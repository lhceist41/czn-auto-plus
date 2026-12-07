"""Choose the card an Epiphany goes on in Sortie and Chaos, and the variant it takes in either mode.

Upstream sparks only the cards on the user's Epiphany list and presses Skip when none is offered, which the empty default does at every
Epiphany. Its variant pick knows nothing of Divine Epiphanies or the build preset's pins, and with no listed variant offered it picks at random.
It also reads the variants while they deal in, so it picks from a partial offer or, finding none yet, leaves the screen to Skip.
"""

import re
import time
from dataclasses import dataclass

from ok import Logger

from src.en import cards, piles
from src.en.game_text import DESCRIPTIONS, DIVINE_EPIPHANIES
from src.en.handlers import StandIn, loaded, register, standing_in, wrap
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The prompts that spark an Epiphany, as upstream's `select_card` names them.
ACTIONS = ("闪光", "灵光")
# The variant lines that give or save AP: "Gain # AP", "# AP next turn" and "Reduce Cost of this card by #". Most are Divine Epiphany lines
# too, so they also split two Divine variants. Unlike `cards.AP_GAIN` these are unanchored, since the reader runs words together.
AP_LINES = (re.compile(r"Gain\s*(\d+)\s*AP", re.I), re.compile(r"(\d+)\s*AP\s*(?:on\s*the\s*)?next\s*turn", re.I),
            re.compile(r"Reduce\s*Cost\s*of\s*this\s*card\s*by\s*(\d+)", re.I))
# Where a Divine Epiphany screen names its god, as "Epiphany: Diallos". An ordinary Epiphany screen has no caption there.
GOD_REGION = (0.3, 0.82, 0.7, 0.95)
# How long after a variant tap the screen is left to answer. The result or the Faint Memory notice took 0.9-2.5s to draw, and a
# second tap in that gap lands above the notice and dismisses it.
TAP_SETTLE_SECONDS = 3.0
# The task attribute holding when the last variant tap went out.
TAPPED_AT = "_epiphany_variant_tapped_at"
# The longest one screen's variants are waited on to finish dealing in, after which they go as read. Read as none, that leaves the screen
# to upstream's Skip, which keeps the card's old Epiphany.
MAX_DEAL_SECONDS = 8.0
# A gap between two reads longer than this makes the second a new screen. A pass can take 3-7s on a slower PC, and a window shorter than
# that makes every read a new screen, which never settles and never reaches `MAX_DEAL_SECONDS`. A variant tap, a re-roll and an empty
# screen left to Skip each start the next screen afresh, so the window only has to tell a slow pass from a screen left some other way.
NEW_SCREEN_SECONDS = 20.0
# How long reads may keep an Epiphany screen waiting before the log says so, once per screen. Reads further apart than this start over.
LONG_WAIT_SECONDS = 30.0
# The task attribute holding the `Offer` being waited on.
DEALING = "_epiphany_offer_dealing"
# The task attribute holding `(since, latest read, logged)` while reads keep an Epiphany screen waiting.
WAITING = "_epiphany_offer_waiting"
# Names each change in the shared record of what a function already carries.
TAG = "own Epiphany choice"
VARIANT_TAG = "Epiphany variant choice"
REROLL_TAG = "Epiphany variant wait after a re-roll"

_patched = False


@dataclass
class Offer:
    """An Epiphany screen whose variants are being waited on to finish dealing in."""

    # How many variants the latest read found, or None before the first read.
    count: int | None
    # `time.monotonic()` at the screen's first read, which `MAX_DEAL_SECONDS` counts from.
    first: float
    # `time.monotonic()` at the latest read, which `NEW_SCREEN_SECONDS` counts from.
    seen: float


def sparked(name):
    """Say whether the last deck read found a card already carrying an Epiphany.

    The prompt's own card text runs its lines together too badly to match, so this goes by the All Piles read. Any copy counts, since
    upstream taps a card by its name and cannot tell the copies apart.

    Args:
        name: A card name as the prompt read it.

    Returns:
        True when a copy in the deck holds a version other than the base. False for a card the deck read missed.
    """
    name = cards.canonical(name)
    return any(text != DESCRIPTIONS.get(name) for text in cards.COPIES.get(name, ()))


def tapped_for(target, name):
    """Say whether upstream's list match taps a card for a listed name.

    Upstream taps the first card on the page whose name, stripped, holds the listed name or is held in it, so "Anchor" can tap "Anchor Shot".

    Args:
        target: A name on the list `select_card` is given.
        name: A card's name as read.

    Returns:
        True when either name, stripped, contains the other.
    """
    target, name = target.strip(), name.strip()
    return target in name or name in target


def ranked(offered):
    """Order the cards on one page that an Epiphany may go on, best first.

    A card already carrying an Epiphany is left out, since a new one replaces it, Divine or not, and so is a card whose name upstream's
    match would also tap such a card for.

    Args:
        offered: The cards `recognize_cards_in_deck` found, which `pins` has already narrowed to the pinned ones when there are any.

    Returns:
        Their names as read, strongest first, in the order offered where nothing tells them apart. Empty when no card is safe, and before
        the task's first deck read.
    """
    # A real deck is never empty, so an empty one is a deck not read yet, which cannot tell which cards carry an Epiphany.
    if not cards.COPIES:
        return []
    carrying = [card["name"] for card in offered if sparked(card["name"])]
    fresh = [card for card in offered if not sparked(card["name"]) and not any(tapped_for(card["name"], name) for name in carrying)]
    return [card["name"] for card in sorted(fresh, key=lambda card: -cards.strength(cards.features(card["name"])))]


def choosing(select_card, utils):
    """Wrap `select_card` so a Sortie or Chaos Epiphany goes on the user's listed card, or else on the strongest card without one.

    Only the modes that read the deck every layer choose, since the ranking leaves out every card that read found with an Epiphany. A page
    with no other card adds no name, so upstream reads on and presses Skip when no page matches.

    Args:
        select_card: The function to wrap, upstream's or another patch's.
        utils: The module holding `recognize_cards_in_deck`.

    Returns:
        The wrapped function.
    """
    def wrapped(task, card_names, count=1, action=""):
        if action not in ACTIONS or type(task).__name__ not in piles.DECK_MODES:
            return select_card(task, card_names, count=count, action=action)
        names = list(card_names or [])
        configured = len(names)
        original = utils.recognize_cards_in_deck

        def listing(*args, **kwargs):
            offered = original(*args, **kwargs)
            names[configured:] = ranked(offered)
            if names[configured:]:
                logger.info(f"Epiphany goes on the first of {names[configured:]} unless a listed card is offered")
            else:
                logger.info("no card read here is known to be free of an Epiphany, so only a listed card takes it")
            return offered

        with standing_in(utils, recognize_cards_in_deck=listing):
            return select_card(task, names, count=count, action=action)

    return wrapped


def ap_gain(card):
    """Read how much AP a variant gives or saves.

    Args:
        card: A card dict from `recognize_cards`.

    Returns:
        The largest number on one of its `AP_LINES`, or 0 when it has none.
    """
    text = card.get("description") or ""
    return max((int(number) for line in AP_LINES for number in line.findall(text)), default=0)


def dealt(task, count):
    """Say whether an Epiphany screen's variants have finished dealing in, so one can be chosen.

    They draw in after the screen does. A Latent Epiphany's first read has held 2 of its 3, and a Divine or re-rolled one's none at all.

    Args:
        task: The running task, which carries the `Offer` being waited on.
        count: How many variants this frame's read found.

    Returns:
        True once two reads in a row find the same number of variants, or once the screen has waited `MAX_DEAL_SECONDS` since its first
        read, however slow the passes.
    """
    now = time.monotonic()
    offer = getattr(task, DEALING, None)
    if offer is None or now - offer.seen > NEW_SCREEN_SECONDS:
        offer = Offer(None, now, now)
        setattr(task, DEALING, offer)
    settled = count > 0 and count == offer.count
    changed = count != offer.count
    offer.count, offer.seen = count, now
    if settled:
        setattr(task, WAITING, None)
        return True
    if now - offer.first >= MAX_DEAL_SECONDS:
        logger.info(f"Epiphany screen still reads {count} variant(s) after {MAX_DEAL_SECONDS:g}s, so it goes as read")
        setattr(task, WAITING, None)
        if not count:
            # Upstream presses Skip on an empty read, so a screen soon after is another one, which waits for its own variants.
            setattr(task, DEALING, None)
        return True
    if changed:
        logger.debug(f"Epiphany screen reads {count} variant(s), so the next read has to agree before one is chosen")
    kept_waiting(task, now)
    return False


def kept_waiting(task, now):
    """Note a read that kept an Epiphany screen waiting, and say so once the wait runs long.

    `dealt` lets no screen wait past `MAX_DEAL_SECONDS`, so a long wait means reads came too far apart to count as one screen.

    Args:
        task: The running task, which carries the wait.
        now: `time.monotonic()` at this read.
    """
    since, latest, logged = getattr(task, WAITING, None) or (now, now, False)
    if now - latest > LONG_WAIT_SECONDS:
        since, logged = now, False
    if not logged and now - since >= LONG_WAIT_SECONDS:
        logger.info(f"Epiphany screen has kept its variant choice waiting {now - since:.0f}s, with reads {now - latest:.1f}s apart")
        logged = True
    setattr(task, WAITING, (since, now, logged))


def god_of(task):
    """Read which god a Divine Epiphany screen belongs to.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        The god's name as `DIVINE_EPIPHANIES` keys it, or None on an ordinary Epiphany screen.
    """
    return next((god for god in DIVINE_EPIPHANIES if text_in_region(task, f"Epiphany: {god}", GOD_REGION)), None)


def divine(card, god):
    """Say whether a variant on offer carries a Divine Epiphany.

    Only the god's own lines count. Ordinary variants share wording with `DIVINE_SHARED`, such as "Morale 1" and "1 Tenacity Damage".

    Args:
        card: A card dict from `recognize_cards`.
        god: The screen's god, from `god_of`, or None on an ordinary Epiphany screen.

    Returns:
        True when its text holds one of that god's lines under the card's own wording.
    """
    if god is None:
        return False
    name, text = cards.canonical(card["name"]), card.get("description") or ""
    return any(line in DIVINE_EPIPHANIES[god] for line in piles.divine_lines(text, piles.closest_version(name, text)))


class FirstBest(StandIn):
    """Stands in for `random` so upstream's random variant pick takes the one giving the most AP, the first offered on a tie."""

    def choice(self, offered):
        """Take the variant with the most AP from the cards upstream would pick among.

        Args:
            offered: The sequence upstream passes to `random.choice`.

        Returns:
            The first card with the most AP, or the real random choice for anything that is not a list of cards.
        """
        if not offered or not all(isinstance(card, dict) for card in offered):
            return self.original.choice(offered)
        best = max(offered, key=ap_gain)
        # One card is a pick `choosing_variant` already made and logged.
        if len(offered) > 1:
            logger.info(f"no listed Epiphany variant offered, so the one giving {ap_gain(best)} AP goes: {best.get('description')}")
        return best


def choosing_variant(handler, utils):
    """Wrap `handle_view_original` so a Divine Epiphany is taken first, then a pinned variant, then the user's list, then the most AP.

    A Divine or pinned winner is the only card upstream is shown, which puts it ahead of the user's list. Otherwise every card is, and
    upstream's own list match stands, with `FirstBest` in place of its random fallback. The frame is claimed without a tap until `dealt`
    says the variants are all in, and while a tap within `TAP_SETTLE_SECONDS` of the last is held back.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding `recognize_cards` and `random`.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        original, tap = utils.recognize_cards, utils._move_and_click
        god = god_of(task)
        dealing = False

        def ranked_offer(*args, **kwargs):
            nonlocal dealing
            offered = original(*args, **kwargs) or []
            if not dealt(task, len(offered)):
                # Upstream gives up on an empty offer, and the claim below keeps Skip from pressing in the meantime.
                dealing = True
                return []
            for reason, outranks in ((f"{god}'s Divine Epiphany", lambda card: divine(card, god)), ("pinned", lambda card: card.get("pinned"))):
                ahead = [card for card in offered if outranks(card)]
                if ahead:
                    card = max(ahead, key=ap_gain)
                    logger.info(f"Epiphany variant is {reason}, so it goes: {card.get('description')}")
                    return [card]
            return offered

        # Named after the handler, since upstream logs its caller's name with every tap.
        def handle_view_original(task_, x, y):
            if time.monotonic() - (getattr(task_, TAPPED_AT, None) or float("-inf")) < TAP_SETTLE_SECONDS:
                logger.debug("Epiphany variant was tapped moments ago, so the screen is left to answer")
                return
            setattr(task_, TAPPED_AT, time.monotonic())
            # The next screen waits for its own variants, whatever this one read.
            setattr(task_, DEALING, None)
            tap(task_, x, y)

        with standing_in(utils, recognize_cards=ranked_offer, random=FirstBest(utils.random), _move_and_click=handle_view_original):
            return handler(task) or dealing

    return wrapped


def rerolling(handler):
    """Wrap a handler that can tap the re-roll button so the variants a re-roll deals in are waited on afresh.

    Within `NEW_SCREEN_SECONDS` the first read after a re-roll would otherwise agree with the count read before it, and a tap would land
    on the old variants as they leave.

    Args:
        handler: The handler to wrap, upstream's or another patch's.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        tapped = handler(task)
        if tapped:
            setattr(task, DEALING, None)
        return tapped

    return wrapped


def install(utils):
    """Choose a card for every Sortie and Chaos Epiphany, and the variant for every Epiphany.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
    """
    if utils is not None:
        wrap(utils, "select_card", lambda select_card: choosing(select_card, utils), TAG)
        wrap(utils, "handle_view_original", lambda handler: choosing_variant(handler, utils), VARIANT_TAG)
        wrap(utils, "handle_reflash", rerolling, REROLL_TAG)
        # The re-roll caption holds the Epiphany caption, so `handle_flash`, which runs first, is the one that taps it.
        wrap(utils, "handle_flash", rerolling, REROLL_TAG)


def apply():
    """Spend a Sortie or Chaos Epiphany on a card without one rather than skip it, and take the best variant on offer."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils")))
    _patched = True
