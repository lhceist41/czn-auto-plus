"""Keep the app's own update check at start off the network when it runs from a git checkout.

In a plain git checkout, pyappify answers that check by fetching every tag and the default branch from `origin` into the repository.
The About page's Check and Update buttons still do that when pressed, and the launcher and installed builds keep their check.
"""

from ok import Logger

from src.en.framework import import_ui

logger = Logger.get_logger(__name__)

_patched = False


def skipping_checkout(original):
    """Wrap `UpdateCard.check_for_updates` so the automatic check does nothing in a plain git checkout.

    Args:
        original: The unbound `check_for_updates` being replaced.

    Returns:
        The replacement.
    """
    def check_for_updates(self, automatic=False):
        """Check as before, unless the app started the check itself from a git checkout.

        Args:
            self: The update card.
            automatic: True for the check the app runs at start, False for the user's own press.
        """
        # Another run or a commit may be using that repository, so nothing is written into it without a press. The card
        # asked pyappify once when it was built and took an error there as False, so a failing ask never breaks the start.
        if automatic and getattr(self, "local_checkout", False):
            logger.info("skipping the update check at start: the app runs from a git checkout")
            return None
        return original(self, automatic=automatic)

    return check_for_updates


def apply():
    """Patch the update card. Safe to call twice."""
    global _patched
    if _patched:
        return
    update_card = import_ui("about.UpdateCard", "UpdateCard")
    if update_card is None:
        return
    update_card.check_for_updates = skipping_checkout(update_card.check_for_updates)
    _patched = True
