"""Check what the picker does with a hand once a turn is under way.

`cards.py` decides what a hand is worth. This is the layer above it: which card actually gets a key pressed
for it, what happens when the game refuses one, and when a turn should just be ended.
"""

import json
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

# The real module, for a prompt the fork runs unchanged over a different reading of the screen.
import utils_sortie as real_sortie  # noqa: E402

from src.en import analysis, battle, board, cards, ego, observe, overrides, stall, story, stuck  # noqa: E402
from src.en.game_text import EPIPHANIES  # noqa: E402
from src.en.handlers import standing_in, wrap  # noqa: E402
from tests.TestBoard import EGO_SLOTS_AT, FakeTask, flat, paint, paint_enemy, pasted  # noqa: E402
from tests.fakes import WIDTH, FakeBox  # noqa: E402

# Haru is Justice and Renoa is Void, and these two cards are otherwise identical: one Action Point, an
# Attack, exactly "100% Damage". So only a weakness read off the screen can order them.
ATTACK = "Anchor"
VOID_ATTACK = "Annihilation Shot"
BIG_ATTACK = "Charge Launcher"
# A Status Ailment that buffs the enemies when played, so the picker neither plays it nor clears it.
AILMENT = "Horrifying Memory"
# A neutral 1-point Skill that only shields.
SHIELD = "Barrier Utilization"
# One Ego of each kind, as the planner would have read them off their previews.
GUARD_EGO = ego.Ego("Legato of Faith", frozenset({ego.GUARD}), "")
STRIKE_EGO = ego.Ego("Execution", frozenset({ego.STRIKE}), "")
SETUP_EGO = ego.Ego("Tactical Command", frozenset({ego.SETUP}), "")
HEALING_SETUP_EGO = ego.Ego("Vitality Boosting Potion", frozenset({ego.GUARD, ego.SETUP}), "Heal142% 1 Morale for 1turn")
EXHAUST_EGO = ego.Ego("Activate Defense Module", frozenset({ego.SETUP}), "For 1 turn, when a card is Exhausted, 1 Weaken to a random enemy")
# Blazebell's Ego as live OCR read its preview, words run together.
DISCARD_EGO = ego.Ego("Hellfire", frozenset({ego.STRIKE}), "880%Defense-Based Damage and 1 Melting to all enemies Discard all cards inhand except "
                      "for Unique and Bind cards Create 4 Rliie Flame")

# Where the painted enemy stands. Anywhere inside the band the counters are looked for in will do.
ENEMY_AT = (0.50, 0.25)
# The game's check when a turn is ended with a card it would still take, with its Cancel and Confirm buttons.
CARDS_LEFT_PROMPT = (FakeBox("Cards in your hand can still be used.", 0.5, 0.36, width=600),
                     FakeBox("取消", 0.34, 0.60), FakeBox("确认", 0.67, 0.60))


def hand(*names_in_order, keyless=(), at=None):
    """Build a hand the way `_hand_cards` hands one over.

    Args:
        names_in_order: Card names, left to right as they sit on screen.
        keyless: Names whose hotkey the reader failed to pair up, so they cannot be played.
        at: Left edges of the names as screen fractions, for a hand read short of the counter. Spread evenly
            when not given, since only the order matters to a hand read in full.

    Returns:
        A list of hand-card dicts.
    """
    at = at or [0.2 + 0.1 * index for index in range(len(names_in_order))]
    return [{"name": name, "key": None if name in keyless else str(index + 1), "left_x": left_x}
            for index, (name, left_x) in enumerate(zip(names_in_order, at))]


def handlers_of(module):
    """Index a mode's page handlers by name.

    Args:
        module: The upstream mode module whose `PAGE_HANDLERS` list is read.

    Returns:
        A dict of handler name to handler.
    """
    return {getattr(handler, "__name__", None): handler for handler in module.PAGE_HANDLERS}


@contextmanager
def counting(module, name):
    """Count the calls to one function while still letting it do its real work.

    Args:
        module: The module the function is looked up on.
        name: Its name there.

    Yields:
        A list that gains an entry per call.
    """
    real = getattr(module, name)
    calls = []

    def counted(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    setattr(module, name, counted)
    try:
        yield calls
    finally:
        setattr(module, name, real)


class TestChoosing(unittest.TestCase):
    """Which card gets played, given what the turn has already learnt."""

    def test_the_best_card_is_chosen(self):
        chosen = battle.choose(hand(ATTACK, BIG_ATTACK), cards.Board(), set())
        self.assertEqual(chosen["name"], BIG_ATTACK)

    def test_a_refused_card_is_passed_over(self):
        # The game would not play it earlier in this turn, so trying it again only wastes the frame.
        chosen = battle.choose(hand(ATTACK, BIG_ATTACK), cards.Board(), {BIG_ATTACK})
        self.assertEqual(chosen["name"], ATTACK)

    def test_a_card_with_no_hotkey_is_passed_over(self):
        # There is no way to press a key the reader never found.
        chosen = battle.choose(hand(BIG_ATTACK, ATTACK, keyless=(BIG_ATTACK,)), cards.Board(), set())
        self.assertEqual(chosen["name"], ATTACK)

    def test_nothing_left_ends_the_turn(self):
        self.assertIsNone(battle.choose(hand(ATTACK), cards.Board(), {ATTACK}))

    def test_a_hand_of_curses_ends_the_turn(self):
        self.assertIsNone(battle.choose(hand(AILMENT), cards.Board(), set()))

    def test_spare_points_clear_a_card_that_hurts_while_held(self):
        # Live: three Bleeds sat out turn after turn with all three points unspent. Bleed deals damage, so it goes
        # ahead of Parasitic Spores. Abyssal Erosion hurts through its Retain line, but costs 4.
        # Every Curse goes once points are spare, so two Stickiness no longer sit out a turn the game said they could be played in.
        for held, points, cleared in ((("Parasitic Spores", "Bleed"), 3, "Bleed"), (("Abyssal Erosion",), 3, None),
                                      (("Abyssal Erosion",), 4, "Abyssal Erosion"), (("Stickiness", AILMENT), 3, "Stickiness"), (("Overflow",), 2, "Overflow")):
            with self.subTest(held=held, points=points):
                chosen = battle.choose(hand(*held), cards.Board(action_points=points), set())
                self.assertEqual(cleared, chosen and chosen["name"])

    def test_an_empty_hand_ends_the_turn(self):
        self.assertIsNone(battle.choose([], cards.Board(), set()))

    def test_an_invulnerable_enemy_is_not_attacked(self):
        # Damage is wasted while it cannot lose Health, so attacks stay in hand and the turn ends once the shields are played.
        invulnerable = cards.Board(invulnerable=True)
        for held, played in (((ATTACK, BIG_ATTACK), None), ((ATTACK, SHIELD), SHIELD)):
            with self.subTest(held=held):
                chosen = battle.choose(hand(*held), invulnerable, set())
                self.assertEqual(played, chosen and chosen["name"])


class Previewed:
    """A task whose screen shows an Ego's preview card once its key is pressed."""

    def __init__(self, boxes):
        self.boxes = boxes
        self.all_texts = []
        self.width, self.height = 1920, 1080
        self.executor = types.SimpleNamespace(ocr_po_translation=None)
        self.clicked = []

    def send_key(self, key):
        pass

    def sleep(self, seconds):
        pass

    def ocr(self, box=None):
        return self.boxes

    def click_box(self, box):
        self.clicked.append(box)


class TestEgoPlanner(unittest.TestCase):
    """Which Ego a turn fires, from what the screen says about the fight."""

    def test_roles_come_from_the_preview_text(self):
        # Morale's "Damage Amount" is a buff, not damage, which is the misreading that would fire a buff as a strike.
        for text, roles in (("Heal 140% Activate the Retain effect of all of Orlea's cards in hand", {ego.GUARD}),
                            ("Gain 2 Morale and 1 Fortitude for 1 turn", {ego.SETUP}),
                            ("Morale +100% Damage Amount", {ego.SETUP}),
                            ("Deal 300% Damage to all enemies", {ego.STRIKE}),
                            ("Gain 120% Shield. Draw 1 card", {ego.GUARD, ego.SETUP})):
            with self.subTest(text=text):
                self.assertEqual(ego.roles_of(text), roles)

    def test_a_learnt_ego_is_known_to_the_next_run(self):
        # The point of saving them: a restart must not preview every Ego again.
        mark = np.linspace(-1, 1, 128, dtype=np.float32)
        mark /= np.linalg.norm(mark)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(ego, "EGO_FILE", str(Path(folder) / "data" / "egos.json")), \
                mock.patch.object(ego, "_known", None):
            ego.learn(mark, ego.Ego("Legato of Faith", ego.roles_of("Heal 140%"), "Heal 140%"))
            ego._known = None
            self.assertEqual(ego.recall(ego.known(), mark), GUARD_EGO._replace(text="Heal 140%"))

    def test_both_kinds_of_preview_card_read(self):
        # Combatant Egos label their card "Ego Skill" where partners say "Partners". Laid out as Legato of Faith's card measured.
        for label, name in (("Partners", "Legato of Faith"), ("Ego Skil", "Reflection: Zero")):
            with self.subTest(label=label):
                task = Previewed([FakeBox(name, 0.480, 0.479, width=300), FakeBox(label, 0.466, 0.517, width=150),
                                  FakeBox("Heal140%", 0.453, 0.574, width=150), FakeBox("all of Orlea's cards in hand", 0.509, 0.644, width=450),
                                  FakeBox("Wound", 0.587, 0.857), FakeBox("Cancel", 0.105, 0.728)])
                read = ego.identify(task, types.SimpleNamespace(), "F1")
                self.assertEqual((read.name, read.text, read.roles), (name, "Heal140% all of Orlea's cards in hand", {ego.GUARD}))

    def test_a_combatant_card_leaves_out_the_panel_beside_it(self):
        # Live, Charisma of Resolve sat left beside the Ego panel and read with its EP count and Cancel button in the text.
        task = Previewed([FakeBox("Charisma of Resolve", 0.249, 0.479, width=300), FakeBox("Ego Skill", 0.21, 0.518, width=150),
                          FakeBox("450% Defense-Based", 0.237, 0.575, width=250), FakeBox("5", 0.062, 0.634, width=20),
                          FakeBox("Damage to all enemies", 0.24, 0.611, width=300), FakeBox("Create 1 Vulture Ejection", 0.247, 0.644, width=350),
                          FakeBox("'Cancel", 0.113, 0.818, width=120)])
        read = ego.identify(task, types.SimpleNamespace(), "F2")
        self.assertEqual(read.text, "450% Defense-Based Damage to all enemies Create 1 Vulture Ejection")

    def test_two_silver_haired_portraits_are_told_apart(self):
        # Live, Owen's Ego in F3 was recalled as Khalipe's Charisma of Resolve in F2, so it was never previewed.
        frame = pasted("ego_slot_used", *EGO_SLOTS_AT)
        self.assertIsNone(ego.recall([(ego.signature(frame, "F2"), STRIKE_EGO)], ego.signature(frame, "F3")))

    def test_the_first_rule_that_applies_wins(self):
        every = [("F1", GUARD_EGO, True), ("F2", STRIKE_EGO, True), ("F3", SETUP_EGO, True)]
        cases = (
            # (name, slots, banked, after_hit, invulnerable, attacking, boss, fired)
            ("a hit the team cannot take", every, 3, 0.2, False, True, False, "F1"),
            ("a full bar on a healthy team", every, 7, 0.9, False, True, False, "F2"),
            ("a full bar on a hurt team", every, 7, 0.4, False, True, False, "F1"),
            ("a full bar into invulnerability", every[1:], 7, 0.9, True, True, False, "F3"),
            ("invulnerable short of a full bar", every[1:], 3, 0.9, True, True, False, None),
            ("a set-up ahead of the attacks", every, 3, 0.9, False, True, False, "F3"),
            ("no attacks to set up", every, 3, 0.9, False, False, False, None),
            ("a healing set-up on a healthy team", [("F2", HEALING_SETUP_EGO, True)], 3, 0.9, False, True, False, None),
            ("a healing set-up on a hurt team", [("F2", HEALING_SETUP_EGO, True)], 3, 0.4, False, True, False, "F2"),
            ("a boss saving for its strike", [("F2", STRIKE_EGO, False), ("F3", SETUP_EGO, True)], 3, 0.9, False, True, True, None),
            ("an unaffordable guard", [("F1", GUARD_EGO, False), ("F3", SETUP_EGO, True)], 3, 0.2, False, True, False, "F3"),
            ("an Ego never read", [("F1", None, True)], 7, 0.2, False, True, False, None),
        )
        for name, slots, banked, after_hit, invulnerable, attacking, boss, fired in cases:
            with self.subTest(name):
                choice = ego.decide(slots, banked, after_hit, invulnerable, attacking, boss, False)
                self.assertEqual(fired, choice and choice[0])

    def test_a_tinted_badge_fires_only_on_a_bar_that_pays_its_cost(self):
        # Live, Hugo's 5 and Tiphera's 4 were both tinted the green of a reduced cost on 0 EP, and Last Resort was pressed.
        badges = {"F2": "5", "F3": "4"}

        def ocr(left, top, right, bottom, frame=None, frame_processor=None):
            key = next(key for key, at in board.EGO_BADGE_Y.items() if top < at < bottom)
            return [FakeBox(badges[key], board.EGO_BADGE_X, board.EGO_BADGE_Y[key])] if key in badges else []

        # F1's badge does not read, so it is taken at its tint.
        for banked, fired in ((0, set()), (4, {"F1", "F3"}), (5, {"F1", "F2", "F3"})):
            with self.subTest(banked=banked):
                self.assertEqual(fired, ego.payable(types.SimpleNamespace(ocr=ocr), None, board.EGO_KEYS, banked))

    def test_no_ego_fires_ahead_of_a_breakdown_card(self):
        def frame_read(**kwargs):
            raise AssertionError("the Egos were read with a breakdown card still in hand")

        task = types.SimpleNamespace(find_feature=lambda **kwargs: [True], box_of_screen=lambda *box: None, frame=None)
        utils = types.SimpleNamespace(_hand_cards=lambda task: [{"name": "Fear", "key": "1"}, {"name": ATTACK, "key": "2"}])
        with mock.patch.object(ego, "frame_of", frame_read):
            self.assertFalse(ego.take_turn(task, utils, types.SimpleNamespace(ego_fires=0)))

    def test_only_a_steady_ego_the_bar_can_pay_for_is_previewed(self):
        # Live, Rita's 5-cost Hour of Glory was previewed on 2 EP, then the Ego in F2 fired. And a combatant's art sweeping over the panel
        # was read as a new portrait, so a known Ego was previewed again and the covered look saved.
        task = types.SimpleNamespace(find_feature=lambda **kwargs: [True], box_of_screen=lambda *box: None, log_info=lambda message: None)
        utils = types.SimpleNamespace(_hand_cards=lambda task: [])
        portrait, cover = np.array([1.0, 0.0]), np.array([0.0, 1.0])
        previewed = []
        for affordable, looks, expected in (({"F2"}, (portrait, portrait), ["F2"]), (set(), (portrait, portrait), []),
                                            ({"F2"}, (cover, portrait), [])):
            seen = iter(looks)
            with self.subTest(affordable=affordable, covered=looks[0] is cover), \
                    mock.patch.object(ego, "frame_of", lambda task: None), mock.patch.object(board, "banked_points", lambda frame: 2), \
                    mock.patch.object(board, "affordable_egos", lambda task: []), mock.patch.object(ego, "payable", lambda *args: affordable), \
                    mock.patch.object(ego, "known", lambda: []), mock.patch.object(ego, "signature", lambda frame, key: next(seen) if key == "F2" else None), \
                    mock.patch.object(ego, "identify", lambda task, utils, key: previewed.append(key)), \
                    mock.patch.object(ego, "_unread", []), mock.patch.object(ego, "_sighted", {}), \
                    mock.patch.object(board, "team_after_hit", lambda frame: 1.0), mock.patch.object(board, "has_action_points", lambda task: False):
                previewed.clear()
                for _ in looks:
                    ego.take_turn(task, utils, types.SimpleNamespace(ego_fires=0, invulnerable=False, ego_held=False))
                self.assertEqual(expected, previewed)

    def test_an_exhaust_ego_waits_for_a_card_to_exhaust(self):
        # Live, Activate Defense Module fired ahead of the attacks with no Exhaust card in hand, so its Weaken never landed.
        for banked in (3, 7):
            for exhausting, fired in ((False, None), (True, "F1")):
                with self.subTest(banked=banked, exhausting=exhausting):
                    choice = ego.decide([("F1", EXHAUST_EGO, True)], banked, 0.9, False, True, False, exhausting)
                    self.assertEqual(fired, choice and choice[0])

    def test_a_hand_discarding_ego_waits_for_the_attacks(self):
        # A full bar fires its strike at once, and Hellfire would throw away the attacks the turn was about to play.
        for attacking, fired in ((True, None), (False, "F1")):
            with self.subTest(attacking=attacking):
                choice = ego.decide([("F1", DISCARD_EGO, True)], 7, 0.9, False, attacking, False, False)
                self.assertEqual(fired, choice and choice[0])

    def test_a_press_the_game_ignored_does_not_use_up_the_turn(self):
        # Live, F1 pressed while an attack still played left the bar at 3 EP, and the retry that did fire was counted as a second.
        # Each retry costs the turn ~5s, so a second miss ends the Egos for the turn rather than pressing until the cap.
        # Live, the first miss left Last Resort selected, and upstream pressed end turn past it for 20s.
        for ignored, counted, cancels in ((False, [1, 2], 0), (True, [0, ego.FIRES_PER_TURN], 2)):
            with self.subTest(ignored=ignored):
                clicked = []
                task = types.SimpleNamespace(frame=flat(255 if ignored else 0), send_key=lambda key: None, sleep=lambda seconds: None,
                                             log_info=lambda message: None, executor=types.SimpleNamespace(ocr_po_translation=None),
                                             ocr=lambda box=None: [FakeBox("Cancel", 0.105, 0.819)], width=1920, height=1080,
                                             click_box=clicked.append)
                turn = types.SimpleNamespace(ego_fires=0, ego_missed=False)
                fires = []
                for _ in range(2):
                    ego.fire(task, None, turn, "F1", SETUP_EGO, "ahead of the attacks", 3)
                    fires.append(turn.ego_fires)
                self.assertEqual(counted, fires)
                self.assertEqual(cancels, len(clicked))


class TestTurnTracking(unittest.TestCase):
    """Telling a card the game would not play apart from one it did, and both apart from a fresh turn."""

    def test_a_card_still_in_hand_was_refused(self):
        # Counting the whole hand is not enough: a card that draws replaces itself, so the hand size can be
        # unchanged on a card that played perfectly well. How many of that one card are left does answer it.
        self.assertTrue(battle.was_refused(ATTACK, 1, [ATTACK, BIG_ATTACK]))

    def test_a_card_gone_from_hand_was_played(self):
        self.assertFalse(battle.was_refused(ATTACK, 1, [BIG_ATTACK]))

    def test_a_card_that_drew_another_is_not_a_refusal(self):
        self.assertFalse(battle.was_refused(ATTACK, 1, [BIG_ATTACK, AILMENT]))

    def test_another_copy_of_the_same_card_is_not_a_refusal(self):
        # A deck holds several copies of a card, so a hand can too. One of three going down to two is the
        # game accepting it, not refusing it - reading that as a refusal stranded the other two.
        self.assertFalse(battle.was_refused(ATTACK, 3, [ATTACK, ATTACK]))

    def test_the_last_copy_staying_put_is_a_refusal(self):
        self.assertTrue(battle.was_refused(ATTACK, 2, [ATTACK, ATTACK]))

    def test_a_card_that_drew_its_own_copy_was_played(self):
        """Live, Inferno Rhapsody drew another Rhapsody into the hand, and was left for the turn as refused."""
        feed = [FakeBox("Draw 1 card(s)", 0.102, 0.249, width=200), FakeBox("Flame Arts + 1", 0.101, 0.305, width=200),
                FakeBox("Descent +1", 0.093, 0.470, width=200)]
        task = types.SimpleNamespace(width=1920, height=1080, all_texts=feed)
        self.assertEqual(1, battle.draws_shown(task), "the toast had climbed above where a draw still on its way is looked for")
        self.assertFalse(battle.was_refused("Inferno Rhapsody", 1, ["Inferno Rhapsody", "Amp Therapy"], drew=True))

    def test_nothing_attempted_is_not_a_refusal(self):
        self.assertFalse(battle.was_refused(None, 0, [ATTACK]))

    def test_only_a_deal_after_end_turn_is_a_new_turn(self):
        for description, before, after, ended, expected in (
                ("a bigger hand after end turn", 1, 5, True, True),
                ("the same hand", 5, 5, True, False),
                ("a shrinking hand", 5, 4, True, False),
                ("the first frame of a battle", None, 5, False, True),
                # Luke's Stealth Reload adds bullets mid-turn, and Finisher Round counts what the turn has played.
                ("a hand grown by a card mid-turn", 4, 6, False, False),
        ):
            with self.subTest(description):
                self.assertEqual(battle.new_turn(before, after, ended), expected)


class Pressed:
    """A task that records what was sent to the game instead of sending it."""

    def __init__(self, hand_cards, smart=True, action_points=True, egos=(), weakness=None):
        self.hand_cards = hand_cards
        # What a template search for the Attack button finds. Nothing, unless a test puts the button up.
        self.attack_button = None
        self.clicked = []
        self.config = {overrides.SMART_CARD_PLAY: smart}
        # A fresh list per frame, the way `SortieMode.run` rebinds it after every OCR pass.
        self.all_texts = []
        # A flat frame is enough for the readout, which is judged on how much of it is lit, so white reads as
        # points remaining and black as none. The badges are painted on by the same helpers `TestBoard` uses.
        self.frame = flat(255 if action_points else 0)
        self.height, self.width = self.frame.shape[:2]
        # What the Action Point digit reads as when a test gives a count, and nothing otherwise.
        self.points = [FakeBox(str(action_points), 0.508, 0.923)] if type(action_points) is int else []
        if weakness:
            paint_enemy(self.frame, ENEMY_AT[0], ENEMY_AT[1], board.ATTRIBUTE_HUES[weakness])
        paint(self.frame, egos)
        self.keys = []
        self.logged = []
        # Where `_move_and_click` tapped, as screen fractions, and what cropped reads of the hand prompt's counter and hand give.
        self.taps = []
        self.progress = []
        self.prompt_hand = []
        # What each fresh read of the "Not enough AP." toast's region, or of a key's answer, gives in turn. Nothing once they run out.
        self.toasts = []
        # What reads of a key's answer give once the toasts run out. A card lifted to the middle unless a test says the key got nothing.
        self.picked = [FakeBox("Attack", 0.505, 0.593)]
        # What a cropped read of just the hand row gives.
        self.hand_row = []

    def send_key(self, key):
        self.keys.append(key)

    def ocr(self, *region, **kwargs):
        if region == battle.POINTS_DIGIT:
            return self.points
        if region == battle.NO_POINTS_REGION:
            return self.toasts.pop(0) if self.toasts else []
        if region == battle.KEY_ANSWER_REGION:
            return self.toasts.pop(0) if self.toasts else self.picked
        if region == battle.HAND_ROW:
            return self.hand_row
        return self.prompt_hand if region == battle.PROMPT_HAND else self.progress

    def box_of_screen(self, *region):
        return region

    def find_one(self, feature_name=None, box=None):
        return self.attack_button if feature_name == battle.START_ATTACK else None

    def find_feature(self, feature_name=None, box=None):
        # The end-turn button is never up, so the Ego planner leaves these frames to the picker and upstream.
        return []

    def click_box(self, box):
        self.clicked.append(box)

    def sleep(self, seconds):
        pass

    def log_info(self, message):
        self.logged.append(message)


@contextmanager
def upstream(hand_cards, smart=True, action_points=True, egos=(), weakness=None):
    """Stand the two upstream modules up in `sys.modules` so the install has something to patch.

    Args:
        hand_cards: What `_hand_cards` should report.
        smart: What the Smart Card Play setting reads as.
        action_points: Whether the Action Point readout should look lit, or the count its digit reads.
        egos: Slot keys whose cost badge should look affordable.
        weakness: An attribute colour to draw on an enemy's badge, or None for no enemies at all.

    Yields:
        The fake `utils_sortie` module and the task the replacement is called with.
    """
    utils = types.ModuleType("utils")
    utils._get_config_value = lambda task, key, default: task.config.get(key, default)
    utils._simplify_texts = lambda texts: texts
    utils_sortie = types.ModuleType("utils_sortie")
    utils_sortie._hand_cards = lambda task: task.hand_cards
    # The counter, which a test reading the hand short of it sets on the task.
    utils_sortie._read_hand_count = lambda task: getattr(task, "counter", None) or len(task.hand_cards)
    utils_sortie._is_card_name = lambda name: True
    utils_sortie.find_box_at_point = real_sortie.find_box_at_point
    utils_sortie._move_and_click = lambda task, x, y: task.taps.append((round(x, 3), round(y, 3)))
    utils_sortie.name_reads = []
    utils_sortie._hand_card_names = lambda task: utils_sortie.name_reads.append(task.all_texts) or []
    utils_sortie.blind_calls = []
    utils_sortie._try_all_card_keys = lambda task, count: utils_sortie.blind_calls.append(count)
    utils_sortie.offered = []

    def choice(options):
        """Answer the way the real `random` would, recording what it was given to choose between.

        Args:
            options: What is being chosen between.

        Returns:
            One of them. Which one does not matter, but what was on offer does.
        """
        options = list(options)
        utils_sortie.offered.append(options)
        return options[0]

    utils_sortie.random = types.SimpleNamespace(choice=choice, uniform=lambda low, high: low)
    utils_sortie.asked = []

    def handle_battle_page(task):
        """Stand in for upstream's battle frame, putting `random` the questions upstream puts it.

        Asking here rather than afterwards is the point: what matters is what upstream's own call returns
        while the frame is running, not what the stand-in would say once it has been put back.

        Args:
            task: The task the frame is running against.
        """
        utils_sortie.asked.append({"ego": utils_sortie.random.choice(list(board.EGO_KEYS)),
                                   "other": utils_sortie.random.choice(["a", "b"]),
                                   "wait": utils_sortie.random.uniform(0.2, 0.8)})

    utils_sortie.handle_battle_page = handle_battle_page

    def handle_battle_hand_select(task):
        """Stand in for upstream's hand prompt, which clicks a box chosen at random from the hand.

        Args:
            task: The task whose `all_texts` holds the hand.
        """
        task.click_box(utils_sortie.random.choice(task.all_texts))

    utils_sortie.handle_battle_hand_select = handle_battle_hand_select
    utils_sortie.handle_return_to_draw_pile = types.SimpleNamespace(__name__="handle_return_to_draw_pile")
    # The seam edits this list rather than the module attribute, so the fake has to carry one too, with the anchor
    # the fork inserts its own handler in front of.
    utils_sortie.PAGE_HANDLERS = [handle_battle_page, handle_battle_hand_select, types.SimpleNamespace(__name__="handle_center_confirm")]
    saved = {name: sys.modules.get(name) for name in ("utils", "utils_sortie")}
    sys.modules["utils"], sys.modules["utils_sortie"] = utils, utils_sortie
    try:
        yield utils_sortie, Pressed(hand_cards, smart, action_points, egos, weakness)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


class TestInstalling(unittest.TestCase):
    """The patch itself. A replacement that silently fails to install would look exactly like working code."""

    def test_the_blind_fallback_is_replaced(self):
        with upstream(hand(ATTACK)) as (utils_sortie, _):
            battle.install()
            self.assertTrue(getattr(utils_sortie._try_all_card_keys, "_en_picker", False))

    def test_installing_again_does_not_wrap_the_replacement(self):
        with upstream(hand(ATTACK)) as (utils_sortie, _):
            battle.install()
            once = utils_sortie._try_all_card_keys
            battle.install()
            self.assertIs(utils_sortie._try_all_card_keys, once)

    def test_story_leaves_battles_to_auto_unless_it_is_locked(self):
        # Story's own handler only turns the game's Auto on, so a fight with Auto locked waited there for good.
        def handle_battle_auto_check_recording(task):
            return True

        confirm = types.SimpleNamespace(__name__="handle_center_confirm")
        utils_story = types.SimpleNamespace(PAGE_HANDLERS=[handle_battle_auto_check_recording, confirm])
        with upstream(hand(ATTACK)) as (utils_sortie, _):
            battle.install()
            # Story loads after the picker is in, and unseen its end-of-turn check confirmed a turn ended on an unread hand.
            with mock.patch.dict(sys.modules, utils_story=utils_story):
                battle.install()
                for _ in range(2):
                    battle.fight_story_battles()
            gate, picker, prompt, *_ = utils_story.PAGE_HANDLERS
            self.assertEqual([gate, picker, prompt, battle.handle_cards_left, battle.handle_devour_text, confirm], utils_story.PAGE_HANDLERS)
            self.assertIsNot(picker, utils_sortie.handle_battle_page)
            self.assertIsNot(prompt, utils_sortie.handle_battle_hand_select)
            left, top, _, _ = battle.AUTO_SLOT
            # A prompt shades the padlock too dim to read, so the fight has to be remembered from before it. Started on
            # the prompt, there is nothing to remember, and Auto's check would only wait on it.
            task = FakeTask(flat(0))
            for step, (crop, auto_plays) in enumerate((("story_auto_locked_dim", False), ("story_auto_on", True),
                                                       ("story_auto_locked_dim", True), ("story_auto_locked", False),
                                                       ("story_auto_locked_dim", False))):
                with self.subTest(step=step, crop=crop):
                    task.frame = pasted(crop, int(left * 1920), int(top * 1080))
                    self.assertEqual(auto_plays, gate(task))

    def test_chaos_leaves_battles_to_auto_unless_it_is_locked(self):
        # Chaos's Auto handler only turns the game's Auto on, which stays locked below Captain Lv 30, so a locked fight would wait there for good.
        def handle_battle_auto_check(task):
            return True

        crash = types.SimpleNamespace(__name__="handle_battle_crash")
        confirm = types.SimpleNamespace(__name__="handle_center_confirm")
        utils_chaos = types.SimpleNamespace(PAGE_HANDLERS=[crash, handle_battle_auto_check, confirm])
        with upstream(hand(ATTACK)) as (utils_sortie, _):
            utils_sortie.PAGE_HANDLERS.insert(0, types.SimpleNamespace(__name__="handle_battle_crash"))
            battle.install()
            with mock.patch.dict(sys.modules, utils_chaos=utils_chaos):
                battle.install()
                for _ in range(2):
                    battle.fight_chaos_battles()
            gate, picker, prompt, *_ = utils_chaos.PAGE_HANDLERS[1:]
            # Chaos checked for a crash already, so Sortie's check is not run a second time behind the gate.
            self.assertEqual([crash, gate, picker, prompt, battle.handle_cards_left, confirm], utils_chaos.PAGE_HANDLERS)
            self.assertIsNot(picker, utils_sortie.handle_battle_page)
            left, top, _, _ = battle.AUTO_SLOT
            task = FakeTask(flat(0))
            task.hand_cards = []
            # Chaos's prompts shade the padlock less than Story's do, so a shaded frame can be bright enough to pass for a plain one.
            for step, (crop, auto_plays) in enumerate((("chaos_auto_locked_shaded", False), ("chaos_auto_locked", False),
                                                       ("chaos_auto_locked_shaded", False), ("story_auto_on", True),
                                                       ("chaos_auto_locked_shaded", True), ("chaos_auto_locked", False))):
                with self.subTest(step=step, crop=crop):
                    task.frame = pasted(crop, int(left * 1920), int(top * 1080))
                    self.assertEqual(auto_plays, gate(task))

    def test_chaos_fights_are_installed_with_the_picker(self):
        with mock.patch.object(battle, "_patched", False), mock.patch.object(battle, "register") as register:
            battle.apply()
        self.assertIn(mock.call(battle.fight_chaos_battles), register.call_args_list)

    def test_chaos_auto_check_keeps_the_new_bar_and_the_recorder_for_fights_auto_can_play(self):
        upstream_frames = []

        def handle_battle_auto_check(task):
            upstream_frames.append(task.frame)
            return True

        confirm = types.SimpleNamespace(__name__="handle_center_confirm")
        utils_chaos = types.ModuleType("utils_chaos")
        utils_chaos.handle_battle_auto_check = handle_battle_auto_check
        utils_chaos.PAGE_HANDLERS = [handle_battle_auto_check, confirm]
        recorded, bar_reads = [], []
        with upstream(hand(ATTACK)) as (utils_sortie, _), mock.patch.dict(sys.modules, utils_chaos=utils_chaos), \
                mock.patch.object(analysis, "enabled", return_value=True), mock.patch.object(observe.BURST, "battle_seen"), \
                mock.patch.object(observe, "write", lambda task: recorded.append(task.frame)), \
                mock.patch.object(story, "battle_auto_off", lambda frame: bar_reads.append(frame)):
            # The order the installs run in on every task load: Story's new bar Auto, the picker, the fights, then the recorder.
            for _ in range(2):
                wrap(utils_chaos, "handle_battle_auto_check", story.turning_auto_on, "new bar Auto")
                battle.install()
                battle.fight_story_battles()
                battle.fight_chaos_battles()
                observe.install()
            gate = utils_chaos.PAGE_HANDLERS[0]
            self.assertEqual("handle_chaos_auto", gate.__name__)
            left, top, _, _ = battle.AUTO_SLOT
            task = FakeTask(pasted("story_auto_on", int(left * 1920), int(top * 1080)))
            task.hand_cards, task.trigger_interval = [], 1
            # A fight Auto can play reaches all three as before, and starts no clock for a fight that stops moving on.
            self.assertTrue(gate(task))
            unlocked = task.frame
            self.assertEqual(([unlocked], [unlocked], [unlocked]), (upstream_frames, bar_reads, recorded))
            self.assertFalse(hasattr(task, battle.STALL))
            # A locked fight reaches neither the bar's Auto tap nor the recorder of what Auto plays.
            task.frame = pasted("chaos_auto_locked", int(left * 1920), int(top * 1080))
            self.assertFalse(gate(task))
            self.assertEqual(([unlocked], [unlocked], [unlocked]), (upstream_frames, bar_reads, recorded))

    def test_a_locked_chaos_fight_that_stops_moving_on_stops_the_run(self):
        # With Auto locked nothing else plays the fight, and a battle screen keeps animating, so the stuck clock would never stop it.
        def handle_battle_auto_check(task):
            return True

        utils_chaos = types.SimpleNamespace(PAGE_HANDLERS=[handle_battle_auto_check])
        messages = []
        with upstream(hand(ATTACK)) as (utils_sortie, _), mock.patch.dict(sys.modules, utils_chaos=utils_chaos), \
                mock.patch.object(battle, "give_up", lambda task, message: (messages.append(message), task.disable())):
            utils_sortie._read_hand_count = lambda task: task.counter
            battle.install()
            battle.fight_chaos_battles()
            gate = utils_chaos.PAGE_HANDLERS[0]
            left, top, _, _ = battle.AUTO_SLOT
            task = FakeTask(pasted("chaos_auto_locked", int(left * 1920), int(top * 1080)))
            task.counter, task.disable = 5, mock.Mock()

            def frames(*seconds):
                answers = []
                for second in seconds:
                    with mock.patch("time.monotonic", return_value=second):
                        answers.append(gate(task))
                return answers

            # Frames every 10s. Away from the hand counter nothing counts, however long it lasts.
            self.assertEqual([False] * 10, frames(*range(0, 100, 10)))
            setattr(task, battle.TURN, battle.Turn(5))
            task.counter = None
            self.assertEqual([False] * 20, frames(*range(100, 300, 10)))
            task.counter = 5
            self.assertEqual([False] * 18, frames(*range(300, 480, 10)))
            # Away for longer than a hold or a pause would leave it, the clock starts again.
            self.assertEqual([False] * 18, frames(*range(510, 690, 10)))
            # So does a card played, end turn pressed, or the hand read differently.
            turn = getattr(task, battle.TURN)
            turn.played.append(ATTACK)
            self.assertEqual([False] * 18, frames(*range(690, 870, 10)))
            turn.ended = True
            self.assertEqual([False] * 18, frames(*range(870, 1050, 10)))
            turn.hand.append(ATTACK)
            self.assertEqual([False] * 18, frames(*range(1050, 1230, 10)))
            task.disable.assert_not_called()
            self.assertEqual([True], frames(1230))
            task.disable.assert_called_once_with()
            self.assertEqual([battle.STALL_MESSAGE], messages)
            self.assertIn("Auto locked", battle.STALL_MESSAGE)

    def test_the_chosen_card_gets_its_hotkey_pressed(self):
        with upstream(hand(ATTACK, BIG_ATTACK)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, len(task.hand_cards))
            # Charge Launcher is the better buy, and it is the second card, so key 2 then the confirm.
            self.assertEqual(task.keys, ["2", battle.CONFIRM_KEY])

    def test_an_aimed_card_is_tabbed_onto_the_boss_before_it_is_confirmed(self):
        # Tapping the boss's HP bar never moved the target. Only TAB moves a raised card's reticle, and an enemy with Taunt holds it.
        tab, enter = battle.TAB_KEY, battle.CONFIRM_KEY
        for case, card, rings, keys in (("moved", ATTACK, [0.52, 0.76], ["1", tab, enter]), ("taunt", ATTACK, [0.52, 0.52], ["1", tab, enter]),
                                        ("no target", SHIELD, [0.52, 0.76], ["1", enter])):
            reads = iter(rings)
            with self.subTest(case), upstream(hand(card)) as (utils_sortie, task), \
                    standing_in(board, boss_x=lambda _: 0.76, reticle_x=lambda _: next(reads)):
                battle.install()
                utils_sortie._try_all_card_keys(task, 1)
                self.assertEqual(task.keys, keys)

    def test_a_planned_kill_is_tabbed_onto_its_target_and_not_the_boss(self):
        # The enemy to kill stands at 0.747, its ring about 0.07 further right. The game raises the card on the leftmost enemy.
        tab, enter = battle.TAB_KEY, battle.CONFIRM_KEY
        foes = (0.552, 0.747)
        for case, card, rings, keys, said in (
                ("moved", ATTACK, [0.62, 0.82], ["1", tab, enter], "pressing TAB to move it to the enemy it can kill, marked at 0.747"),
                ("already there", ATTACK, [0.82], ["1", enter], None),
                ("taunt", ATTACK, [0.62, 0.62], ["1", tab, enter],
                 "TAB did not bring the reticle to the enemy it can kill, marked at 0.747, so the card goes to the enemy at 0.620"),
                ("no reticle", ATTACK, [None], ["1", enter], "no reticle read over an enemy"),
                ("a ring over no enemy", ATTACK, [0.33], ["1", enter], "no reticle read over an enemy"),
                ("no target", SHIELD, [0.62, 0.82], ["1", enter], None)):
            reads = iter(rings)
            bosses = []
            with self.subTest(case), upstream(hand(card)) as (_, task), \
                    standing_in(board, boss_x=lambda _: bosses.append(1) or 0.9, reticle_x=lambda _: next(reads)):
                self.assertTrue(battle.play_key(task, "1", card, 0.747, foes))
                self.assertEqual(keys, task.keys)
                self.assertEqual([], bosses)
                if said:
                    self.assertTrue(any(said in line for line in task.logged), task.logged)
                else:
                    self.assertFalse(any("TAB" in line or "reticle" in line for line in task.logged), task.logged)

    def test_a_damage_card_keeps_the_old_wait_after_enter_and_a_skill_leaves_once_resolved(self):
        # The hit a damage card did is learnt from the next frame, which a play resolved 0.5s after Enter could show before the HP drops.
        for card, damage in ((ATTACK, True), (SHIELD, False)):
            now, entered = [100.0], []
            with self.subTest(card), upstream(hand(card)) as (_, task), standing_in(board, boss_x=lambda _: None, reticle_x=lambda _: None), \
                    mock.patch("time.monotonic", side_effect=lambda: now[0]):
                self.assertEqual(damage, bool(cards.features(card).damage))
                pressing = task.send_key
                task.send_key = lambda key, *args: (entered.append(now[0]) if key == battle.CONFIRM_KEY else None, pressing(key, *args))
                task.sleep = lambda seconds: now.__setitem__(0, now[0] + seconds)
                self.assertTrue(battle.play_key(task, "1", card))
                waited = now[0] - entered[0]
                if damage:
                    self.assertGreaterEqual(waited, battle.AFTER_CONFIRM)
                else:
                    self.assertLess(waited, battle.AFTER_CONFIRM)

    def test_a_ring_over_an_enemy_not_read_is_tabbed_past_to_the_kill(self):
        # Two enemies counted, one read: the 30 at 0.566. The game raises the card on the other, at the left, ring at 0.40 over no enemy
        # read. With every enemy read, such a ring is scenery and the card stays where it was raised.
        tab, enter = battle.TAB_KEY, battle.CONFIRM_KEY
        for case, unread, rings, keys, said in (
                ("one not read", True, [0.40, 0.636], ["1", tab, enter],
                 "the reticle is over an enemy not read at 0.400, pressing TAB to move it to the enemy it can kill, marked at 0.566"),
                ("one not read, a ring TAB never moves", True, [0.40, 0.40], ["1", tab, enter], "TAB did not bring the reticle"),
                ("every enemy read", False, [0.40, 0.636], ["1", enter], "no reticle read over an enemy")):
            reads = iter(rings)
            with self.subTest(case), upstream(hand(ATTACK)) as (_, task), standing_in(board, reticle_x=lambda _: next(reads)):
                self.assertTrue(battle.play_key(task, "1", ATTACK, 0.566, (0.566,), unread))
                self.assertEqual(keys, task.keys)
                self.assertTrue(any(said in line for line in task.logged), task.logged)

    def test_a_hand_of_curses_ends_the_turn(self):
        with upstream(hand(AILMENT)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 1)
            self.assertEqual(task.keys, [battle.END_TURN_KEY])

    def test_switching_it_off_hands_back_to_upstream(self):
        with upstream(hand(ATTACK), smart=False) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 4)
            self.assertEqual(task.keys, [])
            self.assertEqual(utils_sortie.blind_calls, [4])

    def test_the_type_label_filter_is_taught_english(self):
        # Upstream's own filter lists only Chinese type labels, so on the Global client every English one
        # reached the hand as a card name.
        with upstream(hand(ATTACK)) as (utils_sortie, _):
            battle.install()
            self.assertFalse(utils_sortie._is_card_name("Basic Attack"))
            self.assertFalse(utils_sortie._is_card_name("Status Ailm"))
            self.assertTrue(utils_sortie._is_card_name(ATTACK))

    def test_upstreams_own_chinese_labels_are_still_excluded(self):
        # The catalog rewrites some English labels into Chinese, and upstream's filter is what catches those.
        # Replacing its filter rather than wrapping it let "技能" and "基础技能" back into the hand.
        with upstream(hand(ATTACK)) as (utils_sortie, _):
            utils_sortie._is_card_name = lambda name: "技能" not in name
            battle.install()
            self.assertFalse(utils_sortie._is_card_name("技能"))
            self.assertFalse(utils_sortie._is_card_name("基础技能"))
            self.assertTrue(utils_sortie._is_card_name(ATTACK))

    def test_the_hand_is_only_read_once_for_one_ocr_pass(self):
        # Upstream reads the hand twice a frame and the picker would make it three. Each read logs a line per
        # box on screen, so on the busiest screen in the game that is the difference worth removing. An empty hand
        # keeps an empty read from adding a crop of the hand row.
        with upstream([]) as (utils_sortie, task):
            battle.install()
            utils_sortie._hand_card_names(task)
            utils_sortie._hand_card_names(task)
            self.assertEqual(len(utils_sortie.name_reads), 1)

    def test_the_next_ocr_pass_reads_the_hand_again(self):
        with upstream([]) as (utils_sortie, task):
            battle.install()
            utils_sortie._hand_card_names(task)
            task.all_texts = []
            utils_sortie._hand_card_names(task)
            self.assertEqual(len(utils_sortie.name_reads), 2)

    def test_an_empty_read_takes_the_hand_row_read_on_its_own(self):
        # Live, holo art hid a raised 0-cost Counterblade from the full frame, so the hand read empty and the
        # bot pressed End Turn on a playable card. A crop of just the row read it at 0.99.
        counterblade, attack = FakeBox("Counterblade", 0.648, 0.762), FakeBox(ATTACK, 0.4, 0.76)
        for description, full, expected in (("empty", [], [counterblade]), ("read", [attack], [attack])):
            with self.subTest(description), upstream(hand(ATTACK)) as (utils_sortie, task):
                utils_sortie._hand_card_names = lambda task_: list(task_.all_texts)
                task.counter, task.all_texts, task.hand_row = 1, full, [counterblade]
                battle.install()
                self.assertEqual(expected, utils_sortie._hand_card_names(task))

    def test_reading_the_hand_does_not_shout_every_box_at_the_log(self):
        # Upstream prints one line per box on screen from inside this read, plus two summaries - a debugging
        # aid for its own region filter, shipped at info level, and about a ninth of a day's log.
        with upstream(hand(ATTACK)) as (utils_sortie, task):
            quiet_read = utils_sortie._hand_card_names

            def noisy_read(task_):
                task_.log_info("  OCR: box one")
                return quiet_read(task_)

            utils_sortie._hand_card_names = noisy_read
            battle.install()
            utils_sortie._hand_card_names(task)
            self.assertEqual([], task.logged)

    def test_a_raised_card_the_game_refuses_at_0_ap_is_tried_once(self):
        # A card read by name sits raised, so it is tried with the readout dark. Once the game says it costs too much, the turn ends.
        with upstream(hand(BIG_ATTACK), action_points=False) as (utils_sortie, task):
            task.toasts = [[FakeBox("Not enough AP.", 0.5, 0.52)]]
            battle.install()
            utils_sortie._try_all_card_keys(task, 1)
            utils_sortie._try_all_card_keys(task, 1)
            self.assertEqual(task.keys, ["1", battle.END_TURN_KEY])

    def test_a_lit_readout_still_plays_a_card(self):
        with upstream(hand(ATTACK, BIG_ATTACK), action_points=True) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(task.keys, ["2", battle.CONFIRM_KEY])

    def test_the_turn_is_planned_against_the_points_the_digit_shows(self):
        # Live, 2 AP was planned as 3: Voluntary Control went first and left 1 for a Mealtime lowered to 2.
        for points, key in ((True, "1"), (2, "2")):
            with self.subTest(points=points), upstream(hand("Distortion: Gear Bag", BIG_ATTACK), action_points=points) as (utils_sortie, task):
                battle.install()
                utils_sortie._try_all_card_keys(task, 2)
                self.assertEqual(task.keys, [key, battle.CONFIRM_KEY])

    def test_a_count_unread_mid_turn_is_planned_as_one_point_first(self):
        # Live, 1 AP left read as nothing, was planned as 3, and Cassius's Cards went ahead of Iceberg Cleave and a free Longsword Slash.
        for cards_in_hand, key in (((ATTACK, BIG_ATTACK), "1"), ((BIG_ATTACK,), "1")):
            with self.subTest(hand=cards_in_hand), upstream(hand(*cards_in_hand)) as (utils_sortie, task):
                battle.install()
                turn = battle.Turn(5)
                turn.played = [SHIELD]
                setattr(task, battle.TURN, turn)
                utils_sortie._try_all_card_keys(task, len(cards_in_hand))
                self.assertEqual(task.keys, [key, battle.CONFIRM_KEY])

    def test_the_attribute_the_enemies_are_weak_to_is_preferred(self):
        with upstream(hand(ATTACK, VOID_ATTACK), weakness="PURPLE") as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            # Renoa's card is the Void one, and it is second in hand, so key 2.
            self.assertEqual(task.keys, ["2", battle.CONFIRM_KEY])

    def test_with_no_enemies_read_the_hand_order_stands(self):
        with upstream(hand(ATTACK, VOID_ATTACK)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY])

    def test_the_weakness_is_read_once_a_turn(self):
        # It describes the fight rather than the frame, it costs a pass over a third of the screen, and a hit
        # landing over an enemy hides its badge for a frame or two.
        with upstream(hand(ATTACK, BIG_ATTACK), weakness="PURPLE") as (utils_sortie, task):
            battle.install()
            with counting(board, "weakness") as reads:
                utils_sortie._try_all_card_keys(task, 2)
                utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(len(reads), 1)

    def test_a_turn_that_reads_no_weakness_says_it_opened_once(self):
        # Live, a turn with no weakness on show logged "turn opens" on every frame, which split one turn into many.
        with upstream(hand(ATTACK, BIG_ATTACK)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(sum(message.startswith("turn opens") for message in task.logged), 1)

    def test_a_fresh_hand_reads_the_weakness_again(self):
        # A new turn can be a new fight, so what the last one saw no longer counts.
        with upstream(hand(ATTACK, BIG_ATTACK), weakness="PURPLE") as (utils_sortie, task):
            battle.install()
            with counting(board, "weakness") as reads:
                utils_sortie._try_all_card_keys(task, 2)
                battle.end_of_turn(task)
                task.hand_cards = hand(ATTACK, BIG_ATTACK, AILMENT)
                utils_sortie._try_all_card_keys(task, 3)
            self.assertEqual(len(reads), 2)

    def test_a_hand_grown_mid_turn_keeps_the_turn_and_its_plays(self):
        with upstream(hand(ATTACK, BIG_ATTACK)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            turn = getattr(task, battle.TURN)
            task.hand_cards = hand(ATTACK, ATTACK, ATTACK)
            utils_sortie._try_all_card_keys(task, 3)
            self.assertIs(getattr(task, battle.TURN), turn)
            self.assertEqual(turn.played, [BIG_ATTACK])

    def test_an_end_turn_upstream_presses_closes_the_turn(self):
        # Upstream ends an empty hand itself, so the card tried last left the hand without the picker seeing it go.
        with upstream(hand(ATTACK)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 1)
            battle.noting_end_of_turn(task)(battle.END_TURN_KEY)
            task.hand_cards = hand(ATTACK, BIG_ATTACK)
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(getattr(task, battle.TURN).last_turn, (ATTACK,))

    def test_a_deal_no_bigger_than_the_hand_left_is_a_new_turn_once_the_hand_emptied(self):
        # Live, a turn ended holding 6 and the next dealt 5, so the deal read as the old turn still going.
        with upstream(hand(ATTACK, BIG_ATTACK, AILMENT)) as (utils_sortie, task):
            battle.install()
            page = handlers_of(utils_sortie)["handle_battle_page"]
            page(task)
            ended = getattr(task, battle.TURN)
            battle.end_of_turn(task)
            task.hand_cards = []
            page(task)
            task.hand_cards = hand(ATTACK, BIG_ATTACK)
            page(task)
            self.assertIsNot(getattr(task, battle.TURN), ended)

    def test_only_a_screen_with_text_on_it_ends_the_turn_when_the_counter_is_gone(self):
        # Live, a hit's WEAK and damage number over a hidden hand were taken as off the battle screen, and the turn ended holding 3 cards.
        for description, screen, shown, back, ends in (
                ("an Ego's cut-in, which blanks the screen", [], [], 3, False),
                ("a hand prompt rising, which hides only the counter", [FakeBox(ATTACK, 0.4, 0.75)], [ATTACK], 3, False),
                ("a hit's numbers, with the same hand back after", [FakeBox("WEAK", 0.5, 0.3)], [], 2, False),
                ("a fight won by a card", [FakeBox("Victory", 0.5, 0.3)], [], 3, True),
        ):
            with self.subTest(description), upstream(hand(ATTACK, ATTACK)) as (utils_sortie, task):
                battle.install()
                page = handlers_of(utils_sortie)["handle_battle_page"]
                page(task)
                before = getattr(task, battle.TURN)
                counter, names, task.all_texts = utils_sortie._read_hand_count, utils_sortie._hand_card_names, screen
                utils_sortie._read_hand_count, utils_sortie._hand_card_names = lambda task: None, lambda task: list(shown)
                page(task)
                utils_sortie._read_hand_count, utils_sortie._hand_card_names, task.all_texts = counter, names, []
                task.hand_cards = hand(*[ATTACK] * back)
                page(task)
                self.assertEqual(getattr(task, battle.TURN) is not before, ends)
                self.assertEqual(ends, before.ended)

    def test_a_battle_keeps_every_play_until_the_next_node(self):
        # Two turns back is still this fight, but upstream counts the next node on leaving the route screen, before its fight opens.
        with upstream(hand(ATTACK)) as (utils_sortie, task):
            battle.install()
            task.node_status = {"node_count": 1}
            for count in (1, 2):
                utils_sortie._try_all_card_keys(task, count)
                battle.end_of_turn(task)
                task.hand_cards = hand(*[ATTACK] * (count + 1))
            utils_sortie._try_all_card_keys(task, 3)
            self.assertEqual((ATTACK, ATTACK), getattr(task, battle.TURN).earlier)
            task.node_status["node_count"] += 1
            utils_sortie._try_all_card_keys(task, 3)
            turn = getattr(task, battle.TURN)
            self.assertEqual(((), ()), (turn.earlier, turn.last_turn))

    def test_the_next_run_on_the_same_node_starts_with_no_plays(self):
        # Every run of a task keeps one start time, so the place repeats. Upstream builds a new status for the next run, whether or
        # not its result page was read and counted the run.
        for counted in (1, 0):
            with self.subTest(counted=counted), upstream(hand(ATTACK)) as (utils_sortie, task):
                battle.install()
                task.start_time = "run"
                task.node_status = {"pass_final_boss_count": 0, "node_count": 1, "total_rounds": 0}
                for count in (1, 2):
                    utils_sortie._try_all_card_keys(task, count)
                    battle.end_of_turn(task)
                    task.hand_cards = hand(*[ATTACK] * (count + 1))
                utils_sortie._try_all_card_keys(task, 3)
                self.assertEqual((ATTACK, ATTACK), getattr(task, battle.TURN).earlier)
                task.node_status = {"pass_final_boss_count": 0, "node_count": 1, "total_rounds": counted}
                utils_sortie._try_all_card_keys(task, 3)
                turn = getattr(task, battle.TURN)
                self.assertEqual(((), ()), (turn.earlier, turn.last_turn))

    def test_a_turn_spares_its_first_frame_for_the_team_read(self):
        # Live, a restart mid-battle never read the team: by the time the read could tap, every turn already had a card in flight.
        with upstream(hand(ATTACK)) as (utils_sortie, task):
            battle.install()
            page = handlers_of(utils_sortie)["handle_battle_page"]
            setattr(task, battle.TEAM_WANTED, True)
            page(task)
            self.assertEqual([], utils_sortie.asked)
            page(task)
            self.assertEqual(1, len(utils_sortie.asked))

    def test_the_next_turn_knows_what_was_kept(self):
        # The Attack was pressed after the last read, so only the Curse was still in hand when the turn ended.
        with upstream(hand(ATTACK, AILMENT)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            battle.end_of_turn(task)
            task.hand_cards = hand(AILMENT, ATTACK, BIG_ATTACK)
            utils_sortie._try_all_card_keys(task, 3)
            self.assertEqual(getattr(task, battle.TURN).kept, (AILMENT,))

    def test_every_copy_of_a_card_gets_played(self):
        # Caught live: a hand of three Escapism played one, read the other two as the game refusing it, and
        # ended the turn with both still sitting there and still playable.
        with upstream(hand(ATTACK, ATTACK)) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            task.hand_cards = hand(ATTACK)
            utils_sortie._try_all_card_keys(task, 1)
            self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY, "1", battle.CONFIRM_KEY])

    def test_a_read_that_lost_cards_since_the_last_play_waits_a_frame(self):
        # Live, Rhythm's hit still played over the hand after its key. The read caught Call & Response alone, which was played, and the
        # Encore that would have procced the Rhythm was passed by.
        with upstream(hand("Rhythm", "Encore", "Call & Response", "Rhythm")) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 4)
            pressed = list(task.keys)
            task.hand_cards = hand("Call & Response", at=[0.5])
            for _ in range(battle.SETTLE_WAIT):
                utils_sortie._try_all_card_keys(task, 3)
            self.assertEqual(pressed, task.keys)
            # A read that never fills back in is played on regardless.
            utils_sortie._try_all_card_keys(task, 3)
            self.assertEqual(len(pressed) + 2, len(task.keys))

    def test_a_draw_on_its_way_to_the_hand_waits_a_frame(self):
        # Live, a key pressed under "Draw 2 card(s)" landed after the draw had shifted the hand, and played Multishot for Quiver Reload.
        with upstream(hand(ATTACK, BIG_ATTACK)) as (utils_sortie, task):
            task.all_texts = [FakeBox("Draw 2 card(s)", 0.104, 0.416)]
            battle.install()
            for _ in range(battle.SETTLE_WAIT):
                utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual([], task.keys)
            # A toast that never clears is played on regardless.
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(2, len(task.keys))

    def test_a_card_the_game_cannot_afford_is_left_on_its_key(self):
        # Live, each unaffordable key was confirmed and waited on. The toast is enough to move to the next card, and so is a key
        # to a lowered card, which lifts nothing and puts up no toast. That one was confirmed into nothing and retried, ~4s a press.
        silent = [[]] * round(battle.PICKED_WAIT / battle.TOAST_POLL)
        for answer in ([[FakeBox("Not enough AP.", 0.502, 0.501)]], silent):
            with self.subTest(toast=bool(answer[0])), upstream(hand(ATTACK, BIG_ATTACK)) as (utils_sortie, task):
                task.toasts = list(answer)
                battle.install()
                utils_sortie._try_all_card_keys(task, 2)
                utils_sortie._try_all_card_keys(task, 2)
                self.assertEqual(task.keys, ["2", "1", battle.CONFIRM_KEY])

    def test_a_play_resolves_once_the_card_is_down_and_the_hand_reads_the_same_twice(self):
        # Upstream slept a flat 2s after every Enter. Leaving while the card is up, or past 2s, is what this pins.
        up, a, ab = [FakeBox("Attack", 0.505, 0.593)], [FakeBox("Anchor", 0.3, 0.75)], [FakeBox("Anchor", 0.3, 0.75), FakeBox("Slash", 0.5, 0.75)]
        cap = round(battle.AFTER_CONFIRM / battle.TOAST_POLL)
        for why, reads, polls in (
            ("the card is still up", [up, up, up, ab, ab], 5),
            ("the hand is still being dealt", [a, ab, ab], 3),
            ("the card never comes down", [up] * (cap + 2), cap),
        ):
            with self.subTest(why):
                left = list(reads)
                task = types.SimpleNamespace(width=1920, height=1080, sleep=lambda seconds: None, ocr=lambda *region: left.pop(0))
                battle.resolve(task)
                self.assertEqual(len(reads) - len(left), polls)

    def test_a_lowered_card_costs_what_its_digit_reads(self):
        # Live, "rbidenEctasyofVolence" took the assumed cost of 1, and so read as lowered to 0 for a card at 8.
        task = Pressed([])
        for name, digits, expected in (
                ("rbidenEctasyofVolence", [FakeBox("8", 0.5, 0.5)], 8),
                # A name the data does not know.
                ("Unheard Of", [], cards.ASSUMED_COST),
                # Live, Mutation's free copy read no digit and was taken for 8.
                ("Forbidden: Ecstasy of Violence", [], 0),
        ):
            box = FakeBox(name, 0.7, 0.75)
            reader = types.SimpleNamespace(_hand_card_names=lambda task: [box])
            with self.subTest(name=name, expected=expected), mock.patch.object(board, "cost_lowered", return_value=True):
                task.progress = digits
                [card] = battle.priced(task, reader, [{"name": box.name, "key": "1", "left_x": box.x / task.width}])
                self.assertEqual(expected, cards.price(card))

    def test_a_name_cut_at_the_front_has_its_cost_read_where_the_whole_name_starts(self):
        # Live, "dden: Dispos" put the digit box 5 letters right of the real one, and a free Forbidden: Disposable Ego was taken for 1 AP.
        task = Pressed([])
        box = FakeBox("dden: Dispos", 0.5, 0.75, width=100)
        reader = types.SimpleNamespace(_hand_card_names=lambda task: [box])
        with mock.patch.object(board, "cost_digit", wraps=board.cost_digit) as digit, mock.patch.object(board, "cost_lowered", return_value=False):
            battle.priced(task, reader, [{"name": "Forbidden: Disposable Ego", "key": "1", "left_x": box.x / task.width}])
        self.assertAlmostEqual((box.x - 100 * 5 / 10) / task.width, digit.call_args.args[0])

    def test_a_reading_too_short_for_the_data_is_the_card_the_turn_last_read(self):
        # Live, a crowded hand read Void Fragment as "Void" and "foid", and the free card was never played.
        for name, hand, expected in (
                ("Void", ["Void Fragment", "Strike"], "Void Fragment"),
                ("foid", ["Void Fragment", "Strike"], "Void Fragment"),
                ("Voi", ["Void Fragment"], "Voi"),
                ("Shar", ["Shard:Light", "Shard:Dark"], "Shar"),
                ("Void", ["Strike"], "Void"),
                ("Strike", ["Strike (Cycle)"], "Strike"),
        ):
            with self.subTest(name=name):
                self.assertEqual(expected, battle.remembered(name, hand))

    def test_a_card_read_under_another_spelling_is_not_waited_on(self):
        # Live, ~1 in 4 settle frames waited on a card still in hand under a fuller read, such as "Kyrke" as Kyrken's Apostle.
        for last, now, lost in (
                (["Glacia", "Bloom: Shock"], ["Glacial Iron Fist", "Bloom: Shock"], []),
                (["lce Fra", "Frost Shield"], ["Ice Fragment", "Frost Shield"], []),
                (["Glacial Iron Fist", "Ice Fragment"], ["Glacia"], ["Ice Fragment"]),
                (["Frost Shield", "Ice Fragment"], ["Bloom: Shock"], ["Frost Shield", "Ice Fragment"]),
        ):
            with self.subTest(last=last, now=now):
                turn = battle.Turn(6)
                turn.hand = last
                self.assertEqual(lost, battle.unsettled(turn, now, 6))

    def test_an_unaffordable_card_or_a_crowded_hand_is_not_waited_on(self):
        # A 2-cost Overpower dims with 1 point left and stops reading. A 9-card hand dropped Time Acceleration for good after one frame.
        for count, points, lost in (
                (6, 1, []), (6, 0, []), (6, 2, ["Overpower"]), (6, None, ["Overpower"]),
                (battle.CROWDED_HAND - 1, None, ["Overpower"]), (battle.CROWDED_HAND, None, []),
        ):
            with self.subTest(count=count, points=points):
                turn = battle.Turn(count)
                turn.hand = ["Overpower", "Lashing"]
                self.assertEqual(lost, battle.unsettled(turn, ["Lashing"], count, points=points))

    def test_a_card_still_in_hand_is_not_tried_again(self):
        # The game kept it twice running, so the next frame should reach for the other card instead. A Retrieve the deck read showed
        # sends the card back to hand once, which is one stay more before that.
        for retrieves, frames in ((0, 3), (1, 4)):
            with self.subTest(retrieves=retrieves), upstream(hand(ATTACK, BIG_ATTACK), action_points=3) as (utils_sortie, task), \
                    mock.patch.dict(cards.RETRIEVES, {BIG_ATTACK: retrieves}):
                battle.install()
                for _ in range(frames):
                    utils_sortie._try_all_card_keys(task, 2)
                self.assertEqual(task.keys, ["2", battle.CONFIRM_KEY] * (frames - 1) + ["1", battle.CONFIRM_KEY])

    def test_a_refusal_holds_while_ocr_misreads_the_hand(self):
        # Caught live: a lowered hand read as one card spelled a new way each frame, and as one card then two,
        # while the counter held at four. Each looked like a different card or a new turn, so the same refused
        # key was pressed for over a minute.
        with upstream(hand("Homing Laser L", at=[0.541])) as (utils_sortie, task):
            task.counter = 2
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            utils_sortie._try_all_card_keys(task, 2)
            task.hand_cards = hand(AILMENT, "loming Laser L", at=[0.393, 0.541])
            utils_sortie._try_all_card_keys(task, 2)
            task.hand_cards = hand(AILMENT, "oming Laser L", at=[0.393, 0.541])
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(task.keys, ["2", battle.CONFIRM_KEY, "2", battle.CONFIRM_KEY, battle.END_TURN_KEY])

    def test_text_keyed_past_the_hand_size_is_not_a_card(self):
        # Live: a Bleed tooltip's lines were read as two cards and upstream counted them on to keys 5 and 9.
        read = [{"name": "Magnetic Field", "key": "1", "left_x": 0.259}, {"name": "Damage on", "key": "5", "left_x": 0.5},
                {"name": "Combatants", "key": "5", "left_x": 0.52}, {"name": "Bleed", "key": "9", "left_x": 0.675}]
        with upstream(read) as (utils_sortie, task):
            task.counter = 4
            battle.install()
            self.assertEqual([("Magnetic Field", "1"), ("Bleed", "4")],
                             [(card["name"], card["key"]) for card in utils_sortie._hand_cards(task)])

    def test_a_name_on_two_lines_does_not_double_the_keys(self):
        # Live, as upstream keyed it in a hand of 5: key 5 was pressed for Unity, which sat third.
        read = [{"name": "Strike", "key": "1", "left_x": 0.2422}, {"name": "Flame Dragon Guardian", "key": "3", "left_x": 0.3542},
                {"name": "Unity", "key": "5", "left_x": 0.4688}, {"name": "Attack and Defense", "key": "5", "left_x": 0.4948},
                {"name": "Rapid Fire", "key": "7", "left_x": 0.5786}]
        with upstream(read) as (utils_sortie, task):
            task.counter = 5
            battle.install()
            self.assertEqual("3", next(card["key"] for card in utils_sortie._hand_cards(task) if card["name"] == "Unity"))

    def test_a_name_cut_at_the_front_is_keyed_from_where_the_whole_name_starts(self):
        # Live, "sidual Herb" was read 0.268 into a hand of 8 and keyed 2, though Harmonization: Residual Herb sat first.
        boxes = [FakeBox("sidual Herb", 0.2849, 0.75, width=64), FakeBox("hidden:Guid", 0.6771, 0.75, width=58)]
        read = [{"name": box.name, "key": key, "left_x": box.x / WIDTH} for box, key in zip(boxes, "17")]
        with upstream(read) as (utils_sortie, task), mock.patch.dict(cards.DECK, {"Harmonization: Residual Herb": ""}):
            task.counter = 8
            utils_sortie._hand_card_names = lambda task: boxes
            battle.install()
            self.assertEqual([("sidual Herb", "1"), ("hidden:Guid", "7")], [(card["name"], card["key"]) for card in utils_sortie._hand_cards(task)])

    def test_a_hand_read_short_is_keyed_by_where_each_card_sits(self):
        # The same lowered hand: only the raised fourth card was read, and upstream keyed it 1 - Pulse Fire, which
        # cost the point the turn no longer had. Measured off the capture, Homing Laser L's name starts at 0.705.
        with upstream(hand("Homing Laser L", at=[0.705])) as (utils_sortie, task):
            task.counter = 4
            task.all_texts = [FakeBox("Not enough AP.", 0.5, 0.52)]
            battle.install()
            # Live, a key pressed on the deal's first frame, with 5 of 6 read, played Stealth Reload for Chain Fire.
            utils_sortie._try_all_card_keys(task, 4)
            self.assertEqual([], task.keys)
            utils_sortie._try_all_card_keys(task, 4)
            self.assertEqual(task.keys, ["4", battle.CONFIRM_KEY])

    def test_a_card_ocr_missed_is_tried_before_the_turn_ends(self):
        # Live: the counter read three, OCR read only two status cards at keys 2 and 3, and the turn was ended
        # with Cobalt Light, the unread first card, still in hand and points to spend.
        with upstream(hand(AILMENT, AILMENT, at=[0.468, 0.605])) as (utils_sortie, task):
            task.counter = 3
            battle.install()
            # The turn's first read is short, so it waits a frame for the deal.
            for _ in range(3):
                utils_sortie._try_all_card_keys(task, 3)
            self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY, battle.END_TURN_KEY])

    def test_the_games_out_of_points_toast_ends_the_turn(self):
        # The readout read as lit behind the lowered hand, so only the toast said the turn was spent.
        with upstream(hand(ATTACK, BIG_ATTACK), action_points=True) as (utils_sortie, task):
            task.all_texts = [FakeBox("Not enough AP.", 0.5, 0.52)]
            battle.install()
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(task.keys, [battle.END_TURN_KEY])


class TestCallingBackTheTurn(unittest.TestCase):
    """A hand the game has not raised yet reads as empty, and upstream ends the turn on an empty read."""

    def run_frames(self, *, names, popups):
        """Run one battle frame, then the popup handler on each popup frame after it.

        Args:
            names: The card names the hand read returns on the battle frame.
            popups: How many frames the game's "cards can still be used" check stays up for.

        Returns:
            The task, and what the popup handler returned on each popup frame.
        """
        with upstream([]) as (utils_sortie, task):
            task.counter = 7
            utils_sortie._hand_card_names = lambda _: list(names)
            battle.install()
            handlers = handlers_of(utils_sortie)
            handlers["handle_battle_page"](task)
            answers = []
            for _ in range(popups):
                task.all_texts = list(CARDS_LEFT_PROMPT)
                answers.append(handlers["handle_cards_left"](task))
        return task, answers

    def test_ending_on_an_unread_hand_is_called_back(self):
        task, answers = self.run_frames(names=[], popups=1)
        self.assertEqual(answers, [True])
        self.assertEqual([box.name for box in task.clicked], ["取消"])

    def test_an_end_the_picker_chose_is_left_to_confirm(self):
        task, answers = self.run_frames(names=[ATTACK], popups=1)
        self.assertEqual(answers, [False])
        self.assertEqual(task.clicked, [])

    def test_a_hand_that_never_reads_is_not_called_back_forever(self):
        task, answers = self.run_frames(names=[], popups=battle.CALLBACKS + 1)
        self.assertEqual(answers, [True] * battle.CALLBACKS + [False])

    def test_a_hand_that_read_cards_is_waited_on_before_a_blank_read_ends_the_turn(self):
        # Live, a discard prompt closed with the hand still lowered, and the game ended the turn with no warning.
        with upstream([]) as (utils_sortie, task):
            task.counter = 2
            battle.install()
            battle.turn_of(task, 2).hand = ["Dirge Bullet", "Last-Ditch Assault"]
            page = handlers_of(utils_sortie)["handle_battle_page"]
            for _ in range(battle.SETTLE_WAIT + 1):
                page(task)
            self.assertEqual(len(utils_sortie.asked), 1)

    def test_a_raised_type_label_with_no_name_plays_its_key_instead_of_ending_the_turn(self):
        # Live, a raised The Other Side of Nightmares never read, even in a crop of the hand row, where only its 技能 label did. The turn
        # was ended on it, the game warned, and keys were swept from 1. The label sits under the third card of six.
        for description, row, keys, asked in (("label", [FakeBox("技能", 0.4414, 0.7713)], ["3", battle.CONFIRM_KEY], 0),
                                              ("stray glyph", [FakeBox("Sk", 0.4414, 0.7713)], [], 1)):
            with self.subTest(description), upstream([]) as (utils_sortie, task):
                task.counter, task.hand_row = 6, row
                battle.install()
                handlers_of(utils_sortie)["handle_battle_page"](task)
                self.assertEqual(keys, task.keys)
                self.assertEqual(asked, len(utils_sortie.asked))

    def test_a_blank_read_after_a_play_looks_again_before_ending_the_turn(self):
        # Live, the next card was still rising on the first frame after a play, the turn was ended, and the game warned it could still play.
        rising = FakeBox(ATTACK, 0.4, 0.76)
        for description, after_wait, asked in (("a card rises", [rising], 0), ("still blank", [], 1)):
            with self.subTest(description), upstream([]) as (utils_sortie, task):
                utils_sortie._hand_card_names = lambda task_: list(task_.all_texts)
                task.counter = 1
                task.sleep = lambda seconds: setattr(task, "hand_row", after_wait) if seconds == battle.SECOND_LOOK else None
                battle.install()
                battle.turn_of(task, 1).attempted = ATTACK
                handlers_of(utils_sortie)["handle_battle_page"](task)
                self.assertEqual(asked, len(utils_sortie.asked))
                self.assertEqual([], task.keys)

    def test_an_empty_counter_before_the_deal_does_not_end_the_turn(self):
        # Live, a Story fight opened on 00/10 under the Start Turn banner, and upstream ended its first turn before the cards came.
        for case, ended in (("first turn", None), ("next turn", True), ("cards all played", False)):
            with self.subTest(case), upstream([]) as (utils_sortie, task):
                battle.install()
                if ended is not None:
                    battle.turn_of(task, 3).ended = ended
                handlers_of(utils_sortie)["handle_battle_page"](task)
                self.assertEqual(len(utils_sortie.asked), 0 if ended in (None, True) else 1)

    def test_an_empty_counter_that_outlasts_the_deal_ends_the_turn(self):
        # Live, a turn played its last card with 3 AP left, was taken as ended, and then waited on 00/10 for a deal that never came.
        for case, button, asked in (("player's turn", [True], 1), ("enemy's turn", [], 0)):
            with self.subTest(case), upstream([]) as (utils_sortie, task):
                task.find_feature = lambda **kwargs: button
                battle.install()
                battle.turn_of(task, 3).ended = True
                for _ in range(battle.DEAL_WAIT + 1):
                    handlers_of(utils_sortie)["handle_battle_page"](task)
                self.assertEqual(len(utils_sortie.asked), asked)

    def test_a_raised_card_passed_over_for_cost_is_tried_at_0_ap_without_ending_the_turn(self):
        # Live, Rossweisse's Sword Resonance showed 0 AP against the data's 1, and two Distortion: The Other Side of Nightmares read
        # without their prefix were priced at 1. Each 0 AP turn was ended on a raised card, for the game to warn it could still be played.
        with upstream(hand("Sword Resonance"), action_points=False) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 1)
            self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY])

    def test_unread_keys_are_tried_at_0_ap_once_the_game_says_a_card_plays(self):
        # Live, a crowded hand read only a held Growth Acceleration of 7 cards, and the turn was ended twice over a 0 AP card unread.
        with upstream(hand("Growth Acceleration", at=[0.2]), action_points=False) as (utils_sortie, task):
            task.counter = 3
            battle.install()
            handlers = handlers_of(utils_sortie)
            # The first frame settles a short deal, and the second ends the turn.
            utils_sortie._try_all_card_keys(task, 3)
            utils_sortie._try_all_card_keys(task, 3)
            self.assertEqual(task.keys, [battle.END_TURN_KEY])
            task.all_texts = list(CARDS_LEFT_PROMPT)
            self.assertTrue(handlers["handle_cards_left"](task))
            task.all_texts, task.keys = [], []
            utils_sortie._try_all_card_keys(task, 3)
            self.assertNotIn(battle.END_TURN_KEY, task.keys)
            self.assertTrue(task.keys and task.keys[0].isdigit())

    def test_an_unread_key_goes_before_a_dealt_card_being_cleared(self):
        # Live, Hew went unread at 3 AP and a Distortion: Horrifying Memory was cleared first, leaving too little to play Hew.
        with upstream(hand("Distortion: Horrifying Memory", at=[0.5]), action_points=3) as (utils_sortie, task):
            task.counter = 2
            battle.install()
            # The first frame settles a short deal.
            utils_sortie._try_all_card_keys(task, 2)
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY])

    def test_cards_the_game_refused_are_tried_again_once_it_says_they_play(self):
        # Live, a final boss turn refused every card with all three points to spend, then warned that they could still be played.
        with upstream(hand("Rapid Fire")) as (utils_sortie, task):
            battle.install()
            handlers = handlers_of(utils_sortie)
            for _ in range(battle.REFUSALS + 1):
                utils_sortie._try_all_card_keys(task, 1)
            self.assertEqual(task.keys[-1], battle.END_TURN_KEY)
            task.all_texts = list(CARDS_LEFT_PROMPT)
            self.assertTrue(handlers["handle_cards_left"](task))
            task.all_texts, task.keys = [], []
            utils_sortie._try_all_card_keys(task, 1)
            self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY])
            # Asked once a turn, so a card the game will not take after all cannot hold the turn open.
            task.all_texts = list(CARDS_LEFT_PROMPT)
            self.assertFalse(handlers["handle_cards_left"](task))

    def test_a_hand_still_unread_after_a_callback_has_its_keys_tried(self):
        # Live, a 0 AP card never read over its holographic art, so each callback came back to the same empty hand.
        with upstream([], action_points=False) as (utils_sortie, task):
            task.counter = 4
            battle.install()
            handlers = handlers_of(utils_sortie)
            page, cards_left = handlers["handle_battle_page"], handlers["handle_cards_left"]
            page(task)
            task.all_texts = list(CARDS_LEFT_PROMPT)
            self.assertTrue(cards_left(task))
            task.all_texts = []
            # Key 1 is refused and key 2 plays with the readout dark, so only the card that slid onto key 2 is tried before the warning
            # is asked again: live, the keys after it went on into a hand at 0 AP, 4s each, for 35s.
            toast = [FakeBox("Not enough AP.", 0.5, 0.52)]
            for counter, answers in ((4, [toast, []]), (4, []), (3, [toast, []]), (3, [])):
                task.counter, task.toasts = counter, list(answers)
                page(task)
            self.assertEqual(task.keys, ["1", "2", battle.CONFIRM_KEY, "2"])
            # The next warning picks up where it stopped. Live, a restart from key 1 retried cards the game had already refused.
            task.all_texts = list(CARDS_LEFT_PROMPT)
            self.assertTrue(cards_left(task))
            task.all_texts = []
            for answers in ([toast, []], []):
                task.toasts = list(answers)
                page(task)
            self.assertEqual(task.keys, ["1", "2", battle.CONFIRM_KEY, "2", "3"])
            # Every key tried, so the game's next check is the end of the turn.
            task.all_texts = list(CARDS_LEFT_PROMPT)
            self.assertFalse(cards_left(task))

    def test_a_blind_key_that_plays_tries_the_card_that_slid_onto_it(self):
        # Live, each card played this way went back through end turn and the game's warning, 6.5s a card. At 0 AP that was a run of
        # holographic 0 AP Homing Lasers, one round trip each.
        for points in (True, False):
            with self.subTest(action_points=points), upstream([], action_points=points) as (utils_sortie, task):
                task.counter = 3
                battle.install()
                handlers = handlers_of(utils_sortie)
                page = handlers["handle_battle_page"]
                page(task)
                task.all_texts = list(CARDS_LEFT_PROMPT)
                self.assertTrue(handlers["handle_cards_left"](task))
                task.all_texts = []
                for counter in (3, 2, 1):
                    task.counter = counter
                    page(task)
                self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY] * 3)


class TestEgoChoice(unittest.TestCase):
    """Which Ego skill gets fired. Upstream picks one of the three at random, affordable or not."""

    def fire(self, utils_sortie, task):
        """Run one battle frame and report what it fired, as the frame itself saw it.

        Args:
            utils_sortie: The fake upstream module.
            task: The task the frame runs against.

        Returns:
            What upstream's own `random.choice(["F1", "F2", "F3"])` returned during the frame.
        """
        utils_sortie.PAGE_HANDLERS[0](task)
        return utils_sortie.asked[-1]["ego"]

    def test_an_affordable_ego_is_chosen(self):
        with upstream(hand(ATTACK), egos=("F2",)) as (utils_sortie, task):
            battle.install()
            self.assertEqual(self.fire(utils_sortie, task), "F2")

    def test_only_the_affordable_ones_are_chosen_between(self):
        # Firing one the bar cannot pay for is the defect. Which of the affordable ones goes is still left to
        # chance, so a fight fought twice does not open the same way both times.
        with upstream(hand(ATTACK), egos=("F2", "F3")) as (utils_sortie, task):
            battle.install()
            self.fire(utils_sortie, task)
            self.assertEqual(utils_sortie.offered[0], ["F2", "F3"])

    def test_nothing_affordable_falls_back_to_upstream(self):
        # Upstream fires only when it believes the bar is full, so if no badge reads as affordable the
        # reading is more likely wrong than the game is, and guessing beats refusing to act.
        with upstream(hand(ATTACK), egos=()) as (utils_sortie, task):
            battle.install()
            self.fire(utils_sortie, task)
            self.assertEqual(utils_sortie.offered[0], list(board.EGO_KEYS))

    def test_every_other_random_choice_is_left_alone(self):
        with upstream(hand(ATTACK), egos=("F1",)) as (utils_sortie, task):
            battle.install()
            utils_sortie.PAGE_HANDLERS[0](task)
            self.assertEqual(utils_sortie.asked[-1]["other"], "a")
            self.assertEqual(utils_sortie.asked[-1]["wait"], 0.2)


class TestStartingTheFight(unittest.TestCase):
    """A fight entered from a Sortie event opens on an Attack button, and upstream's Sortie frame waited on it forever."""

    def test_the_attack_button_is_pressed_before_upstream_waits(self):
        with upstream(hand(ATTACK)) as (utils_sortie, task):
            task.attack_button = types.SimpleNamespace(confidence=0.99)
            battle.install()
            self.assertTrue(utils_sortie.PAGE_HANDLERS[0](task))
            self.assertEqual(task.clicked, [task.attack_button])
            self.assertEqual(utils_sortie.asked, [])

    def test_upstreams_template_matches_the_global_button(self):
        # The template was cut from the Chinese client. `attack_button.png` is `START_ATTACK_REGION` cut out of
        # a Global frame, and the framework's default cutoff is 0.8.
        annotations = json.loads((REPO_ROOT / "ok_tasks" / "assets" / "coco_annotations.json").read_text(encoding="utf-8"))
        category = next(c["id"] for c in annotations["categories"] if c["name"] == battle.START_ATTACK)
        found = next(a for a in annotations["annotations"] if a["category_id"] == category)
        image = next(i["file_name"] for i in annotations["images"] if i["id"] == found["image_id"])
        x, y, width, height = found["bbox"]
        template = cv2.imread(str(REPO_ROOT / "ok_tasks" / "assets" / image))[y:y + height, x:x + width]
        region = cv2.imread(str(REPO_ROOT / "tests" / "images" / "attack_button.png"))
        score = cv2.minMaxLoc(cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED))[1]
        self.assertGreaterEqual(score, 0.8)


class TestKits(unittest.TestCase):
    """Rossweisse's Shards, which need the turn and its prompts handled differently, not just the cards ranked differently."""

    # Her hand mid-turn, as a hand prompt reads it.
    SHARDS_AROUND_A_SLASH = (("Shard:Light", 0.25), ("Sword Slash", 0.50), ("Shard:Dark", 0.75))

    def test_the_turn_waits_for_the_shards_to_fuse(self):
        # Upstream ends the turn on an empty read, and the hand reads empty for a second mid-fusion.
        with upstream(hand("Shard:Light", "Sword Slash", "Shard:Dark")) as (utils_sortie, task):
            battle.install()
            page = handlers_of(utils_sortie)["handle_battle_page"]
            utils_sortie._try_all_card_keys(task, 3)
            # The Tassels the Shards made sit in hand with them until they fuse.
            task.hand_cards = hand("Shard:Light", "Sword Tassel", "Shard:Dark")
            # A counter that blanks mid-animation is no reason to wait, and no reason to raise either.
            self.assertFalse(battle.kit_waiting(task, utils_sortie, None))
            page(task)
            task.hand_cards, task.counter = [], 2
            for _ in range(battle.KIT_WAIT - 1):
                page(task)
            self.assertEqual(utils_sortie.asked, [])
            # A fusion that never comes cannot hold the turn for good, past the frames any blank read gets.
            for _ in range(battle.SETTLE_WAIT + 1):
                page(task)
            self.assertEqual(len(utils_sortie.asked), 1)

    def test_a_finale_ends_the_turn_without_the_end_turn_key(self):
        # Live, Reloading ended Anika's turn, and the next deal was played as the same turn, with its plays and enemy reads.
        with upstream(hand("Reloading")) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 1)
            task.hand_cards = hand("Rapid Fire", "Blaster Swing")
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(getattr(task, battle.TURN).last_turn, ("Reloading",))

    def test_a_finale_waits_on_cards_a_read_lost(self):
        # Live, Rapid Fire and Sir Kowalski sat lowered out of the name band for 2s, and Reloading alone ended the turn on two points.
        with upstream(hand("Reloading", "Rapid Fire", "Sir Kowalski")) as (utils_sortie, task):
            battle.install()
            utils_sortie._try_all_card_keys(task, 3)
            task.hand_cards, task.counter, task.keys = hand("Reloading"), 2, []
            for _ in range(battle.KIT_WAIT):
                utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(task.keys, [])
            utils_sortie._try_all_card_keys(task, 2)
            self.assertEqual(task.keys, ["1", battle.CONFIRM_KEY])

    def test_a_hand_prompt_never_gives_up_a_shard(self):
        with upstream(hand(ATTACK)) as (utils_sortie, task):
            battle.install()
            task.all_texts = [FakeBox(name, x, 0.80) for name, x in self.SHARDS_AROUND_A_SLASH]
            handlers_of(utils_sortie)["handle_battle_hand_select"](task)
            self.assertEqual([box.name for box in task.clicked], ["Sword Slash"])

    def test_return_to_draw_pile_passes_over_the_shard_on_the_left(self):
        # Upstream's own handler takes the leftmost card, and the leftmost card is always Shard:Light.
        for description, in_hand, expected in (
                ("a card between the Shards", self.SHARDS_AROUND_A_SLASH, "Sword Slash"),
                # Card text in the same band is not a card, so it must not count as one still to clear.
                ("only the Shards, over their card text", (("Shard:Light", 0.25), ("150% Damage", 0.50), ("Shard:Dark", 0.75)), "Shard:Light"),
        ):
            with self.subTest(description):
                task = Pressed([])
                task.all_texts = [FakeBox("请选择1张要移动至抽牌堆的卡牌", 0.484, 0.111, width=600), *(FakeBox(name, x, 0.80) for name, x in in_hand)]
                with standing_in(task, all_texts=battle.unheld_texts(task)):
                    self.assertTrue(real_sortie.handle_return_to_draw_pile(task))
                self.assertEqual([box.name for box in task.clicked], [expected])


class TestHandPrompt(unittest.TestCase):
    """The prompt that takes cards out of the hand mid-fight, answered against its own counter."""

    # Precision Aim's prompt as it stuck live: upstream tapped "Basi", "Fixer's Approach" and "XAttac" while the counter stayed at 0/1.
    SCREEN = (FakeBox("请选择1张要移动至抽牌堆的卡牌", 0.5, 0.111, width=600), FakeBox("05/10", 0.505, 0.971), FakeBox("Launcher", 0.273, 0.721),
              FakeBox("Basi", 0.27, 0.80), FakeBox("Opening Found", 0.349, 0.765), FakeBox("Hunting Instincts", 0.603, 0.757), FakeBox(AILMENT, 0.73, 0.776))

    def frames(self, *counters, screens=(), played=None, cropped=(), ego=False):
        """Answer the prompt once per counter reading.

        Args:
            counters: What a cropped read of the prompt's counter gives each frame, empty for nothing read, a tuple for more than one box.
            screens: What the full-screen pass reads on the first frames, `SCREEN` for every frame after them.
            played: The card whose key opened the prompt, or None for a turn not tracked.
            cropped: What a read of the hand alone gives.
            ego: Whether `played` is an Ego fired rather than a card.

        Returns:
            The task, with every tap it made.
        """
        with upstream(hand(ATTACK)) as (utils_sortie, task):
            battle.install()
            if played:
                turn = battle.Turn(5)
                setattr(turn, "ego_opened" if ego else "attempted", played)
                setattr(task, battle.TURN, turn)
            for index, counter in enumerate(counters):
                task.all_texts = list(screens[index] if index < len(screens) else self.SCREEN)
                task.progress = [FakeBox(text, 0.5, 0.17) for text in ((counter,) if isinstance(counter, str) else counter) if text]
                task.prompt_hand = list(cropped)
                handlers_of(utils_sortie)["handle_battle_hand_select"](task)
        return task

    def test_it_gives_up_the_curse_and_confirms_only_once_the_counter_moves(self):
        # Live, a stray "1" read beside "0/3" ran into it as "0/31", and a count that high would never be met.
        for counters in (("0/1", "1/1"), (("0/1", "1"), ("1/1", "1"))):
            with self.subTest(counters=counters):
                task = self.frames(*counters)
                self.assertEqual([(0.73, round(0.776 + battle.CARD_BODY, 3)), battle.PROMPT_CONFIRM], task.taps)
                self.assertEqual([], task.clicked, "upstream's random pick never ran")

    def test_the_top_of_the_draw_pile_takes_the_dearest_card_then_the_best_over_the_curse(self):
        # The card comes straight back next turn, so a curse put there is drawn again.
        top = (FakeBox("请选择1张要移动至抽牌堆顶的卡牌", 0.5, 0.111, width=600), *self.SCREEN[1:])
        task = self.frames("0/1", screens=(top,))
        self.assertEqual([(0.349, round(0.765 + battle.CARD_BODY, 3))], task.taps, "Opening Found, the best of the 1-cost cards")
        task = self.frames("0/1", screens=((*top, FakeBox("Relentless Endurance", 0.45, 0.765)),))
        self.assertEqual([(0.45, round(0.765 + battle.CARD_BODY, 3))], task.taps, "Relentless Endurance, the one 2-cost card, though Opening Found rates higher")

    def test_an_upgrade_or_a_kit_buff_is_never_given_up_on_a_tie(self):
        prompt = (FakeBox("请选择1张卡牌", 0.5, 0.111, width=600), FakeBox("04/10", 0.505, 0.971))
        for description, hand, taken in (
            # Live, Adagio's discard rated Exorcist's Formation level with Stroke and G Chord, and took it for being leftmost.
            ("an Upgrade", ("Exorcist's Formation", "Mutation: Forbidden Algorithm", "Stroke", "G Chord"), 0.55),
            # Live, Flower of Devoured Fate's discard rated Strike of Darkness level with the Dark Blade it would boost.
            ("Rei's Strike of Darkness", ("Strike of Darkness", "Dark Blade", "Annihilation Shot", "Annihilation Shot"), 0.40),
        ):
            with self.subTest(description):
                live = (*prompt, *(FakeBox(name, x, 0.80) for name, x in zip(hand, (0.285, 0.40, 0.55, 0.70))))
                task = self.frames("0/1", screens=(live,))
                self.assertEqual([(taken, round(0.80 + battle.CARD_BODY, 3))], task.taps)

    def test_flower_of_devoured_fate_is_fed_a_bullet_first(self):
        # Live, it gave up Predator's Blade and Annihilation Shot every turn, though a bullet fed to it fires and comes back.
        live = (FakeBox("请选择2张卡牌", 0.5, 0.111, width=600), FakeBox("04/10", 0.505, 0.971), FakeBox("Annihilation Shot", 0.285, 0.80),
                FakeBox("Dirge Bullet", 0.40, 0.80), FakeBox("Echo of Sorrow", 0.55, 0.80))
        task = self.frames("0/2", screens=(live,), played="Flower of Devoured Fate")
        self.assertEqual([(0.40, round(0.80 + battle.CARD_BODY, 3))], task.taps)

    def test_flower_of_devoured_fate_keeps_the_bullets_for_last_ditch_assault(self):
        # A bullet fed to it only comes back, while any other card fed to it is one more bullet for Last-Ditch Assault.
        live = (FakeBox("请选择2张卡牌", 0.5, 0.111, width=600), FakeBox("04/10", 0.505, 0.971), FakeBox("Annihilation Shot", 0.285, 0.80),
                FakeBox("Dirge Bullet", 0.40, 0.80), FakeBox("Last-Ditch Assault", 0.55, 0.80))
        task = self.frames("0/2", screens=(live,), played="Flower of Devoured Fate")
        self.assertEqual([(0.285, round(0.80 + battle.CARD_BODY, 3))], task.taps)

    def test_flower_of_devoured_fate_never_takes_last_ditch_assault(self):
        # Live, a discard offered two bullets and Last-Ditch Assault, and took a bullet and then the payoff.
        live = (FakeBox("请选择2张卡牌", 0.5, 0.111, width=600), FakeBox("03/10", 0.505, 0.971), FakeBox("Dirge Bullet", 0.40, 0.80),
                FakeBox("Last-Ditch Assault", 0.55, 0.80))
        task = self.frames("1/2", screens=(live,), played="Flower of Devoured Fate")
        self.assertEqual([(0.40, round(0.80 + battle.CARD_BODY, 3))], task.taps)

    def test_a_pick_to_place_in_hand_takes_the_best_card(self):
        # Live, Nia's Curiosity offered two Amp Therapy and an Inferno Rhapsody, and sat 11s for the stuck-screen fallback's random click.
        offered = [{"name": name, "description": "", "x": x, "y": 0.33} for name, x in (("Amp Therapy", 0.26), ("Amp Therapy", 0.51), ("Inferno Rhapsody", 0.76))]
        # G Chord's pick of a card to proc sat 13s the same way.
        for caption in ("请选择1张放入手牌的卡牌", "→ Select 1 card(s) to place in hand.", "Select 1 additional card(s) to proc."):
            with self.subTest(caption=caption):
                taps = []
                utils = types.SimpleNamespace(recognize_cards=lambda task, page: offered, _move_and_click=lambda task, x, y: taps.append((x, y)))
                task = types.SimpleNamespace(width=1920, height=1080, all_texts=[FakeBox(caption, 0.50, 0.13, width=600)],
                                             log_info=lambda message: None, sleep=lambda seconds: None)
                with mock.patch.object(battle, "frame_of", lambda task: None), mock.patch.object(battle.board, "team_after_hit", lambda frame: 1.0):
                    self.assertTrue(battle.attribute_handler(utils)(task))
                self.assertEqual([(0.76, 0.33)], taps)

    def test_a_pile_prompt_takes_the_best_card_and_confirms_on_its_own_button(self):
        # Live, Joker's grid of the Draw Pile and Discard Pile has no hand counter, so nothing answered it and the fight froze for 80s.
        pile = (FakeBox("请选择1张卡牌", 0.5, 0.111, width=600), FakeBox("Draw Pile or Discard Pile", 0.15, 0.14), FakeBox("Cards", 0.103, 0.27),
                FakeBox("Wild Card", 0.29, 0.27), FakeBox("Iceberg Cleave", 0.66, 0.27), FakeBox("Dice Trick", 0.84, 0.27), FakeBox(AILMENT, 0.11, 0.73))
        task = self.frames("0/1", "1/1", screens=(pile, pile))
        self.assertEqual([(0.84, round(0.27 + battle.CARD_BODY, 3)), battle.PILE_CONFIRM], task.taps)

    def test_an_up_to_exhaust_takes_only_dealt_cards(self):
        # Live, Unity of Attack and Defense's Epiphany Exhausted two Strikes a play, until the Draw Pile was empty.
        caption = FakeBox("请选择至多2张卡牌", 0.5, 0.111, width=600)
        for screen, taps in (((caption, *self.SCREEN[1:]), [(0.73, round(0.776 + battle.CARD_BODY, 3))]), ((caption, *self.SCREEN[1:-1]), [battle.PROMPT_CONFIRM])):
            with self.subTest(taps=taps):
                self.assertEqual(taps, self.frames("0/2", screens=(screen,)).taps)

    def test_a_mental_breakdown_card_is_kept_over_any_other(self):
        # Live, an "up to 3" discard gave up two Impulses, the free cards that end a combatant's Mental Breakdown when played.
        screen = (FakeBox("请选择1张卡牌", 0.5, 0.111, width=600), self.SCREEN[1], FakeBox("Impulse", 0.38, 0.765), FakeBox("Dice Trick", 0.50, 0.765))
        task = self.frames("0/1", screens=(screen,))
        self.assertEqual([(0.50, round(0.765 + battle.CARD_BODY, 3))], task.taps, "Dice Trick, so Impulse stays to be played")

    def test_a_boost_goes_to_the_best_card_it_fits(self):
        # Opening Found rates highest, but Growth Acceleration can only pick Orlea's own cards, and the curse is no boost at all.
        choose = next(text for text in EPIPHANIES["Dark Condensation"] if text.startswith("Choose"))
        cases = (("Growth Acceleration", (*self.SCREEN, FakeBox("Growing Creature", 0.45, 0.765)), 0.45, {}, False),
                 ("Dark Condensation", self.SCREEN, 0.349, {}, False),
                 # Live, a deck holding this Epiphany took its prompt for a discard and kept tapping a Skill the prompt would not take.
                 ("Dark Condensation", self.SCREEN, 0.349, {"Dark Condensation": [choose]}, False),
                 # An Ego opens one too. Live, Field Overview's "apply Linked" gave up the worst card instead.
                 ("Field Overview", self.SCREEN, 0.349, {}, True))
        self.addCleanup(cards.use_deck, {})
        for played, screen, x, deck, ego in cases:
            with self.subTest(played=played, epiphany=bool(deck)):
                cards.use_deck(deck)
                task = self.frames("0/1", screens=(screen,), played=played, ego=ego)
                self.assertEqual([(x, round(0.765 + battle.CARD_BODY, 3))], task.taps)

    def test_a_hand_not_read_yet_is_waited_for(self):
        # Live, the prompt opened on a frame with no card name read, and upstream's random pick gave up an Impulse over the curse.
        task = self.frames("0/1", "0/1", screens=(self.SCREEN[:2],))
        self.assertEqual([(0.73, round(0.776 + battle.CARD_BODY, 3))], task.taps)
        self.assertEqual([], task.clicked, "upstream's random pick never ran")

    def test_a_hand_the_full_screen_pass_misses_is_read_on_its_own(self):
        # Live, Dark Condensation's prompt glowed over Call & Response, and the full-screen pass read no name for 50s of random taps.
        task = self.frames("0/1", screens=(self.SCREEN[:2],), cropped=self.SCREEN[2:])
        self.assertEqual([(0.73, round(0.776 + battle.CARD_BODY, 3))], task.taps)
        self.assertEqual([], task.clicked, "upstream's random pick never ran")

    def test_upstream_takes_over_from_a_counter_that_never_moves_or_never_reads(self):
        # A prompt that ignores every tap must not hold the fight for good.
        for counters, taps in ((("0/1",) * (battle.PROMPT_TAPS + 1), battle.PROMPT_TAPS), (("",), 0)):
            with self.subTest(counters=counters):
                task = self.frames(*counters)
                self.assertEqual(taps, len(task.taps))
                self.assertEqual(1, len(task.clicked))


class TestFightControlsLocked(unittest.TestCase):
    """`fight_controls_locked` tells a crossed-out Fast Forward from an amber or plain grey/white one."""

    @staticmethod
    def placed_corner(name, grey=False, base=None):
        patch = cv2.imread(str(Path(__file__).resolve().parent / "images" / f"{name}.png"))
        if grey:
            patch = cv2.cvtColor(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8) if base is None else base.copy()
        frame[0:patch.shape[0], 1536:1536 + patch.shape[1]] = patch
        return frame

    def test_locked_and_normal_hud_fixtures_read_their_state(self):
        for name, expected in (
            ("fight_hud_locked_1", True),
            ("fight_hud_locked_2", True),
            ("fight_hud_locked_3", True),
            ("fight_hud_normal_1", False),
            ("fight_hud_normal_2", False),
            ("fight_hud_normal_3", False),
        ):
            with self.subTest(fixture=name):
                task = types.SimpleNamespace(frame=self.placed_corner(name))
                self.assertIs(expected, battle.fight_controls_locked(task))

    def test_greyed_normal_hud_black_frame_and_missing_frame_read_not_locked(self):
        cases = (
            ("greyed normal 1", self.placed_corner("fight_hud_normal_1", grey=True)),
            ("all black", np.zeros((1080, 1920, 3), dtype=np.uint8)),
            ("no frame", None),
        )
        for label, frame in cases:
            with self.subTest(case=label):
                task = types.SimpleNamespace(frame=frame)
                self.assertFalse(battle.fight_controls_locked(task))

    def _battle_setup(self, utils_sortie, task):
        """Wire upstream's page handler to drive the installed card picker and track disable calls."""
        def handle_battle_page(running):
            utils_sortie._try_all_card_keys(running, utils_sortie._read_hand_count(running))
            return True

        def handle_battle_hand_select(running):
            return False

        utils_sortie.handle_battle_page = handle_battle_page
        utils_sortie.handle_battle_hand_select = handle_battle_hand_select
        utils_sortie.PAGE_HANDLERS[0] = handle_battle_page
        utils_sortie.PAGE_HANDLERS[1] = handle_battle_hand_select
        task.disabled = False
        task.disable = lambda: setattr(task, "disabled", True)
        task.auto_clicks = 0
        task.end_turn_clicks = []
        task.click_box = lambda box: task.end_turn_clicks.append(box)
        task.find_feature = lambda feature_name, box=None: [FakeBox("finishturn", 0.92, 0.88)] if feature_name == ego.FINISH_TURN else []

    def test_locked_fight_stops_sortie_chaos_and_story_at_30s_with_no_input(self):
        expected = ("Stopped: the game has locked this fight's controls (Fast Forward crossed out, no key hints) for 30s. "
                    "The game does this while one of its tutorials is unfinished or after an in-game download. "
                    "Close the game and start it again, and finish any tutorial the game shows by its own steps before the next fight.")
        for mode, fixture in (("sortie", "fight_hud_locked_1"), ("chaos", "fight_hud_locked_2"), ("story", "fight_hud_locked_3")):
            with self.subTest(mode=mode, fixture=fixture):
                messages = []
                with upstream(hand(ATTACK)) as (utils_sortie, task), \
                        mock.patch.object(battle, "give_up", lambda running, message: (messages.append(message), running.disable())):
                    self._battle_setup(utils_sortie, task)
                    auto_check = lambda running: setattr(running, "auto_clicks", running.auto_clicks + 1) or True
                    auto_check.__name__ = "handle_battle_auto_check"
                    utils_story = types.SimpleNamespace(PAGE_HANDLERS=[auto_check])
                    utils_chaos = types.SimpleNamespace(PAGE_HANDLERS=[auto_check])
                    with mock.patch.dict(sys.modules, utils_story=utils_story, utils_chaos=utils_chaos):
                        battle.install()
                        battle.fight_story_battles()
                        battle.fight_chaos_battles()
                    chain = {"sortie": [handlers_of(utils_sortie)["handle_battle_page"]],
                             "story": utils_story.PAGE_HANDLERS,
                             "chaos": utils_chaos.PAGE_HANDLERS}[mode]
                    task.frame = self.placed_corner(fixture, base=task.frame)
                    stopped_at = None
                    for second in range(32):
                        with mock.patch("time.monotonic", return_value=float(second)):
                            for handler in chain:
                                if handler(task):
                                    break
                        if task.disabled:
                            stopped_at = second
                            break
                    self.assertEqual(30, stopped_at)
                    self.assertEqual([expected], messages)
                    self.assertEqual([], task.keys)
                    self.assertEqual([], task.taps)
                    self.assertEqual([], task.end_turn_clicks)
                    self.assertEqual(0, task.auto_clicks)

    def test_locked_for_20s_then_normal_resets_clock_and_plays_cards(self):
        messages = []
        with upstream(hand(ATTACK)) as (utils_sortie, task), \
                mock.patch.object(battle, "give_up", lambda running, message: (messages.append(message), running.disable())):
            self._battle_setup(utils_sortie, task)
            battle.install()
            page = handlers_of(utils_sortie)["handle_battle_page"]
            base_frame = task.frame.copy()
            task.frame = self.placed_corner("fight_hud_locked_1", base=base_frame)
            for second in range(21):
                with mock.patch("time.monotonic", return_value=float(second)):
                    page(task)
            self.assertFalse(task.disabled)
            self.assertEqual([], task.keys)
            self.assertEqual([], messages)
            task.frame = self.placed_corner("fight_hud_normal_1", base=base_frame)
            with mock.patch("time.monotonic", return_value=21.0):
                page(task)
            self.assertFalse(task.disabled)
            self.assertEqual(["1", "enter"], task.keys)
            self.assertEqual([], messages)
            # Locked again for 20s after the normal frame must start a fresh clock and not stop early.
            task.keys.clear()
            task.frame = self.placed_corner("fight_hud_locked_1", base=base_frame)
            for second in range(22, 43):
                with mock.patch("time.monotonic", return_value=float(second)):
                    page(task)
            self.assertFalse(task.disabled)
            self.assertEqual([], task.keys)
            self.assertEqual([], messages)

    def test_locked_fight_stops_at_30s_before_stall_clicks_end_turn_at_90s(self):
        for mode, fixture in (("sortie", "fight_hud_locked_1"), ("chaos", "fight_hud_locked_2")):
            with self.subTest(mode=mode, fixture=fixture):
                messages = []
                stall_handler = stall.recovering(lambda running: False)
                with upstream(hand(ATTACK)) as (utils_sortie, task), \
                        mock.patch.object(battle, "give_up", lambda running, message: (messages.append(message), running.disable())), \
                        mock.patch.object(stall, "give_up", lambda running, message: (messages.append(message), running.disable())):
                    self._battle_setup(utils_sortie, task)
                    auto_check = lambda running: setattr(running, "auto_clicks", running.auto_clicks + 1) or True
                    auto_check.__name__ = "handle_battle_auto_check"
                    utils_chaos = types.SimpleNamespace(PAGE_HANDLERS=[auto_check])
                    with mock.patch.dict(sys.modules, utils_chaos=utils_chaos):
                        battle.install()
                        battle.fight_chaos_battles()
                    battle_chain = [handlers_of(utils_sortie)["handle_battle_page"]] if mode == "sortie" else utils_chaos.PAGE_HANDLERS
                    chain = [stall_handler, *battle_chain]
                    task.frame = self.placed_corner(fixture, base=task.frame)
                    start_wall = 1000.0
                    setattr(task, stuck.CLOCK, start_wall)
                    stopped_at = None
                    for second in range(96):
                        with mock.patch("time.monotonic", return_value=float(second)), \
                                mock.patch("time.time", return_value=start_wall + second):
                            for handler in chain:
                                if handler(task):
                                    break
                        if task.disabled:
                            stopped_at = second
                            break
                    self.assertEqual(30, stopped_at)
                    self.assertEqual(1, len(messages))
                    self.assertIn("Fast Forward crossed out, no key hints", messages[0])
                    self.assertEqual([], task.end_turn_clicks)
                    self.assertEqual([], task.keys)
                    self.assertEqual(0, task.auto_clicks)

    def test_non_fight_chaos_screen_with_crossed_out_fast_forward_never_stops_and_falls_through(self):
        # Chaos draws crossed-out Fast Forward and the Auto padlock on non-fight screens too (shop, map, rewards),
        # where no N/10 hand counter reads; controls_locked_wait must let those frames pass to later handlers.
        messages = []
        next_hits = [0]
        with upstream([]) as (utils_sortie, task), \
                mock.patch.object(battle, "give_up", lambda running, message: (messages.append(message), running.disable())):
            self._battle_setup(utils_sortie, task)
            utils_sortie._read_hand_count = real_sortie._read_hand_count

            def handle_battle_page(running):
                count = utils_sortie._read_hand_count(running)
                if count is None:
                    return False
                utils_sortie._try_all_card_keys(running, count)
                return True

            utils_sortie.handle_battle_page = handle_battle_page
            utils_sortie.PAGE_HANDLERS[0] = handle_battle_page
            auto_check = lambda running: setattr(running, "auto_clicks", running.auto_clicks + 1) or True
            auto_check.__name__ = "handle_battle_auto_check"

            def handle_next(running):
                next_hits[0] += 1
                return True

            utils_chaos = types.SimpleNamespace(PAGE_HANDLERS=[auto_check, handle_next])
            with mock.patch.dict(sys.modules, utils_chaos=utils_chaos):
                battle.install()
                battle.fight_chaos_battles()
            task.frame = self.placed_corner("fight_hud_locked_2")
            task.all_texts = [FakeBox("Shop", 0.12, 0.05), FakeBox("Leave", 0.85, 0.92)]
            for second in range(32):
                with mock.patch("time.monotonic", return_value=float(second)):
                    for handler in utils_chaos.PAGE_HANDLERS:
                        if handler(task):
                            break
                if task.disabled:
                    break
            self.assertFalse(task.disabled)
            self.assertEqual([], messages)
            self.assertEqual([], task.keys)
            self.assertEqual([], task.taps)
            self.assertEqual([], task.end_turn_clicks)
            self.assertEqual(0, task.auto_clicks)
            self.assertEqual(32, next_hits[0])


if __name__ == "__main__":
    unittest.main()
