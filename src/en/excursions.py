"""Spend the day's Communication Passes on excursions around Ark City, one visit in each area before moving to the next.

Upstream never opens the areas. Visits go to people under Affinity 20 first, and to anyone else only once a whole lap finds nobody under it.
How many passes there are differs between accounts, so it is read off the Excursion screen. The game's offer to sell more is always refused.
"""

import re

import cv2
import numpy as np

from src.en.daily_screens import ARK_CITY_BAR
from src.en.daily_screens import BACK
from src.en.daily_screens import CLOSE
from src.en.daily_screens import close_items
from src.en.daily_screens import Count
from src.en.daily_screens import count_of
from src.en.daily_screens import EVERYWHERE
from src.en.daily_screens import JobFailed
from src.en.daily_screens import looks
from src.en.daily_screens import mark_shows
from src.en.daily_screens import open_ark_city
from src.en.daily_screens import pressable
from src.en.daily_screens import seek_text
from src.en.daily_screens import tap_box
from src.en.daily_screens import TAP_TO_CLOSE
from src.en.daily_screens import wait_text
from src.en.excursion_map import choose
from src.en.excursion_map import people
from src.en.excursion_map import Person
from src.en.excursion_map import TARGET
from src.en.overrides import EXCURSIONS
from src.en.screen import centre_of
from src.en.screen import frame_of
from src.en.screen import in_region
from src.en.screen import lines_in
from src.en.screen import text_in_region
from src.en.story import find_icon
from src.en.story import SKIP_IMAGE
from src.en.story import SKIP_MATCH
from src.en.story import tap

# The four areas, in the order the right arrow goes through them.
AREAS = ("Main Street", "Academy", "Administrative District", "Vacation Spot")
NEXT_AREA = (0.975, 0.500)
# Where an area's name reads, at the top left. The longer two wrap, so only a name's first word is looked for.
AREA_NAME = (0.05, 0.10, 0.18, 0.18)
# The Excursion screen's button, where its caption reads and the part of it whose colour is read.
SPEND = "Spend Time Together"
SPEND_CAPTION = (0.70, 0.86, 0.90, 0.92)
SPEND_FILL = (0.69, 0.86, 0.90, 0.915)
# The person's Affinity level and the "5/6" passes left on the same screen.
LEVEL = (0.05, 0.87, 0.115, 0.92)
PASSES = (0.90, 0.86, 0.98, 0.92)
# How much the passes are enlarged for a second read. The last one spent leaves a dim red 0, which a read of the whole screen drops.
PASSES_ZOOM = 3
# The heart around that level, the red diamond on it while a level's reward waits, and the panel the heart opens: its title, its Claim All
# button and the part of that whose colour is read, and its X.
HEART = (0.083, 0.875)
HEART_MARK = (0.1105, 0.797, 0.127, 0.827)
BONUS = "Affinity Bonus"
CLAIM_ALL = (0.790, 0.870)
CLAIM_ALL_FILL = (0.710, 0.850, 0.755, 0.890)
BONUS_CLOSE = (0.844, 0.092)
# What the dialog behind the button says when it takes a pass, and the word it has when it would take Crystals.
ONE_PASS = "1 Communication Pass will be consumed"
# What Skip on the scene's bar asks, unless "Do not show until next login" was ticked before. Its question sits where replies are drawn.
SKIP_STORY = "Do you want to skip this story"
CRYSTALS = "Crystal"
# The report after the scene, which a tap anywhere moves past.
REPORT = "Excursion Report"
MIDDLE = (0.5, 0.5)
# Where the replies to pick from are drawn, one above the other. Speech and names are lower down and off to the left.
REPLIES = (0.45, 0.28, 0.55, 0.60)
# Seconds the map gets to stop moving, the Excursion screen to become readable, and the scene to finish.
MAP_LIMIT, READ_LIMIT, SCENE_LIMIT = 4, 4, 180
# How many looks in a row may know nothing on screen before it is tapped. It comes to about 8 seconds.
UNKNOWN_LOOKS = 10

# How a visit to an area ended.
VISITED = "visited"
SKIPPED = "skipped"
NO_PASSES = "no passes"


def everyone(task) -> list[Person]:
    """Read the map once its pins have stopped moving.

    Args:
        task: The running task.

    Returns:
        Everyone on the map, from the first two looks in a row that agree, or the last look when none do.
    """
    found = []
    for _ in looks(task, MAP_LIMIT):
        before, found = found, people(task)
        if found and found == before:
            break
    return found


def back_to_map(task) -> None:
    """Leave the Excursion screen for the area it was opened from.

    Args:
        task: The running task.
    """
    tap(task, BACK)
    wait_text(task, ("Garden Cafe",), ARK_CITY_BAR)


def enlarged(image: np.ndarray) -> np.ndarray:
    """Enlarge the passes for OCR.

    Args:
        image: The counter, cut from the frame by `task.ocr`.
    """
    return cv2.resize(image, None, fx=PASSES_ZOOM, fy=PASSES_ZOOM, interpolation=cv2.INTER_CUBIC)


def read_passes(task) -> Count | None:
    """Read the passes off the current look at the Excursion screen.

    Args:
        task: The running task, whose `all_texts` holds the look.

    Returns:
        The passes, or None when they cannot be read.
    """
    passes = count_of(lines_in(task, PASSES))
    if passes is None:
        closer = task.ocr(*PASSES, frame=frame_of(task), frame_processor=enlarged) or []
        passes = count_of(" ".join(box.name for box in sorted(closer, key=lambda box: box.x)))
    return passes


def passes_left(task) -> Count:
    """Read the passes off the Excursion screen.

    Args:
        task: The running task.

    Raises:
        JobFailed: If they cannot be read.
    """
    for _ in looks(task, READ_LIMIT):
        passes = read_passes(task)
        if passes is not None:
            return passes
    raise JobFailed("could not read how many passes are left")


def reply(task):
    """Find the top one of the replies the scene is waiting on.

    Args:
        task: The running task, whose `all_texts` holds the current look.

    Returns:
        The reply's OCR box, or None when there is nothing to pick.
    """
    shown = [box for box in task.all_texts if in_region(box, REPLIES, task.width, task.height)]
    return min(shown, key=lambda box: centre_of(box, task.width, task.height)[1], default=None)


def claim_affinity(task) -> None:
    """Claim the rewards of the Affinity levels the person on screen has reached, if any wait, and come back to the Excursion screen.

    Args:
        task: The running task, on the Excursion screen.

    Raises:
        JobFailed: If the Excursion screen does not come back.
    """
    if not mark_shows(task, HEART_MARK):
        return
    tap(task, HEART)
    if seek_text(task, (BONUS,)) is None:
        task.log_info(f"Excursions: the heart did not open {BONUS}: {[box.name for box in task.all_texts]}")
        return
    if any(pressable(task, CLAIM_ALL_FILL) for _ in looks(task, READ_LIMIT)):
        tap(task, CLAIM_ALL)
        claimed = seek_text(task, (TAP_TO_CLOSE,)) is not None
        close_items(task)
        task.log_info(f"Excursions: Affinity rewards {'claimed' if claimed else 'not claimed'}")
    tap(task, BONUS_CLOSE)
    wait_text(task, (SPEND,), SPEND_CAPTION)


def play_scene(task, passes: Count) -> None:
    """Confirm the one-pass dialog on screen, then get through the scene, the report and the rewards, back to the Excursion screen.

    Args:
        task: The running task.
        passes: The passes there were before this visit. The visit is in once the screen shows fewer.

    Raises:
        JobFailed: If the scene does not finish in time.
    """
    unknown = 0
    for _ in looks(task, SCENE_LIMIT):
        confirm = text_in_region(task, "Confirm", EVERYWHERE)
        if confirm is not None and any(text_in_region(task, question, EVERYWHERE) for question in (ONE_PASS, SKIP_STORY)):
            # Still up after a tap means the game missed it, and no pass is gone yet.
            tap_box(task, confirm)
            continue
        if text_in_region(task, SPEND, SPEND_CAPTION):
            now = read_passes(task)
            if now is not None and now.left < passes.left:
                return
            continue
        skip = find_icon(frame_of(task), SKIP_IMAGE, SKIP_MATCH)
        if text_in_region(task, TAP_TO_CLOSE, EVERYWHERE):
            close_items(task)
        elif text_in_region(task, REPORT, EVERYWHERE):
            tap(task, MIDDLE)
        elif skip is not None:
            tap(task, skip)
        elif (answer := reply(task)) is not None:
            tap_box(task, answer)
        else:
            unknown += 1
            if unknown % UNKNOWN_LOOKS == 0:
                task.log_info(f"Excursions: tapping past a screen nothing here knows: {[box.name for box in task.all_texts]}")
                tap(task, CLOSE)
            continue
        unknown = 0
    raise JobFailed("the excursion never finished")


def visit(task, over: bool) -> str:
    """Visit one person in the area on screen.

    Args:
        task: The running task.
        over: Whether people already at `TARGET` may be visited when nobody is under it.

    Returns:
        `VISITED`, `SKIPPED` when nobody here can be, or `NO_PASSES`.

    Raises:
        JobFailed: If the map never comes back or a visit does not finish.
    """
    found = everyone(task)
    task.log_info(f"Excursions: Affinity levels here are {[person.level for person in found]}")
    while (person := choose(found, over)) is not None:
        found.remove(person)
        tap(task, person.tap)
        if seek_text(task, (SPEND,), SPEND_CAPTION) is None:
            task.log_info(f"Excursions: no {SPEND} here, trying the next person: {[box.name for box in task.all_texts]}")
            if text_in_region(task, "Garden Cafe", ARK_CITY_BAR) is None:
                back_to_map(task)
            continue
        claim_affinity(task)
        passes = passes_left(task)
        if passes.left == 0:
            return NO_PASSES
        # The level is read again here, since a pin can be misread and two close ones can open each other's person.
        level = re.search(r"\d+", lines_in(task, LEVEL))
        allowed = over or (int(level.group()) if level else person.level) < TARGET
        if not allowed or not any(pressable(task, SPEND_FILL) for _ in looks(task, READ_LIMIT)):
            back_to_map(task)
            continue
        tap_box(task, wait_text(task, (SPEND,), SPEND_CAPTION))
        asked = seek_text(task, (CRYSTALS, ONE_PASS))
        selling = text_in_region(task, CRYSTALS, EVERYWHERE) is not None
        if asked is None or selling:
            task.log_info(f"Excursions: refusing a dialog that is not for one pass: {[box.name for box in task.all_texts]}")
            tap_box(task, wait_text(task, ("Cancel",)))
            if selling:
                return NO_PASSES
            back_to_map(task)
            continue
        play_scene(task, passes)
        claim_affinity(task)
        back_to_map(task)
        return VISITED
    return SKIPPED


def run(task) -> str:
    """Go around the areas until the passes are gone.

    Args:
        task: The running task.

    Returns:
        How many visits were made.

    Raises:
        JobFailed: If a screen never shows or a visit does not finish. The message says how many visits were made first.
    """
    open_ark_city(task)
    tap_box(task, wait_text(task, AREAS[:1]))
    visits, over = 0, False
    try:
        while True:
            before = visits
            for area in AREAS:
                wait_text(task, (area.split()[0],), AREA_NAME)
                outcome = visit(task, over)
                if outcome == NO_PASSES:
                    return f"{visits} visits" if visits else "no passes left"
                if outcome == VISITED:
                    visits += 1
                    task.info_set(EXCURSIONS, f"{visits} visits")
                tap(task, NEXT_AREA)
            if visits == before:
                if over:
                    return f"{visits} visits"
                over = True
    except JobFailed as reason:
        raise JobFailed(f"{reason}, {visits} visits") from reason
