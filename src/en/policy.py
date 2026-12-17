"""Approve the policies waiting at Ark City's Policy Office, picking the better of the two documents each time.

Upstream never visits it. Each policy is a pair of documents whose effects are written out as text, and one is approved by dragging the
stamp onto it. A document that asks for a payment or starts a mission is never approved, and an index gain counts only up to its cap.
"""

import re
from typing import NamedTuple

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
from src.en.overrides import POLICY_OFFICE
from src.en.screen import lines_in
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
NONE_LEFT = "no pending policies"
ON_MISSION = "Currently on mission"
# Shown where a new operation's objective is picked, which sets what its review pays.
OBJECTIVE = "operations objective"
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


def choose(left: Document | None, right: Document | None, indexes: dict[str, int]) -> str | None:
    """Pick the document to approve.

    Args:
        left: The left document, or None when it could not be read.
        right: The right document, or None when it could not be read.
        indexes: Where each index stands, from `read_indexes`.

    Returns:
        "left" or "right", or None when neither may be approved. A tie goes to the one that raises the lowest index, then to the
        smaller loss, then to the left.
    """
    lowest = min(indexes, key=indexes.get) if indexes else None

    def worth(side):
        document = sides[side]
        loss = sum(amount for amount in document.effects.values() if amount < 0)
        return score(document, indexes), document.effects.get(lowest, 0) > 0, loss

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
    indexes = read_indexes(task)
    side = choose(left, right, indexes)
    task.log_info(f"Policies: left {left}, right {right}, indexes {indexes}, picking {side}")
    if side is None:
        raise JobFailed("neither policy can be approved")
    task.swipe_relative(*STAMP, *DROPS[side], duration=DRAG_SECONDS, settle_time=0.3)
    wait_text(task, (RESULT,))


def change_operation(task) -> bool:
    """Take one step from a finished operation's review, through Ark City and the next one's alert, back towards the office.

    Args:
        task: The running task, whose `all_texts` holds the current look.

    Returns:
        False when the screen is none of those, so nothing was tapped.

    Raises:
        JobFailed: If the next operation is waiting for its objective, which is the player's to pick.
    """
    if text_in_region(task, OBJECTIVE, EVERYWHERE):
        raise JobFailed("pick the next operation's objective at the Policy Office")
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
        if text_in_region(task, NONE_LEFT, EVERYWHERE):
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
