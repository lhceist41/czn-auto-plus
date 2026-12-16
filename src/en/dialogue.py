"""Get a narration screen moving, which the Global client needs and no mode does.

Upstream's only tap-the-screen handler, `handle_close_page`, keys off the literal "点击屏幕". The Global client
prints no such prompt - its narration is a line of prose over a darkened frame, and an NPC talks in a speech
bubble over the scene - so nothing in Chaos or Sortie ever advances either, and upstream's stuck detector misses
them because its general random-click fallback is commented out.
"""

import random
import re
import time
from pathlib import Path

import numpy as np

from ok import Logger

from src.en.board import icon_match
from src.en.handlers import append, register
from src.en.screen import colour_share, frame_of, in_region, patch_of
from src.en.story import auto_off, tap
from src.en.story_relay import chapter_map
from src.en.stuck import frozen_for

logger = Logger.get_logger(__name__)

# Shape alone was not enough: over the 702 captures in `captures/` it turned up 18 matches, 15 of them
# tooltips, tip banners and selection prompts, so the band and the box count below joined the rule, and the
# corpus then yields three matches, all prose. Every threshold's measurement is in `tests/TestDialogue.py`.
# Where narration sits, as `(left, top, right, bottom)` screen fractions. Measured prose runs 0.834 to 0.880
# top to bottom, and the button and tooltip rows that share the lower screen start at 0.908, so the band
# closes above one and below the other. The line also has to be near the middle to count.
NARRATION_REGION = (0.35, 0.80, 0.65, 0.90)
# How wide it has to be. Across the capture corpus prose measured 0.316 to 0.798, and the widest other line in
# the band was the Persona card picker's tip at 0.283, so this splits the two. A shorter line needs the arrow.
MIN_WIDTH = 0.30
# The down-pointing arrow narration draws in the bottom right corner once a line is waiting for a tap, cut from
# a 1080p frame. Three narration captures out of six show it, so it lets a short line in rather than being required.
ARROW_IMAGE = Path(__file__).with_name("images") / "advance_arrow.png"
# Where the arrow bobs, as `(left, top, right, bottom)` screen fractions. Its top edge measured 924 to 933 down at
# 1080p, and the keyboard hint drawn under it on PC starts at 977.
ARROW_REGION = (0.911, 0.833, 0.958, 0.903)
# The three captures showing the arrow scored 0.869 to 1.000, and the best of 846 others 0.570.
ARROW_MATCH = 0.75
# How much text a narration screen can carry. It dims the frame and hides the HUD, so the measured ones read
# three to six boxes. A screen busy enough to hold ten is showing something else and is not ours to tap.
MAX_TEXT_BOXES = 10
# How long the frame has to sit unchanged before a speech bubble is looked for. A bubble can be drawn anywhere
# over the scene, so its line has no band or width to be told apart by. The freeze is what says no other handler
# wanted the frame.
BUBBLE_AFTER_STUCK = 3
# Where a speech bubble can sit, as `(left, top, right, bottom)` screen fractions: under the HUD and above the
# party's feet. The stalled bubble's lines measured 0.356 and 0.394 down, and the button row starts at 0.908.
SPEECH_REGION = (0.0, 0.12, 1.0, 0.65)
# How many words a line needs to read as speech rather than a label. The stalled bubble's shorter line had five.
MIN_SPEECH_WORDS = 3
# A word, for counting them. Two letters or more, so a stray OCR fragment does not count as one.
WORD = re.compile(r"[A-Za-z']{2,}")
# Where a tap that advances the dialogue lands, picked at random inside this `(left, top, right, bottom)` box of
# screen fractions. A tap anywhere advances it, and the middle is scene art on every event screen captured, clear
# of the option cards from 0.78 down, the prompt above 0.30 and the magnifier one event draws at (0.60, 0.39).
TAP_AREA = (0.42, 0.42, 0.58, 0.58)
# How long a tap gets to land before the screen is read again. A tap either finishes drawing a line or moves to the next one.
BETWEEN_TAPS = 0.2
# The most taps one pass makes before handing the frame back, so a line that never advances cannot hold the run loop.
MAX_TAPS = 30
# How long after tapping the button to keep tapping the prose instead of tapping the button again. Some screens
# draw the button but never let it turn on, and tapping it again every frame left one run on the same line for
# over a minute. Long enough to carry a whole cutscene, short enough that the next one tries the button again.
TOGGLE_RETRY = 30
# Where a memory cutscene shows, as `(left, top, right, bottom)` screen fractions: the middle of the scene, clear of the HUD and the prose.
MEMORY_REGION = (0.1, 0.25, 0.9, 0.75)
# A memory cutscene is drawn in greyscale and draws its auto-advance button but ignores it. Colour is any pixel past this saturation.
COLOURED_LOW = np.array((0, 41, 0), dtype=np.uint8)
COLOURED_HIGH = np.array((179, 255, 255), dtype=np.uint8)
# The 11:31 memory cutscene measured 0.015 coloured at brightness 131. The 847 captures held no narration under 0.12, and the black
# test frames sit under the brightness floor.
MAX_MEMORY_COLOUR = 0.05
MIN_MEMORY_BRIGHTNESS = 80
# Set on the task: when Auto was last tapped, so a tap that did not take is not repeated every frame.
TOGGLED = "_en_auto_advance_toggled"
# A handler Chaos, Sortie and Story all carry, which is how the tap reaches those three.
MODE_ANCHOR = "handle_event_task"

_patched = False


def narration_line(task):
    """Find the line of prose on a narration screen, if this is one.

    Shape rather than content, because the text is different every time and the reader has nothing else to go
    on. Any qualifying line will do, since the tap that follows goes to the middle of the screen, not the line.

    Args:
        task: The running task, holding the current OCR pass and capture.

    Returns:
        The narration box, or None when this screen is not one.
    """
    lines = [box for box in task.all_texts if box.name.strip() and in_region(box, NARRATION_REGION, task.width, task.height)]
    wide = next((box for box in lines if box.width / task.width >= MIN_WIDTH), None)
    if wide is not None or not lines:
        return wide
    return lines[0] if advance_arrow_showing(task) else None


def advance_arrow_showing(task):
    """Report whether the game is drawing the arrow that says a narration line is waiting for a tap.

    Args:
        task: The running task, whose `frame` holds the current capture.

    Returns:
        True when the arrow is in the corner. False when it is not, or there is no frame to read.
    """
    frame = frame_of(task)
    patch = patch_of(frame, ARROW_REGION)
    if patch is None or patch.size == 0:
        return False
    return icon_match(patch, ARROW_IMAGE, frame.shape[0]) >= ARROW_MATCH


def speech_line(task):
    """Find a line of an NPC's speech bubble, on a frame nothing else has claimed for a while.

    Args:
        task: The running task, holding the current OCR pass and upstream's stuck clock.

    Returns:
        The first speech line, or None when the frame has not been frozen long enough, holds none, or is a story chapter map.
    """
    frozen = frozen_for(task)
    if frozen is None or frozen < BUBBLE_AFTER_STUCK:
        return None
    # A chapter map's episode titles read as speech here, and a tap mid-map can open a node; Story pans an idle map instead.
    if chapter_map(task):
        return None
    for box in task.all_texts:
        if in_region(box, SPEECH_REGION, task.width, task.height) and len(WORD.findall(box.name)) >= MIN_SPEECH_WORDS:
            return box
    return None


def memory_scene(task):
    """Report whether the frame is a greyscale memory cutscene, whose auto-advance button is locked.

    Args:
        task: The running task, whose `frame` holds the current capture.

    Returns:
        True when the middle of the scene is bright and all but colourless.
    """
    patch = patch_of(frame_of(task), MEMORY_REGION)
    if patch is None or patch.size == 0:
        return False
    return patch.mean() >= MIN_MEMORY_BRIGHTNESS and colour_share(patch, COLOURED_LOW, COLOURED_HIGH) < MAX_MEMORY_COLOUR


def handle_dialogue(task):
    """Advance narration or a speech bubble, by turning the top bar's Auto on where that can be reached and a tap where it cannot.

    Args:
        task: The running task.

    Returns:
        True when the screen was acted on, which claims the frame.
    """
    # A busy screen is checked once here, since it rules out both kinds of line.
    if not task.all_texts or len(task.all_texts) > MAX_TEXT_BOXES:
        return False
    line = narration_line(task) or speech_line(task)
    if line is None:
        return False
    point = auto_off(frame_of(task))
    if point is not None and time.monotonic() - getattr(task, TOGGLED, float("-inf")) >= TOGGLE_RETRY and not memory_scene(task):
        task.log_info("dialogue with Auto off, turning it on")
        setattr(task, TOGGLED, time.monotonic())
        tap(task, point)
        return True
    tap_through(task, line)
    return True


def tap_through(task, line):
    """Tap the middle of the screen, then keep tapping for as long as it still reads as narration.

    The screen is read again between taps here rather than left to the run loop, which only reads it once a second.

    Args:
        task: The running task.
        line: The line on screen, from `narration_line` or `speech_line`, which is logged rather than tapped.
    """
    left, top, right, bottom = TAP_AREA
    for _ in range(MAX_TAPS):
        task.log_info(f"dialogue, tapping to advance: {line.name}")
        task.click(random.uniform(left, right), random.uniform(top, bottom), after_sleep=BETWEEN_TAPS)
        task.all_texts = task.ocr()
        line = narration_line(task) if len(task.all_texts) <= MAX_TEXT_BOXES else None
        if line is None:
            return


def apply():
    """Give the modes a way past the narration screens nothing else advances.

    Appended last, after everything that recognises a screen by name, which is what keeps an immediate tap safe.
    """
    global _patched
    if _patched:
        return
    register(lambda: append(handle_dialogue, MODE_ANCHOR))
    _patched = True
