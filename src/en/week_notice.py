"""Hide Chaos mode notices for a week when a run shows one.

Upstream only presses Confirm on them, so the Nightmare and Hardcore notices come back on every run. Global puts a week-long opt-out on the popup,
which is ticked here and the Confirm press is left to the handlers that already do it.
"""

import time

from ok import Logger

from src.en.handlers import insert_before, register
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The end of the "Don't see for a week" caption beside the checkbox.
CAPTION = "for a week"
# The whole screen, as (x1, y1, x2, y2). No other text on a Chaos screen carries the caption.
ANYWHERE = (0.0, 0.0, 1.0, 1.0)
# A second tap would untick the box, so it is left alone this long after one.
RETRY = 30
# Set on the task: when the box was last ticked.
TICKED = "_en_week_notice_ticked"

_patched = False


def handle_week_notice(task):
    """Tick the week-long opt-out on a popup that offers one.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it ticked the box, so Confirm is pressed on a later frame.
    """
    caption = text_in_region(task, CAPTION, ANYWHERE)
    if caption is None or time.monotonic() - getattr(task, TICKED, float("-inf")) < RETRY:
        return False
    setattr(task, TICKED, time.monotonic())
    logger.info("the notice offers to stay hidden for a week, so that is ticked")
    task.click_box(caption)
    return True


def install():
    """Put the tick ahead of every confirm handler in Chaos."""
    insert_before("handle_center_confirm", handle_week_notice, only=("utils_chaos",))


def apply():
    """Tick the week-long opt-out on Chaos popups."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
