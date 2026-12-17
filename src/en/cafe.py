"""Order the free daily drink at Ark City's Garden Cafe.

Upstream never visits it. The order is one claim a day, taken either as Aether on the spot or as a bottle to keep, and the red diamond
over the cafe is gone once it is in. The drink on the spot still counts with Aether full, since it goes over the cap.
"""

from src.en.daily_screens import CAFE_MARK
from src.en.daily_screens import close_items
from src.en.daily_screens import count_of
from src.en.daily_screens import EVERYWHERE
from src.en.daily_screens import JobFailed
from src.en.daily_screens import looks
from src.en.daily_screens import mark_shows
from src.en.daily_screens import marked
from src.en.daily_screens import open_ark_city
from src.en.daily_screens import ORDER_MARK
from src.en.daily_screens import pressable
from src.en.daily_screens import TAP_TO_CLOSE
from src.en.daily_screens import wait_text
from src.en.overrides import CAFE_ORDER
from src.en.overrides import FOR_HERE
from src.en.overrides import TO_GO
from src.en.screen import frame_of
from src.en.screen import lines_in
from src.en.screen import text_in_region
from src.en.story import find_icon
from src.en.story import SKIP_IMAGE
from src.en.story import SKIP_MATCH
from src.en.story import tap

# Garden Cafe on Ark City's bottom bar.
CAFE = (0.444, 0.885)
# The cafe's Order button, and where its caption reads.
ORDER = (0.860, 0.913)
ORDER_CAPTION = (0.70, 0.87, 0.90, 0.95)
# The "0/4" count of bottles held, at the top of the cafe.
BOTTLES = (0.79, 0.02, 0.87, 0.08)
# The order menu's two choices.
CHOICES = {FOR_HERE: (0.627, 0.269), TO_GO: (0.846, 0.269)}
# The "+80" on the For Here card, which is how much Aether it gives.
AMOUNT = (0.60, 0.53, 0.70, 0.59)
# The menu's own Order button, and the part of it whose colour is read.
MENU_ORDER = (0.736, 0.875)
MENU_ORDER_FILL = (0.66, 0.85, 0.82, 0.90)
# Seconds the coffee clip may run. Skip shows partway in.
CLIP_LIMIT = 60

CLAIMED = "already claimed"


def choice_for(wanted: str, bottles) -> str:
    """Pick the order that will go through.

    Args:
        wanted: The Cafe Order setting, `FOR_HERE` or `TO_GO`.
        bottles: The `Count` of bottles held, or None when it could not be read.

    Returns:
        `wanted`, except that a full shelf cannot take another bottle and gets `FOR_HERE`.
    """
    return FOR_HERE if bottles is not None and bottles.left >= bottles.cap else wanted


def run(task) -> str:
    """Claim today's drink.

    Args:
        task: The running task.

    Returns:
        What was claimed, or `CLAIMED` when today's order is already in.

    Raises:
        JobFailed: If a screen never shows or the order does not go through.
    """
    open_ark_city(task)
    if not mark_shows(task, CAFE_MARK):
        return CLAIMED
    tap(task, CAFE)
    wait_text(task, ("Order",), ORDER_CAPTION)
    if not mark_shows(task, ORDER_MARK):
        return CLAIMED
    choice = choice_for(task.config[CAFE_ORDER], count_of(lines_in(task, BOTTLES)))
    tap(task, ORDER)
    wait_text(task, (FOR_HERE,))
    gives = f"{lines_in(task, AMOUNT)} Aether".strip() if choice == FOR_HERE else "1 bottle"
    tap(task, CHOICES[choice])
    if not any(pressable(task, MENU_ORDER_FILL) for _ in looks(task, 5)):
        raise JobFailed(f"the cafe would not take a {choice} order")
    tap(task, MENU_ORDER)
    for _ in looks(task, CLIP_LIMIT):
        if text_in_region(task, TAP_TO_CLOSE, EVERYWHERE):
            close_items(task)
            break
        skip = find_icon(frame_of(task), SKIP_IMAGE, SKIP_MATCH)
        if skip is not None:
            tap(task, skip)
    else:
        raise JobFailed("the cafe order never finished")
    wait_text(task, ("Order",), ORDER_CAPTION)
    if marked(frame_of(task), ORDER_MARK):
        raise JobFailed("the cafe order did not go through")
    return gives
