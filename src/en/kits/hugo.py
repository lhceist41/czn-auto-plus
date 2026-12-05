"""Hugo: build Commence the Hunt stacks with skills, then spend them with attacks.

Dingo Howling and Fan of Daggers give stacks, Hunting Instincts gives one for each Skill another combatant plays, and stacks carry over
between turns. The generic picker plays Dingo Howling after the attacks that spend it, Quick Fix first for a draw that needs a stack, and
Fan of Daggers as a single 60% hit.
"""

from src.en.game_text import DESCRIPTIONS
from src.en.kits.kit import PHASE_ATTACK, PHASE_OTHER, PHASE_PRIME, SKILL_CATEGORY, Kit, base_name, borrowed, count, owned, text

FAN = "Fan of Daggers"
# His cards that give Commence the Hunt stacks.
STACKERS = frozenset({"Dingo Howling", FAN})
# Draws only in a Commence the Hunt state, so without a recent stack-giver it waits for one.
QUICK_FIX = "Quick Fix"
# Hits Fan of Daggers lands, which its base text leaves out though its effect still counts 3. Its Epiphanies write their own count.
FAN_HITS = 3


class Hugo(Kit):
    """Puts the stack-givers and other combatants' skills ahead of the attacks that spend the stacks."""

    name = "Hugo"
    cards = owned("Hugo")
    # Dingo Howling with the primers, Fan of Daggers first of the attacks, and Knife Toss, his filler, last of them.
    places = {"Dingo Howling": PHASE_PRIME, FAN: PHASE_ATTACK - 0.5, "Knife Toss": PHASE_ATTACK + 0.5}

    def phase(self, name, board, base):
        """Hold Quick Fix behind a stack-giver, and bring other combatants' skills forward of the attacks.

        Args:
            name: The card being placed.
            board: The `cards.Board` it would be played into.
            base: Where the generic order puts it.

        Returns:
            The card's place in the turn.
        """
        card = base_name(name)
        if card == QUICK_FIX:
            # Stacks carry over, so a stack-giver played this turn or last is the best sign there is one to draw on.
            stacked = count((*board.played, *board.last_turn), STACKERS) > 0
            return base if stacked else PHASE_ATTACK - 0.25
        if base == PHASE_OTHER and borrowed(card, SKILL_CATEGORY, self.name):
            # Each feeds Hunting Instincts a stack, just ahead of Fan of Daggers.
            return PHASE_ATTACK - 0.75
        return super().phase(name, board, base)

    def worth(self, name, board, base, rate):
        """Price a base Fan of Daggers for all its hits.

        Args:
            name: The card being valued.
            board: The `cards.Board` it would be played into, whose `deck` says which version of the card is held.
            base: What the generic picker made of it, one hit's damage for the base text.
            rate: Gives the generic value of any card by name.

        Returns:
            The value to plan with.
        """
        if base_name(name) == FAN and text(name, board) == DESCRIPTIONS.get(FAN):
            return base * FAN_HITS
        return base


KIT = Hugo()
