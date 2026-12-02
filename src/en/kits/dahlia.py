"""Dahlia: lay Rendez-vous before the attacks, and count the Blooming Energy stacks a card feeds once Blooming Charge is up.

The generic picker plays Bloom Booster among the attacks its Rendez-vous should buff. It also prices each card by its own text alone, which
says nothing of the stack it adds, under the deck's version of Blooming Charge, to the Blooming Energy hit that fires at the end of the turn.
"""

import re
from functools import lru_cache

from src.en.game_battle import CARD_CATEGORY, CARD_OWNER, COMBATANT_ATTRIBUTE
from src.en.game_text import DESCRIPTIONS
from src.en.kits.kit import ATTACK_CATEGORY, PHASE_PRIME, Kit, base_name, count, owned, text

NAME = "Dahlia"
# Her plain 100% Damage basic, whose rating carries the weakness and Invulnerable a turn gives her damage.
SHOT = "Blooming Shot"
CHARGE = "Blooming Charge"
# Promise LUV is made at 3 Anticipation, so the data gives it no owner and `owned` cannot find it through a "Create" line.
OWN = owned(NAME) | {"Promise LUV"}
JUSTICE = COMBATANT_ATTRIBUTE[NAME]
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
    """Plays Bloom Booster ahead of the attacks, and adds what each card feeds Blooming Energy to its value."""

    name = NAME
    cards = OWN
    # Rendez-vous raises the damage of the next Justice attacks, so it has to land before them.
    places = {"Bloom Booster": PHASE_PRIME}

    def worth(self, name, board, base, rate):
        """Add the Blooming Energy stacks a card feeds once Blooming Charge is up, priced off Blooming Shot's 100%.

        Args:
            name: The card being valued.
            board: The `cards.Board` it would be played into.
            base: What the generic picker made of it.
            rate: Gives the generic value of any card by name, here Blooming Shot's.

        Returns:
            The value to plan with.
        """
        charge = text(CHARGE, board) if count(board.battle, {CHARGE}) else ""
        added = stacks(base_name(name), charge) * stack_percent(charge)
        return base + added * rate(SHOT) / 100 if added else base


KIT = Dahlia()
