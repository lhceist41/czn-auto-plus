"""Dahlia: lay Rendez-vous before the attacks it raises, hold Promise LUV a turn to stack Bind, and count what each card feeds Blooming Energy.

The generic picker prices each card by its own text alone. That says nothing of the Justice attacks Bloom Booster's Rendez-vous raises, of
the Bind stack the next 3 Anticipation adds to a Promise LUV still in hand, or of the stack a card adds, under the deck's version of
Blooming Charge, to the Blooming Energy hit that fires at the end of the turn.
"""

import re
from functools import lru_cache

from src.en.game_battle import CARD_CATEGORY, CARD_COST, CARD_PULVERIZE, COMBATANT_ATTRIBUTE, X_COST
from src.en.game_text import DESCRIPTIONS, EPIPHANY_PULVERIZE
from src.en.kits.kit import ATTACK_CATEGORY, DEALT_TO_YOU, PHASE_PRIME, Kit, attribute, base_name, carries, count, owned, text

NAME = "Dahlia"
# Her plain 100% Damage basic, whose rating carries the weakness and Invulnerable a turn gives her damage.
SHOT = "Blooming Shot"
CHARGE = "Blooming Charge"
LUV = "Promise LUV"
# Promise LUV is made at 3 Anticipation, so the data gives it no owner and `owned` cannot find it through a "Create" line.
OWN = owned(NAME) | {LUV}
JUSTICE = COMBATANT_ATTRIBUTE[NAME]
# The Blooming Energy card a Blooming Charge version makes, as in "create X Blooming Energy: Surge in Draw Pile".
MAKES = re.compile(r"create X (Blooming Energy(?:: [\w ]+?)?) in Draw Pile")
# What each Bind stack adds to that card's hit, as in "+60% base Damage Amount for each".
PER_STACK = re.compile(r"\+(\d+)% base Damage Amount for each")
# The Justice version makes 2 Surge a card, per the December 2 patch notes. The data writes the count as X.
JUSTICE_SURGES = 2
# The Pursuit version makes 2 Pursuit for a Pulverize card, per the same notes, where the data again writes X.
PULVERIZE_PURSUITS = 2
# The Rendez-vous a card lays, as in "2 Rendez-vous" or "1 Rendez-vous for each target Hit". Only the first counts: the data drops the
# "Purity:" that marks a second line as conditional.
RENDEZVOUS = re.compile(r"^(\d+) Rendez-vous( for each target Hit)?", re.M)
# What each Rendez-vous stack adds to the Damage Amount of the next ally Justice attack, per the patch notes.
RENDEZVOUS_RAISE = 0.6


def justice(card):
    """Say whether a card is Justice, as Dahlia's own are and those of every other Justice combatant.

    Args:
        card: A card's base name, from the hand.

    Returns:
        True for a Justice card. A neutral card has no owner, so it never is.
    """
    return card in OWN or attribute(card) == JUSTICE


def stacks(card, charge, board):
    """Count the Blooming Energy stacks playing a card adds, under one version of Blooming Charge.

    Args:
        card: A card's base name, from the hand.
        charge: The text of the Blooming Charge the deck holds, which says what its trigger counts.
        board: The `cards.Board`, whose `deck` says whether the card's version has Pulverize.

    Returns:
        The stacks the card adds. 0 for the versions that count Bind stacks or Action Points, which every card shares alike.
    """
    if charge.startswith("After a card of this unit"):
        return int(card in OWN)
    if charge.startswith("When an Attack Card"):
        if CARD_CATEGORY.get(card) != ATTACK_CATEGORY:
            return 0
        return PULVERIZE_PURSUITS if carries(card, board, CARD_PULVERIZE, EPIPHANY_PULVERIZE) else 1
    if "Justice Card" in charge:
        return JUSTICE_SURGES if justice(card) else 0
    return 0


# Every card in hand asks about the same Blooming Charge.
@lru_cache(maxsize=8)
def stack_percent(charge):
    """Read what each Bind stack adds to the hit of the Blooming Energy card one version of Blooming Charge makes.

    Args:
        charge: The text of the Blooming Charge the deck holds, or an empty string before one is played.

    Returns:
        The percent each stack adds, 0 when the card it makes has no per-stack figure.
    """
    made = MAKES.search(charge)
    per_stack = PER_STACK.search(DESCRIPTIONS.get(made[1], "")) if made else None
    return int(per_stack[1]) if per_stack else 0


def rendezvous(name, board, rate):
    """Price the Rendez-vous a card lays by the Justice attacks left in hand that it would raise.

    Args:
        name: The card being valued, as the hand holds it.
        board: The `cards.Board` it would be played into.
        rate: Gives the generic value of any card by name.

    Returns:
        What the best of those attacks are worth together, one per stack and only as many as the points left after the card can pay for.
    """
    laid = RENDEZVOUS.search(text(name, board))
    if not laid:
        return 0
    left = int(laid[1]) * (board.enemies if laid[2] else 1)
    spare = board.action_points - CARD_COST.get(base_name(name), 0)
    raised = 0
    others = ((card, base_name(card)) for card in board.hand if card != name)
    attacks = sorted(((rate(card), base) for card, base in others if CARD_CATEGORY.get(base) == ATTACK_CATEGORY and justice(base)), reverse=True)
    for worth, base in attacks:
        cost = CARD_COST.get(base, X_COST)
        if left and 0 <= cost <= spare:
            raised += worth
            left -= 1
            spare -= cost
    return raised


class Dahlia(Kit):
    """Plays Bloom Booster ahead of the attacks it raises, keeps a lone Promise LUV for a turn, and adds what each card feeds Blooming Energy."""

    name = NAME
    cards = OWN
    # Rendez-vous raises the damage of the next Justice attacks, so it has to land before them.
    places = {"Bloom Booster": PHASE_PRIME}

    def held(self, name, board):
        """Keep a lone Promise LUV through the turn, so the next 3 Anticipation adds a Bind stack to it rather than making another.

        Its Retain keeps it in hand for free. It is let go once it has waited a turn, once a second copy shows the first is full, and
        whenever the rest of the hand cannot spend the points without it.

        Args:
            name: The card in question.
            board: The `cards.Board` it would be played into.

        Returns:
            True to keep it.
        """
        if base_name(name) != LUV or count(board.hand, {LUV}) > 1 or count(board.kept, {LUV}):
            return False
        rest = [CARD_COST.get(card, 0) for card in map(base_name, board.hand) if card != LUV and CARD_CATEGORY.get(card) not in DEALT_TO_YOU]
        return sum(board.action_points if cost == X_COST else cost for cost in rest) >= board.action_points

    def worth(self, name, board, base, rate):
        """Add the Rendez-vous a card lays and the Blooming Energy stacks it feeds, the latter priced off Blooming Shot's 100%.

        Args:
            name: The card being valued.
            board: The `cards.Board` it would be played into.
            base: What the generic picker made of it.
            rate: Gives the generic value of any card by name, here Blooming Shot's and the attacks Rendez-vous raises.

        Returns:
            The value to plan with.
        """
        charge = text(CHARGE, board) if count(board.battle, {CHARGE}) else ""
        percent = stack_percent(charge)
        added = stacks(base_name(name), charge, board) * percent if percent else 0
        fed = added * rate(SHOT) / 100 if added else 0
        return base + fed + rendezvous(name, board, rate) * RENDEZVOUS_RAISE


KIT = Dahlia()
