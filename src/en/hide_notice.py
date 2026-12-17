"""Tick the opt-out on popups that offer to stay hidden for a week or for the day.

Upstream only presses Confirm on them, so the same notices come back on every run or every card. Global puts a checkbox on the popup, which
is ticked here and the Confirm press is left to the handlers that already do it.
"""

import time

from ok import Logger

from src.en.handlers import insert_before, register
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The checkbox captions, "Don't see for a week" and "Do not show again for today.", cut no shorter so a line of dialogue does not match.
# "Do not show until next login" stays out, since `battle.py` reads the end-of-turn warning carrying it.
CAPTIONS = ("see for a week", "show again for today")
# The whole screen, as (x1, y1, x2, y2). Popups differ in height, so the caption has no one place.
ANYWHERE = (0.0, 0.0, 1.0, 1.0)
# How long the popup gets to finish opening before the box is tapped. A tap that lands while it opens can dismiss it.
SETTLE_SECONDS = 1
# A second tap would untick the box, so it is left alone this long after one.
RETRY = 30
# Set on the task: when a box was last ticked.
TICKED = "_en_hide_notice_ticked"

_patched = False


def handle_hide_notice(task):
    """Tick the opt-out on a popup that offers one.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it ticked the box, so Confirm is pressed on a later frame.
    """
    caption = next((box for text in CAPTIONS if (box := text_in_region(task, text, ANYWHERE))), None)
    if caption is None or time.monotonic() - getattr(task, TICKED, float("-inf")) < RETRY:
        return False
    logger.info(f"the popup offers to stay hidden, so that is ticked: {caption.name}")
    task.sleep(SETTLE_SECONDS)
    task.click_box(caption)
    setattr(task, TICKED, time.monotonic())
    return True


def install():
    """Put the tick ahead of the centre Confirm in every mode that presses it."""
    insert_before("handle_center_confirm", handle_hide_notice)


def apply():
    """Tick the opt-out on popups before they are confirmed."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
