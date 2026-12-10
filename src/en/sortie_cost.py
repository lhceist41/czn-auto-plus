"""Stop Sortie on its formation when the Aether on hand does not cover the run's entry cost.

Upstream's `handle_battle_member_config` presses the formation's Enter without reading the cost beside it or the Aether
counter. Short of Aether, that press opens Recharge Aether, whose Confirm spends Aether Cells or Crystals. So the press
goes ahead only once both numbers read and the counter covers the cost; otherwise Sortie stops with nothing pressed,
after waiting a few seconds for numbers that did not read.
"""

import re
import time

from ok import Logger

from src.en.dashboard import give_up
from src.en.handlers import insert_before, loaded, register
from src.en.notify import announce
from src.en.runs import forgetting
from src.en.screen import in_region

logger = Logger.get_logger(__name__)

# Upstream's own reads: the title it claims the page by, and the line under a set combatant that sends it to Enter.
TITLE = "主战员配置"
TITLE_POINT = (0.130, 0.043)
COMBATANT_POINT = (0.188, 0.799)
ANCHOR = "handle_battle_member_config"
# The Aether counter read "231/240十" and "49/240+" centred at (0.807-0.811, 0.047), the Aether Cells count "0/9+" at
# (0.961, 0.048) beside it. The cost read "10" at (0.948-0.949, 0.914), right of Enter.
AETHER_REGION = (0.74, 0.02, 0.88, 0.08)
COST_REGION = (0.93, 0.89, 0.97, 0.94)
# OCR reads the counter's plus sign as "+", "十", "÷" or "-", so any one character goes; the Aether is the first number either way.
AETHER = re.compile(r"(\d+)/(\d+)\D?")
COST = re.compile(r"\d+")
# A page still drawing in, or one misread pass, gets this long to read both numbers before Sortie stops: several passes,
# well past the page's draw-in, and short enough that a page that never reads stops the session soon.
UNREAD_SECONDS = 5
# Unread passes this far apart belong to separate visits, so the wait starts afresh. Kept well above `UNREAD_SECONDS` and
# above the longest pause between passes seen in the bot's logs (42 s), so a slow PC still reaches the stop.
UNREAD_GAP_SECONDS = 60
# `(first, latest)` `time.monotonic()` of the formation's unread passes.
UNREAD = "_en_sortie_cost_unread"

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
    # The page always shows a cost, so a 0 is a misread rather than a free run.
    return (int(aether.group(1)) if aether else None, (int(cost.group()) or None) if cost else None)


def unread_for(task):
    """Note an unread pass on the formation and say how long it has gone unread.

    Args:
        task: The running task, which carries the wait.

    Returns:
        Seconds since the first unread pass of this visit.
    """
    now = time.monotonic()
    first, latest = getattr(task, UNREAD, None) or (None, None)
    if first is None or now - latest >= UNREAD_GAP_SECONDS:
        first = now
    setattr(task, UNREAD, (first, now))
    return now - first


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
            setattr(task, UNREAD, None)
            return False
        combatant = utils_sortie.find_box_at_point(task, *COMBATANT_POINT)
        # With no combatant set upstream taps the empty slot, which spends nothing.
        if not (combatant and combatant.name.strip()):
            setattr(task, UNREAD, None)
            return False
        aether, cost = aether_and_cost(task)
        if aether is None or cost is None:
            # Claimed with nothing pressed, so upstream's Enter behind this waits too.
            if unread_for(task) < UNREAD_SECONDS:
                return True
            setattr(task, UNREAD, None)
            give_up(task, "Stopped: Sortie could not read the run's Aether cost or your Aether on the formation, so it did not press "
                          "Enter. Check the game, then press Start again.")
            return True
        if aether >= cost:
            setattr(task, UNREAD, None)
            return False
        setattr(task, UNREAD, None)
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
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, Sortie's wait for the formation's numbers will carry over between runs")
    else:
        # Every Start waits afresh, so a Start soon after Stop was pressed during the wait does not carry that wait on.
        BaseTask.enable = forgetting((UNREAD,), BaseTask.enable)

    def install():
        utils_sortie = loaded("utils_sortie")
        if utils_sortie is None:
            return
        insert_before(ANCHOR, cost_handler(utils_sortie), only=("utils_sortie",))

    register(install)
    _patched = True
