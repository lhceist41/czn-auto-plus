"""Never spend account currency, delete or retreat on a tap nobody chose.

Two of upstream's fallbacks act without reading the screen. `handle_stuck_log` taps a random card or an unknown page's
button once a screen has sat still for ten seconds, and `handle_center_confirm` presses any centred Confirm whatever the
dialog asks. Either can buy Aether with Crystals, pay real money, drop a stored save or abandon a run. The blind taps
now decline on any screen that can spend or discard, and a centred Confirm on a dialog that spends outside the run,
deletes or retreats unasked is cancelled once, announced, and the run stopped. A Rescue screen or dialog stops the run
before the centred Confirm sees it, with no input: pulls and their records are the user's to choose. Upstream's Enter
handler is kept off an Enter that may be a run's Escape, which abandons the run. On Chaos Info and Stage Info, the two
in-run menus whose round button is that Escape, the run presses nothing: one handler right behind the stuck stop takes
every frame of them, so no handler behind it reads the button as its own caption. Upstream's own retreat handler presses
Escape only while a setting asks the run to leave after its first floor.

In-run Credits stay allowed: the shop, card removal, Meditation and Extract all run on them.
"""

import re
from typing import NamedTuple

from src.en.handlers import insert_before, loaded, register, wrap
from src.en.notify import announce, stuck as reporting_stuck
from src.en.screen import centre_of, in_region
from src.en.stuck import CLOCK

# Upstream's own band for the centred Confirm, copied from `handle_center_confirm`. It leaves out the top bar, where
# the mode screens count Aether and Sortie counts Reason.
CONFIRM_REGION = (0.009, 0.168, 0.977, 0.875)
# The lower half of that band, where a dialog keeps its buttons.
CANCEL_REGION = (0.1, 0.5, 0.9, 0.875)
CONFIRM = "确认"
CANCEL = ("取消", "cancel")
ENTER = "进入"
# The round action button, where `src/en/enter.py` keeps upstream's Enter outside Story. Of 44 Enter boxes read there
# on saved captures, none shared its row with a Cancel or another Enter. The resume prompt's Cancel, Enter and Escape do.
ROUND_BUTTON = (0.90, 0.85, 1.0, 1.0)
# How far apart down the screen two boxes' centres can sit and still be one button row.
ROW = 0.03

# Each group reads as what the dialog would do, which is how the stop is announced.
ACCOUNT = "spend account currency"
MONEY = "spend real money"
PURCHASE = "buy something not priced in Credits"
DELETION = "delete something nobody asked to delete"
RETREAT = "retreat from a run nobody asked to leave"
IN_RUN = "spend or discard within the run"

# Recharge Aether's title, folded, and where it sits above the band: (0.502, 0.138), as Daily reads it. Its Confirm spends
# Aether Cells or Crystals, so the title alone makes it risky. Matched whole, since the card Recharging shares its stem.
RECHARGE_TITLE = "rechargeaether"
RECHARGE_TITLE_REGION = (0.42, 0.11, 0.58, 0.17)

# Words `ocr.po` maps, in both forms, and upstream's own literals. "Escape" stays English: the Global client's button
# that abandons a run, on the resume prompt and both battle menus. Card text reading Escape counts too, as the card
# named Retreat does.
# Two lines the Global client's Recharge Aether dialog prints inside the band, so its cancel never rests on the title above
# the band or on the one sentence reading Aether. A bare "Recharg" would also match the card Recharging and "Recharge Tenacity".
MARKERS = {
    ACCOUNT: ("补充理性", "Charge Reason", "recharging method", "to recharge"),
    PURCHASE: ("购买", "Buy"),
    DELETION: ("记忆消除",),
    RETREAT: ("逃脱", "脱逃", "Retreat", "Escape"),
    IN_RUN: ("德朗商店", "Dellang Shop", "刷新", "Refresh", "提炼", "Extract", "以信用点接收", "Receive as Credits", "移除", "Remove",
             "存储数据收集完成", "Save Data collection complete"),
}
# Words taken from public item names and the dialogs' likely wording rather than from captures; they await captures.
UNCAPTURED = {
    ACCOUNT: ("以太", "Aether", "Crystal", "Rescue Anchor", "Tear of God", "Communication Pass"),
    PURCHASE: ("Purchase",),
    DELETION: ("Delete", "Recycle", "Erase", "Eliminat"),
    RETREAT: ("Abandon", "Give Up"),
    IN_RUN: ("Discard", "Dismantle"),
}
# Card words that start with a marker without being it. A card behind the Card Reward skip dialog reads
# "2 Crystallization", and Foggy Crystal Ball is a card. A marker counts wherever one of these does not start at it.
NOT_MARKERS = {"Crystal": ("Crystalliz", "Crystal Ball")}
# A price in a real currency, the symbol or code on either side of the number, read off folded text.
CURRENCY = r"(?:us\$|\$|€|£|₩|¥|krw|usd|jpy|cny)"
MONEY_PRICE = re.compile(rf"{CURRENCY}\s?\d|\d\s?{CURRENCY}")
# The shop's in-run price icon, from `coco_annotations.json`.
PRICE_ICON = "credit_icon"

# Read off the Global client's Rescue screens and their dialogs.
RESCUE_MARKERS = ("Re-Rescue", "Rescue Record", "Remaining Multis", "Confirm Rescue", "Selective Rescue", "Rescue 1 time",
                  "Rescue 10 time", "Free Rescue", "Rescue Merit")
# Each from the start of a word, its spaces and hyphens optional: OCR drops a space now and then, and a plain substring
# would read "you were rescued" as Re-Rescue.
RESCUE_PHRASES = tuple(re.compile(r"(?<![a-z])" + r"[\s-]*".join(map(re.escape, re.split(r"[\s-]+", marker.casefold()))))
                       for marker in RESCUE_MARKERS)
# The title the Rescue screens print top left, which the catalog hands over as 营救. The Lobby's Rescue button reads
# the same but sits low on the right.
RESCUE_HEADER = ("营救", "rescue")
RESCUE_HEADER_REGION = (0.0, 0.0, 0.25, 0.09)

# Set in `node_status` by upstream when the run itself asked for the step: `handle_data_collected` after it tapped a
# save's trash icon under the user's threshold, `handle_escape` after it pressed Retreat on the escape page.
DELETE_ASKED = "storage_delete_clicked"
RETREAT_ASKED = "is_escaped"

# Upstream's settings that send a run out after its first floor through the run menu's Escape, the only reason it has to
# press that button.
LEAVE_SETTINGS = ("只打第一层", "首层刷特定闪光")
# Where upstream's `handle_escape` looks for that button.
ESCAPE_POINT = (0.952, 0.928)

# The two in-run menus, Chaos Info and Sortie's Stage Info. Both captures read the title top left at x 0.101-0.234,
# y 0.024-0.079, behind an icon OCR reads as a stray glyph, and the End key hint beside the round button at x 0.804-0.857,
# y 0.877-0.903. No other saved screen reads either there: battle prints its END at x 0.03 and End Turn's key at (0.96, 0.95).
RUN_MENU_TITLES = ("chaosinfo", "stageinfo")
RUN_MENU_TITLE_REGION = (0.0, 0.0, 0.30, 0.10)
END_HINT = "end"
END_HINT_REGION = (0.78, 0.86, 0.88, 0.92)
# Upstream's caption handlers that press a box at or around the round button. Neither menu shows a caption of theirs, so
# whatever one of them reads there is the Escape button misread.
RUN_MENU_HANDLERS = ("handle_next_step", "handle_continue", "handle_close_page", "handle_skip", "handle_settlement")
# The modes whose runs reach the two menus, and the handlers the run-menu handler goes behind: the stuck stop, so it still
# ends a run held on a menu, and the Game Language check, which presses nothing. `remote`'s hold leads where there is no stop.
RUN_MENU_MODES = ("utils_chaos", "utils_sortie", "utils_story")
AHEAD_OF_RUN_MENU = ("stop_when_stuck", "check_game_language")
HOLD = "handle_remote"

# Upstream's stuck threshold, used only to log a declined blind tap once per freeze.
STUCK_SECONDS = 10
# Parked on the task: the stuck clock's value when a declined tap was last logged.
LOGGED = "_en_spend_screen_logged"
# The same for a declined Enter.
ENTER_LOGGED = "_en_escape_enter_logged"
# The same for a run menu and a declined retreat.
MENU_LOGGED = "_en_run_menu_logged"
ESCAPE_LOGGED = "_en_escape_declined_logged"


class Dialog(NamedTuple):
    """A dialog told apart by its title, its "Do not show" label and its button row, each where the client draws it.

    A position alone never tells two of these dialogs apart: the Rescue dialog draws its box at the same x as Story's.
    """

    name: str
    # Folded, as `folded` leaves a box's text. `title_exact` asks for the whole title rather than a part of it.
    title: str
    title_exact: bool
    title_region: tuple
    # Folded, matched from the start of the label, since OCR sometimes runs the box's edge on as a trailing letter.
    label: str
    label_region: tuple
    buttons: tuple
    buttons_region: tuple


# OCR read the last word as "dlialogue" once, so only the start of the title is matched. Read off five captures: title at
# y 0.212-0.213, label at (0.519-0.520, 0.677), buttons at y 0.784-0.786.
SKIP_DIALOG = Dialog("Story skip dialog", "doyouwanttoskipthecurrent", False, (0.30, 0.15, 0.70, 0.27),
                     "donotshowuntilnextlogin", (0.40, 0.64, 0.66, 0.71), ("取消", "确认"), (0.25, 0.75, 0.75, 0.82))
# Where that dialog retells the scene, three lines at y 0.293-0.371 on every capture, with room for a fourth. The title,
# label and buttons all sit outside it.
SYNOPSIS_REGION = (0.009, 0.25, 0.977, 0.42)
# The smaller skip dialog Story, Excursion and the park's stories draw, without a synopsis: title at (0.501-0.502,
# 0.412-0.413), label at (0.520, 0.530), buttons at y 0.631, its box at (0.392, 0.532).
COMPACT_SKIP_DIALOG = Dialog("compact story skip dialog", "doyouwanttoskipthisstory", False, (0.30, 0.37, 0.70, 0.45),
                             "donotshowuntilnextlogin", (0.40, 0.50, 0.66, 0.56), ("取消", "确认"), (0.25, 0.60, 0.75, 0.66))
# That dialog's own box, holding its title, key hints, label and buttons. The speaker and the subtitle line stay readable
# under it, at y 0.753 and 0.835-0.837.
COMPACT_SKIP_AREA = (0.25, 0.37, 0.75, 0.66)
# The dialog Chaos shows over a reward's cards when its Skip is pressed, Card Reward and Select Card Space alike: its two
# lines at y 0.413 and 0.454, buttons at y 0.631-0.634. It names no title, so its first line stands in for one.
REWARD_SKIP_DIALOG = Dialog("reward skip dialog", "rewardscannotbeobtainedifyouchoosetoskip", False, (0.25, 0.38, 0.75, 0.44),
                            "areyousureyouwanttoskipit", (0.25, 0.43, 0.75, 0.48), ("取消", "确认"), (0.25, 0.60, 0.75, 0.66))
# The solid part of that dialog's full-width band, which holds its lines. The cards' names stop above it at y 0.31, and
# their text shows through the button strip below it (y 0.649) and under it (0.708-0.746).
REWARD_SKIP_AREA = (0.009, 0.33, 0.977, 0.57)

TAPS_TAG = "no blind tap on a spend screen"
CONFIRM_TAG = "no Confirm on an account spend"
ENTER_TAG = "no Enter on a run's Escape"
RUN_MENU_TAG = "presses nothing on a run menu"
ESCAPE_TAG = "retreats only when a setting asks"

# notify's stuck notice without upstream's stuck handler, which taps, under it: the run-menu handler takes the frames that
# handler would see, and a run held on a menu still says so at a minute.
report_stuck = reporting_stuck(lambda task: False)

_patched = False
_run_menus_patched = False


def folded(text):
    """Fold a box's text for matching.

    Args:
        text: The text OCR read, or a marker.

    Returns:
        The text case-folded with its spaces and hyphens taken out, since OCR drops a space now and then and a
        hyphen stands in for one.
    """
    return text.casefold().replace(" ", "").replace("-", "")


def cleaned(text):
    """Strip a box's text down to its letters, digits and Chinese, the way upstream compares a button.

    Args:
        text: The text OCR read.

    Returns:
        The case-folded remainder.
    """
    return re.sub(r"[^一-鿿\w]", "", text).casefold()


def shown(task, dialog):
    """Say whether a dialog is on screen, its title, label and every button each read where the client draws them.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        dialog: The `Dialog` to look for.

    Returns:
        True only when all of them are there.
    """
    boxes = getattr(task, "all_texts", None) or []

    def found(matches, region):
        return any(matches(box) and in_region(box, region, task.width, task.height) for box in boxes)

    if dialog.title_exact:
        title = found(lambda box: folded(box.name) == dialog.title, dialog.title_region)
    else:
        title = found(lambda box: dialog.title in folded(box.name), dialog.title_region)
    return (title and found(lambda box: folded(box.name).startswith(dialog.label), dialog.label_region)
            and all(found(lambda box, button=button: cleaned(box.name) == button, dialog.buttons_region) for button in dialog.buttons))


WORDS = {group: tuple(folded(word) for word in MARKERS.get(group, ()) + UNCAPTURED.get(group, ()))
         for group in (ACCOUNT, PURCHASE, DELETION, RETREAT, IN_RUN)}


def marker_pattern(marker):
    """Build the pattern a marker is read with.

    Args:
        marker: A marker as listed above.

    Returns:
        The folded marker, compiled so that it never matches where one of its `NOT_MARKERS` starts.
    """
    word = folded(marker)
    tails = "|".join(re.escape(folded(longer)[len(word):]) for longer in NOT_MARKERS.get(marker, ()))
    return re.compile(re.escape(word) + (f"(?!{tails})" if tails else ""))


PATTERNS = {folded(marker): marker_pattern(marker) for table in (MARKERS, UNCAPTURED) for words in table.values() for marker in words}


def read_texts(boxes):
    """Fold each box's text, and add the lot joined in reading order.

    A dialog's lines come back one box each, so a name like "Rescue Anchor" can arrive split over two of them.

    Args:
        boxes: OCR boxes.

    Returns:
        The folded texts, then all of them joined.
    """
    texts = [folded(box.name) for box in sorted(boxes, key=lambda box: (box.y, box.x))]
    return [*texts, "".join(texts)]


def marker_in(texts, group):
    """Find a group's first marker in a set of folded texts.

    Args:
        texts: Folded box texts.
        group: One of the group names above, or MONEY for the price pattern.

    Returns:
        The marker as it matched, or None.
    """
    for text in texts:
        if group == MONEY:
            price = MONEY_PRICE.search(text)
            if price:
                return price.group()
            continue
        for word in WORDS[group]:
            if PATTERNS[word].search(text):
                return word
    return None


def spends_or_discards(task):
    """Say whether the screen shows anything a random tap could spend, discard, delete or retreat with.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when a marker, a price in any currency or a Rescue screen is on screen, or the shop's price icon is.
    """
    texts = read_texts(getattr(task, "all_texts", None) or [])
    if any(marker_in(texts, group) for group in (*WORDS, MONEY)) or rescue_marker(task):
        return True
    return bool(task.find_one(PRICE_ICON))


def rescue_marker(task):
    """Find what shows a Rescue screen or one of its dialogs.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The text that gave it away, or None.
    """
    for box in getattr(task, "all_texts", None) or []:
        if any(phrase.search(box.name.casefold()) for phrase in RESCUE_PHRASES):
            return box.name
        if cleaned(box.name) in RESCUE_HEADER and in_region(box, RESCUE_HEADER_REGION, task.width, task.height):
            return box.name
    return None


def handle_rescue_screen(task):
    """Stop the run on a Rescue screen or dialog, pressing nothing.

    A centred Confirm there rolls the pulls again and throws the unsaved ones away, or ends a Selective Rescue for
    good, and the dialog band alone can hold nothing that says so.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the run has been stopped, which claims the frame.
    """
    marker = rescue_marker(task)
    if marker is None:
        return False
    task.log_info(f"on a Rescue screen (read {marker!r}), pressing nothing")
    announce(task, "Stopped on the Rescue screen: pulls and their records are yours to choose. Close it, then press Start again.")
    task.disable()
    return True


def guarding_taps(original, utils):
    """Wrap the stuck-screen handler so it never taps blind on a screen that can spend or discard.

    Args:
        original: `handle_stuck_log`, as currently installed.
        utils: Upstream's `utils`, for the stuck detector the original would have run.

    Returns:
        The wrapped handler.
    """
    def handle_stuck_log(task):
        if not spends_or_discards(task):
            return original(task)
        # Run in the original's place, so the stuck clock `src/en/notify.py` reads keeps up with this screen.
        if utils.is_frame_stuck(task, stuck_threshold_seconds=STUCK_SECONDS):
            clock = getattr(task, CLOCK, None)
            if getattr(task, LOGGED, None) != clock:
                setattr(task, LOGGED, clock)
                task.log_info("not tapping at random on a screen that can spend or discard")
        return False

    return handle_stuck_log


def centred_confirm(task):
    """Find the centred Confirm upstream's handler would press.

    Args:
        task: The running task.

    Returns:
        The box, or None.
    """
    for box in getattr(task, "all_texts", None) or []:
        if cleaned(box.name) == CONFIRM and in_region(box, CONFIRM_REGION, task.width, task.height):
            return box
    return None


def risky_confirm(task):
    """Say whether the centred Confirm would spend outside the run, delete or retreat unasked.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        A `(group, marker)` pair naming what the dialog would do and the text that gave it away, or None when there
        is no centred Confirm or the dialog is safe to confirm.
    """
    if centred_confirm(task) is None:
        return None
    title = next((box for box in task.all_texts
                  if cleaned(box.name) == RECHARGE_TITLE and in_region(box, RECHARGE_TITLE_REGION, task.width, task.height)), None)
    if title is not None:
        return ACCOUNT, title.name
    boxes = [box for box in task.all_texts if in_region(box, CONFIRM_REGION, task.width, task.height)]
    # The synopsis retells the scene, so a story in which the group retreats or buys something would stop Story at its skip.
    if shown(task, SKIP_DIALOG):
        boxes = [box for box in boxes if not in_region(box, SYNOPSIS_REGION, task.width, task.height)]
    # So would a line of dialogue the compact dialog leaves showing under it, so only that dialog's own box is read.
    if shown(task, COMPACT_SKIP_DIALOG):
        boxes = [box for box in boxes if in_region(box, COMPACT_SKIP_AREA, task.width, task.height)]
    # And a card named Retreat or Elimination under the reward skip dialog, so only the band holding its lines is read.
    if shown(task, REWARD_SKIP_DIALOG):
        boxes = [box for box in boxes if in_region(box, REWARD_SKIP_AREA, task.width, task.height)]
    texts = read_texts(boxes)
    asked = getattr(task, "node_status", None) or {}
    for group in (ACCOUNT, MONEY):
        marker = marker_in(texts, group)
        if marker:
            return group, marker
    marker = marker_in(texts, PURCHASE)
    if marker and not task.find_one(PRICE_ICON, box=task.box_of_screen(*CONFIRM_REGION)):
        return PURCHASE, marker
    for group, flag in ((DELETION, DELETE_ASKED), (RETREAT, RETREAT_ASKED)):
        marker = marker_in(texts, group)
        if marker and not asked.get(flag):
            return group, marker
    return None


def cancel_button(task):
    """Find the dialog's Cancel.

    Args:
        task: The running task.

    Returns:
        The box, or None when no Cancel can be read.
    """
    for box in task.all_texts:
        if cleaned(box.name) in CANCEL and in_region(box, CANCEL_REGION, task.width, task.height):
            return box
    return None


def guarding_confirm(original):
    """Wrap the centred Confirm so a risky dialog is cancelled once and the run stopped.

    Args:
        original: `handle_center_confirm`, as currently installed.

    Returns:
        The wrapped handler.
    """
    def handle_center_confirm(task):
        risk = risky_confirm(task)
        if risk is None:
            return original(task)
        group, marker = risk
        cancel = cancel_button(task)
        task.log_info(f"not confirming a dialog that would {group} (read {marker!r}), {'cancelling it' if cancel else 'no Cancel to press'}")
        # The dialog would only come back from the screen under it, so the one Cancel is all the input there is.
        if cancel is not None:
            task.click_box(cancel)
        announce(task, f"Stopped: a dialog would {group}. Check the game, then press Start again.")
        task.disable()
        return True

    return handle_center_confirm


def covers(box, point, task):
    """Say whether a tap at a point would land on a box.

    Args:
        box: The OCR box.
        point: `(x, y)` screen fractions.
        task: The running task, for the screen size.

    Returns:
        True when the point is inside the box.
    """
    x, y = point[0] * task.width, point[1] * task.height
    return box.x <= x <= box.x + box.width and box.y <= y <= box.y + box.height


def run_menu(task):
    """Find what shows Chaos Info or Stage Info, whose round button is the run's Escape.

    Either mark is enough, so a pass that misses one, or reads the Escape button as something else, still tells.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The text that gave it away, the menu's title or its End key hint, or None.
    """
    for box in getattr(task, "all_texts", None) or []:
        text = cleaned(box.name)
        if any(title in text for title in RUN_MENU_TITLES) and in_region(box, RUN_MENU_TITLE_REGION, task.width, task.height):
            return box.name
        if text == END_HINT and in_region(box, END_HINT_REGION, task.width, task.height):
            return box.name
    return None


def log_once(task, attribute, message):
    """Log a declined press once per freeze, rather than on every frame of it.

    Args:
        task: The running task.
        attribute: Where on the task the stuck clock's value at the last such log is parked.
        message: The line to log.
    """
    clock = getattr(task, CLOCK, None)
    if getattr(task, attribute, None) != clock:
        setattr(task, attribute, clock)
        task.log_info(message)


def escape_at_enter(task):
    """Find what says an Enter upstream could press may be a run's Escape.

    The prompt to resume an open Chaos run reads Cancel, Enter and Escape in one row, Escape in the round button's
    corner. Read there as Enter, alone or over the Escape box, it would be pressed as the round button. On the two
    run menus the Escape box is the round button itself, with nothing beside it, so any Enter there is refused.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The text that gave it away, a run menu's mark, a retreat word under an Enter or a Cancel or second Enter in
        the round button's row, or None.
    """
    boxes = getattr(task, "all_texts", None) or []
    for box in boxes:
        if cleaned(box.name) != ENTER:
            continue
        menu = run_menu(task)
        if menu is not None:
            return menu
        point = centre_of(box, task.width, task.height)
        round_button = in_region(box, ROUND_BUTTON, task.width, task.height)
        for other in boxes:
            if other is box:
                continue
            if marker_in([folded(other.name)], RETREAT) and covers(other, point, task):
                return other.name
            if (round_button and cleaned(other.name) in (ENTER, *CANCEL)
                    and abs(centre_of(other, task.width, task.height)[1] - point[1]) <= ROW):
                return other.name
    return None


def guarding_enter(original):
    """Wrap upstream's Enter so it presses nothing that may be a run's Escape.

    Args:
        original: `handle_enter`, as currently installed.

    Returns:
        The wrapped handler.
    """
    def handle_enter(task):
        reason = escape_at_enter(task)
        if reason is None:
            return original(task)
        clock = getattr(task, CLOCK, None)
        if getattr(task, ENTER_LOGGED, None) != clock:
            setattr(task, ENTER_LOGGED, clock)
            task.log_info(f"not pressing Enter: it may be the run's Escape (read {reason!r})")
        return False

    return handle_enter


def guarding_run_menu(original):
    """Wrap a caption handler so it presses nothing on Chaos Info or Stage Info.

    Args:
        original: The handler, as currently installed.

    Returns:
        The wrapped handler.
    """
    def handler(task, *args, **kwargs):
        mark = run_menu(task)
        if mark is None:
            return original(task, *args, **kwargs)
        log_once(task, MENU_LOGGED, f"on a run menu (read {mark!r}), pressing nothing: its round button is the run's Escape")
        return False

    return handler


def asked_to_leave(task, utils):
    """Say whether a setting asks the run to leave after its first floor.

    Read through upstream's own config reader, which `src/en/story_relay.py` wraps, so a relayed Story run reads both as off.

    Args:
        task: The running task.
        utils: Upstream's `utils`, for `_get_config_value`.

    Returns:
        True when either setting is on.
    """
    return any(utils._get_config_value(task, key, False) is True for key in LEAVE_SETTINGS)


def upstream_reads_escape(task, utils):
    """Say whether upstream's own `handle_escape` reads the box at its point, which it takes only as `逃脱` or `脱逃`.

    Args:
        task: The running task.
        utils: Upstream's `utils`, for its box and game text helpers.

    Returns:
        True when upstream itself would press that box.
    """
    box = utils.find_box_at_point(task, *ESCAPE_POINT)
    return bool(box and (utils._get_game_text(task, "逃脱") in box.name or "脱逃" in box.name))


def guarding_escape(original, utils):
    """Wrap upstream's retreat handler so it presses Escape only when a setting asks the run to leave, and only as upstream reads it.

    Upstream presses any box at the menu's Escape that reads as Retreat, whatever the settings say, and its press is what
    lets the centred Confirm through the retreat dialog after it. The English reading `src/en/farm_start.py` puts over it
    would press the Global run menu's "Escape" too, a leave never watched on that client, so even an asked leave goes
    through only upstream's own read.

    Args:
        original: `handle_escape`, as currently installed.
        utils: Upstream's `utils`, for `_get_config_value`.

    Returns:
        The wrapped handler.
    """
    def handle_escape(task):
        if asked_to_leave(task, utils):
            return upstream_reads_escape(task, utils) and original(task)
        box = utils.find_box_at_point(task, *ESCAPE_POINT)
        if box is not None and marker_in([folded(box.name)], RETREAT):
            log_once(task, ESCAPE_LOGGED, f"not pressing {box.name!r}: no setting asks the run to leave")
        return False

    return handle_escape


def holding_run_menu(utils, retreats):
    """Build the handler that takes every frame of Chaos Info or Stage Info and presses nothing.

    Behind it, any handler could read the round button as its own caption and press the run's Escape; a run menu that
    nobody closes then sits until the stuck stop ends the run.

    Args:
        utils: Upstream's `utils`, for `_get_config_value` and the guarded `handle_escape`.
        retreats: Whether the mode's list holds upstream's retreat handler, which then still runs when a setting asks.

    Returns:
        The handler.
    """
    def handle_run_menu(task):
        mark = run_menu(task)
        if mark is None:
            return False
        if retreats and asked_to_leave(task, utils):
            if utils.handle_escape(task):
                return True
            if (getattr(task, "node_status", None) or {}).get(RETREAT_ASKED):
                # The retreat the setting asked for is pressed: its dialog's Confirm comes after this.
                return False
        report_stuck(task)
        log_once(task, MENU_LOGGED, f"on a run menu (read {mark!r}), pressing nothing: its round button is the run's Escape")
        return True

    return handle_run_menu


def install_run_menus(utils):
    """Put the run-menu handler behind the stuck stop and the Game Language check in Chaos, Sortie and Story.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
    """
    if utils is None:
        return
    for name in RUN_MENU_MODES:
        names = [getattr(existing, "__name__", None) for existing in getattr(loaded(name), "PAGE_HANDLERS", None) or ()]
        ahead = [names.index(anchor) for anchor in (*AHEAD_OF_RUN_MENU, HOLD) if anchor in names]
        index = max(ahead) + 1 if ahead else 0
        if index < len(names):
            insert_before(names[index], holding_run_menu(utils, "handle_escape" in names), only=(name,))


def install(utils):
    """Wrap both of upstream's fallbacks and its Enter wherever the run reaches them, and stop on Rescue ahead of the centred Confirm.

    Also keeps the caption handlers off the run menus, and upstream's retreat handler off the run's Escape unless asked.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
    """
    if utils is None:
        return
    wrap(utils, "handle_stuck_log", lambda handler: guarding_taps(handler, utils), TAPS_TAG)
    wrap(utils, "handle_center_confirm", guarding_confirm, CONFIRM_TAG)
    # Over `src/en/enter.py`'s wrapper, which shows upstream the round button's box alone.
    wrap(utils, "handle_enter", guarding_enter, ENTER_TAG)
    for name in RUN_MENU_HANDLERS:
        wrap(utils, name, guarding_run_menu, RUN_MENU_TAG)
    wrap(utils, "handle_escape", lambda handler: guarding_escape(handler, utils), ESCAPE_TAG)
    # In Chaos and Sortie this is well ahead of their own Rescue header stop, which comes after the Confirm.
    insert_before("handle_center_confirm", handle_rescue_screen)


def apply():
    """Keep blind taps off spend screens and upstream's button handlers off a run's Escape, stop on Rescue, and stop at a risky centred Confirm."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils")))
    _patched = True


def apply_run_menus():
    """Press nothing on Chaos Info or Stage Info, ahead of every handler behind the stuck stop."""
    global _run_menus_patched
    if _run_menus_patched:
        return
    register(lambda: install_run_menus(loaded("utils")))
    _run_menus_patched = True
