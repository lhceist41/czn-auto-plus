"""Spend the free Command Delegations before entering a Chaos the ordinary way.

Upstream only presses Enter on Chaos's Team Formation screen. Global puts a Delegate button beside it that skips most of the combat, with a
number of free uses that refill daily. Paid Delegation Modules are never spent.
"""

import time

from ok import Logger

from src.en.handlers import insert_before, loaded, register
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The Delegate button and the tag that shows on its left while a free one is held, as (x1, y1, x2, y2).
DELEGATE = "delegate"
DELEGATE_REGION = (0.680, 0.870, 0.830, 0.960)
FREE_REGION = (0.600, 0.870, 0.700, 0.960)
# `ocr.po` rewrites a tag read as exactly "Free" into the Chinese literal.
FREE = ("免费", "free")
# The line only the free popup has. The paid one asks the same question without it.
FREE_MODULE = "free command delegation module"
FREE_MODULE_REGION = (0.250, 0.520, 0.750, 0.600)
# The popup's orange button, read with its icon as "●Enter" and so usually left in English.
CONFIRM = ("enter", "进入")
CONFIRM_REGION = (0.500, 0.620, 0.820, 0.720)
# How long after a tap on Delegate to leave it to Enter. The game refuses Delegate on some Chaos and teams, which would otherwise loop.
RETRY = 30
# Set on the task: when Delegate was last tapped.
TAPPED = "_en_delegate_tapped"

_patched = False


def handle_delegate(task):
    """Tap Delegate on the Team Formation screen while it is marked free.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it tapped Delegate.
    """
    button = text_in_region(task, DELEGATE, DELEGATE_REGION)
    if button is None or not any(text_in_region(task, word, FREE_REGION) for word in FREE):
        return False
    if time.monotonic() - getattr(task, TAPPED, float("-inf")) < RETRY:
        return False
    setattr(task, TAPPED, time.monotonic())
    logger.info("a free Command Delegation is held, so this Chaos is entered with it")
    task.click_box(button)
    task.sleep(1)
    return True


def handle_delegate_confirm(task):
    """Confirm the popup that enters with a free Command Delegation.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it confirmed the popup.
    """
    if text_in_region(task, FREE_MODULE, FREE_MODULE_REGION) is None:
        return False
    for word in CONFIRM:
        button = text_in_region(task, word, CONFIRM_REGION)
        if button is not None:
            task.click_box(button)
            # A run begins here as it does on upstream's Enter, which clears what the last one left behind.
            loaded("utils").reset_mission_status(task)
            task.sleep(1)
            return True
    return False


def install():
    """Put the popup ahead of every confirm handler and the Delegate button just ahead of Enter, in Chaos only."""
    insert_before("handle_center_confirm", handle_delegate_confirm, only=("utils_chaos",))
    insert_before("handle_enter", handle_delegate, only=("utils_chaos",))


def apply():
    """Use the free Command Delegations in Chaos."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
