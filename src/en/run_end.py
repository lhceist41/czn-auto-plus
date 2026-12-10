"""Pass the closing screens of the Chaos run that reaches the run limit, then stop on the screen the next run starts from.

Upstream's stop for `几轮后停止(0为不停止)` reads no screen and fires on the first frame after the run is counted, so Chaos
would stop on that run's result with its Confirm still up and its saves not yet stored. Instead, Chaos presses the
result's Confirm and the Next of the Exploration Results and Save Data screens, the same presses every other run gets,
and stops once the Team Formation or The Blue Pot's detail shows. It presses nothing else on the way: no save is ever
deleted, and the save threshold is not applied to that last run, so all its saves are kept.
"""

import time
from collections import Counter

from ok import Logger

from src.en import daily
from src.en.chaos_entry import (HUB_CARD_REGION, HUB_TITLE_REGION, MAP_INTRODUCTION, MAP_TITLE_REGION, box_in, reads_blue_pot,
                                reads_chaos, reads_manifestation)
from src.en.handlers import insert_before, loaded, register, standing_in
from src.en.runs import forgetting, stop
from src.en.screen import in_region, text_in_region
from src.en.spend_guard import cleaned
from src.en.story import team_formation
from src.en.story_relay import SAVE_LIMIT, SAVE_LIMIT_REGION
from src.en.summary import SAVE_DATA_SCREENS, SAVE_DETAILS, SAVE_DETAILS_REGION

logger = Logger.get_logger(__name__)

CHAOS_MODE = "ChaosMode"
LIMIT = "几轮后停止(0为不停止)"
SAVE_THRESHOLD = "保留大于多少TB的存档"
ROUNDS = "total_rounds"
# Ahead of upstream's own stop, which would otherwise end the run on the first closing frame.
ANCHOR = "handle_auto_stop"
ONLY = ("utils_chaos",)

WHOLE_SCREEN = (0.0, 0.0, 1.0, 1.0)
# The Exploration Results title, read at (0.625, 0.122), where upstream's result handler looks for it.
RESULT_TITLE = "探险结果"
RESULT_TITLE_REGION = (0.45, 0.05, 0.80, 0.20)
# The run result after it: `MVP` at (0.087, 0.202) and `Reward` at (0.614-0.624, 0.626). The Exploration Results page reads
# `MVP` too, but never `Reward`.
MVP = "mvp"
MVP_REGION = (0.0, 0.12, 0.25, 0.30)
# A lost run's result shows no `MVP`, but it and every won one read `Chaos Size` at (0.693-0.697, 0.272-0.274). Battle
# Mission and Promotion Mission results read `MVP` and `Reward` too, with the mission (`B1 Battle Missions`) on that line
# instead, at times split into `B4 Battle` and `Missions`.
CHAOS_SIZE = "Chaos Size"
MISSIONS = "Missions"
CHAOS_SIZE_REGION = (0.55, 0.24, 0.85, 0.31)
REWARD = "reward"
REWARD_REGION = (0.40, 0.50, 0.85, 0.75)
# Next, read at (0.934-0.940, 0.917-0.918), in upstream's Next region, and the whole box inside the button, which spans
# y 0.883-0.954. The trash icons of the saves end at y 0.837, so no misread or merged box can lead a press there.
NEXT = "下一步"
NEXT_REGION = (0.833, 0.885, 0.954, 0.957)
NEXT_BAND = (0.87, 0.96)
# Confirm on the run result, read at (0.917, 0.917) on the round button, right of its `进入` key hint at (0.807, 0.887).
CONFIRM = "确认"
CONFIRM_REGION = (0.90, 0.85, 1.0, 1.0)
# A dialog's buttons. Any Cancel means a dialog, and on the Save Data screens so does any Confirm or OK.
CANCEL = "取消"
SAVE_DIALOG = (CONFIRM, "确定", CANCEL)
# The Blue Pot named on its detail, read at (0.760, 0.215), above the detail's own Enter.
DETAIL_PLANET_REGION = (0.60, 0.15, 0.95, 0.28)

# About three times the 14 s from Exploration Results to the landing seen live, and well short of the stuck stop's 5 minutes.
CLOSING_SECONDS = 45
# A longer gap between two passes of this handler means the loop was not looking (a hold, a pause, a break), so it does
# not count toward `CLOSING_SECONDS`. A pass that presses takes a few seconds at most.
GAP_SECONDS = 10
# A landing the game rests on ends the closing once it has shown this long under one name, counted as closing time.
LANDING_HOLD = 3
# How often one button may be pressed while closing. A third need means the press did not move the screen on.
PRESS_LIMIT = 2
WAIT_SECONDS = 0.5

# Parked on the task: the run count this handler last saw, the closing time so far, when it last looked, its presses,
# the wait it last logged, and the landing showing with the closing time it started at.
SEEN = "_en_run_end_seen"
CLOSING = "_en_run_end_closing"
LAST_PASS = "_en_run_end_last_pass"
PRESSES = "_en_run_end_presses"
WAITING = "_en_run_end_waiting"
LANDING_SINCE = "_en_run_end_landing_since"
MARKS = (SEEN, CLOSING, LAST_PASS, PRESSES, WAITING, LANDING_SINCE)

# The clock the closing time is measured on, here so a test can run it without real time passing.
clock = time.monotonic

MAP_LANDING = "the Chaos Manifestation map"
DETAIL_LANDING = "The Blue Pot's detail"
# The map and the detail turn into the Team Formation by themselves with nothing pressed, seen live within 6 s and 15 s,
# so neither ends the closing while closing time is left.
PASSING = (MAP_LANDING, DETAIL_LANDING)

_patched = False


def runs_done(count):
    """Name how many runs were played, for a stop line."""
    return f"Stopped after {count} run{'' if count == 1 else 's'}"


def limit_of(task, utils):
    """Read the run limit through upstream's config reader, which `src/en/story_relay.py` sets to 0 for a relayed run.

    Args:
        task: The running task.
        utils: Upstream's `utils`.

    Returns:
        The limit, 0 when it is off or unreadable.
    """
    try:
        return max(0, int(utils._get_config_value(task, LIMIT, 0) or 0))
    except (TypeError, ValueError):
        return 0


def threshold_of(task, utils):
    """Read the save threshold, 0 when it is off or unreadable."""
    try:
        return float(utils._get_config_value(task, SAVE_THRESHOLD, 0) or 0)
    except (TypeError, ValueError):
        return 0


def anywhere(task, word):
    """Find a box anywhere on screen whose cleaned text contains a word."""
    return next((box for box in getattr(task, "all_texts", None) or [] if word in cleaned(box.name)), None)


def exact_in(task, word, region):
    """Find a box whose cleaned text is exactly a word, its centre inside a region."""
    return next((box for box in getattr(task, "all_texts", None) or []
                 if cleaned(box.name) == word and in_region(box, region, task.width, task.height)), None)


def next_box(task):
    """Find the Next box, read exactly and lying wholly inside the Next button's band."""
    top, bottom = NEXT_BAND
    return next((box for box in getattr(task, "all_texts", None) or []
                 if cleaned(box.name) == NEXT and in_region(box, NEXT_REGION, task.width, task.height)
                 and box.y >= top * task.height and box.y + box.height <= bottom * task.height), None)


def run_result(task):
    """Say whether a Chaos run's result shows, won or lost, and not a result that names a mission on its size line."""
    return (exact_in(task, REWARD, REWARD_REGION) is not None
            and (exact_in(task, MVP, MVP_REGION) is not None or text_in_region(task, CHAOS_SIZE, CHAOS_SIZE_REGION) is not None)
            and text_in_region(task, MISSIONS, CHAOS_SIZE_REGION) is None)


def save_data(task):
    """Say whether a Save Data screen shows: saving, the collection, or a save's details."""
    return (any(text_in_region(task, screen, WHOLE_SCREEN) for screen in SAVE_DATA_SCREENS)
            or text_in_region(task, SAVE_DETAILS, SAVE_DETAILS_REGION) is not None)


def landing(task):
    """Name the Chaos screen the closing screens led to, or None while they have not.

    Returns:
        The screen's name for the stop line, or None.
    """
    if team_formation(task) and text_in_region(task, SAVE_LIMIT, SAVE_LIMIT_REGION) is not None:
        return "the Team Formation"
    if box_in(task, reads_manifestation, MAP_TITLE_REGION) is not None:
        if text_in_region(task, *MAP_INTRODUCTION) is not None:
            return MAP_LANDING
        # The title alone also shows while the detail draws in.
        return DETAIL_LANDING if box_in(task, reads_blue_pot, DETAIL_PLANET_REGION) is not None else None
    if box_in(task, reads_chaos, HUB_TITLE_REGION) is not None and box_in(task, reads_manifestation, HUB_CARD_REGION) is not None:
        return "the Chaos hub"
    if daily.on_lobby(task):
        return "the Lobby"
    return None


def closing(task, utils):
    """Say whether this pass belongs to closing the last run, and count its time.

    Closing starts only on a pass where the run count has risen to the limit since this handler last looked. A limit
    reached any other way, lowered mid-run for one, is left to upstream's stop, which ends the run at once.

    Args:
        task: The running task.
        utils: Upstream's `utils`.

    Returns:
        True while closing.
    """
    if type(task).__name__ != CHAOS_MODE:
        return False
    count = (getattr(task, "node_status", None) or {}).get(ROUNDS, 0)
    seen = vars(task).get(SEEN)
    vars(task)[SEEN] = count
    limit = limit_of(task, utils)
    if not limit or count < limit:
        # A limit raised or switched off mid-closing ends it, so a later closing starts afresh and needs a new rise.
        for name in (CLOSING, LAST_PASS, PRESSES, WAITING, LANDING_SINCE):
            vars(task).pop(name, None)
        return False
    now = clock()
    if CLOSING not in vars(task):
        if seen is None or count <= seen:
            return False
        vars(task)[CLOSING] = 0.0
        task.log_info(f"run {count} of {limit} done, passing its closing screens before stopping")
        threshold = threshold_of(task, utils)
        if threshold > 0:
            task.log_info(f"the save threshold ({threshold:g} TB) is not applied to the last run: all its saves are kept")
    else:
        last = vars(task).get(LAST_PASS, now)
        if 0 <= now - last <= GAP_SECONDS:
            vars(task)[CLOSING] += now - last
    vars(task)[LAST_PASS] = now
    return True


def landing_held(task, place):
    """Say whether the closing may stop on a landing: one the game rests on has shown for `LANDING_HOLD` seconds of closing
    time, a passing one never, and either once closing time has run out."""
    closed = vars(task).get(CLOSING, 0.0)
    shown, since = vars(task).get(LANDING_SINCE, (None, None))
    if shown != place:
        vars(task)[LANDING_SINCE] = (place, closed)
        since = closed
    return closed >= CLOSING_SECONDS or (place not in PASSING and closed - since >= LANDING_HOLD)


def press(task, utils, handler, box, label, count):
    """Press one closing button through the installed upstream handler, shown that box and no other.

    Args:
        task: The running task.
        utils: Upstream's `utils`, holding the handler as the run installed it.
        handler: The handler's name, `handle_next_step` or `handle_confirm`.
        box: The box this handler picked.
        label: Names the button and screen, for the press count and a stop line.
        count: The runs played, for a stop line.

    Returns:
        True, which claims the frame.
    """
    presses = vars(task).setdefault(PRESSES, Counter())
    if presses[label] >= PRESS_LIMIT:
        return stop(task, f"{runs_done(count)}: {label} stayed on screen after {PRESS_LIMIT} presses. Check the game, then press Start again.")
    vars(task).pop(WAITING, None)
    # Upstream finds its own box by looser rules, so it is shown only the one picked here.
    with standing_in(task, all_texts=[box]):
        pressed = getattr(utils, handler)(task)
    if pressed:
        presses[label] += 1
        return True
    return wait(task, f"{label} is not ready yet", count)


def wait(task, what, count):
    """Hold a closing frame with nothing pressed, and stop once closing has run `CLOSING_SECONDS`.

    Args:
        task: The running task.
        what: What the frame waits for, logged once per change.
        count: The runs played, for the stop line.

    Returns:
        True, which claims the frame.
    """
    if vars(task).get(CLOSING, 0.0) >= CLOSING_SECONDS:
        return stop(task, f"{runs_done(count)}. The last run's closing screens did not finish in {CLOSING_SECONDS} seconds (a screen Chaos "
                          "does not know), so Chaos pressed nothing more. Check the game, then press Start again.")
    if vars(task).get(WAITING) != what:
        vars(task)[WAITING] = what
        task.log_info(f"closing the last run: {what}, pressing nothing")
    task.sleep(WAIT_SECONDS)
    return True


def finish_last_run(task):
    """Pass the closing screens of the run that reached the run limit, then stop on the Chaos start screen they lead to.

    While closing, every frame is claimed, so no handler behind this one sees a closing screen. A Save Data screen can only
    get its Next, and a dialog on any closing screen stops the run with nothing pressed.

    Args:
        task: The running mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True while closing, which claims the frame; False otherwise.
    """
    utils = loaded("utils")
    if utils is None or not closing(task, utils):
        return False
    count = task.node_status.get(ROUNDS, 0)
    if anywhere(task, CANCEL) is not None:
        return stop(task, f"{runs_done(count)}: a dialog opened on the last run's closing screens, and Chaos pressed nothing on it. "
                          "Check the game, then press Start again.")
    if save_data(task):
        if (text_in_region(task, SAVE_DETAILS, SAVE_DETAILS_REGION) is not None
                or any(anywhere(task, word) is not None for word in SAVE_DIALOG)):
            return stop(task, f"{runs_done(count)}: a save's details or a dialog opened on the Save Data screen, and Chaos pressed nothing "
                              "on it. Check the game, then press Start again.")
        box = next_box(task)
        if box is not None:
            return press(task, utils, "handle_next_step", box, "the Save Data Next", count)
        return wait(task, "Save Data is still drawing", count)
    place = landing(task)
    if place is not None and not landing_held(task, place):
        return wait(task, f"{place}, which can still turn into the Team Formation" if place in PASSING else f"{place}, until it holds", count)
    vars(task).pop(LANDING_SINCE, None)
    if place is not None:
        return stop(task, f"{runs_done(count)}, on {place}.", failed=False)
    if text_in_region(task, RESULT_TITLE, RESULT_TITLE_REGION) is not None:
        box = next_box(task)
        if box is not None:
            return press(task, utils, "handle_next_step", box, "the Exploration Results Next", count)
        return wait(task, "Exploration Results has no Next yet", count)
    if run_result(task):
        box = exact_in(task, CONFIRM, CONFIRM_REGION)
        if box is not None:
            return press(task, utils, "handle_confirm", box, "the run result's Confirm", count)
        return wait(task, "the run result has no Confirm yet", count)
    return wait(task, "a screen between the closing screens", count)


def install():
    """Put the closing handler just ahead of upstream's stop in Chaos's list, behind the hand-back to Story."""
    insert_before(ANCHOR, finish_last_run, only=ONLY)


def apply():
    """Have Chaos pass its last run's closing screens before it stops at the run limit."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, the closing marks will carry over between runs")
    else:
        # Every start and every stop forgets the closing, so a new start counts afresh.
        BaseTask.enable = forgetting(MARKS, BaseTask.enable)
        BaseTask.disable = forgetting(MARKS, BaseTask.disable)
    register(install)
    _patched = True
