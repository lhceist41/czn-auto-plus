"""Approve the policies waiting at Ark City's Policy Office, picking the better of the two documents each time.

Upstream never visits it. Each policy is a pair of documents whose effects are written out as text, and one is approved by dragging the
stamp onto it. A document that asks for a payment or starts a mission is never approved. What the operation's objective still lacks counts
first, since its review pays by how many targets are met.
"""

import re
from typing import NamedTuple

import cv2
import numpy as np

from src.en.daily_screens import ARK_CITY_BAR
from src.en.daily_screens import CLOSE
from src.en.daily_screens import count_of
from src.en.daily_screens import EVERYWHERE
from src.en.daily_screens import JobFailed
from src.en.daily_screens import looks
from src.en.daily_screens import open_ark_city
from src.en.daily_screens import REVIEW
from src.en.daily_screens import tap_box
from src.en.daily_screens import TAP_TO_CLOSE
from src.en.daily_screens import wait_text
from src.en.objectives import start_operation
from src.en.overrides import POLICY_OFFICE
from src.en.screen import frame_of
from src.en.screen import hsv_of
from src.en.screen import lines_in
from src.en.screen import patch_of
from src.en.screen import text_in_region
from src.en.story import tap

# Policy Office on Ark City's bottom bar, the folder that opens the next policy, and the speech bubble that moves past a result.
OFFICE = (0.220, 0.885)
FOLDER = (0.730, 0.450)
BUBBLE = (0.73, 0.20)
# The "7 / 8" count of policies waiting, at the bottom right of the office.
WAITING = (0.90, 0.90, 0.97, 0.95)
# The stamp, and where it is dropped on each document. The drag needs its full second, since a quick one drops the stamp early.
STAMP = (0.734, 0.80)
DROPS = {"left": (0.607, 0.42), "right": (0.86, 0.42)}
DRAG_SECONDS = 1
# Where each document's text sits.
LEFT = (0.50, 0.15, 0.73, 0.60)
RIGHT = (0.75, 0.15, 0.98, 0.60)
# The four indexes -> the part of the name that tells it apart, since OCR has read "Adminstrative", "Ecoromic" and "Public Oorder".
INDEXES = {"Happiness": "happi", "Administrative": "admin", "Economic Activity": "eco", "Public Order": "public"}
# Each index's row at the bottom left, in the same order.
INDEX_ROWS = (0.633, 0.723, 0.815, 0.908)
# Half a row's height, and the right edge of the rows.
ROW_REACH, ROW_RIGHT = 0.03, 0.25
# Each index's bar, in the same order: the height of its middle, half of the strip read there, and where 0 and 100 sit on it.
BARS = (0.6630, 0.7546, 0.8463, 0.9380)
BAR_REACH = 0.0023
BAR_LEFT, BAR_RIGHT = 0.026, 0.2297
# How far under a bar's middle the diamond sits that marks what the operation's objective asks of that index.
DIAMOND_DROP = 0.0176
# The orange tick across the bar above the diamond, and the diamond's own near white, as OpenCV HSV bounds.
TICK = (np.array((6, 90, 170), dtype=np.uint8), np.array((28, 255, 255), dtype=np.uint8))
DIAMOND = (np.array((0, 0, 225), dtype=np.uint8), np.array((179, 90, 255), dtype=np.uint8))
# The share of a column that has to be in colour, and the step every objective's numbers come in, which a read is rounded to.
MIN_COLUMN = 0.75
TARGET_STEP = 5
# What an index cannot go over.
INDEX_CAP = 100
# "Increase Public Order Index by 4" and "Reduce Happiness by 1". "Reduced" is left out, as it ends the line about days above them.
CHANGE = re.compile(r"(increase|reduce(?!d))\s*([a-z ]{3,30}?)\s*by\s*(\d+)")
# "Economic Activity value decreased by 5", which is how a cost paid in an index reads.
COST = re.compile(r"([a-z ]{3,30}?)\s*value\s*decreased\s*by\s*(\d+)")
# What a document that takes a payment or starts a mission says.
CHARGES = re.compile(r"consume\s*\d|tax\s*rate|battle\s*mission")
# What every document pays, which tells one that moves no index from one that could not be read.
PAYS = "policy point"
# Shown while a pair of documents waits for the stamp, once it has landed, on the office, when none are left and during a mission.
CHOOSING = "Drag the stamp"
RESULT = "Items Obtained"
PROPOSE = "Propose policy"
# The card an empty office draws where the folder was, which spends a stored policy item when tapped, and what the bubble says there.
NONE_LEFT = ("Add Policy", "no pending policies")
ON_MISSION = "Currently on mission"
# Seconds the next pair gets to open, which can take a review and the next operation's alert, and both documents get to become readable.
OPEN_LIMIT, READ_LIMIT = 60, 4
# How many looks in a row may know nothing on screen before the bubble is tapped.
UNKNOWN_LOOKS = 3


class Document(NamedTuple):
    """One of the two policies on offer."""

    # Index name from `INDEXES` -> how far it moves, negative for a loss.
    effects: dict[str, int]
    # Whether approving it takes a payment or starts a mission.
    avoid: bool


def index_in(text: str) -> str | None:
    """Name the index a piece of text is about.

    Args:
        text: The lower-case text.

    Returns:
        A key of `INDEXES`, or None when it is about none of them.
    """
    return next((name for name, part in INDEXES.items() if part in text), None)


def read_indexes(task) -> dict[str, int]:
    """Read the city's four indexes off the bottom left of the screen.

    Args:
        task: The running task, whose `all_texts` holds the current look.

    Returns:
        Index name -> value, without any that could not be read.
    """
    indexes = {}
    for name, y in zip(INDEXES, INDEX_ROWS):
        count = count_of(lines_in(task, (0.0, y - ROW_REACH, ROW_RIGHT, y + ROW_REACH)))
        if count is not None:
            indexes[name] = count.left
    return indexes


def read_targets(task) -> dict[str, int]:
    """Read what the operation's objective asks of the indexes off the ticks on their bars.

    Args:
        task: The running task, whose frame shows the office or a pair of documents.

    Returns:
        Index name -> the value it has to be kept at, without the index the objective leaves out or any tick that could not be found.
    """
    targets = {}
    for name, y in zip(INDEXES, BARS):
        # A bar's empty part shows the picture behind it, which can be orange too, so the diamond has to be there as well.
        strips = [hsv_of(patch_of(frame_of(task), (BAR_LEFT, middle - BAR_REACH, BAR_RIGHT, middle + BAR_REACH))) for middle in (y, y + DIAMOND_DROP)]
        if any(strip is None for strip in strips):
            continue
        tick, diamond = (cv2.inRange(strip, *colour).mean(axis=0) >= MIN_COLUMN * 255 for strip, colour in zip(strips, (TICK, DIAMOND)))
        columns = np.flatnonzero(tick & diamond)
        if columns.size:
            targets[name] = round(columns.mean() / tick.size * 100 / TARGET_STEP) * TARGET_STEP
    return targets


def read_document(task, region: tuple) -> Document | None:
    """Read what approving one document does.

    Args:
        task: The running task, whose `all_texts` holds the current look.
        region: The document, `LEFT` or `RIGHT`.

    Returns:
        The document, or None when it could not be read.
    """
    text = lines_in(task, region).casefold()
    effects = {}
    changes = [(name, int(amount) if verb == "increase" else -int(amount)) for verb, name, amount in CHANGE.findall(text)]
    for name, amount in [*changes, *((name, -int(amount)) for name, amount in COST.findall(text))]:
        index = index_in(name)
        if index is not None:
            effects[index] = effects.get(index, 0) + amount
    avoid = CHARGES.search(text) is not None
    return Document(effects, avoid) if effects or avoid or PAYS in text else None


def score(document: Document, indexes: dict[str, int], cap: int = INDEX_CAP) -> int:
    """Add up what a document does to the indexes, with nothing counted above the cap.

    Args:
        document: The document.
        indexes: Where each index stands, from `read_indexes`.
        cap: What an index cannot go over.

    Returns:
        The total, negative when it loses more than it gains.
    """
    return sum(min(amount, max(0, cap - indexes.get(name, 0))) for name, amount in document.effects.items())


def progress(document: Document, indexes: dict[str, int], targets: dict[str, int]) -> int:
    """Add up how much closer a document brings the indexes to what the objective asks for.

    Args:
        document: The document.
        indexes: Where each index stands, from `read_indexes`.
        targets: What the objective asks for, from `read_targets`.

    Returns:
        The total, negative when it opens a wider gap than it closes. What an index has over its target counts for nothing.
    """
    short = {name: target - indexes[name] for name, target in targets.items() if name in indexes}
    return sum(max(0, gap) - max(0, gap - document.effects.get(name, 0)) for name, gap in short.items())


def choose(left: Document | None, right: Document | None, indexes: dict[str, int], targets: dict[str, int]) -> str | None:
    """Pick the document to approve.

    Args:
        left: The left document, or None when it could not be read.
        right: The right document, or None when it could not be read.
        indexes: Where each index stands, from `read_indexes`.
        targets: What the objective asks for, from `read_targets`. A review pays by how many of them are met.

    Returns:
        "left" or "right", or None when neither may be approved. The most progress wins, then the best `score`, then the one that raises
        the lowest index, then the smaller loss, then the left.
    """
    lowest = min(indexes, key=indexes.get) if indexes else None

    def worth(side):
        document = sides[side]
        loss = sum(amount for amount in document.effects.values() if amount < 0)
        return progress(document, indexes, targets), score(document, indexes), document.effects.get(lowest, 0) > 0, loss

    sides = {side: document for side, document in (("left", left), ("right", right)) if document is not None and not document.avoid}
    return max(sides, key=worth, default=None)


def approve(task) -> None:
    """Stamp the better of the two documents on screen.

    Args:
        task: The running task.

    Raises:
        JobFailed: If neither may be approved, or the stamp does not land. It is never dragged a second time, since the first may have
            gone through behind a slow screen.
    """
    left = right = None
    for _ in looks(task, READ_LIMIT):
        # Two looks have to agree, since a document still fading in can be missing a line.
        before, left, right = (left, right), read_document(task, LEFT), read_document(task, RIGHT)
        if left is not None and right is not None and (left, right) == before:
            break
    indexes, targets = read_indexes(task), read_targets(task)
    side = choose(left, right, indexes, targets)
    task.log_info(f"Policies: left {left}, right {right}, indexes {indexes}, targets {targets}, picking {side}")
    if side is None:
        raise JobFailed("neither policy can be approved")
    task.swipe_relative(*STAMP, *DROPS[side], duration=DRAG_SECONDS, settle_time=0.3)
    wait_text(task, (RESULT,))


def change_operation(task) -> bool:
    """Take one step from a finished operation's review, through Ark City and starting the next one, back towards the office.

    Args:
        task: The running task, whose `all_texts` holds the current look.

    Returns:
        False when the screen is none of those, so nothing was tapped.

    Raises:
        JobFailed: If the next operation's objectives cannot be told apart.
    """
    if start_operation(task):
        return True
    confirm = text_in_region(task, "Confirm", EVERYWHERE)
    if confirm is not None and text_in_region(task, REVIEW, EVERYWHERE):
        tap_box(task, confirm)
    elif text_in_region(task, TAP_TO_CLOSE, EVERYWHERE):
        tap(task, CLOSE)
    elif text_in_region(task, "Garden Cafe", ARK_CITY_BAR):
        tap(task, OFFICE)
    else:
        return False
    return True


def approve_next(task) -> bool:
    """Get to the next pair of documents, from the office or from the last result, and approve one.

    Args:
        task: The running task.

    Returns:
        False when the office has no more policies.

    Raises:
        JobFailed: If the next pair never opens or cannot be approved.
    """
    unknown = 0
    for _ in looks(task, OPEN_LIMIT):
        if text_in_region(task, CHOOSING, EVERYWHERE):
            approve(task)
            return True
        if any(text_in_region(task, caption, EVERYWHERE) for caption in NONE_LEFT):
            return False
        if text_in_region(task, ON_MISSION, EVERYWHERE):
            raise JobFailed("a policy mission is still running")
        if text_in_region(task, RESULT, EVERYWHERE):
            tap(task, BUBBLE)
        elif text_in_region(task, PROPOSE, EVERYWHERE):
            tap(task, FOLDER)
        elif not change_operation(task):
            unknown += 1
            if unknown % UNKNOWN_LOOKS == 0:
                tap(task, BUBBLE)
            continue
        unknown = 0
    raise JobFailed("the next policy never opened")


def run(task) -> str:
    """Approve every policy that is waiting now.

    Args:
        task: The running task.

    Returns:
        How many were approved.

    Raises:
        JobFailed: If the office cannot be read or a policy cannot be approved. The message says how many were approved first.
    """
    open_ark_city(task)
    for _ in looks(task, OPEN_LIMIT):
        if any(text_in_region(task, caption, EVERYWHERE) for caption in (PROPOSE, "Current Grade")):
            break
        change_operation(task)
    else:
        raise JobFailed("the Policy Office never opened")
    waiting = next((count for _ in looks(task, READ_LIMIT) if (count := count_of(lines_in(task, WAITING)))), None)
    if waiting is None:
        raise JobFailed("could not read how many policies are waiting")
    approved = 0
    try:
        while approved < waiting.left and approve_next(task):
            approved += 1
            task.info_set(POLICY_OFFICE, f"{approved} approved")
    except JobFailed as reason:
        raise JobFailed(f"{reason}, {approved} approved") from reason
    return f"{approved} approved"
