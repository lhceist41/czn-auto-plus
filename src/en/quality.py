"""Grade cards, equipment and combatants from the client's own data.

Names are folded before matching, because neither the reader nor the client spells them predictably.
"""

import re
from collections import Counter
from difflib import SequenceMatcher
from difflib import get_close_matches
from typing import NamedTuple

from ok import Logger

from src.en.game_quality import (
    CARD_CLASSES, CARD_RARITY, COMBATANT_CLASS, COMBATANT_TAG_WEIGHTS, EQUIPMENT_RARITY, EQUIPMENT_SLOT,
    EQUIPMENT_TAGS,
)
from src.en.hand_tags import HAND_TAGS

logger = Logger.get_logger(__name__)

# Grades worth spending on, best first. Rare is deliberately excluded: it is the bulk of what a shop offers,
# and buying it is how you end a run with no Credits and nothing to show.
WORTH_TAKING = ("UNIQUE", "LEGEND")

# The client's internal class ids, and what the game calls them on screen.
CLASS_NAMES = {
    "striker": "Striker",
    "vanguard": "Vanguard",
    "ranger": "Ranger",
    "hunter": "Hunter",
    "psionic": "Psionic",
    "controller": "Controller",
}

# Everything that is not a letter, a digit or one of the geometric shapes. Apostrophes, hyphens, spaces and
# the zero-width space the client hides in one card name all disappear, which is what makes a concatenated
# OCR reading match. The shapes are kept because one real card is named `○ △ □` and nothing else -
# without them it folds away to nothing, and then every punctuation-only box the reader produces folds to
# the same nothing and matches it.
INSIGNIFICANT = re.compile(r"[^0-9a-z一-鿿■-◿]+")

# Characters the reader hands back for one another, grouped by what they look like on screen. The first of each group is the spelling the
# rest fold into. Only what the logs actually show being swapped is here, and a capital I read as a lowercase l is far the commonest of them -
# `Magic-lnfused Sapphire`, `Instinct lgnition`, `Mutation: lron Wall` are all real readings, and a capital J goes the same way, as `loker`
# for Joker. Letters that would turn one real word into another are deliberately absent: reading v as m or r as f would quietly match the
# wrong name, and a wrong match is worse than any number of missed ones.
CONFUSABLE = {letter: group[0] for group in ("il1j", "o0", "s5", "gq9", "b6", "z2") for letter in group}
# Below this many characters a single edit is most of the name, and the screen is full of stray glyphs and
# fragments that would each find something to be one edit from. `Dice`, `Quick` and `+60` are all real
# readings that stop here.
SHORTEST_WORTH_GUESSING = 6
# A long name can lose a letter in this many and still be recognised, as long as the rest stay in order. The client squeezes a
# long name to fit, and live `Harmonization: Criticism of Discord` came back as `HarmonizationcicimofDicord`, five short of 31.
# Across 5,018 readings in the logs, one in six named no card wrongly.
LETTERS_PER_DROP = 6
# A long reading that both misses and swaps letters is matched on how alike it is overall, once nothing stricter answers. Live,
# "distortionhorifyingmemd" scored 0.90 against Distortion: Horrifying Memory and 0.69 against the next card of its family.
SHORTEST_CLOSE = 15
CLOSE_ENOUGH = 0.8
# How far ahead of the runner-up the closest name must be, so a reading between two names is left alone.
CLOSE_MARGIN = 0.1


class Lookup(NamedTuple):
    """Everything needed to recognise a name the reader produced.

    The tables are held behind `look_up` rather than beside it because reaching past the tiers is the easy
    mistake, and a quiet one: a reading repaired on the shop screen would go unrepaired in a battle hand.
    """

    # Every spelling a name answers to - folded, and the fallbacks - each pointing at the client's own.
    spellings: dict
    # Only the exact folded spellings, which is the roster the edit-distance pass walks.
    exact: dict

    def look_up(self, name):
        """Find the client's own spelling of a name the reader produced.

        The spellings are tried cheapest first: three dictionary lookups, each keeping every letter of the
        reading, and only then a walk of the whole roster. Which tier answers cannot change the answer, since
        `index` gives a name a fallback spelling only where it is the sole owner of it.

        Args:
            name: The name as read off the screen.

        Returns:
            The canonical name, or None when nothing in the index answers to it.
        """
        folded = fold(name)
        for spell in SPELLINGS:
            found = self.spellings.get(spell(folded))
            if found is not None:
                return found
        return self.nearest(folded)

    def nearest(self, folded):
        """Find the one real name a reading is a single edit from.

        The pass of last resort, for readings that lost a character rather than merely rearranging them. It
        answers only when a single name is that close: two candidates means the reading cannot say which. The
        floor is on the reading's own length, not the candidate's, which is what keeps short names safe.

        Args:
            folded: The reading, already folded.

        Returns:
            The canonical name, or None when nothing or too much is close.
        """
        if len(folded) < SHORTEST_WORTH_GUESSING:
            return None
        found, how = [name for known, name in self.exact.items() if one_edit_apart(folded, known)], "one edit away"
        if not found:
            found, how = [name for known, name in self.exact.items() if letters_dropped(folded, known)], "with letters dropped"
        if len(found) != 1:
            return None
        logger.info(f"reading 「{folded}」 as {found[0]}, {how}")
        return found[0]

    def closest(self, folded):
        """Find the one real name a long reading is most alike, clear of every other.

        The last resort, after `look_up` and any pass that knows the deck, since a reading cut at the front scores closest to a name
        without its prefix - "n:Spore Harvestel" to Spore Harvester over Bloom: Spore Harvester.

        Args:
            folded: The reading, already folded.

        Returns:
            The canonical name, or None when the reading is short, nothing is close enough, or two names are near alike.
        """
        if len(folded) < SHORTEST_CLOSE:
            return None
        near = get_close_matches(folded, self.exact, n=2, cutoff=CLOSE_ENOUGH - CLOSE_MARGIN)
        scores = [SequenceMatcher(None, folded, known).ratio() for known in near]
        if not scores or scores[0] < CLOSE_ENOUGH or len(scores) > 1 and scores[0] - scores[1] < CLOSE_MARGIN:
            return None
        logger.info(f"reading 「{folded}」 as {self.exact[near[0]]}, the closest")
        return self.exact[near[0]]



def fold(name):
    """Reduce a name to the form used for matching.

    Args:
        name: A card, equipment or combatant name, from either the client's data or the reader.

    Returns:
        The name, lower cased with punctuation and spacing removed.
    """
    return INSIGNIFICANT.sub("", (name or "").casefold())


def unconfused(folded):
    """Rewrite the characters the reader swaps for one another into one spelling each.

    Args:
        folded: A name that has been through `fold`.

    Returns:
        The same name with every lookalike character replaced by the one standing for its group.
    """
    return "".join(CONFUSABLE.get(character, character) for character in folded)


def sorted_letters(folded):
    """Reduce an already-folded name to its letters in order, so word order stops mattering.

    Args:
        folded: A name that has been through `fold`.

    Returns:
        The same characters, sorted.
    """
    return "".join(sorted(folded))


# The spellings a reading is retried under, in falling order of how much of it they take on trust. `str`
# leaves it exactly as read; sorting comes last because it throws away the order, and it is applied to the
# unconfused form so a name that was both misread and scrambled still lands.
SPELLINGS = (str, unconfused, lambda folded: sorted_letters(unconfused(folded)))


def one_edit_apart(left, right):
    """Report whether two strings are exactly one insertion, deletion or substitution apart.

    Args:
        left: One folded name.
        right: The other.

    Returns:
        True at a distance of exactly one. Identical strings are False, since nothing was misread.
    """
    if abs(len(left) - len(right)) > 1:
        return False
    shorter, longer = sorted((left, right), key=len)
    for position, (here, there) in enumerate(zip(shorter, longer)):
        if here != there:
            if len(shorter) == len(longer):
                return shorter[position + 1:] == longer[position + 1:]
            return shorter[position:] == longer[position + 1:]
    return len(longer) - len(shorter) == 1


def letters_dropped(reading, known):
    """Report whether a reading is a long name with a few of its letters lost and the rest in order.

    Args:
        reading: The folded reading.
        known: A folded real name.

    Returns:
        True when every letter of the reading appears in the name in order, with at most one in `LETTERS_PER_DROP` missing.
    """
    return 0 < len(known) - len(reading) <= len(known) // LETTERS_PER_DROP and in_order(reading, known)


def in_order(reading, known):
    """Report whether every letter of a reading appears in a name in the same order, with any number lost between them.

    Args:
        reading: The folded reading.
        known: A folded real name.

    Returns:
        True when the reading is the name with letters dropped.
    """
    letters = iter(known)
    return all(letter in letters for letter in reading)


def index(names):
    """Build a folded lookup for a set of names.

    The reader mangles a name in two ways that keep all its letters - it swaps lookalike characters and it hands
    the words back out of order - so `Magic-Infused Sapphire` arrives as `Magic-lnfusedSapphire` and
    `Assault Gauntlets` as `GauntletsAssault`. Hence several keys per name, the folded name first.

    Args:
        names: An iterable of canonical names.

    Returns:
        A `Lookup`. A name that folds away to nothing is left out, since that key would match every reading made
        only of characters the fold discards.
    """
    exact = {folded: name for folded, name in ((fold(name), name) for name in names) if folded}
    lookup = dict(exact)
    for spell in SPELLINGS[1:]:
        keyed = [(spell(folded), name) for folded, name in exact.items()]
        owners = Counter(key for key, _ in keyed)
        for key, name in keyed:
            # Never over a key already claimed: an exact spelling, and then a nearer guess, both outrank this.
            if owners[key] == 1:
                lookup.setdefault(key, name)
    return Lookup(spellings=lookup, exact=exact)


# The game's own labels, with the hand-read ones filling the gaps it left. The generated half wins wherever
# both speak, since it is the developers' answer and the other is a reading of the effect text.
TAGS = {**HAND_TAGS, **EQUIPMENT_TAGS}

CARD_INDEX = index(CARD_RARITY)
EQUIPMENT_INDEX = index(EQUIPMENT_RARITY)
COMBATANT_INDEX = index(COMBATANT_CLASS)


def word_table(pairs):
    """Turn names into folded word lists for `longest_named`, longest name first, so "Distortion: Pale Eternal Flame" beats "Pale Eternal Flame".

    Args:
        pairs: `(name, value)` pairs, the name as the game spells it.

    Returns:
        `(folded words, value)` pairs, longest name first.
    """
    return sorted(((tuple(fold(word) for word in name.split()), value) for name, value in pairs), key=lambda pair: -len("".join(pair[0])))


def longest_named(table, text):
    """Find the value of the longest name whose every word a folded option text holds, as in "Obtain Equipment [Mutation: Vine Camouflage]".

    Each word is looked for on its own, since OCR splits a bracketed name and reads it out of order: "Flame]Equipment [Distortion: Pale".

    Args:
        table: The names to look for, from `word_table`.
        text: The option text, folded by `events.fold`.

    Returns:
        The matched name's value, or None when the text names none.
    """
    return next((value for words, value in table if all(word in text for word in words)), None)


# Each equipment name's folded words and rarity, for `longest_named`.
EQUIPMENT_WORDS = word_table(EQUIPMENT_RARITY.items())


def team_classes(names):
    """Turn the combatants on screen into the set of classes they cover.

    Args:
        names: Combatant names as read from the Combatants screen.

    Returns:
        The set of class ids, empty when none were recognised.
    """
    classes = set()
    for name in names:
        canonical = COMBATANT_INDEX.look_up(name)
        if canonical:
            classes.add(COMBATANT_CLASS[canonical])
    return classes


def named(classes):
    """Say a set of classes the way the game does.

    Args:
        classes: Internal class ids.

    Returns:
        The in-game names, sorted, so a log line reads in the player's terms.
    """
    return sorted(CLASS_NAMES.get(klass, klass) for klass in classes)


def usable_by(card_name, classes):
    """Report whether anyone on the team could hold a card.

    Args:
        card_name: The canonical card name.
        classes: The team's classes, as `team_classes` returns them.

    Returns:
        True when the card is unrestricted, when its classes overlap the team's, or when the team is unknown.
    """
    restricted_to = CARD_CLASSES.get(card_name)
    if not restricted_to or not classes:
        return True
    return bool(set(restricted_to) & classes)


def grade(name, table, lookup):
    """Look a name up in one of the client's grade tables.

    Args:
        name: The name as read off the screen.
        table: The grade table to read.
        lookup: The folded index for that table.

    Returns:
        A `(canonical_name, grade)` pair, or None when the name is not in the table.
    """
    canonical = lookup.look_up(name)
    if canonical is None:
        return None
    return canonical, table[canonical]


def wants(combatant):
    """Read the kinds of equipment a combatant is said to want.

    Args:
        combatant: The combatant's name, in any spelling.

    Returns:
        A dict of equipment kind to the weight this combatant puts on it, empty when the data has no opinion
        about them at all.
    """
    return COMBATANT_TAG_WEIGHTS.get(COMBATANT_INDEX.look_up(combatant)) or {}


def tallied(equipment, weights):
    """Add up what one combatant's weights say about one piece of equipment.

    Args:
        equipment: The equipment's name as the client spells it, or None when it is not known equipment.
        weights: That combatant's weights, from `wants`.

    Returns:
        The total weight, zero when either side carries nothing.
    """
    return sum(weights.get(tag, 0) for tag in TAGS.get(equipment) or ())


def suits(equipment_name, combatant):
    """Say how much a piece of equipment suits the combatant who would wear it.

    Args:
        equipment_name: The equipment name as read off the screen, in any spelling.
        combatant: The combatant's name, in any spelling.

    Returns:
        The weight that combatant puts on the kinds this piece serves, on the game's own scale. Zero when
        either side carries nothing, which reads as "no opinion" rather than as "unsuitable".
    """
    return tallied(EQUIPMENT_INDEX.look_up(equipment_name), wants(combatant))


def worth_taking(names, classes=(), cards=True, suited_to=None, favoured=None):
    """Pick out the names worth spending on, best first.

    Args:
        names: Candidate names as read off the screen, which may be concatenated or misspelt.
        classes: The team's classes, used to skip cards nobody could hold.
        cards: True to grade against cards, False for equipment.
        suited_to: The combatant who would wear the equipment, used to order pieces of equal rarity. None
            leaves the order exactly as it was.
        favoured: Takes a canonical name and says whether it wins a tie on rarity, such as a team member's own card. None favours nothing.

    Returns:
        The canonical names worth taking, Unique before Legend, each appearing once.
    """
    table, lookup = (CARD_RARITY, CARD_INDEX) if cards else (EQUIPMENT_RARITY, EQUIPMENT_INDEX)
    found = {}
    for name in names:
        graded = grade(name, table, lookup)
        if graded is None:
            continue
        canonical, rarity = graded
        if rarity not in WORTH_TAKING:
            continue
        if cards and not usable_by(canonical, classes):
            logger.info(f"skipping {canonical}, a {rarity} card no one on this team can hold")
            continue
        found[canonical] = rarity
    # Only equipment carries the tags, and only within one rarity, so a preference can never talk the run
    # into a worse piece than it would have bought anyway. The combatant is the same for every name here, so
    # their weights are read once rather than per name, and `found` already holds the client's own spelling.
    weights = {} if cards else wants(suited_to)
    return sorted(found, key=lambda name: (WORTH_TAKING.index(found[name]), not (favoured and favoured(name)), -tallied(name, weights), name))


def slot_of(name):
    """Say which equipment slot a piece fills.

    Args:
        name: The equipment name as read off the screen.

    Returns:
        The slot index, or None when the name is not known equipment.
    """
    return EQUIPMENT_SLOT.get(EQUIPMENT_INDEX.look_up(name))
