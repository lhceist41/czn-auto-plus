"""Buy on a run shop's purchase page only once the price beside Buy reads.

Upstream's `handle_card_assign` and `handle_equipment` cancel a purchase whose price is above the run's Credits, but a
price that does not read falls through to Buy. So the Purchase Card page and the equipment purchase page are held with
nothing pressed while the price is read again, for a couple of seconds, and cancelled if it still does not read. The shop
keeps no memory of a cancelled item and picks it again, so after a second such cancel in one visit the shop is left.
"""

import re
import time

from ok import Logger

from src.en.handlers import loaded, register, wrap
from src.en.runs import forgetting
from src.en.screen import in_region
from src.en.state import GEAR, say_once

logger = Logger.get_logger(__name__)

# Upstream's own reads of the Purchase Card page: the prompt and the point it is read at, the band the title sits in,
# and the band holding Cancel, Buy and the price.
CARD_PROMPT = "请选择要接受卡牌的主战员"
CARD_PROMPT_POINT = (0.863, 0.133)
CARD_TITLE = "购买卡牌"
CARD_TITLE_REGION = (0.326, 0.057, 0.671, 0.210)
CARD_BUTTONS_REGION = (0.016, 0.878, 0.995, 0.996)
# The same for the equipment purchase page, which upstream knows by its title, its install prompt and both buttons.
GEAR_TITLE = "装备"
GEAR_TITLE_POINT = (0.499, 0.126)
GEAR_PROMPT = "请选择主战员"
GEAR_PROMPT_POINT = (0.921, 0.135)
GEAR_BUTTONS_REGION = (0.013, 0.881, 0.992, 0.994)
CANCEL = "取消"
BUY = "购买"
PRICE = re.compile(r"\d+")
# A price still drawing in, or one misread pass, gets this long to read before the purchase is cancelled: several
# passes at the loop's usual pace, and short enough that a page that never reads is left soon.
UNREAD_SECONDS = 2
# Unread passes this far apart belong to separate visits, so the wait starts afresh. Kept above the longest pause
# between passes seen in the bot's logs (42 s), so a slow PC still reaches the cancel.
UNREAD_GAP_SECONDS = 60
# `(first, latest)` `time.monotonic()` of each page's unread passes.
CARD_UNREAD = "_en_shop_price_card_unread"
GEAR_UNREAD = "_en_shop_price_gear_unread"
# Unread-price cancels in this shop visit. From the second on, `handle_shop` declines the shelf, so `handle_leave` behind it
# leaves: the shop would only pick the same item again, and a misread every pass would cycle the run forever.
CANCELS = "_en_shop_price_cancels"
LEAVE_AFTER = 2
# Set on every route page while the run enters shops, and cleared by `handle_shop` on its first pass of a visit.
SHOP_PENDING = "shop"
# Name each change in the shared record of what a function already carries.
CARD_TAG = "card price read"
GEAR_TAG = "equipment price read"
LEAVE_TAG = "shop left after unread prices"

_patched = False


def buttons_and_price(task, utils, region):
    """Read a purchase page's Cancel, Buy and price the way upstream reads them.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        utils: The module holding upstream's price parser.
        region: The band holding the buttons and the price.

    Returns:
        `(cancel, buy, price)`: the two boxes, each None when it is not there, and the price, None when it did not read or read 0.
    """
    band = [box for box in task.all_texts if box.name.strip() and in_region(box, region, task.width, task.height)]
    cancel = next((box for box in band if CANCEL in box.name), None)
    buy = next((box for box in band if BUY in box.name), None)
    price_box = next((box for box in band if PRICE.fullmatch(box.name.strip())), None)
    # Nothing in the shop is free, so a 0 is a misread rather than a price.
    return cancel, buy, (utils._parse_discounted_price(price_box.name) or None) if price_box else None


def card_purchase(task, utils):
    """Read the Purchase Card page, when this frame shows it.

    Args:
        task: The running task.
        utils: The module holding upstream's reads.

    Returns:
        `(cancel, buy, price)` as `buttons_and_price` gives them, or None on any other screen.
    """
    prompt = utils.find_box_at_point(task, *CARD_PROMPT_POINT)
    if not (prompt and utils._get_game_text(task, CARD_PROMPT) in prompt.name):
        return None
    if not any(CARD_TITLE in box.name and in_region(box, CARD_TITLE_REGION, task.width, task.height) for box in task.all_texts):
        return None
    return buttons_and_price(task, utils, CARD_BUTTONS_REGION)


def gear_purchase(task, utils):
    """Read the equipment purchase page, when this frame shows it.

    Args:
        task: The running task.
        utils: The module holding upstream's reads.

    Returns:
        `(cancel, buy, price)` as `buttons_and_price` gives them, or None on any other screen.
    """
    title = utils.find_box_at_point(task, *GEAR_TITLE_POINT)
    if not (title and title.name == GEAR_TITLE):
        return None
    prompt = utils.find_box_at_point(task, *GEAR_PROMPT_POINT)
    if not (prompt and utils._get_game_text(task, GEAR_PROMPT) in prompt.name):
        return None
    return buttons_and_price(task, utils, GEAR_BUTTONS_REGION)


def unread_for(task, name):
    """Note an unread pass on a purchase page and say how long its price has gone unread.

    Args:
        task: The running task, which carries the wait.
        name: The attribute the page's wait is kept under.

    Returns:
        Seconds since the first unread pass of this visit.
    """
    now = time.monotonic()
    first, latest = getattr(task, name, None) or (None, None)
    if first is None or now - latest >= UNREAD_GAP_SECONDS:
        first = now
    setattr(task, name, (first, now))
    return now - first


def reading_the_price(handler, utils, page, name, label):
    """Wrap a purchase page's handler so it only reaches Buy once the price has read.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding upstream's reads.
        page: Reads the page as `card_purchase` does, or None on any other screen.
        name: The attribute the page's wait is kept under.
        label: The page as the log names it.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        cancel, buy, price = page(task, utils) or (None, None, None)
        # Upstream only presses Buy with both buttons on screen, and handles a page missing either itself.
        if not (cancel and buy) or price is not None:
            setattr(task, name, None)
            return handler(task)
        waited = unread_for(task, name)
        if waited < UNREAD_SECONDS:
            if not waited:
                logger.info(f"{label}: the price did not read, so it is read again for up to {UNREAD_SECONDS} seconds")
            # Claimed with nothing pressed, so neither upstream's Buy nor any later handler acts on this frame.
            return True
        setattr(task, name, None)
        setattr(task, CANCELS, (getattr(task, CANCELS, None) or 0) + 1)
        logger.info(f"{label}: the price still did not read after {waited:.1f} seconds, so the purchase is cancelled")
        task.click_box(cancel)
        task.sleep(1)
        return True

    return wrapped


def leaving_after_unread_prices(handler):
    """Wrap `handle_shop` so it declines the shelf once this visit has cancelled `LEAVE_AFTER` purchases for an unread price.

    Declining hands the frame to `handle_leave`, which presses the shop's Leave, the same way `src/en/shop.py` leaves a shop
    it cannot spend in.

    Args:
        handler: The handler to wrap, upstream's or another patch's.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        status = getattr(task, "node_status", None)
        # A shop not yet entered starts a new visit, so the last visit's cancels no longer count.
        if isinstance(status, dict) and status.get(SHOP_PENDING) is True:
            setattr(task, CANCELS, None)
        cancels = getattr(task, CANCELS, None) or 0
        if cancels < LEAVE_AFTER:
            return handler(task)
        say_once(task, GEAR, f"{cancels} purchases in this shop were cancelled for a price that did not read, so the shop is left")
        return False

    return wrapped


def install(utils):
    """Wrap both purchase pages' handlers, and the shop's, which leaves after repeated unread prices.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
    """
    if utils is None:
        return
    wrap(utils, "handle_card_assign", lambda handler: reading_the_price(handler, utils, card_purchase, CARD_UNREAD, "Purchase Card"),
         CARD_TAG)
    wrap(utils, "handle_equipment", lambda handler: reading_the_price(handler, utils, gear_purchase, GEAR_UNREAD, "Purchase Equipment"),
         GEAR_TAG)
    wrap(utils, "handle_shop", leaving_after_unread_prices, LEAVE_TAG)


def apply():
    """Cancel a run shop purchase whose price does not read instead of buying it."""
    global _patched
    if _patched:
        return
    try:
        from ok.task.task import BaseTask
    except ImportError:
        logger.warning("could not import BaseTask, the purchase pages' wait for a price will carry over between runs")
    else:
        # Every Start waits afresh, so a wait cut short by Stop does not carry on into the next run.
        BaseTask.enable = forgetting((CARD_UNREAD, GEAR_UNREAD, CANCELS), BaseTask.enable)
    register(lambda: install(loaded("utils")))
    _patched = True
