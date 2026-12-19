"""Open the Story hub and the newest chapter when Story is started on the Lobby, where upstream's Lobby stop would end it at once.

Story carries upstream's Lobby stop so that a run reaching the Lobby partway stops rather than tap templates on it. Started
there, Story now presses the Lobby's Story key once and taps the hub's Story card, which opens the newest chapter's map on its
next node, and plays from there. On an account whose story is finished, the Lobby and the card read `Chapter N Completed`:
the card is left alone and the hub goes to Battle Missions. A Lobby showing a tutorial guide stops Story with nothing
pressed: a key under a guide can leave the guide stuck. Any later Lobby in the run still goes to upstream's stop.
"""

import re
import time

from ok import Logger

from src.en import battle_missions, daily, skip_tutorial
from src.en.handlers import insert_before, register
from src.en.runs import forgetting, stop
from src.en.screen import centre_of, frame_of, in_region, text_in_region
from src.en.spend_guard import cleaned
from src.en.story import tap
from src.en.story_relay import chapter_map

logger = Logger.get_logger(__name__)

STORY_MODE = "StoryMode"
# The Lobby's Story entry, read at (0.884, 0.156) where upstream's stop looks, and the episode line under it, read at
# (0.822-0.823, 0.193-0.194). OCR reads `Act 1-Chapter 3, Episode 1` and also `Aot 1-Chapter 3, Episode1`.
LOBBY_STORY = "故事"
LOBBY_STORY_REGION = (0.84, 0.12, 0.93, 0.19)
EPISODE = re.compile(r"chapter\s*\d+\s*,?\s*episode\s*\d+")
# A finished story reads `Chapter 4 Completed` there instead, at (0.844, 0.194) on the Lobby and (0.291, 0.817) on the hub.
COMPLETED = re.compile(r"chapter\s*\d+\s*completed")
LOBBY_EPISODE_REGION = (0.70, 0.17, 0.95, 0.22)
# A tutorial guide on the Lobby: `Skip Tutorial` read at (0.879, 0.056), and its box's line `Please proceed to the Epione
# Center.` at (0.572, 0.552), which one capture read without `Skip Tutorial`.
SKIP_TUTORIAL = "skiptutorial"
SKIP_TUTORIAL_REGION = (0.80, 0.02, 0.96, 0.09)
GUIDE_LINE = "pleaseproceedtothe"
# A guide's box low over the dimmed Lobby, which a guide with no Skip Tutorial button shows alone: `You can enter Galactic
# Disaster through` at (0.533, 0.863) and `the banner and Events page.` at (0.492, 0.898). A plain Lobby reads no text there.
LOBBY_GUIDE_REGION = (0.30, 0.82, 0.72, 0.95)
# The key the Lobby shows under its Story entry, which opens the Story hub.
STORY_KEY = "1"
# The hub's Story card: its title `故事` read at (0.331, 0.772) and the episode line at (0.269-0.270, 0.816). Battle Missions'
# card sits right of it from x 0.55.
HUB_STORY_REGION = (0.10, 0.74, 0.45, 0.85)
# How long a press gets to move the screen on before Story stops.
WAIT_SECONDS = 5.0
# Set on Story: when the Lobby key and the hub card were pressed, each with whether another screen has shown since.
ENTRY = "_en_story_entry_key"
CARD = "_en_story_entry_card"
# Set on Story once a chapter map has shown, after which the Lobby key is never pressed.
ON_CHAPTER = "_en_story_entry_on_chapter"
# Set on Story when the Lobby it pressed the key on read the story finished, so the hub's Story card is never tapped, even
# on a pass that misses the card's own line.
FINISHED = "_en_story_entry_finished"
MARKS = (ENTRY, CARD, ON_CHAPTER, FINISHED)

GUIDE_STOP = ("Story stopped with nothing pressed: the game is showing a tutorial guide on the Lobby. Follow it in the game, "
              "then start Story again.")
LOBBY_STOP = "Story pressed the Lobby's Story key and the Lobby still shows. Open the Story hub in the game, then start Story again."
HUB_STOP = "Story tapped the Story card on the Story hub and the hub still shows. Open the chapter in the game, then start Story again."

_patched = False


def story_line(task, pattern, region):
    """Find a box in a region whose text matches an episode or finished-story line, or None."""
    return next((box for box in task.all_texts
                 if pattern.search(box.name.casefold()) and in_region(box, region, task.width, task.height)), None)


def lobby_shown(task):
    """Say whether the screen is the Lobby, by its Story entry and the episode or finished-story line under it.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True on the Lobby with its menu up.
    """
    return (text_in_region(task, LOBBY_STORY, LOBBY_STORY_REGION) is not None
            and any(story_line(task, pattern, LOBBY_EPISODE_REGION) is not None for pattern in (EPISODE, COMPLETED)))


def guide_shown(task):
    """Say whether a tutorial guide is up on the Lobby.

    Args:
        task: The running task on the Lobby, whose `all_texts` holds the current OCR pass.

    Returns:
        True when `Skip Tutorial` or a guide's `Please proceed to the` line is read, any line is read in the guide's box, or
        the frame shows the Skip Tutorial button's outline, which catches a guide whose text OCR missed or worded otherwise.
    """
    if (any(cleaned(box.name) == SKIP_TUTORIAL and in_region(box, SKIP_TUTORIAL_REGION, task.width, task.height) for box in task.all_texts)
            or any(cleaned(box.name).startswith(GUIDE_LINE) for box in task.all_texts)
            or any(in_region(box, LOBBY_GUIDE_REGION, task.width, task.height) for box in task.all_texts)):
        return True
    frame = frame_of(task)
    return frame is not None and skip_tutorial.ring_shown(frame)


def story_card(task):
    """Find the Story card's episode line, or its title, on the Story hub.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The box to tap, or None when neither is read.
    """
    for box in task.all_texts:
        if EPISODE.search(box.name.casefold()) and in_region(box, HUB_STORY_REGION, task.width, task.height):
            return box
    return text_in_region(task, LOBBY_STORY, HUB_STORY_REGION)


def moved_on(task, mark):
    """Note that another screen has shown since a press, so the press took.

    Args:
        task: Story mode.
        mark: `ENTRY` or `CARD`.
    """
    pressed = vars(task).get(mark)
    if pressed is not None:
        setattr(task, mark, (pressed[0], True))


def waited_out(task, mark):
    """Say whether a press has had `WAIT_SECONDS` with its screen showing throughout.

    Args:
        task: Story mode.
        mark: `ENTRY` or `CARD`, already set.

    Returns:
        None while the press is still waiting, True once it has waited too long, and False when another screen has shown since.
    """
    pressed, moved = vars(task)[mark]
    if moved:
        return False
    return time.monotonic() - pressed >= WAIT_SECONDS or None


def handle_lobby_story_entry(task):
    """Press the Lobby's Story key once per run, ahead of upstream's Lobby stop, and stop if it does not take.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the key was pressed, Story waits for it or Story stopped, which claims the frame. False off the Lobby, and
        on a Lobby reached after the key took or after a chapter map, which upstream's stop then ends.
    """
    if type(task).__name__ != STORY_MODE or ON_CHAPTER in vars(task):
        return False
    pressed = vars(task).get(ENTRY)
    lobby = lobby_shown(task)
    if not lobby and chapter_map(task):
        # Story on a chapter is under way, so a Lobby later in the run is left to upstream's stop with no key.
        setattr(task, ON_CHAPTER, True)
        return False
    # The Lobby's Story entry read without its episode line is still the Lobby, so the key has not taken yet.
    if not (lobby or (pressed is not None and not pressed[1] and text_in_region(task, LOBBY_STORY, LOBBY_STORY_REGION) is not None)):
        moved_on(task, ENTRY)
        return False
    if pressed is None:
        if guide_shown(task):
            return stop(task, GUIDE_STOP)
        if story_line(task, COMPLETED, LOBBY_EPISODE_REGION) is not None:
            setattr(task, FINISHED, True)
        setattr(task, ENTRY, (time.monotonic(), False))
        task.log_info("Story starts on the Lobby, opening the Story hub")
        task.send_key(STORY_KEY, after_sleep=1)
        return True
    waited = waited_out(task, ENTRY)
    if waited is None:
        return True
    return stop(task, LOBBY_STOP) if waited else False


def handle_hub_story_card(task):
    """Tap the hub's Story card once after the Lobby key, ahead of the hub's Battle Missions tap, and stop if it does not take.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the card was tapped, Story waits for it or Story stopped, which claims the frame. False when Story did not
        start on the Lobby, the card already took, or the story is finished, which leaves the hub to
        `battle_missions.handle_story_hub` as before.
    """
    if type(task).__name__ != STORY_MODE or ENTRY not in vars(task) or FINISHED in vars(task):
        return False
    if battle_missions.on_hub(task) is None:
        moved_on(task, CARD)
        return False
    if CARD in vars(task):
        waited = waited_out(task, CARD)
        if waited is None:
            return True
        return stop(task, HUB_STOP) if waited else False
    if story_line(task, COMPLETED, HUB_STORY_REGION) is not None:
        setattr(task, FINISHED, True)
        return False
    card = story_card(task)
    if card is None:
        return False
    point = centre_of(card, task.width, task.height)
    for hit in [card] + daily.boxes_at(task, point):
        marker = daily.refused(hit.name)
        if marker:
            task.log_info(f"not pressing the Story card: the box there reads {hit.name!r} ({marker!r})")
            return stop(task, f"Stopped: Story would have pressed {hit.name!r} for the Story card. Check the game, then press Start again.")
    setattr(task, CARD, (time.monotonic(), False))
    task.log_info("Story hub, opening the newest chapter")
    tap(task, point)
    return True


def install():
    """Put the Lobby key ahead of upstream's Lobby stop and the hub card ahead of the Battle Missions tap, in Story's list only."""
    insert_before("handle_non_battle_page", handle_lobby_story_entry, only=("utils_story",))
    insert_before("handle_story_hub", handle_hub_story_card, only=("utils_story",))


def apply():
    """Have Story started on the Lobby open the newest chapter."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, a Story started again on the Lobby would not open the Story hub a second time")
    else:
        # A Story stopped for any reason, or started again, may open the hub from the Lobby once more.
        BaseTask.disable = forgetting(MARKS, BaseTask.disable)
        BaseTask.enable = forgetting(MARKS, BaseTask.enable)
    register(install)
    _patched = True
