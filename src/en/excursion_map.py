"""Find the people on an Ark City area's map, and how high each one's Affinity is.

Upstream never reads the map. Each person is a portrait pin with their Affinity level in a small pink heart at its top left. The pins
stand in other places on every visit to Ark City, and full-screen OCR misses most of the numbers, so each heart is matched as an image and read by itself.
"""

from functools import lru_cache
from functools import partial
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

from src.en.screen import frame_of
from src.en.screen import hsv_of

# The heart, cut from a 1080p capture. Every pixel size below is at 1080p too, so a frame of another size is scaled to it first.
HEART_IMAGE = Path(__file__).with_name("images") / "affinity_heart.png"
WIDTH, HEIGHT = 1920, 1080
# The heart's pink as OpenCV HSV bounds.
PINK_LOW = np.array((160, 80, 150), dtype=np.uint8)
PINK_HIGH = np.array((179, 255, 255), dtype=np.uint8)
# The part of the heart its number is drawn over, as rows and columns. It differs from person to person, so it is left out of the match.
NUMBER_ROWS, NUMBER_COLUMNS = slice(11, 33), slice(10, 39)
# The furthest a heart may be from the image, in colour levels per pixel. Over 10 captures all hearts were within 24, but for one at 38 up in
# the header's shade. Nothing else came under 49, pink hair and blossom included.
MAX_DIFFERENCE = 43
# How close two matches can be and still be the same heart.
APART = 25
# What is cut out around the number for OCR, from the heart's corner as `(left, top, right, bottom)`.
NUMBER = (6, 7, 42, 37)
# The number is enlarged and set in a wide border of the heart's own pink, as BGR. Without both, OCR drops a narrow "17".
BORDER, PINK = 100, (140, 90, 240)
# How many times it is enlarged, and again for a number that came out under 10. Of 447 hearts, 5 times lost a digit on 7, each a 16. 7 times
# read those 7 right but lost others, so neither will do alone.
ZOOM, SECOND_ZOOM = 5, 7
# From a heart's middle to the portrait it belongs to, in screen fractions.
TO_PORTRAIT = (0.017, 0.030)
# The Affinity level the free visits aim for.
TARGET = 20


class Person(NamedTuple):
    """One person on the map."""

    # Their Affinity level, from 1 to 99, or None when it could not be read.
    level: int | None
    # Where their portrait is, as `(x, y)` screen fractions.
    tap: tuple[float, float]


@lru_cache(maxsize=1)
def heart_template() -> tuple[np.ndarray, np.ndarray]:
    """Load the heart and the mask of its pixels that look the same on everyone.

    Returns:
        An `(image, mask)` pair.
    """
    image = cv2.imread(str(HEART_IMAGE))
    pink = cv2.inRange(hsv_of(image), PINK_LOW, PINK_HIGH)
    mask = cv2.dilate(cv2.morphologyEx(pink, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)), np.ones((5, 5), np.uint8))
    mask[NUMBER_ROWS, NUMBER_COLUMNS] = 0
    return image, mask


def full_size(frame: np.ndarray) -> np.ndarray:
    """Scale a capture to the size everything here is measured at.

    Args:
        frame: The capture, of any 16:9 size.
    """
    frame = frame[:, :, :3]
    return frame if frame.shape[:2] == (HEIGHT, WIDTH) else cv2.resize(frame, (WIDTH, HEIGHT), interpolation=cv2.INTER_LANCZOS4)


def find_hearts(frame: np.ndarray) -> list[tuple[int, int]]:
    """Find every Affinity heart on the map.

    Args:
        frame: The capture, from `full_size`.

    Returns:
        Each heart's top-left corner as `(x, y)` pixels, the closest match first.
    """
    image, mask = heart_template()
    scores = cv2.matchTemplate(frame, image, cv2.TM_SQDIFF, mask=cv2.merge([mask] * 3))
    scores = np.sqrt(np.maximum(scores / (np.count_nonzero(mask) * 3), 0))
    hearts = []
    while True:
        lowest, _, (x, y), _ = cv2.minMaxLoc(scores)
        if lowest >= MAX_DIFFERENCE:
            return hearts
        hearts.append((x, y))
        scores[max(0, y - APART):y + APART, max(0, x - APART):x + APART] = np.inf


def enlarged(image: np.ndarray, zoom: int) -> np.ndarray:
    """Enlarge a heart's number and set it in pink, for OCR.

    Args:
        image: The number, cut from the frame by `task.ocr`.
        zoom: How many times to enlarge it, `ZOOM` or `SECOND_ZOOM`.
    """
    image = cv2.resize(image, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)
    return cv2.copyMakeBorder(image, BORDER, BORDER, BORDER, BORDER, cv2.BORDER_CONSTANT, value=PINK)


def read_level(task, frame: np.ndarray, heart: tuple[int, int]) -> int | None:
    """Read the number in one heart.

    Args:
        task: The running task, for its OCR.
        frame: The capture, from `full_size`.
        heart: The heart's top-left corner, from `find_hearts`.

    Returns:
        The level, or None when OCR does not give a number from 1 to 99.
    """
    x, y = heart
    left, top, right, bottom = NUMBER
    area = ((x + left) / WIDTH, (y + top) / HEIGHT, (x + right) / WIDTH, (y + bottom) / HEIGHT)
    level = 0
    for zoom in (ZOOM, SECOND_ZOOM):
        text = "".join(box.name for box in task.ocr(*area, frame=frame, frame_processor=partial(enlarged, zoom=zoom)) or []).strip()
        if text.isdecimal() and int(text) <= 99:
            level = max(level, int(text))
        if level >= 10:
            break
    return level or None


def people(task) -> list[Person]:
    """Read everyone on the map.

    Args:
        task: The running task, whose `frame` is the current capture.

    Returns:
        Each person found, in no particular order.
    """
    frame = frame_of(task)
    if frame is None:
        return []
    frame = full_size(frame)
    image, _ = heart_template()
    middle = image.shape[1] / 2, image.shape[0] / 2
    return [Person(read_level(task, frame, (x, y)), ((x + middle[0]) / WIDTH + TO_PORTRAIT[0], (y + middle[1]) / HEIGHT + TO_PORTRAIT[1]))
            for x, y in find_hearts(frame)]


def choose(found: list[Person], over: bool) -> Person | None:
    """Pick who to visit.

    Args:
        found: Everyone on the map, from `people`.
        over: Whether someone already at `TARGET` may be picked when nobody is under it.

    Returns:
        The person closest under `TARGET`, or else the lowest one at or over it when `over` allows. None when neither is there.
    """
    read = [person for person in found if person.level is not None]
    under = [person for person in read if person.level < TARGET]
    if under:
        return max(under, key=lambda person: person.level)
    return min(read, key=lambda person: person.level, default=None) if over else None
