"""Read and move between the home screen, Ark City and the dialogs the Daily jobs share.

Upstream starts every mode from inside its own lobby, so nothing in `ok_tasks/` can reach Ark City or get back home from it. Screens
are read here in the English the client draws, not through `ocr.po`, and every position is a screen fraction measured on a 1080p capture.
"""

import re
import time
from collections.abc import Iterator
from typing import NamedTuple

import numpy as np

from ok import Logger

from src.en.remote import handle_remote
from src.en.screen import centre_of
from src.en.screen import colour_share
from src.en.screen import frame_of
from src.en.screen import patch_of
from src.en.screen import raw_ocr
from src.en.screen import text_in_region
from src.en.story import tap

logger = Logger.get_logger(__name__)

EVERYWHERE = (0.0, 0.0, 1.0, 1.0)
# The menu down the right of the home screen. No other screen shows both captions there.
HOME_MENU = (0.75, 0.0, 1.0, 1.0)
HOME_CAPTIONS = ("Operational Command", "Ark City")
# Ark City's bottom bar, which its four areas draw as well.
ARK_CITY_BAR = (0.0, 0.85, 1.0, 1.0)
# Back on every screen past home. The Home button would be one tap, but Team Formation and Excursion do not have it.
BACK = (0.042, 0.047)
# An empty part of the home screen, which wakes it from its screensaver.
WAKE = (0.4, 0.2)
# The notice the game raises at the daily reset, which only Confirm gets past.
DATE_CHANGED = "date has changed"
# The review that ends a Policy Office operation, which only Confirm gets past. The screen that picks the next one says it too.
REVIEW = "Achievement Reward"
# The line under every reward panel, and where it sits.
TAP_TO_CLOSE = "Tap to close"
CLOSE = (0.5, 0.935)
# The row of page dots under a tutorial page's picture. The game shows one the first time a device opens a screen, and only its own buttons
# close it. The middle of the row is the flat dark pill the dots sit in, and the current page's dot is orange. Both are BGR colours.
TUTORIAL_DOTS = (0.44, 0.632, 0.56, 0.6425)
TUTORIAL_PILL = (0.490, 0.632, 0.510, 0.6425)
DOT_COLOUR, PILL_COLOUR = (41, 120, 239), (34, 34, 34)
# The least share of each region those colours fill. Measured 0.031 and 0.36 at the lowest over three pages at 1080p, 900p and 720p. No other
# capture of 950 had both.
MIN_DOT, MIN_PILL = 0.015, 0.2
# Where a tutorial's last page has Confirm, and the arrow every page before it has. Opened again from a screen's "?", the same pages have an X
# in place of Confirm.
TUTORIAL_CONFIRM = (0.39, 0.88, 0.61, 0.94)
NEXT_PAGE = (0.957, 0.500)
CLOSE_HELP = (0.970, 0.052)
# How many taps may be spent getting home or closing panels before giving up.
MAX_TAPS = 8
# Seconds the way home gets. The reload after the date changes is long, so a look with no text never counts as one of the `MAX_TAPS`.
HOME_LIMIT = 60
# Seconds between two looks at a screen that is still changing.
LOOK_EVERY = 0.5
# Seconds a screen's text or buttons get to become readable.
READ_LIMIT = 4

# The red diamonds that mark something to claim, as `(left, top, right, bottom)`: above the bar's Policy Office and Garden Cafe, and above
# the cafe's own Order button.
POLICY_MARK = (0.237, 0.815, 0.257, 0.850)
CAFE_MARK = (0.462, 0.815, 0.482, 0.850)
ORDER_MARK = (0.950, 0.850, 0.974, 0.888)
# The diamond's red as OpenCV HSV bounds. Red sits at both ends of the hue scale, so it takes two bands.
MARK_REDS = ((np.array((0, 170, 140), dtype=np.uint8), np.array((6, 255, 255), dtype=np.uint8)),
             (np.array((174, 170, 140), dtype=np.uint8), np.array((179, 255, 255), dtype=np.uint8)))
# The red share of a region that means the diamond is there. It pulses, and measured 0.10 to 0.34 lit against 0.000 without one.
MIN_MARK = 0.05
# Seconds a diamond gets to appear before its absence is believed, since that absence means the claim is already in.
MARK_WAIT = 2
# The orange a button is filled with while it can be pressed, as OpenCV HSV bounds, and the share of the button that has to be.
ORANGE_LOW = np.array((5, 150, 150), dtype=np.uint8)
ORANGE_HIGH = np.array((25, 255, 255), dtype=np.uint8)
MIN_ORANGE = 0.5
# "7 / 8" as it reads most of the time, and with the slash taken for a letter or a one.
COUNT = re.compile(r"(\d+)\s*/\s*(\d+)")
COUNT_MISREAD = re.compile(r"(\d+)[1lI|](\d+)")


class JobFailed(Exception):
    """A Daily job cannot carry on. Its message is the reason shown on the job's Info row."""


class Count(NamedTuple):
    """A "left / most" counter off the screen."""

    # How many there are right now.
    left: int
    # The most this account can hold, which differs between accounts.
    cap: int


def filled(frame, region: tuple, colour: tuple[int, int, int], slack: int) -> float:
    """Measure how much of a region is one flat colour.

    Args:
        frame: The current capture.
        region: Where to look, as `(left, top, right, bottom)` screen fractions.
        colour: The BGR colour.
        slack: How far each channel may be off it.

    Returns:
        The share of the region's pixels, from 0 to 1.
    """
    return float((np.abs(patch_of(frame, region).astype(int) - colour).max(axis=2) <= slack).mean())


def tutorial_shows(frame) -> bool:
    """Say whether the screen is a tutorial page.

    Args:
        frame: The current capture, or None when there is none.
    """
    return frame is not None and filled(frame, TUTORIAL_DOTS, DOT_COLOUR, 25) >= MIN_DOT and filled(frame, TUTORIAL_PILL, PILL_COLOUR, 8) >= MIN_PILL


def see(task) -> float:
    """Take a fresh frame and read its text into `task.all_texts`, first waiting for as long as the bot is held.

    Args:
        task: The running task.

    Returns:
        How many seconds the hold took.
    """
    task.next_frame()
    began = time.monotonic()
    # The other modes reach this through their handler lists, which Daily does not have.
    while handle_remote(task):
        task.next_frame()
    held = time.monotonic() - began
    raw_ocr(task)
    return held


def look(task) -> float:
    """Look at the screen, with any tutorial the game has put over it tapped away first.

    Args:
        task: The running task. Its `all_texts` and `frame` hold the look afterwards.

    Returns:
        How many seconds went on being held and on tutorials, which no wait should count.
    """
    held = see(task)
    began = time.monotonic()
    for attempt in range(MAX_TAPS):
        if not tutorial_shows(frame_of(task)):
            break
        confirm = text_in_region(task, "Confirm", TUTORIAL_CONFIRM)
        logger.info(f"tapping a tutorial page away: {[box.name for box in task.all_texts]}")
        tap(task, (NEXT_PAGE, CLOSE_HELP)[attempt % 2] if confirm is None else centre_of(confirm, task.width, task.height))
        see(task)
    return held + time.monotonic() - began


def looks(task, seconds: float) -> Iterator[None]:
    """Keep looking at the screen until time runs out, handing control back after each look.

    Args:
        task: The running task.
        seconds: How long to keep looking, not counting time spent held. There is always at least one look.

    Yields:
        Nothing. `task.all_texts` and `task.frame` hold the look.
    """
    give_up = time.monotonic() + seconds
    while True:
        give_up += look(task)
        yield
        if time.monotonic() >= give_up:
            return
        task.sleep(LOOK_EVERY)


def tap_box(task, box) -> None:
    """Tap the middle of a piece of text.

    Args:
        task: The running task.
        box: The OCR box to tap, from the current look.
    """
    tap(task, centre_of(box, task.width, task.height))


def seek_text(task, needles: tuple[str, ...], region: tuple = EVERYWHERE, seconds: float = 10):
    """Look for one of several captions until one shows or time runs out.

    Args:
        task: The running task.
        needles: The captions, any of which will do.
        region: Where to look, as `(left, top, right, bottom)` screen fractions.
        seconds: How long to wait.

    Returns:
        The OCR box of the first caption found, or None when none shows in time.
    """
    for _ in looks(task, seconds):
        for needle in needles:
            box = text_in_region(task, needle, region)
            if box is not None:
                return box
    return None


def wait_text(task, needles: tuple[str, ...], region: tuple = EVERYWHERE, seconds: float = 10):
    """Wait for one of several captions that has to show for the job to go on.

    Args:
        task: The running task.
        needles: The captions, any of which will do.
        region: Where to look, as `(left, top, right, bottom)` screen fractions.
        seconds: How long to wait.

    Returns:
        The OCR box of the first caption found.

    Raises:
        JobFailed: If none shows in time.
    """
    box = seek_text(task, needles, region, seconds)
    if box is None:
        raise JobFailed(f"{needles[0]} never showed")
    return box


def at_home(task) -> bool:
    """Say whether the current look is the home screen.

    Args:
        task: The running task.
    """
    return all(text_in_region(task, caption, HOME_MENU) for caption in HOME_CAPTIONS)


def close_items(task) -> None:
    """Tap away every reward panel on screen, and leave the look of what was behind them.

    Args:
        task: The running task.
    """
    for _ in range(MAX_TAPS):
        if text_in_region(task, TAP_TO_CLOSE, EVERYWHERE) is None:
            return
        tap(task, CLOSE)
        look(task)


def go_home(task) -> None:
    """Get to the home screen from wherever the game is.

    Args:
        task: The running task.

    Raises:
        JobFailed: If home has not shown within `HOME_LIMIT` seconds or after `MAX_TAPS` taps on screens with text.
    """
    taps, second = 0, False
    for _ in looks(task, HOME_LIMIT):
        if at_home(task):
            return
        # Home has little or no text while it fades in, and a tap where Back goes opens the ID Card there. So it gets a second look.
        second = not second
        if second:
            continue
        if task.all_texts:
            taps += 1
            if taps > MAX_TAPS:
                break
        confirm, cancel = (text_in_region(task, caption, EVERYWHERE) for caption in ("Confirm", "Cancel"))
        if confirm is not None and any(text_in_region(task, caption, EVERYWHERE) for caption in (DATE_CHANGED, REVIEW)):
            tap_box(task, confirm)
        elif cancel is not None:
            tap_box(task, cancel)
        elif text_in_region(task, TAP_TO_CLOSE, EVERYWHERE):
            tap(task, CLOSE)
        elif not task.all_texts:
            tap(task, WAKE)
        else:
            tap(task, BACK)
    raise JobFailed("could not get back to the home screen")


def open_ark_city(task) -> None:
    """Go home and open Ark City from there.

    Args:
        task: The running task.

    Raises:
        JobFailed: If home or Ark City never shows.
    """
    go_home(task)
    tap_box(task, text_in_region(task, HOME_CAPTIONS[1], HOME_MENU))
    wait_text(task, ("Garden Cafe",), ARK_CITY_BAR, 15)


def marked(frame, region: tuple) -> bool:
    """Say whether a red diamond is drawn in a region.

    Args:
        frame: The current capture, or None when there is none.
        region: Where the diamond goes, such as `CAFE_MARK`.
    """
    patch = patch_of(frame, region)
    return sum(colour_share(patch, low, high) for low, high in MARK_REDS) >= MIN_MARK


def mark_shows(task, region: tuple) -> bool:
    """Say whether a red diamond shows, allowing for a screen that is still fading in.

    Args:
        task: The running task.
        region: Where the diamond goes, such as `CAFE_MARK`.
    """
    return any(marked(frame_of(task), region) for _ in looks(task, MARK_WAIT))


def pressable(task, region: tuple, low: np.ndarray = ORANGE_LOW, high: np.ndarray = ORANGE_HIGH, minimum: float = MIN_ORANGE) -> bool:
    """Say whether a button is filled with the colour the game gives it only while it can be pressed, orange unless told otherwise.

    Args:
        task: The running task.
        region: The button, as `(left, top, right, bottom)` screen fractions.
        low: The colour's lower OpenCV HSV bound.
        high: The colour's upper OpenCV HSV bound.
        minimum: The share of the button that has to be that colour.
    """
    return colour_share(patch_of(frame_of(task), region), low, high) >= minimum


def count_of(text: str) -> Count | None:
    """Read a "7 / 8" counter.

    Args:
        text: The counter as OCR read it, with or without the label beside it.

    Returns:
        The counter, or None when there is none. OCR can take the slash for a one, so "718" is 7 of 8 and never 718.
    """
    found = COUNT.search(text)
    if found is None:
        found = COUNT_MISREAD.fullmatch(text.replace(" ", ""))
        if found is None or int(found[1]) > int(found[2]):
            return None
    return Count(int(found[1]), int(found[2]))
