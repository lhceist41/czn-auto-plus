"""Play a chapter's open Battle Missions from Story, left to right on the game's Auto, and stop at anything else.

Story already presses Enter on a mission's detail and formation and Confirm on its result, but nothing took it from
the Story hub to the list, and on the list it tapped whatever play arrow it saw first, the Promotion Mission's included.
The game moves the arrow to the next open card after a clear and scrolls it into view, so the arrow alone says which
mission is next. Where the Promotion Missions callout hides that card's label and arrow, the card's gold frame marks it
and the label left of it names it. Each mission is started at most twice a run, so a lost fight is tried once more and
never forever. A list or a mission's detail on any tab but NORMAL, a card Story cannot name, a lock, the growth tutorial
and a list with nothing open stop the run with nothing pressed. Where a detail's panel covers the tabs, its Enter is
pressed only on a detail Story opened from a list it read on NORMAL; any other such detail is closed by its X so the
list's tab can read. The Promotion Mission's detail is closed the same way whatever its tab reads, and Story's own play
arrow tap is never let loose on the list or a detail, so it never opens that card.
"""

import functools
import json
import re
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from ok import Logger

from src.en.handlers import HANDLER_LIST, WRAPS, insert_before, loaded, register
from src.en.runs import forgetting, stop
from src.en.screen import centre_of, frame_of, in_region, text_in_region
from src.en.story import find_icon, grey, tap

logger = Logger.get_logger(__name__)

# The Story hub: its title top left, read at (0.106, 0.048), and the Battle Missions card's caption at (0.713, 0.773).
HUB_TITLE = "故事"
HUB_TITLE_REGION = (0.0, 0.0, 0.25, 0.09)
HUB_CARD = "Battle Missions"
HUB_CARD_REGION = (0.55, 0.72, 0.95, 0.84)
# The list: its title top left, read at (0.151, 0.046), and the difficulty tabs along the bottom. A mission's detail
# opens over the list and keeps both, with its Enter read at (0.817, 0.931); Enter belongs to `handle_enter`.
LIST_TITLE = "Battle Missions"
LIST_TITLE_REGION = (0.05, 0.0, 0.30, 0.09)
LIST_TAB = "NORMAL"
# The tab bar keeps its right end and grows to the left with each tab a chapter has, so the count moves every caption:
# Chapter 3's three read NORMAL at x 0.522, HARD at 0.703 and ABYSS at 0.883, Chapter 4's two NORMAL at 0.703 and HARD
# at 0.882. The star count left of the bar, read at 0.359 and 0.538, holds no letters.
TAB_ROW = (0.40, 0.90, 1.0, 0.97)
# Every tab's caption shows on every tab, so which one is selected comes from its pill: the selected pill is drawn
# lighter than its caption, the others darker. The difference survives the tutorial's dimming, where the selected pill
# is only as bright as an unselected caption. Each pill is read as `(median - 5th percentile) - (95th - median)` of its
# brightness: 47 to 160 on the selected NORMAL pill, -28 to -118 on the unselected ones, near 0 where no caption shows.
TAB_BAND = (0.915, 0.950)
# Each tab's caption x and pill span on Chapter 3's bar, where the pills stay when no caption reads. A read caption
# moves its own pill. A pill whose caption did not read follows the others only while the bar sits where Chapter 3 has
# it: on a moved bar one misread caption could put NORMAL's pill on a lit HARD one. A pill moved off the screen is a tab
# the bar does not have, unless its caption read there, and a single pill has nothing to check the lit one against. OCR
# reads HARD beside its padlock as `HAR` now and then.
TAB_PILLS = (("NORMAL", 0.522, 0.44, 0.60), ("HARD", 0.703, 0.64, 0.76), ("ABYSS", 0.883, 0.82, 0.94))
TAB_WORDS = (("NORMAL", re.compile(r"normal")), ("HARD", re.compile(r"hard?")), ("ABYSS", re.compile(r"abyss")))
# How far the captions read may disagree on where the bar sits, against 0.002 at most on every bar captured.
TAB_SLIP = 0.02
TAB_LIT = 20
TAB_UNLIT = -10
DETAIL_ENTER = "进入"
DETAIL_ENTER_REGION = (0.60, 0.85, 1.0, 1.0)
# What upstream's `handle_enter` strips from a box before it asks for Enter exactly, so `进·入` is pressed as Enter too.
ENTER_NOISE = re.compile(r"[^\u4e00-\u9fff\w]")
# A detail's panel covers Chapter 4's tabs, which read again once its X at (0.963, 0.045) closes it. Closed at most this
# often between two reads of the list.
PANEL_CLOSE = (0.963, 0.045)
PANEL_CLOSES = 2
# Where `handle_enter` presses any "进入" on Story's screens.
ENTER_REGION = (0.017, 0.771, 0.996, 0.992)
# A mission's detail heads its panel with this, read at (0.749, 0.143) on every mission and Promotion Mission detail
# captured and on no other screen, so it marks a detail whose title OCR and title image both missed.
PANEL_HEADER = "Client information"
PANEL_HEADER_REGION = (0.65, 0.10, 0.85, 0.19)
# The gold play arrow on the next open card, cut from a capture of the list, and the row of cards it sits on. It scored
# 0.999-1.000 on the open card of the two lists captured with one, and 0.84 at most on lists with no card open.
ARROW_IMAGE = Path(__file__).with_name("images") / "mission_arrow.png"
CARD_ROW = (0.0, 0.47, 1.0, 0.54)
ARROW_MATCH = 0.95
# The list's title, cut from a capture of the list. A detail's panel never covers it, and it is matched on brightness
# alone, so it holds through the tutorial's dimming: 0.99-1.00 on every list and detail captured, 0.74 on one dimmed to
# 3%, and 0.39 at most on any other capture, the Story hub's and chapter map's "故事" in the same corner included.
TITLE_IMAGE = Path(__file__).with_name("images") / "mission_title.png"
TITLE_MATCH = 0.7
# The card's label sits just left of the arrow: `B2` read at x 0.566 with the arrow at 0.578. OCR reads the arrow as a
# trailing `I` or `1` now and then, as in `B1I`.
LABEL_LEFT = 0.08
LABEL_RIGHT = 0.02
LABEL = re.compile(r"B([1-6])[|IL1!>]?")
# The popup a locked card or tab raises: `Content locked` at (0.502, 0.401) and what unlocks it below, from y 0.514.
LOCKED = "Content locked"
LOCKED_REGION = (0.2, 0.3, 0.8, 0.46)
UNLOCK_REGION = (0.05, 0.46, 0.95, 0.85)
# Where a window over the list writes its title and buttons, such as `A Promise Renewed` and `Proceed with Tutorial`.
POPUP_REGION = (0.25, 0.30, 0.75, 0.80)
# The Promotion Mission's card: "Promotion Missions" read at (0.476, 0.416) with the card in view, "Promotion" and
# "Missions" at (0.916, 0.482) and (0.925, 0.517) with it at the list's right edge, and "Promotion complete" in the same
# place once cleared. The card's level requirement read at (0.578, 0.530) as `Requires Lv. 30`.
PROMOTION = "promotion"
PROMOTION_DONE = "complete"
PROMOTION_REGION = (0.0, 0.38, 1.0, 0.60)
REQUIREMENT = re.compile(r"requires\s*lv\.?\s*\d+")
# A detail moves the card it opened to the left of its panel: a mission's label reads at x 0.445-0.449, and Chapter 3's
# Promotion Mission detail reads its card's "Promotion Missions" at (0.474, 0.415) and `Requires Lv.3` at (0.573, 0.529)
# over the same title, NORMAL tab and Enter as a mission's. The next card along starts under the panel's edge, its
# caption read at x 0.59, so no line of it counts here.
PROMOTION_CARD_REGION = (0.0, 0.38, 0.58, 0.56)
# That right-edge callout stays put while the cards scroll under it, its left edge at x 0.776 on Chapter 4's list with
# either B1 or B2 next, so it hides the label and arrow of a card whose caption sits between about 0.67 and 0.75. Each
# card's caption reads above it at y 0.436, with the label 0.108 to its right (B1 at 0.573 under 0.465) and the card's
# left edge 0.059 to its left. OCR reads the caption as `Batle Missions` now and then.
CALLOUT_REGION = (0.85, 0.44, 1.0, 0.56)
CALLOUT_LEFT = 0.776
# The callout's "Promotion" reads 0.142 right of its left edge on every capture (0.918 over 0.776, 0.921 over 0.779), so
# the edge follows a callout drawn further left. It never goes right of `CALLOUT_LEFT`, so a box OCR places too far
# right cannot widen what is checked and tapped beside the callout.
CALLOUT_TEXT = 0.142
CAPTION_ROW = (0.0, 0.40, 1.0, 0.47)
CAPTION = re.compile(r"bat\w*missions")
LABEL_OFFSET = 0.108
# The part of a covered card checked and tapped: from just inside its left edge to just short of the callout, and no
# narrower than `CARD_SHOWING`. The label of the card left of it reads between 0.22 and 0.08 left of its caption.
CARD_INSET = 0.045
CALLOUT_GAP = 0.006
CARD_SHOWING = 0.03
LEFT_LABEL = (0.22, 0.08)
# The game frames the next open card in cream gold, which stands in for the arrow under the callout. On the captures
# every column of an open B2's uncovered part has a lit pixel in the band above it and the band below it, no column of
# a locked B2 under the same callout does, and a cleared card's gold stars reach only the lower band.
FRAME_BANDS = ((0.44, 0.48), (0.53, 0.565))
FRAME_LIT = 0.8
# The forced growth tutorial a mission's formation raises when the team is under the recommended level.
GROWTH = "Some Combatants do not meet the"
SCREEN = (0.0, 0.0, 1.0, 1.0)
# A lost fight leaves its card open, so a second start is the one retry.
MAX_STARTS = 2
HUB_TAPS = 3
# How long one reading of the list has to hold before Story acts on it, so a list still scrolling to the next card or
# fading in is never tapped or stopped on. Readings further apart than `GAP` start over.
SETTLE = 2.0
GAP = 5.0

# Parked on Story: how often each mission was started, how often the hub was tapped since the list last showed, the
# reading of the list waiting to settle, whether the last card Story tapped was on a list that read NORMAL, how often a
# detail's panel was closed since the list last showed, and whether a detail since then read as the Promotion Mission's.
# Any disable drops them, so every run starts afresh.
STARTS = "_en_mission_starts"
HUB_TAPPED = "_en_mission_hub_taps"
PENDING = "_en_mission_pending"
OPENED_ON_NORMAL = "_en_mission_opened_on_normal"
PANEL_CLOSED = "_en_mission_panel_closes"
PROMOTION_OPEN = "_en_mission_promotion_open"
MARKS = (STARTS, HUB_TAPPED, PENDING, OPENED_ON_NORMAL, PANEL_CLOSED, PROMOTION_OPEN)
# Story's own entrance tap, and the change its wrapper records, which keeps it off the list and spends the mark.
ENTRANCE = "handle_enter_story_or_battle"
ENTRANCE_TAG = "no play arrow tapped on Battle Missions"
# Where the frame and OCR of a stop no saved capture explains go, beside the screens Daily does not know.
SAVED_FOLDER = Path("logs") / "unknown"

GROWTH_STOP = ("Story stopped: the game wants a combatant levelled up first (Some Combatants do not meet the recommended "
               "level). Level the team up, then start Story again.")
HUB_STOP = "Story tapped Battle Missions on the Story hub {taps} times and the list did not open. Check the game, then start Story again."
LONE_ENTER_STOP = ("Story stopped: it could read nothing on the screen but Enter, so it could not tell what Enter would start "
                   "and did not press it. Check the game, then start Story again.")
PROMOTION_STOP = ("Battle Missions: the Promotion Mission's detail stayed open after Story closed it. Story never plays the "
                  "Promotion Mission, so it is left to you. Story stopped.")

_patched = False


def on_hub(task):
    """Say whether the screen is the Story hub with its Battle Missions card.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The card's caption box, or None.
    """
    if text_in_region(task, HUB_TITLE, HUB_TITLE_REGION) is None:
        return None
    return text_in_region(task, HUB_CARD, HUB_CARD_REGION)


def is_enter(name):
    """Say whether a box reads Enter as upstream's `handle_enter` matches it, once OCR's stray marks are stripped."""
    return ENTER_NOISE.sub("", name) == DETAIL_ENTER


def enter_in(task, region):
    """Say whether Enter reads in a part of the screen, as the caption match or upstream's exact match finds it.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        region: A `(left, top, right, bottom)` tuple in screen fractions.

    Returns:
        True when a box there holds Enter.
    """
    return text_in_region(task, DETAIL_ENTER, region) is not None or any(
        is_enter(box.name) and in_region(box, region, task.width, task.height) for box in getattr(task, "all_texts", None) or [])


def on_list(task):
    """Say whether the screen is the Battle Missions list with no mission's detail open over it.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True on the bare list.
    """
    return (text_in_region(task, LIST_TITLE, LIST_TITLE_REGION) is not None
            and text_in_region(task, LIST_TAB, TAB_ROW) is not None
            and not enter_in(task, DETAIL_ENTER_REGION))


def tab_word(box):
    """Read a box as a difficulty tab's caption.

    Args:
        box: An OCR box.

    Returns:
        "NORMAL", "HARD" or "ABYSS" when the box's whole text is that caption, else None.
    """
    word = box.name.casefold().replace(" ", "")
    return next((name for name, pattern in TAB_WORDS if pattern.fullmatch(word)), None)


def tab_pills(task):
    """Place each difficulty tab's pill on the tab row, by the captions OCR read there.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        `(name, left, right)` for each tab the bar has, as screen fractions, or None when the captions read disagree on
        where the bar sits, a read caption's pill falls off the screen, a moved bar keeps a pill whose caption did not
        read, or fewer than two pills are left.
    """
    read = {}
    for box in getattr(task, "all_texts", None) or []:
        if not in_region(box, TAB_ROW, task.width, task.height):
            continue
        name = tab_word(box)
        if name is not None:
            read.setdefault(name, []).append(centre_of(box, task.width, task.height)[0])
    shifts = [x - caption for name, caption, _, _ in TAB_PILLS for x in read.get(name, ())]
    if shifts and max(shifts) - min(shifts) > TAB_SLIP:
        return None
    shift = sum(shifts) / len(shifts) if shifts else 0.0
    pills = []
    for name, caption, left, right in TAB_PILLS:
        moved = read[name][0] - caption if name in read else shift
        if left + moved >= 0.0 and right + moved <= 1.0:
            pills.append((name, left + moved, right + moved))
        elif name in read:
            return None
    if abs(shift) > TAB_SLIP and any(name not in read for name, _, _ in pills):
        return None
    return pills if len(pills) >= 2 else None


def selected_tab(task, frame):
    """Read which difficulty tab is selected on the list.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        frame: The current capture, or None when there is none.

    Returns:
        "NORMAL", "HARD" or "ABYSS" when exactly one pill reads selected and the others unselected, else None.
    """
    pills = tab_pills(task)
    if frame is None or not pills:
        return None
    height, width = frame.shape[:2]
    band = grey(frame[int(TAB_BAND[0] * height):int(TAB_BAND[1] * height)])
    lit, unlit = [], []
    for name, left, right in pills:
        low, mid, high = np.percentile(band[:, int(left * width):int(right * width)], (5, 50, 95))
        contrast = (mid - low) - (high - mid)
        if contrast >= TAB_LIT:
            lit.append(name)
        elif contrast <= TAB_UNLIT:
            unlit.append(name)
    return lit[0] if len(lit) == 1 and len(unlit) == len(pills) - 1 else None


def mission_screen(task, frame, tab):
    """Say whether the screen is the Battle Missions list or a mission's detail, on any tab and with a line OCR missed.

    The tab reading alone is no test, since lobby, Chaos and rescue screens read as HARD or ABYSS, and neither is the
    arrow, since Story's chapter map shows the same one. So it takes the list's title or a tab's caption read by OCR, the
    title's image, or the arrow on the row of cards with HARD or ABYSS read off the pills, which no other capture shows.
    The image is what holds on a HARD or ABYSS detail, whose panel covers those pills, so the tab reads as None there.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        frame: The current capture, or None when there is none.
        tab: What `selected_tab` read off the same frame.

    Returns:
        True on the list or a mission's detail.
    """
    if text_in_region(task, LIST_TITLE, LIST_TITLE_REGION) is not None:
        return True
    if any(in_region(box, TAB_ROW, task.width, task.height) and tab_word(box) is not None
           for box in getattr(task, "all_texts", None) or []):
        return True
    if tab != LIST_TAB and find_icon(frame, TITLE_IMAGE, TITLE_MATCH, LIST_TITLE_REGION, grey) is not None:
        return True
    return tab in ("HARD", "ABYSS") and find_icon(frame, ARROW_IMAGE, ARROW_MATCH, CARD_ROW, grey) is not None


def worded(box):
    """Say whether a box holds more than the one or two characters OCR makes of an icon, such as `▲` or `D`."""
    return len(box.name.strip()) > 2


def promotion_line(name):
    """Say whether a line belongs to the Promotion Mission's card: its caption or its level requirement."""
    folded = name.strip().casefold()
    return PROMOTION in folded or REQUIREMENT.fullmatch(folded) is not None


def lone_enter(task):
    """Say whether Enter reads where a detail, formation or chapter node puts it with no other line read.

    Such a pass says nothing about whose Enter it is. A fight's enemy card shows its key hint "进入" at (0.499, 0.980)
    with as little read, and is left as it was.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True on such a pass.
    """
    return enter_in(task, DETAIL_ENTER_REGION) and not any(
        worded(box) and not is_enter(box.name) for box in getattr(task, "all_texts", None) or [])


def forget_lone(task):
    """Drop a lone Enter's reading on any other pass, so only an unbroken run of them stops Story."""
    if vars(task).get(PENDING, ((None,),))[0] == ("lone",) and not lone_enter(task):
        vars(task).pop(PENDING)


def promotion_detail(task):
    """Say whether the detail open over the list is the Promotion Mission's, from its card left of the panel.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when a line of the Promotion Mission's card reads where a detail puts the card it opened.
    """
    return any(in_region(box, PROMOTION_CARD_REGION, task.width, task.height) and promotion_line(box.name)
               for box in getattr(task, "all_texts", None) or [])


def missions_shown(task, frame):
    """Say whether the screen is the Battle Missions list or a mission's detail, whatever its tab reads.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        frame: The current capture, or None when there is none.

    Returns:
        True when the list's title, a tab's caption, the title's image or a detail's panel header shows, none of which
        Story's hub or chapter map shows.
    """
    return text_in_region(task, PANEL_HEADER, PANEL_HEADER_REGION) is not None or mission_screen(task, frame, None)


def save_screen(task, name):
    """Save the frame and its OCR behind a stop no saved capture shows, as Daily's `save_unknown_frame` saves a frame.

    The PNG is encoded in memory and written as bytes, since `cv2.imwrite` reports a failed write only by returning False.
    The OCR goes beside it as `.texts.json`, one `{text, x, y}` per box at its centre. A failure is logged, leaves no
    part of a file behind and changes nothing else.

    Args:
        task: Story mode.
        name: What the files are named by after the time, such as "story_lone_enter".

    Returns:
        The paths written, empty when nothing was saved.
    """
    stem = f"{datetime.now():%Y-%m-%d_%H%M%S}_{name}"
    texts = [{"text": box.name, "x": round(x, 3), "y": round(y, 3)} for box in getattr(task, "all_texts", None) or []
             for x, y in (centre_of(box, task.width, task.height),)]
    frame = frame_of(task)
    files = {}
    try:
        files[SAVED_FOLDER / f"{stem}.texts.json"] = json.dumps(texts, ensure_ascii=False, indent=1).encode("utf-8")
        if frame is not None:
            encoded, png = cv2.imencode(".png", frame)
            if not encoded:
                raise ValueError("the PNG encoder returned nothing")
            files[SAVED_FOLDER / f"{stem}.png"] = png.tobytes()
        SAVED_FOLDER.mkdir(parents=True, exist_ok=True)
        for path, data in files.items():
            path.write_bytes(data)
    except Exception as error:
        logger.warning(f"could not save the screen behind the stop to {SAVED_FOLDER / stem}: {error}")
        for path in files:
            with suppress(OSError):
                path.unlink(missing_ok=True)
        return []
    shown = "" if frame is not None else ", OCR only: there is no frame"
    logger.info(f"saved the screen behind the stop to {SAVED_FOLDER / stem}{shown}")
    return list(files)


def popup_over(task):
    """Read the lines of a window covering the list, leaving out the list's own card captions and star rows.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The lines top to bottom, joined with "; ", or an empty string when none is read.
    """
    # OCR can read the cleared card's caption as two boxes, "Promotion" and "complete".
    promotion = any(PROMOTION in box.name.casefold() for box in task.all_texts)
    lines = sorted((box for box in task.all_texts
                    if in_region(box, POPUP_REGION, task.width, task.height) and worded(box)
                    and any(char.isalpha() for char in box.name) and "missions" not in box.name.casefold()
                    and not promotion_line(box.name)
                    and not (promotion and box.name.strip().casefold() == PROMOTION_DONE)),
                   key=lambda box: box.y)
    return "; ".join(box.name.strip() for box in lines)


def promotion_waiting(task):
    """Read whether the list shows a Promotion Mission that is not marked complete. Story never plays one.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        A sentence naming it for the stop, with the level requirement when the card reads one, or an empty string.
    """
    lines = [box.name.strip() for box in task.all_texts if in_region(box, PROMOTION_REGION, task.width, task.height)]
    folded = [line.casefold() for line in lines]
    if not any(PROMOTION in line for line in folded) or any(PROMOTION_DONE in line for line in folded):
        return ""
    requirements = [line for line, low in zip(lines, folded) if REQUIREMENT.fullmatch(low)]
    shown = f" ({requirements[0]})" if len(requirements) == 1 else ""
    return f" A Promotion Mission is on the list{shown}. Story does not play it, so it is left to you."


def mission_of(name):
    """Read a card label as the mission it names.

    Args:
        name: The text OCR read off the label.

    Returns:
        The mission, such as "B2", or None when the label is not B1 to B6.
    """
    match = LABEL.fullmatch(name.strip().upper().replace(" ", ""))
    return f"B{match.group(1)}" if match else None


def label_by(task, point):
    """Find the label of the card a play arrow sits on.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        point: The arrow's centre as `(x, y)` screen fractions.

    Returns:
        The nearest box just left of the arrow on the row of cards, or None when OCR read none there.
    """
    near = [box for box in task.all_texts
            if in_region(box, CARD_ROW, task.width, task.height)
            and point[0] - LABEL_LEFT <= centre_of(box, task.width, task.height)[0] <= point[0] + LABEL_RIGHT]
    return min(near, key=lambda box: abs(centre_of(box, task.width, task.height)[0] - point[0]), default=None)


def missions_read(task):
    """List the missions whose labels OCR read on the row of cards.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The missions left to right, such as `["B3", "B4", "B5"]`.
    """
    cards = sorted((centre_of(box, task.width, task.height)[0], mission_of(box.name)) for box in task.all_texts
                   if in_region(box, CARD_ROW, task.width, task.height) and mission_of(box.name))
    return [mission for _, mission in cards]


def framed(frame, left, right, band):
    """Measure how much of a stretch of a card has the next card's gold frame in a band above or below it.

    Args:
        frame: The current capture.
        left: Where the stretch starts, as a screen fraction.
        right: Where it ends.
        band: The band's `(top, bottom)` as screen fractions.

    Returns:
        The share of the stretch's columns with a lit pixel in the band, 0.0 to 1.0.
    """
    height, width = frame.shape[:2]
    patch = frame[int(band[0] * height):int(band[1] * height), int(left * width):int(right * width)].astype(np.int16)
    if patch.size == 0:
        return 0.0
    blue, green, red = patch[..., 0], patch[..., 1], patch[..., 2]
    lit = (red >= 235) & (green >= 220) & (red - blue >= 25)
    return float(lit.any(axis=0).mean())


def callout_left(task):
    """Find where the Promotion Missions callout at the list's right edge starts, from its caption.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The callout's left edge as a screen fraction, at most `CALLOUT_LEFT`, or None when the callout does not read.
    """
    read = [centre_of(box, task.width, task.height)[0] for box in task.all_texts
            if in_region(box, CALLOUT_REGION, task.width, task.height) and PROMOTION in box.name.casefold()]
    return min(min(read) - CALLOUT_TEXT, CALLOUT_LEFT) if read else None


def card_under_callout(task, frame):
    """Find the next open card when the Promotion Missions callout hides its label and arrow.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        frame: The current capture, or None when there is none.

    Returns:
        `(point, mission)`, the middle of the card's uncovered part and the mission after the label read left of it,
        with mission None when that label reads as none or several. None unless the callout reads, a card's caption
        puts its label under it with no label read there, and its uncovered part carries the gold frame, and None
        when the card left of it reads B6, since the Promotion Mission follows B6.
    """
    edge = callout_left(task)
    if frame is None or edge is None:
        return None
    labels = [(centre_of(box, task.width, task.height)[0], mission_of(box.name)) for box in task.all_texts
              if in_region(box, CARD_ROW, task.width, task.height) and mission_of(box.name)]
    for box in task.all_texts:
        if not (in_region(box, CAPTION_ROW, task.width, task.height)
                and CAPTION.fullmatch(box.name.casefold().replace(" ", ""))):
            continue
        x = centre_of(box, task.width, task.height)[0]
        left, right = x - CARD_INSET, edge - CALLOUT_GAP
        if x + LABEL_OFFSET < edge or right - left < CARD_SHOWING:
            continue
        if any(x < at <= x + LEFT_LABEL[0] for at, _ in labels):
            return None
        if any(framed(frame, left, right, band) < FRAME_LIT for band in FRAME_BANDS):
            return None
        before = [mission for at, mission in labels if x - LEFT_LABEL[0] <= at <= x - LEFT_LABEL[1]]
        if "B6" in before:
            return None
        point = ((left + right) / 2, (CARD_ROW[1] + CARD_ROW[3]) / 2)
        # Still an open card, so a run that cannot name it must stop as failed, never as done.
        return (point, f"B{int(before[0][1]) + 1}") if len(before) == 1 else (point, None)
    return None


def stop_off_normal(task, tab):
    """Stop Story on a list or detail whose tab does not read NORMAL, with nothing pressed.

    Args:
        task: Story mode.
        tab: The tab read, or None when none could be.

    Returns:
        True, which claims the frame.
    """
    if tab is None:
        return stop(task, "Battle Missions: Story could not tell which difficulty tab is selected, so it stopped. "
                          "Select NORMAL, then start Story again.")
    return stop(task, f"Battle Missions: the {tab} tab is selected and Story plays NORMAL only, so it stopped. "
                      "Select NORMAL, then start Story again.")


def settled(task, reading):
    """Say whether the list has read the same way for `SETTLE` seconds.

    Args:
        task: Story mode.
        reading: What the list says this pass, such as `("start", "B2", False)`.

    Returns:
        True once the reading has held, which also forgets it so the next action waits afresh.
    """
    now = time.monotonic()
    pending = vars(task).get(PENDING)
    if pending is None or pending[0] != reading or now - pending[2] > GAP:
        setattr(task, PENDING, (reading, now, now))
        return False
    if now - pending[1] < SETTLE:
        setattr(task, PENDING, (reading, pending[1], now))
        return False
    vars(task).pop(PENDING, None)
    return True


def handle_mission_stop(task):
    """Stop Story on a lock popup or the growth tutorial, which upstream would close or press through.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when Story has been stopped, which claims the frame.
    """
    # Ahead of upstream's handlers, so a pass one of them claims still breaks a run of lone Enters.
    forget_lone(task)
    if text_in_region(task, LOCKED, LOCKED_REGION) is not None:
        lines = sorted((box for box in task.all_texts
                        if in_region(box, UNLOCK_REGION, task.width, task.height) and worded(box)),
                       key=lambda box: box.y)
        unlock = "; ".join(box.name.strip() for box in lines) or "no unlock condition read"
        return stop(task, f"Story stopped on a locked screen: Content locked ({unlock}).")
    if text_in_region(task, GROWTH, SCREEN) is not None:
        return stop(task, GROWTH_STOP)
    return False


def handle_story_hub(task):
    """Tap the Battle Missions card on the Story hub, where Story finds nothing of its own to enter.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the card was tapped or Story stopped, which claims the frame.
    """
    card = on_hub(task)
    if card is None:
        return False
    taps = vars(task).get(HUB_TAPPED, 0)
    if taps >= HUB_TAPS:
        return stop(task, HUB_STOP.format(taps=taps))
    setattr(task, HUB_TAPPED, taps + 1)
    task.log_info("Story hub, opening Battle Missions")
    tap(task, centre_of(card, task.width, task.height))
    return True


def handle_mission_list(task):
    """Start the open Battle Mission on the list, or stop when none is left or the open card is not one Story plays.

    Args:
        task: Story mode, whose `all_texts` and `frame` hold the current screen.

    Returns:
        True on the list, which claims the frame whether Story tapped, waited for the list to settle or stopped.
    """
    if not on_list(task):
        return False
    vars(task).pop(HUB_TAPPED, None)
    # A detail's header still reading means only its Enter was missed, so its closes and Promotion reading still count.
    if text_in_region(task, PANEL_HEADER, PANEL_HEADER_REGION) is None:
        vars(task).pop(PANEL_CLOSED, None)
        vars(task).pop(PROMOTION_OPEN, None)
    frame = frame_of(task)
    tab = selected_tab(task, frame)
    if tab is not None and tab != LIST_TAB:
        vars(task).pop(OPENED_ON_NORMAL, None)
    point = find_icon(frame, ARROW_IMAGE, ARROW_MATCH, CARD_ROW, grey)
    edge = callout_left(task)
    # The callout hides every card's arrow under it, so a match there is no card Story can name.
    hidden = point is not None and edge is not None and point[0] >= edge
    if hidden:
        point = None
    label = label_by(task, point) if point is not None else None
    mission = mission_of(label.name) if label is not None else None
    covered = card_under_callout(task, frame) if point is None else None
    if covered is not None:
        point, mission = covered
    starts = vars(task).get(STARTS, {}).get(mission, 0)
    # Only what decides the action, so a card label OCR reads on one pass and misses on the next cannot hold off the stop.
    if tab != LIST_TAB:
        reading = ("tab", tab)
    elif point is None:
        reading = ("unknown",) if hidden else ("none",)
    elif mission is None:
        reading = ("unknown",)
    elif starts >= MAX_STARTS:
        reading = ("retried", mission)
    else:
        # With how the card was found, so a covered reading waits out its own settle after an arrow reading of the same card.
        reading = ("start", mission, covered is not None)
    if not settled(task, reading):
        return True
    if reading[0] == "tab":
        return stop_off_normal(task, tab)
    if reading[0] == "none":
        cards = ", ".join(missions_read(task))
        popup = popup_over(task) if not cards else ""
        if popup:
            return stop(task, f"Battle Missions: a window covers the list ({popup}), so no card could be read. Story stopped.")
        return stop(task, f"Battle Missions: no open mission is left on the list (cards read: {cards or 'none'}). The rest "
                          f"are cleared or locked.{promotion_waiting(task)} Story stopped.", failed=False)
    if reading[0] == "unknown":
        if covered is not None:
            return stop(task, "Battle Missions: the next open card is under the Promotion Missions callout, and the card "
                              "left of it has no label Story could read, so it cannot tell which mission it is. Story "
                              "leaves it to you and stopped.")
        name = f"reads '{label.name.strip()}'" if label is not None else "has no label Story could read"
        return stop(task, f"Battle Missions: the next open card {name}, not B1 to B6, so it may be the Promotion Mission. "
                          "Story leaves it to you and stopped.")
    if reading[0] == "retried":
        # A detail that ignored its Enter and was closed again counts as a start with no fight, so neither is certain.
        return stop(task, f"Battle Missions: {mission} was started {starts} times this run and is still open, so its fight "
                          "was likely lost or did not begin. Strengthen the team or check the game, then start Story again.")
    count = vars(task).setdefault(STARTS, {})
    count[mission] = starts + 1
    setattr(task, OPENED_ON_NORMAL, True)
    where = ", its card under the Promotion Missions callout" if covered is not None else ""
    task.log_info(f"Battle Missions: starting {mission} (attempt {starts + 1} of {MAX_STARTS}){where}")
    tap(task, point)
    return True


def handle_list_off_normal(task):
    """Hold Story on the list or a mission's detail whose tab does not read NORMAL, and stop it once that reading holds.

    Keeps Story's own arrow tap off the list unless its NORMAL tab is selected. `handle_mission_list` takes only a pass
    where OCR reads the list's title and NORMAL caption, and `entering` keeps the entrance's template tap off every other
    pass it can tell is Battle Missions; `spending_the_mark` drops the mark when that tap takes a pass not read on NORMAL.

    A detail whose panel hides the tabs counts as NORMAL once, for its Enter, when Story opened it from a list it read on
    NORMAL. Any other detail whose tab does not read is closed by its X, up to `PANEL_CLOSES` times before the list reads
    again, so the list under it decides. Its panel's header marks it where its title missed. The Promotion Mission's
    detail is closed the same way on any tab, and stops Story when it stays. An Enter read where a detail puts it, with
    nothing else on a screen with no tab read, is held until more reads, and stops Story once that holds.

    Args:
        task: Story mode, whose `all_texts` and `frame` hold the current screen.

    Returns:
        True when Story was held, closed a detail or stopped, which claims the frame, or False on NORMAL and on any other
        screen.
    """
    frame = frame_of(task)
    tab = selected_tab(task, frame)
    detail = enter_in(task, DETAIL_ENTER_REGION)
    lone = lone_enter(task)
    # Its card left of the panel reads where any mission's detail reads its own, NORMAL tab and Enter included. Once read,
    # it holds until the list reads again, so a later pass that misses the card's lines is closed all the same.
    promotion = detail and (promotion_detail(task) or vars(task).get(PROMOTION_OPEN, False))
    if promotion:
        setattr(task, PROMOTION_OPEN, True)
    forget_lone(task)
    if not promotion and (tab == LIST_TAB or (tab is None and detail and not lone and vars(task).get(OPENED_ON_NORMAL))):
        # A reading of another tab that did not hold, as on a screen still fading in, must not count towards a later stop.
        pending = vars(task).get(PENDING)
        if pending is not None and pending[0][0] in ("tab", "panel", "lone", "promotion"):
            vars(task).pop(PENDING)
        if detail:
            # One open from a NORMAL list buys one Enter: a detail still showing after it, or another one opened
            # without the list read again, is closed and read afresh unless its own tab reads NORMAL.
            vars(task).pop(OPENED_ON_NORMAL, None)
        return False
    if tab is not None or promotion:
        # Ahead of the screen test, which a list still fading in can miss: a lost mark costs only a close and a reopen.
        vars(task).pop(OPENED_ON_NORMAL, None)
    screen = (promotion or text_in_region(task, PANEL_HEADER, PANEL_HEADER_REGION) is not None
              or mission_screen(task, frame, tab))
    if tab is None and lone:
        # Held, mark and all, until a pass reads more: Story's own detail then gets its Enter, any other screen its rule.
        # One reading whatever the title's image says, so a flickering image can never hold Story for good.
        if not settled(task, ("lone",)):
            return True
        save_screen(task, "story_lone_enter")
        return stop(task, LONE_ENTER_STOP)
    if not screen:
        return False
    closes = vars(task).get(PANEL_CLOSED, 0)
    if (tab is None or promotion) and detail and closes < PANEL_CLOSES:
        if not settled(task, ("panel",)):
            return True
        setattr(task, PANEL_CLOSED, closes + 1)
        if promotion:
            task.log_info("Battle Missions: the Promotion Mission's detail is open and Story never plays it, closing it")
        else:
            task.log_info("Battle Missions: a mission's detail covers the difficulty tabs, closing it to read the tab on the list")
        tap(task, PANEL_CLOSE)
        return True
    if promotion:
        if not settled(task, ("promotion",)):
            return True
        return stop(task, PROMOTION_STOP)
    if not settled(task, ("tab", tab)):
        return True
    return stop_off_normal(task, tab)


def handle_detail_off_normal(task):
    """Keep Story's Enter off a mission's detail unless its NORMAL tab is selected, since Enter starts the mission.

    Args:
        task: Story mode, whose `all_texts` and `frame` hold the current screen.

    Returns:
        True when Story was held or stopped, which claims the frame.
    """
    if not enter_in(task, ENTER_REGION):
        return False
    return handle_list_off_normal(task)


def entrance_under_callout(task):
    """Say whether Story's entrance tap would take a play arrow under the Promotion Missions callout.

    Args:
        task: Story mode, whose `all_texts` holds the current OCR pass.

    Returns:
        True when the callout reads and the leftmost arrow the entrance's templates find sits at or right of its edge.
    """
    edge = callout_left(task)
    if edge is None:
        return False
    # The same search and pick as `handle_enter_story_or_battle`, which taps the leftmost match with no label check.
    area = task.box_of_screen(0.085, 0.124, 0.995, 0.874)
    found = [*task.find_feature(feature_name="enterstory", box=area),
             *task.find_feature(feature_name="enterbattle", box=area, threshold=0.85)]
    if not found:
        return False
    return centre_of(min(found, key=lambda box: box.x), task.width, task.height)[0] >= edge


def spending_the_mark(entrance):
    """Wrap Story's entrance tap so it never taps on Battle Missions, and a tap off NORMAL spends the mark of a NORMAL open.

    The tap takes the leftmost play arrow its template finds with no label read, the Promotion card's included, so on
    the list or a detail it is declined: `handle_mission_list` already takes every pass it can name a card on. An arrow
    under the Promotion Missions callout is never tapped, since no card's arrow shows there, and the mark goes with it.
    The tap still takes a pass whose tab, title and captions all miss, as on a list still fading in. The detail that tap
    opens could be on any tab, so it is closed and read again rather than entered.

    Args:
        entrance: Story's entrance tap as its handler list holds it.

    Returns:
        The wrapper, under the same name.
    """
    @functools.wraps(entrance)
    def entering(task):
        if entrance_under_callout(task):
            vars(task).pop(OPENED_ON_NORMAL, None)
            return False
        frame = frame_of(task)
        if missions_shown(task, frame):
            return False
        if not vars(task).get(OPENED_ON_NORMAL):
            return entrance(task)
        normal = selected_tab(task, frame) == LIST_TAB
        tapped = entrance(task)
        if tapped and not normal:
            vars(task).pop(OPENED_ON_NORMAL, None)
        return tapped

    setattr(entering, WRAPS, (*getattr(entrance, WRAPS, ()), ENTRANCE_TAG))
    return entering


def install():
    """Put the stops ahead of every Story handler that could press past them, and the hub and list ahead of Story's entrance tap."""
    # Ahead of the centred Confirm and the close-page tap, which would press a lock popup or the tutorial away.
    insert_before("handle_center_confirm", handle_mission_stop, only=("utils_story",))
    # Ahead of `handle_enter_story_or_battle`, which taps the leftmost play arrow on any screen, the Promotion card's too.
    insert_before("handle_enter_story_or_battle", handle_story_hub, only=("utils_story",))
    insert_before("handle_enter_story_or_battle", handle_mission_list, only=("utils_story",))
    # A list or detail on another tab is kept from Story's entrance tap and its Enter, either of which starts the mission.
    insert_before("handle_enter_story_or_battle", handle_list_off_normal, only=("utils_story",))
    insert_before("handle_enter", handle_detail_off_normal, only=("utils_story",))
    # In Story's list alone, by position: `handlers.wrap` would also swap it into any other mode's list holding it.
    handlers = getattr(loaded("utils_story"), HANDLER_LIST, None) or []
    for index, handler in enumerate(handlers):
        if getattr(handler, "__name__", None) == ENTRANCE:
            if ENTRANCE_TAG not in getattr(handler, WRAPS, ()):
                handlers[index] = spending_the_mark(handler)
            break


def apply():
    """Have Story play a chapter's open Battle Missions."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, Story will not play Battle Missions")
        _patched = True
        return
    # A Story stopped for any reason starts its next run with no mission counted.
    BaseTask.disable = forgetting(MARKS, BaseTask.disable)
    register(install)
    _patched = True
