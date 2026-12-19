"""Re-observe the Chaos start page until its modifiers avoid the blacklist, as far as the season's Chaos currency allows.

Upstream's `handle_season_chaos_initial_page` re-observes only for a low Save Data Storage Limit, and finds the page by its
Chinese title and button. Neither is ever read on the Global client, so a run starts on whatever modifiers it was dealt.
"""

import re

from ok import Logger

from src.en.handlers import loaded, register, wrap
from src.en.screen import in_region, lines_in, text_in_region

logger = Logger.get_logger(__name__)

# This fork's settings, with English keys since upstream ships neither.
REOBSERVE = "Re-observe Bad Modifiers"
MODIFIER_BLACKLIST = "Modifier Blacklist"
# Every penalty family in the client's `zero_system_eff` table (zero_orb_penalty_001-027) as the panel tags it, with its
# effect across levels for the picker's tooltips. The table names Revenge as Retribution and Neglect as Carelessness.
MODIFIER_HELP = {
    "Anxiety": "Cannot rest in Safe Zones.",
    "Elite": "Adds 2 to 8 Elite Areas.",
    "Gangrene": "Lose 3 to 5% Health at the start of each turn, from turn 2.",
    "Harden": "Monsters gain 1 to 2 Fortitude every 3 turns.",
    "Loss": "40 to 70% fewer Credits from battle.",
    "Neglect": "Discard 1 random card at the start of each turn.",
    "Plague": "Max HP decreased by 20 to 50%.",
    "Rage": "Monsters gain 1 to 2 Fury every 3 turns.",
    "Revenge": "When a monster dies, the others gain 1 to 2 Morale.",
    "Tyrant": "Monsters in Elite and Boss Areas gain 10 to 40% Attack and Health.",
}
MODIFIERS = list(MODIFIER_HELP)
# How OCR's casing of a tag maps back to its family.
FAMILY_OF = {name.casefold(): name for name in MODIFIERS}
DEFAULT_BLACKLIST = ["Anxiety", "Plague"]
# Upstream's minimum Save Data Storage Limit, which picks the run on the same button.
SAVE_LIMIT_KEY = "存储数据保存上限大于多少"
# Upstream's default for `SAVE_LIMIT_KEY`.
DEFAULT_SAVE_LIMIT = 120
SAVE_LIMIT = re.compile(r"(?:Save Data Storage Limit|存储数据保存上限)\D*(\d+)", re.I)
# A modifier line opens with its tag, bracketed or not: "[Plague 1] Decrease Max HP" or "Tyrant 2: Increase Attack".
# The level is required, so a wrapped line like "monsters in Elite and Boss Areas" is not read as the Elite modifier.
TAG = re.compile(r"^\W*\[?([a-z]+) ?\d", re.I)
# The page title, read as "Chaos" or glued to "Season Info", where upstream reads it.
TITLE = "Chaos"
TITLE_REGION = (0.075, 0.014, 0.305, 0.090)
# The button, its cost beside it at (0.955, 0.794), and the season's Chaos currency held at (0.846, 0.048).
BUTTON = "Re-observe"
BUTTON_REGION = (0.659, 0.715, 0.993, 0.851)
COST_REGION = (0.90, 0.76, 0.99, 0.83)
CURRENCY_REGION = (0.80, 0.02, 0.88, 0.08)
# The bonus and modifier lines under the run's name, where upstream reads the save limit.
PANEL_REGION = (0.684, 0.308, 0.982, 0.754)
# How far a cut-off list is scrolled to show its last lines. The start page's cuts off after about four modifiers.
SCROLL_NOTCHES = 3
# Long enough for the panel to redraw, so the next frame reads the new modifiers rather than the old ones fading out.
REDRAW_SECONDS = 2
# Names this change in the shared record of what a function already carries.
TAG_NAME = "modifier blacklist"

_patched = False


def modifiers_in(names):
    """Pick out the modifier families tagged in the panel's text.

    Args:
        names: The OCR text of each box in the panel.

    Returns:
        Each family from `MODIFIERS` that opens a box, in reading order.
    """
    matches = (TAG.match(name) for name in names)
    return [FAMILY_OF[match.group(1).casefold()] for match in matches if match and match.group(1).casefold() in FAMILY_OF]


def save_limit_in(text):
    """Read the Save Data Storage Limit out of a panel's text.

    Args:
        text: The panel's OCR lines, joined into one string.

    Returns:
        The limit, or 0 when the text does not carry it.
    """
    limit = SAVE_LIMIT.search(text)
    return int(limit.group(1)) if limit else 0


def required_limit(task, utils_chaos):
    """Read the minimum Save Data Storage Limit a run is entered at.

    Args:
        task: The running task, for its config.
        utils_chaos: The loaded `utils_chaos` module, for its config reader.

    Returns:
        The minimum, from `SAVE_LIMIT_KEY`.
    """
    return int(utils_chaos._get_config_value(task, SAVE_LIMIT_KEY, DEFAULT_SAVE_LIMIT))


def banned_in(task, utils_chaos, modifiers):
    """Pick out the modifiers the `MODIFIER_BLACKLIST` setting names.

    Args:
        task: The running task, for its config.
        utils_chaos: The loaded `utils_chaos` module, for its config reader.
        modifiers: The modifier families read off the screen, from `modifiers_in`.

    Returns:
        Each blacklisted family, in reading order.
    """
    blacklist = utils_chaos._get_config_value(task, MODIFIER_BLACKLIST, DEFAULT_BLACKLIST)
    return [name for name in modifiers if name in blacklist]


def number_in(task, region):
    """Read the first whole number OCR found in a region.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        region: A `(left, top, right, bottom)` tuple in screen fractions.

    Returns:
        The number, or None when no box there is only digits.
    """
    for box in task.all_texts:
        digits = box.name.strip().replace(",", "")
        if digits.isdigit() and in_region(box, region, task.width, task.height):
            return int(digits)
    return None


def scroll_list(task, utils, region, notches, page):
    """Scroll a list at the middle of its region.

    Args:
        task: The running task.
        utils: The loaded `utils` module, for its scroll helper.
        region: The list's `(left, top, right, bottom)` region in screen fractions.
        notches: How far to scroll, negative for down.
        page: The screen's name, for the scroll's log line.
    """
    utils._scroll_card_page(task, (region[0] + region[2]) / 2, (region[1] + region[3]) / 2, notches, page)


def read_past_cut(task, utils, region, page):
    """Scroll a cut-off list down once and read what is then in its region.

    Args:
        task: The running task, whose `ocr` reads a fresh frame.
        utils: The loaded `utils` module, for its scroll helper.
        region: The list's `(left, top, right, bottom)` region in screen fractions.
        page: The screen's name, for the scroll's log line.

    Returns:
        The OCR text of each box in the region after the scroll.
    """
    scroll_list(task, utils, region, -SCROLL_NOTCHES, page)
    return [box.name for box in task.ocr() if in_region(box, region, task.width, task.height)]


def judge(task, utils_chaos, limit, modifiers):
    """Say what is wrong with a run's save limit and modifiers.

    Args:
        task: The running task, for its config.
        utils_chaos: The loaded `utils_chaos` module, for its config reader.
        limit: The Save Data Storage Limit read off the panel, 0 when unread.
        modifiers: The modifier families read off the panel, from `modifiers_in`.

    Returns:
        One line per reason to re-observe, empty when the run can be entered.
    """
    reasons = []
    required = required_limit(task, utils_chaos)
    if limit and limit < required:
        reasons.append(f"Save Data Storage Limit {limit} is below {required}")
    if utils_chaos._get_config_value(task, REOBSERVE, True) and (banned := banned_in(task, utils_chaos, modifiers)):
        reasons.append(f"blacklisted {', '.join(banned)}")
    return reasons


def reasons_to_reobserve(task, utils_chaos, utils):
    """Say what is wrong with the run on offer, reading past the panel's cut when the visible part passes.

    A panel scrolled to find a reason is scrolled back, so the next roll is read from its save limit down.

    Args:
        task: The running task, on the Chaos start page.
        utils_chaos: The loaded `utils_chaos` module, for its config reader.
        utils: The loaded `utils` module, for its scroll helper, or None to read only what is on screen.

    Returns:
        One line per reason to re-observe, empty when the run can be entered.
    """
    panel = [box.name for box in task.all_texts if in_region(box, PANEL_REGION, task.width, task.height)]
    modifiers = modifiers_in(panel)
    limit = save_limit_in(lines_in(task, PANEL_REGION))
    reasons = judge(task, utils_chaos, limit, modifiers)
    # The save limit sits at the top, so below the cut only the blacklist can find a reason.
    if not reasons and utils is not None and utils_chaos._get_config_value(task, REOBSERVE, True):
        hidden = modifiers_in(read_past_cut(task, utils, PANEL_REGION, "Chaos start page"))
        # The scrolled view repeats the lines that stayed on screen, so only new families are added.
        modifiers += [name for name in hidden if name not in modifiers]
        if reasons := judge(task, utils_chaos, limit, modifiers):
            scroll_list(task, utils, PANEL_REGION, SCROLL_NOTCHES, "Chaos start page")
    logger.debug(f"Chaos start page: modifiers={modifiers}, save limit={limit or 'unread'}")
    return reasons


def reobserving(handler, utils_chaos, utils):
    """Wrap `handle_season_chaos_initial_page` so the Global client's start page is re-observed for its modifiers too.

    Declining leaves the page to `handle_enter`, the next handler in `PAGE_HANDLERS`, which starts the run.

    Args:
        handler: The handler to wrap, upstream's or another patch's. Still run where the English button is not on screen.
        utils_chaos: The loaded `utils_chaos` module.
        utils: The loaded `utils` module, for its scroll helper, or None when it is not importable yet.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        button = text_in_region(task, BUTTON, BUTTON_REGION)
        if button is None or text_in_region(task, TITLE, TITLE_REGION) is None:
            return handler(task)
        reasons = reasons_to_reobserve(task, utils_chaos, utils)
        if not reasons:
            return False
        currency, cost = number_in(task, CURRENCY_REGION), number_in(task, COST_REGION)
        if currency is None or cost is None or currency < cost:
            task.log_info(f"Would re-observe ({'; '.join(reasons)}), but holding {currency} for a cost of {cost}, so entering as is")
            return False
        task.log_info(f"Re-observing for {cost} of {currency}: {'; '.join(reasons)}")
        task.click_box(button)
        task.sleep(REDRAW_SECONDS)
        return True

    return wrapped


def install(utils_chaos, utils):
    """Wrap the Chaos start page handler wherever the run reaches it.

    Args:
        utils_chaos: The loaded `utils_chaos` module, or None when it is not importable yet.
        utils: The loaded `utils` module, for its scroll helper, or None when it is not importable yet.
    """
    if utils_chaos is None:
        return
    wrap(utils_chaos, "handle_season_chaos_initial_page", lambda handler: reobserving(handler, utils_chaos, utils), TAG_NAME)


def apply():
    """Re-observe the Chaos start page for its modifiers and save limit."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils_chaos"), loaded("utils")))
    _patched = True
