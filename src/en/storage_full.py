"""Stop the run on an error when a full Save Data or Memory Fragments collection keeps it from entering.

Upstream's `handle_center_confirm` presses the dialog's Confirm, which only closes it, and Team Formation's Enter then raises it again,
so the run loops there for as long as it is left. Freeing space is the player's call, so the run stops with the reason instead.
"""

from src.en.handlers import insert_before, register
from src.en.screen import lines_in, text_in_region

# The dialog's body, read in English off the Global client: "You cannot enter as it exceeds the possession limit of <collection>."
WARNING = "possession limit of "
WARNING_REGION = (0.1, 0.4, 0.9, 0.56)
# The collections the body can name.
COLLECTIONS = ("Save Data", "Memory Fragments")
# The handler this runs ahead of, so the dialog never reaches its Confirm.
ANCHOR = "handle_center_confirm"

_patched = False


class StorageFull(Exception):
    """Raised to stop the run, which the executor reports as an error with a notification and a screenshot."""


def handle_storage_full(task):
    """Stop the run when the game refuses to enter because a collection is full.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        False when the dialog is not on screen. Otherwise it raises instead of returning.

    Raises:
        StorageFull: The dialog is up, so the run has to stop.
    """
    joined = lines_in(task, WARNING_REGION).casefold().replace(" ", "")
    for collection in COLLECTIONS:
        phrase = WARNING + collection
        if text_in_region(task, phrase, WARNING_REGION) is not None or phrase.casefold().replace(" ", "") in joined:
            raise StorageFull(f"{collection} is full, so the game will not enter a run. Free some space, then start again.")
    return False


def apply():
    """Stop any mode that meets a full collection dialog, ahead of the Confirm that would close it."""
    global _patched
    if _patched:
        return
    register(lambda: insert_before(ANCHOR, handle_storage_full))
    _patched = True
