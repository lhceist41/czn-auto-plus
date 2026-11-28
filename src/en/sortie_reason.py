"""Stop Sortie once its Reason has run out, instead of running on without the Reason to claim its loot.

Sortie chains runs until the Aether cannot pay for one. Out of Reason, `reason.py` skips Obtain on the Settlement page, or declines the
Charge Reason dialog Obtain opens, and every later run gives its loot up, so each of those runs spends Aether for nothing it keeps.
Upstream's `handle_rational_supply`, further down, would also switch the player's Claim Chaos Loot setting off. The bot never charges
Reason with Aether, so either screen means the claim cannot be paid: Sortie stops there with nothing pressed, and the setting stays as
the player set it. With the setting off the player chose no claims, so the chain goes on.
"""

from ok import Logger

from src.en.dice import find_currency
from src.en.handlers import insert_before, loaded, register
from src.en.notify import announce
from src.en.reason import CHARGE_REASON, CHARGE_REASON_REGION, CLAIMING, OUT_OF_REASON, charge_reason_handler
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The handler `reason.py` declines the dialog with, which the dialog's stop runs just ahead of in Sortie's list.
ANCHOR = charge_reason_handler(None).__name__
SETTLEMENT_ANCHOR = "handle_sortie_reward_settlement"
# Upstream's own reads of the Settlement page: its title, and the Obtain button it presses while claiming.
SETTLEMENT_TITLE, SETTLEMENT_POINT = "结算", (0.550, 0.068)
OBTAIN, OBTAIN_POINT = "获得", (0.848, 0.389)
STOPPED = ("Stopped: Sortie is out of Reason to claim this run's loot, so it pressed nothing rather than start more runs whose loot it "
           "cannot claim. Claim it in the game once you have Reason, then press Start again, or turn Claim Chaos Loot off to keep running "
           "Sortie without claiming loot.")

_patched = False


def stop(task):
    """Tell the player why Sortie stops, and stop it.

    Args:
        task: The running Sortie task.

    Returns:
        True, so the handler claims the frame.
    """
    announce(task, STOPPED)
    task.disable()
    return True


def handle_sortie_out_of_reason(task):
    """Stop Sortie with nothing pressed while the Charge Reason dialog is up.

    Args:
        task: The running Sortie task.

    Returns:
        True when it stopped the task.
    """
    if text_in_region(task, CHARGE_REASON, CHARGE_REASON_REGION) is None:
        return False
    return stop(task)


def settlement_handler(utils_sortie):
    """Build the handler that stops Sortie on the Settlement page where Obtain would need Reason the run does not have.

    Args:
        utils_sortie: Upstream's Sortie module, for the reads its own Settlement handler makes.

    Returns:
        The handler.
    """
    def handle_sortie_settlement_out_of_reason(task):
        title = utils_sortie.find_box_at_point(task, *SETTLEMENT_POINT)
        obtain = utils_sortie.find_box_at_point(task, *OBTAIN_POINT)
        if not (title and title.name == SETTLEMENT_TITLE and obtain and obtain.name == OBTAIN):
            return False
        if not utils_sortie._get_config_value(task, CLAIMING, False):
            return False
        if (getattr(task, "node_status", None) or {}).get(OUT_OF_REASON):
            return stop(task)
        counter = find_currency(task.all_texts or [], task.width, task.height)
        # A counter that does not read is not 0, so it goes on as before and the dialog's stop catches a claim that cannot be paid.
        if counter is None or counter[0] > 0:
            return False
        return stop(task)

    return handle_sortie_settlement_out_of_reason


def apply():
    """Stop Sortie ahead of the Charge Reason decline and of the Settlement page's skipped Obtain. After `reason.apply`."""
    global _patched
    if _patched:
        return

    def install():
        insert_before(ANCHOR, handle_sortie_out_of_reason, only=("utils_sortie",))
        utils_sortie = loaded("utils_sortie")
        if utils_sortie is not None:
            insert_before(SETTLEMENT_ANCHOR, settlement_handler(utils_sortie), only=("utils_sortie",))

    register(install)
    _patched = True
