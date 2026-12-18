"""Close an unlock banner in Story on its `Tap the screen.`, follow one offering `Go Now`, and stop on one offering a tutorial.

After a chapter clear the game shows its unlock banners over the chapter map. Left to the rest of Story's list, the dialogue
tap presses beside a `Go Now` banner, which ignores such taps, until the stuck stop, and nothing takes a `Proceed with
Tutorial` banner. `Go Now` moves to the story node the game picks, which can be a new story in another chapter that the
map pan never reaches, so Story follows it and leaves the question it raises to the centred Confirm below.
"""

from ok import Logger

from src.en import daily, unlock_banner
from src.en.handlers import insert_before, register
from src.en.runs import forgetting, stop
from src.en.screen import centre_of
from src.en.spend_guard import cleaned
from src.en.story import tap

logger = Logger.get_logger(__name__)

STORY_MODE = "StoryMode"
GO_NOW = "gonow"
# Set on Story: the line of the banner last pressed, and the presses on it.
LINE = "_en_story_banner_line"
PRESSES = "_en_story_banner_presses"
MARKS = (LINE, PRESSES)
# Presses on one banner line in a run before Story stops: one press takes a banner, so a line offered past these is one the
# game keeps ignoring.
TAP_LIMIT = 3
GO_NOW_LIMIT = 2
# Story's first own handler: every handler that taps in Story's list sits below it.
ANCHOR = "handle_center_confirm"

_patched = False


def refusal(task, banner, point):
    """Give the stop line for a press on a banner's control that must not land, or None.

    Args:
        task: Story mode.
        banner: The `unlock_banner.Banner` read on this pass.
        point: Where the press would land, as screen fractions.

    Returns:
        The stop line when a box under the point must never be pressed, or reads another banner button than `Go Now`, which
        the reader may have passed over for the `Go Now` read at the same spot; None otherwise.
    """
    under = daily.boxes_at(task, point)
    for hit in [banner.control] + under:
        marker = daily.refused(hit.name)
        if marker:
            task.log_info(f"not pressing the unlock banner: the box there reads {hit.name!r} ({marker!r})")
            return (f"Stopped: Story would have pressed {hit.name!r} on the unlock banner '{unlock_banner.name_of(banner)}'. "
                    "Check the game, then press Start again.")
    if banner.layout == unlock_banner.BUTTON:
        other = next((hit for hit in under if cleaned(hit.name) in unlock_banner.BUTTONS and cleaned(hit.name) != GO_NOW), None)
        if other is not None:
            return unlock_banner.button_stop(banner._replace(control=other))
    return None


def handle_story_unlock_banner(task):
    """Close a tap banner, follow `Go Now`, or stop on any other button, which starts a tutorial nothing presses.

    A caption read without its title and line is a tap banner still fading in: the frame is taken with nothing pressed, so
    neither the entrance tap nor the dialogue tap lands on it. The presses count afresh for each banner, told by its line,
    and the same line still showing after its limit stops the run.

    Args:
        task: The running mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when a banner was pressed or held, or Story stopped, which claims the frame.
    """
    if type(task).__name__ != STORY_MODE:
        return False
    banner = unlock_banner.read(task)
    if banner is None:
        return unlock_banner.fading_in(task)
    if banner.layout == unlock_banner.BUTTON and cleaned(banner.control.name) != GO_NOW:
        return stop(task, unlock_banner.button_stop(banner))
    line = cleaned(banner.line.name)
    presses = vars(task).get(PRESSES, 0) if vars(task).get(LINE) == line else 0
    limit = TAP_LIMIT if banner.layout == unlock_banner.TAP else GO_NOW_LIMIT
    if presses >= limit:
        return stop(task, unlock_banner.stuck_stop(banner, limit))
    point = centre_of(banner.control, task.width, task.height)
    refused = refusal(task, banner, point)
    if refused:
        return stop(task, refused)
    setattr(task, LINE, line)
    setattr(task, PRESSES, presses + 1)
    if banner.layout == unlock_banner.TAP:
        task.log_info(unlock_banner.closing(banner))
    else:
        task.log_info(f"following the unlock banner '{unlock_banner.name_of(banner)}': {banner.line.name.strip()}")
    tap(task, point)
    return True


def install():
    """Put the banner ahead of Story's centred Confirm, and so ahead of every Story handler that taps."""
    insert_before(ANCHOR, handle_story_unlock_banner, only=("utils_story",))


def apply():
    """Have Story close, follow or stop on the game's unlock banners."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, a banner's press count of one run may count towards the next run's limit")
    else:
        # A Story stopped for any reason, or started again, counts its banner presses from nothing.
        BaseTask.disable = forgetting(MARKS, BaseTask.disable)
        BaseTask.enable = forgetting(MARKS, BaseTask.enable)
    register(install)
    _patched = True
