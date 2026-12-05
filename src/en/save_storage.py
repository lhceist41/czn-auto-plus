"""Stop the run on an error when a full Save Data collection keeps it from entering.

Upstream's `handle_center_confirm` presses the dialog's Confirm, which only closes it, and Team Formation's Enter then raises it again,
so the run loops there for as long as it is left. Freeing save slots is the player's call, so the run stops with the reason instead.
"""

from src.en.handlers import insert_before, register
from src.en.screen import text_in_region

# The dialog's body, read in English off the Global client: "You cannot enter as it exceeds the possession limit of Save Data."
WARNING = "possession limit of Save Data"
WARNING_REGION = (0.1, 0.4, 0.9, 0.56)
# The handler this runs ahead of, so the dialog never reaches its Confirm.
ANCHOR = "handle_center_confirm"

_patched = False


class SaveStorageFull(Exception):
    """Raised to stop the run, which the executor reports as an error with a notification and a screenshot."""


def handle_save_storage_full(task):
    """Stop the run when the game refuses to enter because Save Data is full.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        False when the dialog is not on screen. Otherwise it raises instead of returning.

    Raises:
        SaveStorageFull: The dialog is up, so the run has to stop.
    """
    if text_in_region(task, WARNING, WARNING_REGION) is None:
        return False
    raise SaveStorageFull("Save Data is full, so the game will not enter a run. Free some save slots, then start again.")


def apply():
    """Stop any mode that meets the full Save Data dialog, ahead of the Confirm that would close it."""
    global _patched
    if _patched:
        return
    register(lambda: insert_before(ANCHOR, handle_save_storage_full))
    _patched = True
