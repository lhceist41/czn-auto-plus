"""Stop Sortie on its formation when the Aether on hand does not cover the run's entry cost.

Upstream's `handle_battle_member_config` presses the formation's Enter without reading the cost beside it or the Aether
counter. Short of Aether, that press opens Recharge Aether, whose Confirm spends Aether Cells or Crystals. So the press
goes ahead only once both numbers read and the counter covers the cost; otherwise Sortie stops with nothing pressed.
"""

import re

from src.en.handlers import insert_before, loaded, register
from src.en.notify import announce
from src.en.screen import in_region

# Upstream's own reads: the title it claims the page by, and the line under a set combatant that sends it to Enter.
TITLE = "主战员配置"
TITLE_POINT = (0.130, 0.043)
COMBATANT_POINT = (0.188, 0.799)
ANCHOR = "handle_battle_member_config"
# The Aether counter read "231/240十" and "49/240+" centred at (0.807-0.811, 0.047), the Aether Cells count "0/9+" at
# (0.961, 0.048) beside it. The cost read "10" at (0.948-0.949, 0.914), right of Enter.
AETHER_REGION = (0.74, 0.02, 0.88, 0.08)
COST_REGION = (0.93, 0.89, 0.97, 0.94)
# OCR reads the counter's plus sign as "+", "十" or "÷".
AETHER = re.compile(r"(\d+)/(\d+)[+十÷]?")
COST = re.compile(r"\d+")

_patched = False


def number_in(task, region, pattern):
    """Find the first box in a region whose text, spaces out, matches a pattern whole.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        region: Where to look, as screen fractions.
        pattern: The pattern the whole text must match.

    Returns:
        The match, or None.
    """
    for box in getattr(task, "all_texts", None) or []:
        found = pattern.fullmatch(box.name.replace(" ", ""))
        if found and in_region(box, region, task.width, task.height):
            return found
    return None


def aether_and_cost(task):
    """Read the Aether on hand and the run's cost off the formation.

    Args:
        task: The running task.

    Returns:
        `(aether, cost)`, each None where it did not read.
    """
    aether = number_in(task, AETHER_REGION, AETHER)
    cost = number_in(task, COST_REGION, COST)
    return (int(aether.group(1)) if aether else None, int(cost.group()) if cost else None)


def cost_handler(utils_sortie):
    """Build the handler that stops Sortie where upstream would press Enter without the Aether to cover it.

    Args:
        utils_sortie: Upstream's Sortie module, whose reads decide when `handle_battle_member_config` presses Enter.

    Returns:
        The handler.
    """
    def handle_sortie_cost(task):
        title = utils_sortie.find_box_at_point(task, *TITLE_POINT)
        if not (title and utils_sortie._get_game_text(task, TITLE) in title.name):
            return False
        combatant = utils_sortie.find_box_at_point(task, *COMBATANT_POINT)
        # With no combatant set upstream taps the empty slot, which spends nothing.
        if not (combatant and combatant.name.strip()):
            return False
        aether, cost = aether_and_cost(task)
        if aether is not None and cost is not None and aether >= cost:
            return False
        if aether is None or cost is None:
            announce(task, "Stopped: Sortie could not read the run's Aether cost or your Aether on the formation, so it did not press "
                           "Enter. Check the game, then press Start again.")
        else:
            announce(task, f"Stopped: a Sortie run costs {cost} Aether and you have {aether}, so Sortie did not press Enter. "
                           "Press Start again once you have the Aether.")
        task.disable()
        return True

    return handle_sortie_cost


def apply():
    """Check the Aether ahead of Sortie's formation handler."""
    global _patched
    if _patched:
        return

    def install():
        utils_sortie = loaded("utils_sortie")
        if utils_sortie is None:
            return
        insert_before(ANCHOR, cost_handler(utils_sortie), only=("utils_sortie",))

    register(install)
    _patched = True
