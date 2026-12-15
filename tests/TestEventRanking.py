"""Check which event option the bot decides to take.

`src/en/events.py` changes two of upstream's decisions, and both are easy to get subtly wrong. Ranking has to
survive OCR that concatenates an option's boxes in an unpredictable order, and an option that gives nothing has
to be withheld while anything else is on offer - a logged Chaos run shows upstream ending the event five times,
and a later one shows it reading the same lore option over and over.

Every description here was captured from the 2026-09-04 and 2026-09-07 Chaos runs, mangling and all. Nothing
is invented.
"""

import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402
import utils_chaos  # noqa: E402
from StoryMode import StoryMode  # noqa: E402

from src.en.events import (  # noqa: E402
    ATTACK, ATTACK_RANK, BESIDES_CREDITS, CREDIT_RANK, CURSE_RANK, DESIRE_RANK, DIALOGUE, DIALOGUE_RANK, DIALOGUE_SUBJECT, ENCOUNTER, ENCOUNTER_RANK, HEALTH_COST,
    HEALTH_COST_RANK, MIN_LATIN_MARKER_LENGTH, MIN_MARKER_LENGTH, OFF_FACTION_RANK, QUIT, QUIT_RANK,
    REFINED, REWARD_RANK, RankingChoice, SPARK, SPARK_RANK, center_of, double_clicking, drop_unwanted, find_pins, fold,
    handle_unavailable_reward, leave_after_refinement, order, rank, ranking, real_options, take_substitute, tap_a_pin,
)
from src.en.enter import HEALTH_POINT, OPTION_TEMPLATES, on_the_button  # noqa: E402
from src.en.etched_memory import (  # noqa: E402
    ENTER_MEMORY_END, ETCHED_MEMORY, MEMORY_BONUS, MEMORY_CARD, choosing_bonus, entering_memory_end, picking_memory, processing_for_bonus,
)
from src.en import navigation, piles  # noqa: E402
from src.en import game_fates  # noqa: E402
from src.en.fates import CHAOS_TIERS, SORTIE_TIERS, choosing_fate  # noqa: E402
from src.en.farm_start import GAP_KEY, INITIAL_CARD_KEY, handle_farm_escape, marked, reading_english_escape  # noqa: E402
from src.en.handlers import standing_in  # noqa: E402
from src.en.stuck import CLOCK  # noqa: E402
from tests.TestChaosEntry import DETAIL, FORMATION  # noqa: E402
from tests.TestSpendGuard import guarded_enter  # noqa: E402
from tests.fakes import HEIGHT, WIDTH, FakeBox  # noqa: E402

# Memory Processing on the Global client, read off a 2026-10-25 capture: three rerolls of Memory: Loss, each carrying
# one bonus over the fixed Justice line, plus the title and the Confirm button.
PROCESSING = [
    ("加工记忆", 0.501, 0.13),
    ("[Memory /Opener]", 0.254, 0.583), ("When an ally Skill Card is stacked,", 0.254, 0.61), ("increase Damage Amount of this", 0.253, 0.635),
    ("unit by 9% (1 time per turn, 2", 0.252, 0.659), ("times per battle)", 0.253, 0.686), ("Increase DamageAmount of", 0.254, 0.71),
    ("Justice Attribute Attack Cards of", 0.253, 0.736), ("this unit by25%", 0.253, 0.76),
    ("[Memory /Opener", 0.504, 0.564), ("When an ally Skill Card is", 0.504, 0.592), ("stacked, +3% Attack to allies", 0.504, 0.619),
    ("(1 time per turn, 2 times per", 0.504, 0.647), ("battle)", 0.505, 0.676), ("Increase DamageAmount of", 0.505, 0.703),
    ("Justice Attribute Attack Cards", 0.504, 0.732), ("of this unit by 25%", 0.504, 0.761),
    ("[Memory", 0.731, 0.584), ("/Opener]", 0.783, 0.585), ("When an ally Skill Card is stacked,", 0.757, 0.61),
    ("increase Damage Amount of allies", 0.757, 0.635), ("by 5% (1 time per turn, 2 times", 0.756, 0.66), ("per battle)", 0.756, 0.686),
    ("Increase Damage Amount of", 0.757, 0.71), ("Justice Attribute Attack Cards of", 0.756, 0.736), ("this unit by 25%", 0.756, 0.762),
    ("确认", 0.843, 0.929),
]

# The three the mushroom event offers, which is where the lore option was caught looping.
MUSHROOM_LORE = "Examine the mushroomPheromonesCheck information on Types of"
MUSHROOM_REWARD = "[Dexterous] Collect a pieceDice Roll 4Upon success Decrease allCombatants' Stress by 3, Ob ."
MUSHROOM_ATTACK = "Provoke the mushroomEvent Encounter: [PheromoneSpore]"

# Real descriptions, with the tier each must land in.
REAL_OPTIONS = {
    # Spark. The client writes this several ways and OCR loses spaces at line breaks.
    "Bury the bodySpark an Epiphany for arandom Combatant 1 time(s)": SPARK_RANK,
    "[Dexterous] Help with the workDice Roll 14Upon success Spark a DivineEpiphany to 1 random card(s)": SPARK_RANK,
    "Extract the essenceA selected combatant gainsEpiphany 1 time, Forcefullyobtain Curse Card(s) [Paras": SPARK_RANK,
    # A Curse without the spark. "Obtain" would otherwise read it as a reward.
    "Steal the offeringIncrease Credits by120Forcefully obtain CurseCard(s) [Desire]": CURSE_RANK,
    # Rewards.
    "Activate WaypointObtain Equipment [AssaultGauntlets]": REWARD_RANK,
    "Examine the rootRecover Health by 40%,Decrease all Combatants'Stress by 6": REWARD_RANK,
    "Carve the wordsSelect and obtain 1 among 3random Neutral Rare Card.": REWARD_RANK,
    "Taste the mushroomIncrease max Health by 10%": REWARD_RANK,
    # Credits and nothing else, in both the wordings the client uses.
    "Gather salvageIncrease Credits by 140": CREDIT_RANK,
    "Listen to their voicesIncrease Credits by200": CREDIT_RANK,
    "ThreatenDice Roll 14Upon success Add 80 CreditsReward": CREDIT_RANK,
    "Give a false OrderIncrease all Combatants'Stress by 5, Increase Creditsby 40, Repeat event": CREDIT_RANK,
    # Credits alongside something that is worth having, which is what the option is worth.
    "Ask about the corpseObtain Equipment [Psionicby80Combat Suit], Increase Credits": REWARD_RANK,
    # A follow-up event.
    "Enter InsideEvent Encounter: Inside theBrood Lord": ENCOUNTER_RANK,
    "Enter through the gateEvent encounter: Inside theTreasure Trove": ENCOUNTER_RANK,
    # Combat.
    "Destroy the mining machineInitiate Battle": ATTACK_RANK,
    # Quit. The catalog rewrites the title box to Chinese and OCR mangles the other phrasing four ways.
    "离开End the event": QUIT_RANK,
    "I'll let you live.End the event": QUIT_RANK,
    "II et you live.End the event": QUIT_RANK,
    'I"I let you live.End the event': QUIT_RANK,
    # Lore. Taking it spends a click and leaves the same screen up, so it ranks below quitting.
    MUSHROOM_LORE: DIALOGUE_RANK,
    # Peregrine's, read with its bracketed name split around the marker and no "on". It tied with a real reward and was taken.
    "Ask about the gods' intentionsIntentions]Check Information [Their": DIALOGUE_RANK,
    # Lore with the bracketed name read between the verb and "Information", and lore worded with another verb. Both tied with a removal.
    "Talk to LuminusCheck [Lost MemoriesLuminus] Information": DIALOGUE_RANK,
    "Ask who they areSuspicious One's ldentityConfirm information on The": DIALOGUE_RANK,
    # Information as the thing asked for, not lore.
    "Request informationSelect and obtain 1 among 3random Neutral Normal - RareCard.": REWARD_RANK,
    "Extract informationConvert selected Cards intoCard(s) [Tactical Debilitation]": REWARD_RANK,
    # Peregrine's Foretold Fates, which tied with a random pick of three. Faithless's Path hands over Distrust every battle, and
    # Pilgrim's Path was read with its bracket split and out of order.
    "Beseech the melody of doubtObtain Foretold Fate[Faithless's Path]": CURSE_RANK,
    "Beseech the melody of resonancePath]Obtain Foretold Fate [Pilgrim's": CURSE_RANK,
    "Request a performanceSelect and obtain 1 of 3random Fate paths": REWARD_RANK,
    "Beseech the melody of doubtObtain Foretold Fate[Icky Credits]": CREDIT_RANK,
    "Beseech the melody of doubtObtain Foretold Fate[Purple Fate]": REWARD_RANK,
}

# The same option, captured twice with its OCR boxes joined in a different order.
SCRAMBLED_PAIRS = [
    ("Bury the bodySpark an Epiphany for arandom Combatant 1 time(s)",
     "Bury the bodyrandom Combatant 1 time(s)Spark an Epiphany for a"),
    ("Examine the rootRecover Health by 40%,Decrease all Combatants'Stress by 6",
     "Examine the rootRecover Health by 40%,Stress by 6Decrease all Combatants'"),
    ("Enter InsideEvent Encounter: Inside theBrood Lord",
     "Enter InsideBrood LordEvent Encounter: Inside the"),
    (MUSHROOM_LORE, "Examine the mushroomCheck information on Types ofPheromones"),
]


def option(description, y=0.95):
    """Build an option dict the shape `recognize_event_options` produces.

    Args:
        description: The option text.
        y: Its centre height, which upstream's upper-half shortcut keys off.

    Returns:
        The option dict.
    """
    return {"description": description, "x": 0.5, "y": y,
            "description_region": (0.4, 0.8, 0.6, 0.9), "feature_name": "event1", "confidence": 0.99}


def is_subsequence(first, second):
    """Upstream's matcher for the user's own keywords, copied so the test needs no game code.

    Args:
        first: The configured keyword.
        second: The option description.

    Returns:
        True when every character of the keyword appears in order.
    """
    second_iter = iter(second)
    return all(char in second_iter for char in first)


class TestEventRanking(unittest.TestCase):

    def test_real_options_land_in_the_right_tier(self):
        for description, expected in REAL_OPTIONS.items():
            with self.subTest(description=description[:48]):
                self.assertEqual(expected, rank(description))

    def test_box_order_does_not_change_the_answer(self):
        """OCR joins an option's boxes in an unstable order, so ranking must not depend on position."""
        for first, second in SCRAMBLED_PAIRS:
            with self.subTest(option=first[:40]):
                self.assertEqual(rank(first), rank(second))

    def test_a_lost_space_does_not_hide_a_marker(self):
        """The reader drops spaces at line breaks, which a plain substring test would miss."""
        self.assertEqual(SPARK_RANK, rank("Sparka DivineEpiphany"))
        self.assertEqual(SPARK_RANK, rank("Spark an Epiphanyfor a"))

    def test_every_marker_survives_folding(self):
        """A marker that folded away to nothing would be `in` every description and match everything."""
        for marker in SPARK + QUIT + ATTACK + ENCOUNTER + DIALOGUE + DIALOGUE_SUBJECT + HEALTH_COST + BESIDES_CREDITS:
            with self.subTest(marker=marker):
                self.assertGreaterEqual(len(fold(marker)), MIN_MARKER_LENGTH)

    def test_latin_markers_are_whole_phrases(self):
        """Two Chinese characters are a specific word; two Latin letters would match half the screen."""
        for marker in SPARK + QUIT + ATTACK + ENCOUNTER + DIALOGUE + DIALOGUE_SUBJECT + HEALTH_COST + BESIDES_CREDITS:
            if marker.isascii():
                with self.subTest(marker=marker):
                    self.assertGreaterEqual(len(fold(marker)), MIN_LATIN_MARKER_LENGTH)

    def test_a_catalog_rewritten_box_still_ranks(self):
        """A box reading exactly "Epiphany" is rewritten to Chinese before the description is assembled."""
        self.assertEqual(SPARK_RANK, rank("Bury the body闪光for a random Combatant"))

    def test_quit_is_withheld_while_anything_else_is_offered(self):
        """The whole point: upstream took the end-the-event option five times in one logged run."""
        for other in ("Gather salvageIncrease Credits by 140",
                      "Enter InsideEvent Encounter: Inside theBrood Lord",
                      "Bury the bodySpark an Epiphany for arandom Combatant 1 time(s)"):
            with self.subTest(other=other[:40]):
                kept = drop_unwanted([option("离开End the event"), option(other)])
                self.assertEqual([other], [o["description"] for o in kept])

    def test_a_withheld_option_survives_when_it_is_the_only_one(self):
        """Withholding the last option would leave the bot with nothing to click."""
        for description in ("离开End the event", MUSHROOM_LORE):
            with self.subTest(description=description[:40]):
                only = [option(description)]
                self.assertEqual(only, drop_unwanted(only))

    def test_the_refinement_event_is_left_once_and_only_once(self):
        """Anything but Leave sends the run back into Memory Refinement on every pass."""
        # Upstream still has to set the flag under this name, or this never fires.
        self.assertIn(f'"{REFINED}"', (REPO_ROOT / "ok_tasks" / "utils_chaos.py").read_text(encoding="utf-8"))
        task = SimpleNamespace(node_status={REFINED: True})
        options = [option("Craft MemoryHeed the Planned Revelation"), option("离开End the event")]
        self.assertEqual(["离开End the event"], [o["description"] for o in leave_after_refinement(task, options)])
        self.assertIsNone(leave_after_refinement(task, options))

    def test_every_quit_phrasing_is_withheld(self):
        quits = [option(text) for text, tier in REAL_OPTIONS.items() if tier == QUIT_RANK]
        kept = drop_unwanted(quits + [option("Gather salvageIncrease Credits by 140")])
        self.assertEqual(1, len(kept))

    def test_the_lore_option_is_withheld_from_the_mushroom_event(self):
        """The logged loop: the lore option tied with the reward and won the coin flip, again and again."""
        offered = [option(MUSHROOM_LORE), option(MUSHROOM_REWARD), option(MUSHROOM_ATTACK)]
        kept = drop_unwanted(offered)
        self.assertEqual([MUSHROOM_REWARD, MUSHROOM_ATTACK], [o["description"] for o in kept])

    def test_a_lore_option_loses_even_to_quitting(self):
        """Ending the event moves the run on. Reading lore puts the same screen back up."""
        kept = drop_unwanted([option(MUSHROOM_LORE), option("离开End the event")])
        self.assertEqual(["离开End the event"], [o["description"] for o in kept])

    def test_a_max_health_cut_gives_way_to_everything_but_lore(self):
        """Not yet captured from a run - the wording mirrors the captured "Increase max Health by 15%"."""
        cut = "Drink the tonicSpark an Epiphany for arandom Combatant 1 time(s), Decrease maxHealth by 10%"
        self.assertEqual(HEALTH_COST_RANK, rank(cut))
        self.assertLess(QUIT_RANK, HEALTH_COST_RANK)
        kept = drop_unwanted([option(cut), option("离开End the event")])
        self.assertEqual(["离开End the event"], [o["description"] for o in kept])
        kept = drop_unwanted([option(cut), option(MUSHROOM_LORE)])
        self.assertEqual([cut], [o["description"] for o in kept])

    def test_ordering_puts_the_best_option_first(self):
        """Upstream's upper-half shortcut takes the first option it can, so first must mean best."""
        options = [option("Destroy the mining machineInitiate Battle"),
                   option("Gather salvageIncrease Credits by 140"),
                   option("Bury the bodySpark an Epiphany for arandom Combatant 1 time(s)")]
        ordered = order(options, [], is_subsequence)
        self.assertEqual(SPARK_RANK, rank(ordered[0]["description"]))
        self.assertEqual(ATTACK_RANK, rank(ordered[-1]["description"]))

    def test_a_follow_up_event_beats_equipment(self):
        """The event an encounter opens tends to pay more than the single item beside it."""
        options = [option("Watch the endEvent Encounter:[Interpretation of the Ending]"),
                   option("Offer comfort togetherDecrease all Combatants'Stress by 3, Increase Creditsby 80"),
                   option("End the sufferingObtain randomRare-Legendary equipment")]
        ordered = order(list(reversed(options)), [], is_subsequence)
        self.assertEqual("Watch the endEvent Encounter:[Interpretation of the Ending]", ordered[0]["description"])

    def test_a_configured_priority_beats_the_ranking(self):
        """The user's own list is upstream's contract and must still win, ahead of any tier."""
        options = [option("Bury the bodySpark an Epiphany for arandom Combatant 1 time(s)"),
                   option("Gather salvageIncrease Credits by 140")]
        ordered = order(options, ["Credits"], is_subsequence)
        self.assertIn("Credits by 140", ordered[0]["description"])

    def test_configured_priorities_keep_their_configured_order(self):
        options = [option("Activate WaypointObtain Equipment [AssaultGauntlets]"),
                   option("Gather salvageIncrease Credits by 140")]
        ordered = order(options, ["Credits", "Equipment"], is_subsequence)
        self.assertIn("Credits by 140", ordered[0]["description"])

    def test_ordering_puts_a_lore_option_last(self):
        """Upstream's shortcut takes the first option it can, so lore must never be first."""
        options = [option(MUSHROOM_LORE), option(MUSHROOM_REWARD), option("离开End the event")]
        ordered = order(options, [], is_subsequence)
        self.assertEqual(MUSHROOM_LORE, ordered[-1]["description"])

    def test_equal_options_keep_their_original_order(self):
        """A stable sort keeps the ordering upstream gave us, which is left to right on screen."""
        options = [option("Activate WaypointObtain Equipment [AssaultGauntlets]"),
                   option("Taste the mushroomIncrease max Health by 10%")]
        self.assertEqual([o["description"] for o in options],
                         [o["description"] for o in order(options, [], is_subsequence)])


class TestCreditOptions(unittest.TestCase):
    """Where credits sit against everything else an event offers.

    A run tied "Increase Credits by 200" with "Select and Remove 2 Cards" and took the credits. Credits only
    matter once a shop turns up to spend them at, while a card removed is worth the rest of the run.
    """

    # The three an event offered, and took the wrong one of.
    CREDITS = "Listen to their voicesIncrease Credits by200"
    REMOVE = "Destroy and silence themSelect and Remove2 Cards"
    DESIRE = "Salvage what's usefulObtain 1 random Desire:Survival card"

    def test_the_run_that_prompted_this_no_longer_takes_the_credits(self):
        # The other two are both real gains and still tie, which is fine - either beats the money.
        offered = (self.CREDITS, self.REMOVE, self.DESIRE)
        best = min(rank(option) for option in offered)
        self.assertEqual([self.REMOVE, self.DESIRE], [o for o in offered if rank(o) == best])

    def test_credits_lose_to_every_kind_of_reward(self):
        for better in (self.REMOVE, "Activate WaypointObtain Equipment [AssaultGauntlets]",
                       "Examine the rootRecover Health by 40%"):
            with self.subTest(better=better[:40]):
                self.assertLess(rank(better), rank(self.CREDITS))

    def test_credits_still_beat_a_battle_and_quitting(self):
        # They are a gain with nothing owed for it, so they are only last among things worth taking.
        for worse in ("Destroy the mining machineInitiate Battle", "离开End the event"):
            with self.subTest(worse=worse[:40]):
                self.assertLess(rank(self.CREDITS), rank(worse))

    def test_a_credit_option_is_never_withheld(self):
        kept = drop_unwanted([{"description": self.CREDITS}, {"description": "离开End the event"}])
        self.assertEqual([{"description": self.CREDITS}], kept)

    def test_a_screen_offering_only_credits_still_takes_them(self):
        options = [{"description": self.CREDITS}]
        self.assertEqual(options, drop_unwanted(options))

    def test_the_random_stand_in_takes_the_removal_over_the_credits(self):
        options = [{"description": self.CREDITS}, {"description": self.REMOVE}]
        self.assertEqual(self.REMOVE, RankingChoice(random).choice(options)["description"])

    def test_a_tie_goes_to_the_rarer_equipment(self):
        # Both rank as rewards. Live, the pick between them was random. The picker here always takes the first it is handed.
        first = SimpleNamespace(choice=lambda sequence: sequence[0])
        for plain, legend in (
            ("Request suppliesObtain Equipment [Mutation:Vine Camouflage]",
             "the secret identification code PriDecrease Credits by 50, ObtainEternal Flame]Equipment [Distortion: Pale"),
            # A rarity spelled out rather than an item named. Live, the heal was taken.
            ("Finish the agonyDecrease all Combatants'by30%Stress by 12, Recover Health", "Watch the evil spiritObtain random Legendary装备"),
        ):
            with self.subTest(legend):
                options = [{"description": plain}, {"description": legend}]
                self.assertEqual(legend, RankingChoice(first).choice(options)["description"])

    def test_spending_is_not_gaining(self):
        # Ranked before the credit check, so an option that pays credits for a spark is worth the spark.
        self.assertEqual(SPARK_RANK, rank("HaggleSpend 100 CreditsSpark an Epiphany to 1 card"))

    def test_a_curse_free_epiphany_beats_a_cursed_epiphany_in_choice_and_order(self):
        clean = "Destroy the altarSpark an Epiphany for a random Combatant 1 time(s)"
        cursed = "Extract the essenceA selected combatant gainsEpiphany 1 time, Forcefullyobtain Curse Card(s) [Paras"
        cursed_legend = "Extract the essenceA selected combatant gainsEpiphany 1 time, Obtain random Legendary装备, Forcefully obtain Curse Card(s)"
        last = SimpleNamespace(choice=lambda sequence: sequence[-1])
        # Choice picks the curse-free option in both screen orders even when random.choice takes the last candidate
        # and even when the cursed option also mentions rarer equipment.
        for pair in ((clean, cursed), (cursed, clean), (clean, cursed_legend), (cursed_legend, clean)):
            with self.subTest(choice_order=pair[0][:15], legend="Legendary" in pair[0] or "Legendary" in pair[1]):
                options = [option(text) for text in pair]
                self.assertEqual(clean, RankingChoice(last).choice(options)["description"])
        # Order puts the curse-free Epiphany ahead of a cursed one even when the cursed one is first on screen.
        ordered = order([option(cursed), option(clean)], [], is_subsequence)
        self.assertEqual([clean, cursed], [o["description"] for o in ordered])

    def test_curse_free_epiphany_tie_break_controls(self):
        cursed_a = "Extract the essenceA selected combatant gainsEpiphany 1 time, Forcefullyobtain Curse Card(s) [Paras"
        cursed_b = "Drink the ichorSpark an Epiphany to 1 card, Forcefully obtain Curse Card(s) [Mutate]"
        clean = "Destroy the altarSpark an Epiphany for a random Combatant 1 time(s)"
        # Both cursed: keeps both candidates in choice and preserves screen order in order.
        first = SimpleNamespace(choice=lambda sequence: sequence[0])
        last = SimpleNamespace(choice=lambda sequence: sequence[-1])
        both = [option(cursed_a), option(cursed_b)]
        self.assertEqual(cursed_a, RankingChoice(first).choice(both)["description"])
        self.assertEqual(cursed_b, RankingChoice(last).choice(both)["description"])
        self.assertEqual([cursed_a, cursed_b], [o["description"] for o in order(both, [], is_subsequence)])
        # Configured keyword matching the cursed option still wins in order.
        ordered = order([option(clean), option(cursed_a)], ["Extract the essence"], is_subsequence)
        self.assertEqual([cursed_a, clean], [o["description"] for o in ordered])
        # A curse without a spark still ranks CURSE_RANK.
        self.assertEqual(CURSE_RANK, rank("Steal the offeringIncrease Credits by120Forcefully obtain CurseCard(s) [Desire]"))

    def test_health_cost_ties_do_not_apply_the_epiphany_curse_filter(self):
        plain_cut = "Drink the tonicDecrease max Health by 10%"
        cursed_cut = "Drink the bloodDecrease max Health by 10%, Forcefully obtain Curse Card(s) [Mutate]"
        self.assertEqual(HEALTH_COST_RANK, rank(plain_cut))
        self.assertEqual(HEALTH_COST_RANK, rank(cursed_cut))
        last = SimpleNamespace(choice=lambda sequence: sequence[-1])
        for first_text, second_text in ((plain_cut, cursed_cut), (cursed_cut, plain_cut)):
            with self.subTest(second=second_text[:15]):
                options = [option(first_text), option(second_text)]
                self.assertEqual(second_text, RankingChoice(last).choice(options)["description"])


class TestDesireOptions(unittest.TestCase):
    """Ranking the event that hands out a Desire card.

    Two of these appear together - one naming a faction, one leaving it to chance - alongside an option that
    just ends the event. Captured wording, from a run's log.
    """

    TARGETED = "Embrace the DesireObtain 1 random Desire: Control card"
    RANDOM = "Swept Away by DesireObtain 1 random Desire card"
    ENDS = "Pull yourself togetherEnd the event"

    def test_an_option_naming_the_faction_being_chased_outranks_a_plain_reward(self):
        self.assertEqual(DESIRE_RANK, rank(self.TARGETED, "Control"))
        self.assertLess(DESIRE_RANK, REWARD_RANK)

    def test_an_epiphany_still_outranks_it(self):
        # An Epiphany permanently upgrades a card, which is worth more than one point of one faction.
        self.assertLess(SPARK_RANK, DESIRE_RANK)

    def test_another_faction_gives_way_to_a_random_one_but_beats_a_battle(self):
        # Every combatant is meant to reach three points, so an off-faction card is kept. The random option can still
        # land on the faction being chased, so it goes first. Captured wording from a run chasing Claim.
        off = "Embrace the DesireObtain 1 random Desire:Inquiry card"
        offered = [option(off), option(self.RANDOM), option(self.ENDS)]
        self.assertEqual([self.RANDOM, off], [o["description"] for o in order(drop_unwanted(offered, "Claim"), [], is_subsequence, "Claim")])
        self.assertEqual(OFF_FACTION_RANK, rank(self.TARGETED, "Claim"))
        self.assertLess(REWARD_RANK, OFF_FACTION_RANK)
        self.assertLess(OFF_FACTION_RANK, ATTACK_RANK)

    def test_an_unnamed_faction_is_only_an_ordinary_reward(self):
        self.assertEqual(REWARD_RANK, rank(self.RANDOM, "Control"))

    def test_ending_the_event_is_still_worst_of_the_three(self):
        self.assertEqual(QUIT_RANK, rank(self.ENDS, "Control"))

    def test_the_faction_alone_is_not_enough(self):
        # "Claim" is an ordinary English word; without Desire beside it this is just a reward.
        self.assertEqual(REWARD_RANK, rank("Claim the salvageObtain Equipment [AssaultGauntlets]", "Claim"))

    def test_no_target_leaves_the_ranking_as_it_was(self):
        self.assertEqual(REWARD_RANK, rank(self.TARGETED))

    def test_the_targeted_option_is_ordered_first(self):
        options = [option(self.ENDS), option(self.RANDOM), option(self.TARGETED)]
        ordered = order(options, [], is_subsequence, "Control")
        self.assertEqual(self.TARGETED, ordered[0]["description"])

    def test_the_random_stand_in_honours_the_faction_too(self):
        # This is the path upstream actually lands on for these events: its own ladder runs out of opinions
        # and it reaches for random.choice. A live Chaos run ranked "Desire: Claim" as an ordinary reward
        # because the faction never reached here.
        chooser = RankingChoice(random, "Control")
        chosen = chooser.choice([option(self.RANDOM), option(self.TARGETED)])
        self.assertEqual(self.TARGETED, chosen["description"])

    def test_the_random_stand_in_without_a_faction_is_unchanged(self):
        chooser = RankingChoice(random, None)
        chosen = chooser.choice([option(self.TARGETED), option(self.RANDOM)])
        self.assertIn(chosen["description"], (self.TARGETED, self.RANDOM))

    def test_a_configured_keyword_still_wins(self):
        # The user's own list has always outranked the ranking, and that does not change here.
        options = [option(self.TARGETED), option(self.RANDOM)]
        ordered = order(options, ["Swept Away"], is_subsequence, "Control")
        self.assertEqual(self.RANDOM, ordered[0]["description"])


class TestScenePins(unittest.TestCase):
    """The client pins a badge over anything in a scene that can be tapped, such as a chest or a Shattered Memory, and redraws its art by event."""

    @staticmethod
    def frame_with(name, left, top):
        """Paste a captured crop back where it came from, in an otherwise black frame.

        Args:
            name: The crop's file name in `tests/images/`.
            left: The crop's left edge on the 1080p capture, in pixels.
            top: The crop's top edge on the 1080p capture, in pixels.

        Returns:
            A 1920x1080 frame showing only the crop.
        """
        frame = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        crop = cv2.imread(str(REPO_ROOT / "tests" / "images" / name))
        frame[top:top + crop.shape[0], left:left + crop.shape[1]] = crop
        return frame

    def new_layout(self):
        """The mascot layout: a badge over each of three chests, the left square touching its lid, and no option."""
        return self.frame_with("treasure_pins.png", 940, 340)

    def test_the_pins_are_found_whatever_the_badge_shows(self):
        # The arrow template this replaced matched only the old badge. Each point is the badge, as a tap on the square does nothing.
        layouts = (("mascot badge", self.new_layout(), [(0.523, 0.491), (0.682, 0.377), (0.801, 0.474)]),
                   ("arrow badge", self.frame_with("treasure_band.png", 915, 362), [(0.524, 0.425), (0.801, 0.430)]),
                   # Upstream's own shard template scored 0.68 on this one, under its 0.7 cutoff, so the event's option was taken instead.
                   ("shard badge", self.frame_with("shard_pin.png", 840, 540), [(0.472, 0.558)]))
        for layout, frame, expected in layouts:
            with self.subTest(layout):
                pins = find_pins(frame)
                self.assertEqual(len(expected), len(pins))
                for (x, y), (expected_x, expected_y) in zip(pins, expected):
                    self.assertAlmostEqual(expected_x, x, delta=0.005)
                    self.assertAlmostEqual(expected_y, y, delta=0.005)

    def test_a_frame_without_pins_finds_none(self):
        # A false pin is tapped wherever it is, so stem-like dots beside a lilac highlight must not pass.
        frames = (("main menu", cv2.imread(str(REPO_ROOT / "tests" / "images" / "main.png"))),
                  ("lilac art", self.frame_with("pin_lookalike_art.png", 937, 436)))
        for case, frame in frames:
            with self.subTest(case):
                self.assertEqual([], find_pins(frame))

    def test_a_pin_on_white_ground_is_found_under_its_key_label(self):
        # The ridge pin's square touches snow inside the stem band. Only its key label, read 0.04 over the badge, lets it pass.
        both, ridge = self.frame_with("pins_tower_and_ridge.png", 864, 389), self.frame_with("pin_on_ridge.png", 1400, 420)
        cases = (("tower and ridge", both, [(0.510, 0.451), (0.783, 0.440)], [(0.508, 0.494), (0.780, 0.481)]),
                 ("ridge", ridge, [(0.782, 0.441)], [(0.780, 0.481)]),
                 ("ridge without its label", ridge, [], []),
                 ("label 0.1 to the side", ridge, [(0.882, 0.441)], []),
                 ("label 0.1 higher", ridge, [(0.782, 0.341)], []),
                 ("label under the badge", ridge, [(0.782, 0.521)], []))
        for case, frame, labels, expected in cases:
            with self.subTest(case):
                pins = find_pins(frame, labels)
                self.assertEqual(len(expected), len(pins))
                for (x, y), (expected_x, expected_y) in zip(pins, expected):
                    self.assertAlmostEqual(expected_x, x, delta=0.005)
                    self.assertAlmostEqual(expected_y, y, delta=0.005)

    def test_only_a_box_reading_a_key_label_confirms_a_pin(self):
        # The top bar's own key labels read "R", "Ctrl" and "Q", and a misread "FI" is no label.
        frame = self.frame_with("pin_on_ridge.png", 1400, 420)
        cases = (("F1", [FakeBox("F1", 0.782, 0.441)], [(0.780, 0.481)]),
                 ("F12", [FakeBox("F12", 0.782, 0.441)], [(0.780, 0.481)]),
                 ("misread FI", [FakeBox("FI", 0.782, 0.441)], []),
                 ("label in a longer line", [FakeBox("F1 Enter", 0.782, 0.441)], []),
                 ("top bar", [FakeBox("R", 0.830, 0.079), FakeBox("Ctrl", 0.894, 0.079), FakeBox("Q", 0.958, 0.078)], []))
        for case, texts, expected in cases:
            with self.subTest(case):
                task = SimpleNamespace(sleep=lambda seconds: None, all_texts=texts, width=WIDTH, height=HEIGHT)
                clicks = self.run_screen([], frame=frame, task=task)
                self.assertEqual(len(expected), len(clicks))
                for (x, y), (expected_x, expected_y) in zip(clicks, expected):
                    self.assertAlmostEqual(expected_x, x, delta=0.005)
                    self.assertAlmostEqual(expected_y, y, delta=0.005)

    def test_a_key_label_in_the_top_bar_confirms_no_pin(self):
        # Moved up so its label falls in the top bar, the ridge pin passes on the label's place alone but not on the screen's OCR.
        top, badge_in_crop = 30, 0.481 * HEIGHT - 420
        frame = self.frame_with("pin_on_ridge.png", 1400, top)
        label = (0.782, (top + badge_in_crop) / HEIGHT - 0.041)
        self.assertEqual(1, len(find_pins(frame, [label])))
        task = SimpleNamespace(sleep=lambda seconds: None, all_texts=[FakeBox("F1", *label)], width=WIDTH, height=HEIGHT)
        self.assertEqual([], self.run_screen([], frame=frame, task=task))

    @staticmethod
    def drawn_pin(square, dots, white=()):
        """Draw a pin's square and stem dots, and any stray white, on a black frame.

        Args:
            square: The 11 pixel square's top-left corner as `(x, y)` pixels.
            dots: The top-left corners of the stem's 2x2 dots as `(x, y)` pixels.
            white: Further white boxes as `(left, top, right, bottom)` pixels, right and bottom excluded.

        Returns:
            A 1920x1080 frame.
        """
        frame = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        frame[square[1]:square[1] + 11, square[0]:square[0] + 11] = 255
        for x, y in dots:
            frame[y:y + 2, x:x + 2] = 255
        for left, top, right, bottom in white:
            frame[top:bottom, left:right] = 255
        return frame

    def assert_pins(self, expected, pins):
        """Check the pins found against the expected badge centres, in the same order, within 0.005 of each.

        Args:
            expected: The expected `(x, y)` badge centres in fractions of the frame.
            pins: The pins found.
        """
        self.assertEqual(len(expected), len(pins))
        for (x, y), (expected_x, expected_y) in zip(pins, expected):
            self.assertAlmostEqual(expected_x, x, delta=0.005)
            self.assertAlmostEqual(expected_y, y, delta=0.005)

    def test_a_labelled_stem_never_hides_a_clear_stem_on_the_same_square(self):
        # Each square is taken once, so a labelled stem seen first must not stand in for the clear stem found after it.
        cases = (("clear stem right, labelled stem up", ((972, 539), (980, 539)), ((959, 526), (959, 518)), (962, 531, 964, 535),
                  (0.4997, 0.3872), (0.5393, 0.4995), (0.4997, 0.4292)),
                 ("clear stem down, labelled stem left", ((959, 552), (959, 560)), ((942, 539), (934, 539)), (950, 538, 955, 540),
                  (0.4596, 0.4575), (0.4997, 0.5699), (0.4596, 0.4995)))
        for case, clear, labelled, white, label, clear_pin, labelled_pin in cases:
            with self.subTest(case):
                # The white touching the square fails the labelled stem's own check, so alone it passes only under its label.
                alone = self.drawn_pin((955, 535), labelled, [white])
                self.assert_pins([], find_pins(alone))
                self.assert_pins([labelled_pin], find_pins(alone, [label]))
                both = self.drawn_pin((955, 535), clear + labelled, [white])
                self.assert_pins([clear_pin], find_pins(both))
                self.assert_pins([clear_pin], find_pins(both, [label]))

    def test_a_labelled_pin_still_needs_a_clear_stem_past_its_nearest_dot(self):
        frame = self.drawn_pin((955, 535), ((959, 526), (959, 518)), [(962, 531, 964, 535)])
        self.assert_pins([(0.4997, 0.4292)], find_pins(frame, [(0.4997, 0.3872)]))
        # White between the two dots, off both of them, is no pin's stem whatever the label says.
        frame[521:523, 962:964] = 255
        self.assert_pins([], find_pins(frame, [(0.4997, 0.3872)]))

    def test_a_key_label_confirms_a_pin_only_just_above_its_badge(self):
        frame = self.drawn_pin((955, 535), ((959, 526), (959, 518)), [(962, 531, 964, 535)])
        (x, y), = find_pins(frame, [(0.4997, 0.3872)])
        cases = (("0.018 right", 0.018, 0.042, 1), ("0.022 right", 0.022, 0.042, 0), ("0.018 left", -0.018, 0.042, 1),
                 ("0.022 left", -0.022, 0.042, 0), ("0.032 above", 0, 0.032, 1), ("0.028 above", 0, 0.028, 0),
                 ("0.053 above", 0, 0.053, 1), ("0.057 above", 0, 0.057, 0))
        for case, across, above, found in cases:
            with self.subTest(case):
                self.assertEqual(found, len(find_pins(frame, [(x + across, y - above)])))

    def test_a_badge_past_the_right_edge_is_measured_where_it_is_drawn(self):
        # The badge centre sits at x 1.018, off screen, and is tapped at the edge. The label is held to the badge, not to the tap.
        frame = self.drawn_pin((1875, 535), ((1892, 539), (1900, 539)), [(1886, 542, 1889, 544)])
        self.assert_pins([], find_pins(frame))
        self.assert_pins([(1.0, 0.4995)], find_pins(frame, [(1.0, 0.4575)]))
        for label_x in (1900, 1910):
            with self.subTest(label_x=label_x):
                self.assert_pins([], find_pins(frame, [(label_x / WIDTH, 0.4575)]))

    def run_screen(self, options, frame=None, task=None):
        """Offer the pin tapper one frame, and report where it clicked.

        Args:
            options: The options upstream reads on the frame, each a whole option or the description of one it reads well.
            frame: The frame, the new layout when None.
            task: A task to reuse across frames, a new one when None.

        Returns:
            The clicks made, as `(x, y)` fractions.
        """
        clicks = []
        task = task or SimpleNamespace(sleep=lambda seconds: None)
        task.frame = self.new_layout() if frame is None else frame
        read = [option if isinstance(option, dict) else read_option(option, "event3", 0.95, 0.5, 0.95) for option in options]
        utils_ = SimpleNamespace(recognize_event_options=lambda task_: read,
                                 _move_and_click=lambda _, x, y: clicks.append((x, y)))
        tap_a_pin(task, utils_)
        return clicks

    def test_a_pin_is_clicked_before_any_option(self):
        # Upstream only knows some badges by template, so a pin left to it beside a real choice is skipped for the option.
        cases = (("no options", []), ("only Leave", ["LeaveEnd the event"]),
                 ("a real choice", ["LeaveEnd the event", "Investigate the surroundingsIncrease Credits by 120"]))
        for case, options in cases:
            with self.subTest(case):
                self.assertEqual(1, len(self.run_screen(options)))

    def test_a_pin_that_never_goes_away_stops_being_clicked(self):
        task = SimpleNamespace(sleep=lambda seconds: None)
        clicked = [self.run_screen([], task=task) for _ in range(8)]
        # Two tries at each of the three pins, then the frame is handed on rather than clicked forever.
        self.assertEqual([1, 1, 1, 1, 1, 1, 0, 0], [len(clicks) for clicks in clicked])
        self.run_screen([], frame=np.zeros((HEIGHT, WIDTH, 3), np.uint8), task=task)
        self.assertEqual(1, len(self.run_screen([], task=task)))


class TestOptionDoubleClick(unittest.TestCase):
    """An event option is selected and confirmed by two taps in one pass, and no other tap is doubled."""

    def test_only_the_option_tap_is_doubled(self):
        # Upstream's own closure works out where to tap, so the center has to match it exactly or nothing is doubled.
        option = {"description_region": (0.44, 0.36, 0.90, 0.44)}
        taps, clicks = [], []
        task = SimpleNamespace(sleep=lambda seconds: None, click=lambda x, y: clicks.append((x, y)))
        tap = double_clicking(lambda _, x, y: taps.append((x, y)), {center_of(option): option})
        left, top, right, bottom = option["description_region"]
        tap(task, (left + right) / 2, (top + bottom) / 2)
        tap(task, 0.959, 0.053)
        self.assertEqual(2, len(taps))
        self.assertEqual(taps[:1], clicks)


class TestUnavailableReward(unittest.TestCase):
    """An Epiphany past its limit is swapped for credits, which are only taken when nothing else on offer beats them.

    The Obelisk options and dialog are the OCR from the 2026-10-25 Chaos run, where upstream confirmed 100 credits
    over an option paying 140. The Sphere ones are from a 2026-10-29 capture, where the 150 credits were worth it.
    """

    CANCEL_BUTTON = FakeBox("取消", 0.347, 0.632, units="fraction")
    OBELISK = ["Pray togetherIncrease Credits by140", "Say it's brokenEpiphany 1 timeA selected combatant gains",
               "Attack the ObeliskSelect and obtain 1 among 3random Neutral RareCard."]
    SPHERE = ["Analyze the SphereSelect Cards 1 card(s)Epiphany", "Collect the bodyIncrease Credits by140"]

    def options(self, descriptions):
        return [{"description": text, "description_region": (0.25 * slot + 0.13, 0.66, 0.25 * slot + 0.37, 0.82)}
                for slot, text in enumerate(descriptions)]

    def dialog(self, alternative):
        return [FakeBox("Unavailable rewards will be substituted. Do you still want to proceed?", 0.500, 0.374, width=1080, units="fraction"),
                FakeBox("Unavailable Reward: Select Cards 1 card(s) Epiphany", 0.500, 0.452, width=820, units="fraction"),
                FakeBox(f"Alternative Reward: {alternative}", 0.500, 0.492, width=680, units="fraction"),
                self.CANCEL_BUTTON, FakeBox("确认", 0.666, 0.632, units="fraction")]

    def pick(self, options, picked):
        """Tap one option the way the event pass does, and return the task holding the pick."""
        task = SimpleNamespace(width=WIDTH, height=HEIGHT, clicked=[], sleep=lambda seconds: None, click=lambda x, y: None,
                               log_info=lambda message: None)
        task.click_box = task.clicked.append
        double_clicking(lambda *_: None, {center_of(option): option for option in options})(task, *center_of(options[picked]))
        return task

    def test_the_substitute_is_weighed_against_what_else_is_on_offer(self):
        cases = (("more credits than the other option", "Increase Credits by 150", self.SPHERE[1:], True),
                 ("fewer credits than the other option", "Increase Credits by 100", self.OBELISK[:1], False),
                 ("a card beats credits", "Increase Credits by 100", self.OBELISK[::2], False),
                 ("credits beat a battle", "Increase Credits by 120", ["Destroy the mining machineInitiate Battle"], True),
                 ("nothing else to take", "Increase Credits by 100", [], True))
        for label, alternative, others, taken in cases:
            with self.subTest(label):
                self.assertEqual(taken, take_substitute(alternative, [{"description": text} for text in others]))

    def test_a_worthwhile_substitute_is_left_for_upstream_to_confirm(self):
        options = self.options(self.SPHERE)
        task = self.pick(options, 0)
        task.all_texts = self.dialog("Increase Credits by 150")
        self.assertFalse(handle_unavailable_reward(task))
        self.assertEqual([], task.clicked)

    def test_a_losing_substitute_is_cancelled_and_another_option_taken(self):
        """Confirming here is the 2026-10-25 loss. Picking the cancelled option again re-opens the dialog forever."""
        options = self.options(self.OBELISK)
        task = self.pick(options, 1)
        task.all_texts = self.dialog("Increase Credits by 100")
        self.assertTrue(handle_unavailable_reward(task))
        self.assertEqual([self.CANCEL_BUTTON], task.clicked)

        # The game leaves the cancelled option raised, and upstream takes a raised option before anything is ranked.
        shown = [{**option, "x": center_of(option)[0], "y": 0.86 if slot == 1 else 0.95, "confidence": 0.99} for slot, option in enumerate(options)]
        vars(task).update(all_texts=[], config={}, node_status={}, name="自动卡厄思模式", box_of_screen=lambda *region: region,
                          find_feature=lambda *args, **kwargs: [], find_one=lambda *args, **kwargs: None)
        with standing_in(utils, recognize_event_options=lambda task, **kwargs: [dict(option) for option in shown]):
            handler = ranking(utils)(utils.handle_event_task)
        tapped = []
        with standing_in(utils, _move_and_click=lambda task, x, y: tapped.append((x, y))):
            self.assertTrue(handler(task))
        self.assertEqual([center_of(options[2])], tapped)


class TestFarmStart(unittest.TestCase):
    """Farm Gaps and Farm Starting Card reroll the starting event until it offers what they farm for. Read off a 2026-11-23 Chaos capture."""

    GAPS = "Open the machineSelect and Remove2 Cards"
    LEGENDARY = "Endure the painDecrease max Health by 20%,random Neutral LegendarySelect and obtain 1 among 3"
    OTHERS = ["Receive graceObtain Equipment [M85Military Grenade], For 3Normal Battles, change HP o ..",
              "Express gratitude for the blessingSpark an Epiphany for arandom Combatant 1 time(s)"]
    WORDINGS = ((GAPS, "移除2张"), ("Surrender to the flowSelect and Remove 2 Cards", "移除2张"),
                ("Let out a cryInitiate Battle, Select andRemove 2 Cards", "移除2张"), (LEGENDARY, "传说卡牌"),
                ("Select and Remove 1 Cards", None), ("Obtain Rare-Legendary equipment", None), ("Obtain 1 random Neutral RareLegendary Card.", None))

    def test_each_wording_carries_its_farm_phrase(self):
        for text, phrase in self.WORDINGS:
            with self.subTest(text):
                self.assertEqual(f"{text} {phrase}" if phrase else text, marked([{"description": text}])[0]["description"])

    def test_the_starting_event_takes_the_farmed_option_or_restarts(self):
        # Ranking withholds the Legendary option for its max Health cost, so ranked here Farm Starting Card would restart forever.
        cases = (("Farm Gaps finds its option", {GAP_KEY: True}, [*self.OTHERS, self.GAPS], 2),
                 ("Farm Starting Card finds its option", {INITIAL_CARD_KEY: "Gear Bag"}, [*self.OTHERS, self.LEGENDARY], 2),
                 ("Farm Gaps restarts without it", {GAP_KEY: True}, [*self.OTHERS, self.LEGENDARY], None))
        for label, config, descriptions, picked in cases:
            with self.subTest(label):
                options = [{"description": text, "x": 0.25 * slot + 0.25, "y": 0.95, "description_region": (0.25 * slot + 0.13, 0.66, 0.25 * slot + 0.37, 0.82),
                            "confidence": 0.99} for slot, text in enumerate(descriptions)]
                task = SimpleNamespace(width=WIDTH, height=HEIGHT, all_texts=[], config=config, node_status={}, name="自动卡厄思模式",
                                       sleep=lambda seconds: None, click=lambda x, y: None, log_info=lambda message: None,
                                       box_of_screen=lambda *region: region, find_feature=lambda *args, **kwargs: [], find_one=lambda *args, **kwargs: None)
                with standing_in(utils, recognize_event_options=lambda task, **kwargs: [dict(option) for option in options]):
                    handler = ranking(utils)(utils.handle_event_task)
                tapped = []
                with standing_in(utils, _move_and_click=lambda task, x, y: tapped.append((x, y))):
                    self.assertTrue(handler(task))
                self.assertEqual([(0.959, 0.053) if picked is None else center_of(options[picked])], tapped)

    def test_the_open_menu_is_escaped_only_while_farming_the_start(self):
        # Without this the event pass reads the menu as an event and taps its close button, which shares the menu button's spot.
        escape = FakeBox("Escape", 0.936, 0.928, width=110)
        menu = [FakeBox("© Chaos Info", 0.168, 0.050), FakeBox("X", 0.958, 0.050),
                FakeBox("The loot you have acquired can be taken back to the ship upon return.", 0.811, 0.818, width=1290), escape]
        cases = (("farming the start", {GAP_KEY: True}, {}, True), ("not farming", {}, {}, False), ("past the start", {GAP_KEY: True}, {"node_count": 1}, False))
        for label, config, status, escapes in cases:
            with self.subTest(label):
                clicked = []
                task = SimpleNamespace(width=WIDTH, height=HEIGHT, all_texts=menu, config=config, node_status=dict(status), name="自动卡厄思模式",
                                       sleep=lambda seconds: None, log_info=lambda message: None, click_box=clicked.append)
                # Upstream's own escape reads only the Chinese button, so it is given the English reading as `install` gives it.
                with standing_in(utils, handle_escape=reading_english_escape(utils.handle_escape, utils)):
                    self.assertEqual(escapes, bool(handle_farm_escape(task)))
                self.assertEqual([escape] if escapes else [], clicked)
                self.assertEqual(escapes, task.node_status.get("is_escaped", False))


class TestEquipmentScreen(unittest.TestCase):
    """The Equipment screen is handed on after a row is picked, and its LEVEL tags can read as an event option."""

    def test_the_event_pass_never_taps_the_equipment_screen(self):
        # The 2026-11-15 Chaos run read row 3's tag as "60LEVELX" and tapped it, so the piece went past the Recommended row.
        tapped = []
        task = SimpleNamespace(width=WIDTH, height=HEIGHT, all_texts=[FakeBox("装备", 0.499, 0.126)], config={}, node_status={},
                               name="自动卡厄思模式", sleep=lambda seconds: None, log_info=lambda message: None, frame=np.zeros((HEIGHT, WIDTH, 3), np.uint8),
                               box_of_screen=lambda *region: region, find_feature=lambda *args, **kwargs: [], find_one=lambda *args, **kwargs: None,
                               click=lambda x, y: tapped.append((x, y)))
        level_tag = {"description": "60LEVELX", "x": 0.703, "y": 0.754, "description_region": (0.6, 0.7, 0.8, 0.8)}
        with standing_in(utils, recognize_event_options=lambda task, **kwargs: [dict(level_tag)]):
            handler = ranking(utils)(utils.handle_event_task)
        with standing_in(utils, _move_and_click=lambda task, x, y: tapped.append((x, y))):
            self.assertFalse(handler(task))
        self.assertEqual([], tapped)


def read_option(description, feature_name, confidence, x, y):
    """Build an option the way `recognize_event_options` reads one off a template match centred at `(x, y)`.

    Args:
        description: The text read above the match.
        feature_name: The template that matched.
        confidence: How well it matched.
        x: The match centre across the screen, as a fraction.
        y: The match centre down the screen, as a fraction.

    Returns:
        The option dict.
    """
    return {"x": x, "y": y, "description": description, "description_region": (x - 0.119, y - 0.208, x + 0.122, y - 0.021),
            "feature_name": feature_name, "confidence": confidence}


class TestFalseOptions(unittest.TestCase):
    """Template matches that are not options: every one logged on this client, against every real option logged beside them.

    The values are the bot log's. The phantom "Q" is the magnifier's, matched by `event9` at (0.7095, 0.8845) beside the
    real Rescue option, and upstream's raised-option shortcut took it again and again. The record card's match sat at
    (0.4445, 0.9745) with no option on screen, and was tapped over and over.
    """

    RESCUE = read_option("Rescue the prisonerObtain Equipment [Cloud-Walking Shoes]", "event3", 0.9603, 0.462, 0.95)
    PHANTOM_Q = read_option("Q", "event9", 0.7425, 0.7095, 0.8845)
    RECORD_CARD = read_option("reduced by 100%.displayed item is", "event9", 0.7183, 0.4445, 0.9745)
    # The lowest and highest score each template reached on a real option.
    REAL = [("Offer supportObtain randomDecrease Health by 10%,Rare-Legendary equipment", "event3", 0.8997),
            ("Ask for medicineConvert selected Cards intoCard(s) [Elixir of Mutation]", "event3", 0.9987),
            ("[Dexterous] Steal the chestDice Roll 9by 120Upon success Increase Credits", "event5", 0.9004),
            ("Ask for different meatConvert selected Cards intoCard(s) [Black Stain Bundle]", "event5", 0.9498),
            ("进入Event Encounter: Cultists'Summoning Ritual", "event7", 0.8549)]
    # Every distinct false match, at the score it was logged with.
    FALSE = [("Q", "event9", 0.7425), ("reduced by 100%.displayed item is", "event9", 0.7183),
             ("Achievement completeThe Cursed One", "event9", 0.7055), ("M", "event9", 0.7202), ("1Wave", "event9", 0.7463),
             ("TTTTI", "event9", 0.7477), ("进入", "event4", 0.7005), ("3F1进入", "event4", 0.7022)]

    def test_every_logged_option_is_judged_as_it_turned_out(self):
        options = [read_option(text, feature, confidence, 0.5, 0.95) for text, feature, confidence in self.REAL + self.FALSE]
        self.assertEqual([(text, confidence) for text, _, confidence in self.REAL],
                         [(option["description"], option["confidence"]) for option in real_options(options)])

    def test_an_option_naming_nothing_is_dropped_whatever_it_scores(self):
        for text, kept in (("Q", False), ("M", False), ("1 2", False), ("%", False), ("就此离开", True), ("Leave", True)):
            with self.subTest(text):
                self.assertEqual(kept, bool(real_options([read_option(text, "event3", 0.95, 0.5, 0.95)])))

    def test_the_floor_sits_between_the_false_matches_and_the_real_options(self):
        for confidence, kept in ((0.7999, False), (0.80, True)):
            with self.subTest(confidence=confidence):
                self.assertEqual(kept, bool(real_options([read_option(self.RESCUE["description"], "event3", confidence, 0.5, 0.95)])))

    def handler_on(self, shown):
        """Run the ranked event pass over one frame upstream reads `shown` on, and return what it said and tapped."""
        task = SimpleNamespace(width=WIDTH, height=HEIGHT, all_texts=[], config={}, node_status={}, name="自动卡厄思模式",
                               sleep=lambda seconds: None, log_info=lambda message: None, click=lambda x, y: None,
                               box_of_screen=lambda *region: region, find_feature=lambda *args, **kwargs: [], find_one=lambda *args, **kwargs: None)
        with standing_in(utils, recognize_event_options=lambda task_, **kwargs: [dict(option) for option in shown]):
            handler = ranking(utils)(utils.handle_event_task)
        tapped = []
        with standing_in(utils, _move_and_click=lambda task_, x, y: tapped.append((round(x, 4), round(y, 4)))):
            handled = handler(task)
        return handled, tapped

    def test_the_phantom_beside_a_real_option_is_never_tapped(self):
        handled, tapped = self.handler_on([self.RESCUE, self.PHANTOM_Q])
        self.assertTrue(handled)
        self.assertEqual({tuple(round(value, 4) for value in center_of(self.RESCUE))}, set(tapped))
        # Where the phantom was tapped live.
        self.assertEqual((0.711, 0.770), tuple(round(value, 3) for value in center_of(self.PHANTOM_Q)))

    def test_a_screen_with_only_a_false_match_is_handed_on(self):
        # Upstream's own "no options" answer, so the notice is left to the handlers after.
        handled, tapped = self.handler_on([self.RECORD_CARD])
        self.assertFalse(handled)
        self.assertEqual([], tapped)

    def test_upstream_still_reports_how_well_each_option_matched(self):
        """The floor reads upstream's score; a read without one would drop every option."""
        match = SimpleNamespace(x=870, y=1010, width=34, height=32, confidence=0.9603)
        task = SimpleNamespace(width=WIDTH, height=HEIGHT, log_info=lambda message: None, box_of_screen=lambda *region: region,
                               find_feature=lambda feature_name=None, **kwargs: [match] if feature_name == "event3" else [])
        with standing_in(utils, _get_region_text=lambda task_, region: "Rescue the prisoner"):
            options = utils.recognize_event_options(task)
        self.assertEqual([0.9603], [option["confidence"] for option in options])


class TestEnterButton(unittest.TestCase):
    """Upstream presses any "Enter" low on the screen, and the Global client now prints one as a key hint on most buttons."""

    def test_only_the_round_button_is_pressed_and_never_over_an_option(self):
        handle_enter = on_the_button(utils)(utils.handle_enter)
        # Named after upstream's own class, so a rename there stops Story mode being recognised here too.
        story = type(StoryMode.__name__, (SimpleNamespace,), {})
        for case, mode, enter_at, option_up, pressed in (
            # The Enter the run moves on with, and the only one upstream ever pressed before the key hints arrived.
            ("round button", SimpleNamespace, (0.946, 0.923), False, True),
            # Pressing it here attacked the event object instead - "Cannot attack." on the rally signal.
            ("event option up", SimpleNamespace, (0.946, 0.923), True, False),
            # The key hint on the Select button, pressed over and over before any card was chosen.
            ("key hint", SimpleNamespace, (0.844, 0.894), False, False),
            # The chapter panel's Enter bar, which left Story mode clicking the episode icon behind it forever.
            ("story panel", story, (0.817, 0.930), False, True),
        ):
            with self.subTest(case):
                clicked = []
                task = mode(
                    all_texts=[FakeBox("进入", *enter_at)], width=WIDTH, height=HEIGHT,
                    box_of_screen=lambda *region: region, click_box=clicked.append,
                    find_one=lambda feature_name=None, **_: object() if option_up and feature_name == OPTION_TEMPLATES else None,
                    log_info=lambda message: None, sleep=lambda seconds: None,
                )
                self.assertEqual(pressed, handle_enter(task))
                self.assertEqual(int(pressed), len(clicked))


# Two event screens whose round button stays grey, read off 1080p captures: the treasure room with its three chests
# pinned, and the prisoner with three search pins over the two options.
TREASURE_ROOM = [("693/724", 0.211, 0.038), ("252", 0.762, 0.051), ("R", 0.831, 0.078), ("Ctrl", 0.894, 0.079), ("Q", 0.96, 0.078),
                 ("米", 0.032, 0.228), ("Beyond the gate lay a lavish chamber overflowing with treasure.", 0.499, 0.229),
                 ("F2", 0.683, 0.334), ("F3", 0.801, 0.431), ("进入", 0.947, 0.924)]
PRISONER = [("549/563", 0.211, 0.036), ("289", 0.761, 0.05), ("R", 0.831, 0.079), ("Ctrl", 0.894, 0.079), ("Q", 0.959, 0.08),
            ("A prisoner, preparing to transform into a ghoul, is desperately requesting salvation", 0.501, 0.21),
            ("from the group.", 0.5, 0.249), ("F3", 0.844, 0.361), ("E2", 0.758, 0.523), ("2", 0.632, 0.749),
            ("Talk to the prisoner", 0.324, 0.799), ("Search the prisoner's belongings", 0.629, 0.799),
            ("Event Encounter: Conversation", 0.371, 0.837), ("with the Prisoner", 0.321, 0.869), ("Rare-Legendary equipment", 0.619, 0.869),
            ("Obtain random", 0.577, 0.837), ("X", 0.942, 0.883), ("进入", 0.946, 0.923)]
# The event whose round button glowed, with an option picked.
BROTHERS = [("543/543", 0.212, 0.037), ("111", 0.763, 0.05), ("R", 0.831, 0.079), ("Ctrl", 0.894, 0.08), ("Q", 0.96, 0.079),
            ("One of the three brothers is lying. You must find out who among them stole the", 0.499, 0.21), ("Credit.", 0.501, 0.248),
            ("3", 0.761, 0.749), ("Point out Steeler", 0.184, 0.798), ("Point out Snipper", 0.447, 0.799), ("Point out the Bolt Runner", 0.733, 0.798),
            ("Results unpredictable", 0.208, 0.836), ("Results unpredictable", 0.469, 0.836), ("Results unpredictable", 0.73, 0.836),
            ("××", 0.947, 0.88), ("进入", 0.947, 0.923)]
# The treasure room once its last chest is open: the button has turned into Continue, with an Enter key hint over it.
TREASURE_OPEN = [("693/724", 0.212, 0.039), ("380", 0.761, 0.05), ("R", 0.831, 0.078), ("Ctrl", 0.894, 0.079), ("Q", 0.959, 0.078),
                 ("米", 0.033, 0.228), ("进入", 0.83, 0.878), ("继续", 0.922, 0.917)]
# Where the ring crops in `tests/images/` were cut from the 1080p captures.
RING_CROP_AT = (1740, 860)
# The treasure room's badges, as the catalog lists them.
CHESTS = [(0.523, 0.490), (0.683, 0.378), (0.801, 0.477)]


def frame_with(*crops):
    """Paste captured crops back where they came from, in an otherwise black frame.

    Args:
        *crops: `(file name in tests/images/, left, top)` triples, in pixels of the 1080p capture.

    Returns:
        A 1920x1080 frame showing only the crops.
    """
    frame = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
    for name, left, top in crops:
        crop = cv2.imread(str(REPO_ROOT / "tests" / "images" / name))
        frame[top:top + crop.shape[0], left:left + crop.shape[1]] = crop
    return frame


def ring(name):
    """Give a frame showing one round button's ring, as the crop list for `frame_with`."""
    return (name, *RING_CROP_AT)


class ChaosMode(SimpleNamespace):
    """A Chaos task on one screen, named after upstream's class."""


class SortieMode(SimpleNamespace):
    """A Sortie task on one screen, named after upstream's class."""


def run_status(**extra):
    """Build the status of a run five nodes in, whose team page has been read.

    Returns:
        The `node_status` dict.
    """
    status = utils._initial_node_status()
    status.update(node_count=5, total_rounds=2, removed_card_count=1, enter_new_node=True,
                  **{navigation.TEAM_TAPPED: (1, 0.0), piles.READ: True}, **extra)
    return status


def screen_task(texts, frame=None, mode=ChaosMode):
    """Put a mode on one screen, recording what it presses and logs.

    Args:
        texts: `(name, x, y)` triples, as fractions of the screen.
        frame: The frame, black when None.
        mode: The task's class, whose name decides which mode it is.

    Returns:
        The task, with `clicked`, `logged` and a run's `node_status`.
    """
    task = mode(all_texts=[FakeBox(name, x, y) for name, x, y in texts], width=WIDTH, height=HEIGHT,
                frame=np.zeros((HEIGHT, WIDTH, 3), np.uint8) if frame is None else frame,
                box_of_screen=lambda *region: region, find_one=lambda feature_name=None, **_: None,
                sleep=lambda seconds: None, node_status=run_status(), member_status={"kept": True}, clicked=[], logged=[])
    task.click_box = lambda box: task.clicked.append((box.name, round((box.x + box.width / 2) / WIDTH, 3), round((box.y + box.height / 2) / HEIGHT, 3)))
    task.log_info = task.logged.append
    return task


class TestEnterInsideARun(unittest.TestCase):
    """Upstream resets the run's records on every Enter it presses, and an event's own Enter inside a run is not a run start."""

    def setUp(self):
        self.handle_enter = on_the_button(utils)(utils.handle_enter)

    def assert_run_carried_on(self, task):
        self.assertEqual(run_status(), task.node_status)
        self.assertEqual({"kept": True}, task.member_status)
        # The reset dropped the read page's markers, which sent the next frame to the team page and back on every press.
        self.assertFalse(navigation.handle_open_team(task))

    def test_a_grey_event_enter_is_left_and_the_run_carries_on(self):
        for case, texts, crop in (("treasure room", TREASURE_ROOM, "enter_ring_grey_treasure.png"),
                                  ("prisoner", PRISONER, "enter_ring_grey_prisoner.png")):
            with self.subTest(case):
                task = screen_task(texts, frame_with(ring(crop)))
                self.assertIs(False, self.handle_enter(task))
                self.assertEqual([], task.clicked)
                self.assert_run_carried_on(task)

    def test_a_lit_event_enter_is_pressed_without_a_reset(self):
        task = screen_task(BROTHERS, frame_with(ring("enter_ring_lit.png")))
        self.assertIs(True, self.handle_enter(task))
        self.assertEqual([("进入", 0.947, 0.923)], task.clicked)
        self.assert_run_carried_on(task)
        self.assertFalse(any("检测到进入按钮" in line for line in task.logged))

    def test_the_health_reads_with_either_slash(self):
        # One capture read the treasure trove's gate as "693／724", which upstream's own health read misses.
        for health in ("693/724", "693／724", "693 /724"):
            with self.subTest(health):
                texts = [(health, 0.211, 0.038)] + TREASURE_ROOM[1:]
                task = screen_task(texts, frame_with(ring("enter_ring_grey_treasure.png")))
                self.assertIs(False, self.handle_enter(task))
                self.assertEqual([], task.clicked)

    def test_a_real_run_start_still_resets(self):
        cases = (("Blue Pot detail", DETAIL, ChaosMode, (0.935, 0.899)), ("Formation", FORMATION, ChaosMode, (0.945, 0.913)),
                 # Sortie keeps upstream's press as it was, whatever the top left reads.
                 ("Sortie with health up", BROTHERS, SortieMode, (0.947, 0.923)))
        for case, texts, mode, spot in cases:
            with self.subTest(case):
                task = screen_task(texts, mode=mode)
                if texts is DETAIL:
                    # Its "Chaos Manifestation" title runs from x 171 to 505 on the capture, over the point health is read at.
                    task.all_texts[0] = FakeBox(DETAIL[0][0], *DETAIL[0][1:], width=334)
                    self.assertIs(task.all_texts[0], utils.find_box_at_point(task, *HEALTH_POINT))
                self.assertIs(True, self.handle_enter(task))
                self.assertEqual([("进入", *spot)], task.clicked)
                self.assertEqual(0, task.node_status["node_count"])
                self.assertEqual(2, task.node_status["total_rounds"])
                self.assertNotIn(piles.READ, task.node_status)
                self.assertNotIn("kept", task.member_status)

    def test_the_escape_guard_still_comes_first_inside_a_run(self):
        # An Escape read over the lit button: the guard over this change refuses it before the run is even looked at.
        task = screen_task(BROTHERS + [("Escape", 0.947, 0.923)], frame_with(ring("enter_ring_lit.png")))
        setattr(task, CLOCK, 1)
        with guarded_enter() as handle_enter:
            self.assertIs(False, handle_enter(task))
        self.assertEqual([], task.clicked)
        self.assertEqual(1, sum("may be the run's Escape" in line for line in task.logged))
        self.assertEqual(run_status(), task.node_status)

    def test_a_grey_enter_is_logged_once_per_appearance(self):
        task = screen_task(TREASURE_ROOM, frame_with(ring("enter_ring_grey_treasure.png")))
        for _ in range(3):
            self.handle_enter(task)
        self.assertEqual(1, sum("is grey" in line for line in task.logged))
        with standing_in(task, all_texts=[box for box in task.all_texts if box.name != "进入"]):
            self.handle_enter(task)
        self.handle_enter(task)
        self.assertEqual(2, sum("is grey" in line for line in task.logged))

    def test_the_treasure_rooms_chests_are_opened_then_its_continue_pressed(self):
        # Upstream's Continue comes before Enter, and the event handler that taps the pins after it, in Chaos's list.
        order = [handler.__name__ for handler in utils_chaos.PAGE_HANDLERS]
        self.assertLess(order.index("handle_continue"), order.index("handle_enter"))
        self.assertLess(order.index("handle_enter"), order.index("handle_event_task"))
        taps = []
        handle_event_task = ranking(utils)(lambda task: self.fail("a pin should take the frame first"))
        room = screen_task(TREASURE_ROOM, frame_with(("treasure_pins.png", 940, 340), ring("enter_ring_grey_treasure.png")))
        with standing_in(utils, _move_and_click=lambda task, x, y: taps.append((x, y))):
            for _ in range(len(CHESTS)):
                self.assertIs(False, self.handle_enter(room))
                self.assertIs(True, handle_event_task(room))
        self.assertEqual([], room.clicked)
        self.assertEqual(len(CHESTS), len(taps))
        for x, y in taps:
            self.assertTrue(any(abs(x - cx) < 0.01 and abs(y - cy) < 0.01 for cx, cy in CHESTS), (x, y))
        opened = screen_task(TREASURE_OPEN)
        self.assertIs(False, self.handle_enter(opened))
        with standing_in(utils, _get_game_text=lambda task, text: text):
            self.assertIs(True, utils.handle_continue(opened))
        self.assertEqual([("继续", 0.922, 0.917)], opened.clicked)
        self.assert_run_carried_on(opened)


class MemoryTask:
    """A Chaos task on one Memory screen, recording where it clicked."""

    width, height = WIDTH, HEIGHT

    def __init__(self, boxes, **config):
        self.all_texts = boxes
        self.config = config
        self.clicked = []

    def log_info(self, message):
        pass

    def move_relative(self, x, y):
        pass

    def sleep(self, seconds):
        pass

    def click(self, x, y):
        self.clicked.append((x, y))

    def click_box(self, box):
        self.clicked.append(box.name)


class TestEtchedMemory(unittest.TestCase):
    """Upstream's own Memory handlers, steered by the Season 5 settings."""

    # Two of the three Interior offers, placed where the selection page draws them.
    OFFERED = [{"name": "Memory: Golden", "description": "+X% Attack to this unit", "x": 0.3, "y": 0.5},
               {"name": "Memory: Loss", "description": "+X% Attack to this unit", "x": 0.6, "y": 0.5}]

    def pick(self, **config):
        task = MemoryTask([FakeBox("选择铭刻的记忆", 0.5, 0.08)], **config)
        with standing_in(utils_chaos, recognize_cards=lambda *args, **kwargs: list(self.OFFERED),
                         find_target_card=lambda task_: ([], [])):
            picking_memory(utils_chaos.handle_memory_card_select, utils_chaos)(task)
        return task.clicked

    def test_the_best_memory_on_offer_is_taken(self):
        self.assertEqual([(0.6, 0.5)], self.pick(**{MEMORY_CARD: "", ETCHED_MEMORY: ["Memory: Kingdom", "Memory: Loss"]}))

    def test_a_filled_memory_card_still_wins(self):
        self.assertEqual([(0.3, 0.5)], self.pick(**{MEMORY_CARD: "Golden", ETCHED_MEMORY: ["Memory: Loss"]}))

    def test_processing_confirms_the_reroll_carrying_the_bonus(self):
        """Upstream's subsequence match finds every bonus inside the fixed Justice line, so it would take whichever card came first."""
        for bonus, card in (("% Damage Amount to this unit", (0.25, 0.54)), ("% Attack to allies", (0.5, 0.54)), ("% Damage Amount to allies", (0.75, 0.54)), ("% Attack to this unit", None)):
            with self.subTest(bonus=bonus):
                task = MemoryTask([FakeBox(*box) for box in PROCESSING], **{MEMORY_CARD: "", MEMORY_BONUS: bonus})
                with standing_in(utils_chaos, recognize_cards=lambda *args, **kwargs: []):
                    choosing_bonus(utils_chaos.handle_memory_process, utils_chaos)(task)
                clicked = [(round(x, 3), round(y, 3)) for x, y in task.clicked]
                self.assertEqual([card, (0.843, 0.929)] if card else [(0.762, 0.935)], clicked)

    def test_refinement_processes_only_a_card_holding_another_bonus(self):
        """Processing is spent once a run, so it is pressed only when the card's bonus reads as a different one."""
        page = [("精密加工记忆", 0.502, 0.13), ("加工记忆", 0.14, 0.8), ("stacked, +7% Attack to this", 0.5, 0.6), ("unit (1 time per turn", 0.5, 0.63)]
        for bonus, pressed in (("% Damage Amount to allies", True), ("% Attack to this unit", False), ("(keep)", False)):
            with self.subTest(bonus=bonus):
                task = MemoryTask([FakeBox(*box) for box in page], **{MEMORY_CARD: "", MEMORY_BONUS: bonus})
                with standing_in(utils_chaos, recognize_cards=lambda *args, **kwargs: [{"name": "Memory: Loss", "description": "", "x": 0.5, "y": 0.5}]):
                    processing_for_bonus(utils_chaos.handle_precision_memory_process, utils_chaos)(task)
                self.assertEqual(pressed, bool(task.clicked))

    def test_the_switch_decides_whether_end_of_memory_is_entered(self):
        for entered in (True, False):
            with self.subTest(entered=entered):
                task = MemoryTask([FakeBox("前往记忆之末", 0.881, 0.908)], **{ENTER_MEMORY_END: entered})
                handled = entering_memory_end(utils_chaos.handle_go_to_memory_end, utils_chaos)(task)
                self.assertEqual(entered, handled)
                self.assertEqual(["前往记忆之末"] if entered else [], task.clicked)


def fate_screen(columns, mode=SimpleNamespace):
    """Lay out a Fate screen the way upstream's title region reads it: three columns, each a name over its description lines.

    Args:
        columns: One (name, description lines) pair per Fate, left to right.
        mode: The task type, `SortieMode` for a Sortie run and plain `SimpleNamespace` for Chaos.

    Returns:
        A task whose `all_texts` holds the screen and whose `clicked` collects what was tapped.
    """
    boxes = [FakeBox("请选择你的命运", 0.499, 0.932)]
    for column, (name, lines) in enumerate(columns):
        x = 0.3 + 0.2 * column
        boxes.append(FakeBox(name, x, 0.506))
        boxes.extend(FakeBox(line, x, 0.535 + 0.02 * row) for row, line in enumerate(lines))
    clicked = []
    return mode(width=WIDTH, height=HEIGHT, all_texts=boxes, config={}, clicked=clicked, sleep=lambda seconds: None,
                log_info=lambda message: None, click_box=lambda box: clicked.append(box.name))


def fates_taken(task):
    """Run the ranked Fate handler under ten seeds and collect every name it taps.

    Args:
        task: A task from `fate_screen`.

    Returns:
        The set of tapped box names.
    """
    handle = choosing_fate(utils)(utils.handle_destiny_choice)
    for seed in range(10):
        random.seed(seed)
        handle(task)
    return set(task.clicked)


class TestFateChoice(unittest.TestCase):
    """Upstream picks a Fate at random off any line in the title region, descriptions included."""

    def test_equipment_beats_a_conversion_the_run_then_skips(self):
        # The 2026-11-26 release Sortie took Convert Tactics, then `handle_convert_card` skipped the conversion it grants.
        task = fate_screen([("Convert Tactics", ["Select up to 2 cards in Deck and", "convert them into random"]),
                            ("Armament of War", ["Gain 1 random Legendary weapon.", "Increase Attack of allies by 5%."]),
                            ("Bits N' Pieces", ["Gain 250 Credits."])], SortieMode)
        self.assertEqual({"Armament of War"}, fates_taken(task))

    def test_only_a_name_is_ever_tapped(self):
        # Read off the 2026-11-20 Chaos run, where upstream once took the description line "Gain 1 Action Point at".
        task = fate_screen([("Envy", ["Each time AP consumed,", "gain 1 Morale for 1 turn"]),
                            ("Sympathy", ["At the start of the battle,", "all enemies gain 1"]),
                            ("Diligence", ["Each time upon", "gain 1 Action Point and"])])
        self.assertLessEqual(fates_taken(task), {"Envy", "Sympathy", "Diligence"})

    def test_chaos_ranks_by_its_own_table(self):
        # None of these names is a Sortie Fate, so ranking a Chaos screen by the Sortie table would pick at random.
        task = fate_screen([("Kleptomania", ["Gain 1 Anemia Curse Card."]), ("Greed", ["Gain 400 Credits."]),
                            ("Research", ["Gain 2 random pieces of", "Rare Equipment."])])
        self.assertEqual({"Research"}, fates_taken(task))

    def test_every_fate_the_screen_can_roll_is_tiered(self):
        # A patch that adds or renames a Fate lands it in the middle tier unseen, so a regenerated `game_fates.py` has to be tiered too.
        for mode, tiers, fates, offered in (("sortie", SORTIE_TIERS, game_fates.SORTIE_FATES, game_fates.SORTIE_OFFERED),
                                            ("chaos", CHAOS_TIERS, game_fates.CHAOS_FATES, game_fates.CHAOS_OFFERED)):
            tiered = [fold(name) for names in tiers.values() for name in names]
            known = {fold(name) for name in fates}
            with self.subTest(mode=mode):
                self.assertEqual([], sorted({fold(name) for name in offered} - set(tiered)), "rolled but not tiered")
                self.assertEqual([], sorted(set(tiered) - known), "tiered but not a Fate")
                self.assertEqual(len(tiered), len(set(tiered)), "tiered twice")


if __name__ == "__main__":
    unittest.main()
