"""Dahlia: price the Promise cards' Extra Attacks, lay Rendez-vous before the attacks, and count Blooming Charge's stacks.

The generic picker reads only "N% Damage", so Promise VOW and Promise LUV, whose hits are Extra Attacks, rate as unread 100s. It plays Bloom
Booster among the attacks its Rendez-vous should buff, and Promise LUV before VOW's boost lands or a Bouquet's new LUV can fuse into it. Once
Blooming Charge is up, each card its trigger counts also stacks the Blooming Energy hit that fires at the end of the turn.
"""

import re
from functools import lru_cache

from src.en.game_battle import CARD_CATEGORY, CARD_OWNER, COMBATANT_ATTRIBUTE
from src.en.game_text import DESCRIPTIONS
from src.en.kits.kit import ATTACK_CATEGORY, PHASE_ATTACK, PHASE_PRIME, Kit, base_name, count, owned, text

NAME = "Dahlia"
SHOT = "Blooming Shot"
CHARGE = "Blooming Charge"
VOW = "Promise VOW"
# Made at 3 Anticipation, so the data gives it no owner and `owned` cannot find it through a "Create" line.
LUV = "Promise LUV"
OWN = owned(NAME) | {LUV}
JUSTICE = COMBATANT_ATTRIBUTE[NAME]
# The hit a Promise card opens with, as in "300% Extra Attack". One Bind stack is assumed, since the stack count is not read.
EXTRA_ATTACK = re.compile(r"^(\d+)% Extra Attack")
# The Blooming Energy card a Blooming Charge version makes, as in "create X Blooming Energy: Surge in Draw Pile".
MAKES = re.compile(r"create X (Blooming Energy(?:: [\w ]+?)?) in Draw Pile")
# What each Bind stack adds to that card's hit, as in "+60% base Damage Amount for each".
PER_STACK = re.compile(r"\+(\d+)% base Damage Amount for each")
# The Justice version makes 2 Surge a card, per the December 2 patch notes. The data writes the count as X.
JUSTICE_SURGES = 2


def stacks(card, charge):
    """Count the Blooming Energy stacks playing a card adds, under one version of Blooming Charge.

    Args:
        card: A card's base name, from the hand.
        charge: The text of the Blooming Charge the deck holds, which says what its trigger counts.

    Returns:
        The stacks the card adds. 0 for the versions that count Bind stacks or Action Points, which every card shares alike.
    """
    if charge.startswith("After a card of this unit"):
        return int(card in OWN)
    if charge.startswith("When an Attack Card"):
        return int(CARD_CATEGORY.get(card) == ATTACK_CATEGORY)
    if "Justice Card" in charge:
        return JUSTICE_SURGES if card in OWN or COMBATANT_ATTRIBUTE.get(CARD_OWNER.get(card, "")) == JUSTICE else 0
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


class Dahlia(Kit):
    """Prices VOW and LUV, plays Bloom Booster first and LUV last among the attacks, and keeps both Promise cards from an Invulnerable enemy."""

    name = NAME
    cards = OWN
    # Rendez-vous buffs the next Justice attacks. VOW raises LUV's damage until LUV is played, and a new LUV fuses into one still in hand.
    places = {"Bloom Booster": PHASE_PRIME, VOW: PHASE_ATTACK - 0.25, LUV: PHASE_ATTACK + 0.5}

    def held(self, name, board):
        """Keep the Promise cards while no damage lands, since both Retain and LUV Exhausts when played.

        Args:
            name: The card in question.
            board: The `cards.Board` it would be played into.

        Returns:
            True for VOW or LUV on a turn an enemy shows Absolute Invincibility.
        """
        return board.invulnerable and base_name(name) in (VOW, LUV)

    def worth(self, name, board, base, rate):
        """Price a Promise card by its Extra Attack, and add the Blooming Energy stacks a card feeds once Blooming Charge is up.

        Both are priced off Blooming Shot's plain 100% Damage, so they take the weakness and Invulnerable the turn gives Dahlia's damage.

        Args:
            name: The card being valued.
            board: The `cards.Board` it would be played into.
            base: What the generic picker made of it.
            rate: Gives the generic value of any card by name, here Blooming Shot's.

        Returns:
            The value to plan with.
        """
        card = base_name(name)
        hit = EXTRA_ATTACK.match(text(name, board)) if card in (VOW, LUV) else None
        charge = text(CHARGE, board) if count(board.battle, {CHARGE}) else ""
        added = stacks(card, charge) * stack_percent(charge)
        if not hit and not added:
            return base
        percent = rate(SHOT) / 100
        return (int(hit[1]) * percent if hit else base) + added * percent


KIT = Dahlia()
