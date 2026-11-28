"""Check what the picker manages to read off a battle screen.

Two kinds of fixture sit behind this. The cut-outs are real pixels and pin the colour thresholds: the Action
Point readouts are deliberately the hardest pair the captures offer, the zero with the most background
bleeding into it and the lowest positive reading seen, so anything that closes that gap fails here first.
The painted frames pin the geometry, where what matters is the size and placement rather than the exact
colour - and `enemy_instinct` is there so the sizes are held to what the game draws and not to what the
painter draws.
"""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import board, boss  # noqa: E402
from src.en.battle import PARTY  # noqa: E402
from tests.fakes import FakeBox  # noqa: E402

IMAGES = REPO_ROOT / "tests" / "images"
WIDTH, HEIGHT = 1920, 1080

# Where each cut-out sat in the frame it came from. The readings are all in fractions of the frame, so a crop
# only means what it meant once it is back at the size and place it was cut from. `enemy_instinct` is one
# enemy of `battle_000`, counter and attribute badge together. `attack_flash` is the magenta burst thrown up
# by a hit landing in `battle_003`, which is square enough and large enough to pass everything but the height.
ENEMY_AT = (1238, 203)
FLASH_AT = (1000, 454)
# The Sortie battle panels, cut from the user's 1080p captures: the EP bar holding 6 of 7, the team HP bar with the next hit
# taking it to about 36%, and the band of enemy statuses with and without the Absolute Invincibility badge.
EP_BAR_AT = (30, 830)
EGO_SLOTS_AT = (100, 740)
TEAM_BAR_AT = (40, 30)
STATUSES_AT = (1270, 190)
# A boss with two summoned minions, their HP numbers where OCR reads them, and a magenta tentacle that passes for a counter.
SUMMONED_AT = (820, 80)
SUMMONED_HEALTH = (("1179", 0.725, 0.108), ("253", 0.535, 0.444), ("206", 0.910, 0.444))
# A boss with two marked minions and an unmarked one beside it, cut from a 1080p frame of a Lv.80 Sortie fight.
WARD_AT = (930, 140)
WARD_HEALTH = (("9312", 0.709, 0.154), ("659", 0.907, 0.239), ("445", 0.590, 0.383), ("643", 0.803, 0.383))
# A raised attack card's reticle in each of its two colours, cut with the enemy behind it, and the x of that enemy's HP number.
RETICLES = (("reticle_white", (894, 395), 0.522), ("reticle_cyan", (1128, 402), 0.642))
# Round scenery Hough takes for a reticle with no card raised: a rock creature's body and a spider's, cut where each stood.
RETICLE_SCENERY = (("reticle_scenery_rock", (1080, 421)), ("reticle_scenery_spider", (1468, 452)))
# The hint a raised card shows for Enter and ESC, cut over a light scene from another frame than the hint it is matched against.
CARD_RAISED_AT = (0, 930)
# The two Weakness badges on the Sortie boss select screen, Shadow Collector's Passion and Cold, Sweet Dream's Void.
BOSS_BADGES_AT = (820, 785)
# Upstream's boss entries for that screen, at the points it reads each name from.
BOSSES = [{"name": "Shadow Collector", "x": 0.358, "y": 0.706}, {"name": "Cold, Sweet Dream", "x": 0.641, "y": 0.706}]


def fixture(name):
    """Load one of the cut-outs.

    Args:
        name: The file's base name.

    Returns:
        The image as the framework hands frames over, in BGR.
    """
    return cv2.imread(str(IMAGES / f"{name}.png"))


class FakeTask:
    """A task holding one frame, which is all the board reading needs."""

    def __init__(self, frame):
        self.frame = frame
        self.height, self.width = frame.shape[:2]


def flat(value):
    """Build a frame of one brightness, for testing the reading rather than the game.

    Args:
        value: The grey level to fill it with.

    Returns:
        A full-size frame.
    """
    return np.full((HEIGHT, WIDTH, 3), value, dtype=np.uint8)


def pasted(name, left, top):
    """Put a cut-out back into a full frame at the place it came from.

    Args:
        name: The file's base name.
        left: Where its left edge sat.
        top: Where its top edge sat.

    Returns:
        A full-size frame, black apart from the cut-out.
    """
    patch = fixture(name)
    frame = flat(0)
    height, width = patch.shape[:2]
    frame[top:top + height, left:left + width] = patch
    return frame


class TestLitFraction(unittest.TestCase):
    """The measurement itself, on the readouts as they really appear."""

    def test_a_zero_is_mostly_dark(self):
        self.assertLess(board.lit_fraction(fixture("action_points_none")), board.LIT_ENOUGH)

    def test_a_positive_reading_is_mostly_lit(self):
        self.assertGreater(board.lit_fraction(fixture("action_points_some")), board.LIT_ENOUGH)

    def test_the_two_are_not_close(self):
        # The digit is drawn bright blue when there are points to spend and thin grey when there are none, so
        # the gap is a property of the game's own rendering rather than a threshold tuned onto noise.
        dark = board.lit_fraction(fixture("action_points_none"))
        lit = board.lit_fraction(fixture("action_points_some"))
        self.assertGreater(lit - dark, 0.05)


class TestActionPoints(unittest.TestCase):
    """The answer the planner actually asks for."""

    def test_an_unlit_readout_means_no_points_left(self):
        self.assertFalse(board.has_action_points(FakeTask(flat(0))))

    def test_a_lit_readout_means_points_remain(self):
        self.assertTrue(board.has_action_points(FakeTask(flat(255))))

    def test_a_frame_that_is_missing_is_not_an_answer(self):
        # `task.frame` is None while capture is between frames, and guessing "no points" there would end a
        # turn that had not finished.
        self.assertTrue(board.has_action_points(FakeTask.__new__(FakeTask)))


def paint(frame, slots):
    """Colour the Ego cost badges of the named slots the blue the game uses for an affordable one.

    Args:
        frame: The frame to draw on.
        slots: The slot keys to light up.

    Returns:
        The frame, for chaining.
    """
    height, width = frame.shape[:2]
    for slot in slots:
        left, top, right, bottom = board.box_around(board.EGO_BADGE_X, board.EGO_BADGE_Y[slot],
                                                    board.EGO_BADGE_HALF)
        frame[int(top * height):int(bottom * height), int(left * width):int(right * width)] = (230, 150, 60)
    return frame


class TestEgoBadges(unittest.TestCase):
    """Which Ego skills the EP bar can actually pay for, read off the badge beside each one."""

    def test_a_badge_reads_affordable_only_when_tinted(self):
        # A reduced cost draws the badge yellow-green rather than blue, and that Ego can still be paid for.
        for name, affordable in (("ego_badge_ready", True), ("ego_badge_reduced", True), ("ego_badge_spent", False)):
            with self.subTest(name):
                self.assertEqual(affordable, board.tinted_fraction(fixture(name)) > board.EGO_READY)

    def test_the_slots_that_are_lit_are_the_ones_offered(self):
        task = FakeTask(paint(flat(0), ("F1", "F3")))
        self.assertEqual(board.affordable_egos(task), ["F1", "F3"])

    def test_nothing_lit_offers_nothing(self):
        self.assertEqual(board.affordable_egos(FakeTask(flat(0))), [])

    def test_slots_come_back_in_the_order_they_are_shown(self):
        task = FakeTask(paint(flat(0), ("F3", "F2", "F1")))
        self.assertEqual(board.affordable_egos(task), ["F1", "F2", "F3"])

    def test_no_frame_offers_nothing(self):
        # Firing an Ego blind is what this replaces, so an unreadable frame has to decline rather than guess.
        self.assertEqual(board.affordable_egos(FakeTask.__new__(FakeTask)), [])


class TestHandCosts(unittest.TestCase):
    """The cost a hand card shows once an effect has lowered it."""

    def test_a_hand_card_reads_lowered_only_when_its_digit_is_lit_green(self):
        # The lowest lit green seen, against white digits over the water and the green card frame that most look like one.
        for name, lowered in (("cost_lowered", True), ("cost_white_on_water", False), ("cost_white_on_green", False)):
            with self.subTest(name):
                self.assertEqual(lowered, board.cost_lowered(fixture(name), (0, 0, 1, 1)))


def in_hue(hue, saturation=220, value=220):
    """Build a BGR colour at one hue, the way the game draws its badges.

    Args:
        hue: The OpenCV hue, 0 to 179.
        saturation: How saturated to make it.
        value: How bright to make it.

    Returns:
        The colour as a BGR tuple.
    """
    pixel = np.array([[[hue, saturation, value]]], dtype=np.uint8)
    return tuple(int(channel) for channel in cv2.cvtColor(pixel, cv2.COLOR_HSV2BGR)[0][0])


def paint_enemy(frame, centre_x, centre_y, hue):
    """Draw an enemy's action counter and the attribute badge beside it.

    Args:
        frame: The frame to draw on.
        centre_x: Where the counter sits across the frame.
        centre_y: Where the counter sits down the frame.
        hue: The hue to draw the attribute badge in.

    Returns:
        The frame, for chaining.
    """
    height, width = frame.shape[:2]
    # Sized as the game draws it, since how tall a counter is now decides whether it is one.
    half = int(0.057 * height / 2)
    counter_x, counter_y = int(centre_x * width), int(centre_y * height)
    frame[counter_y - half:counter_y + half, counter_x - half:counter_x + half] = in_hue(170, 230, 200)
    left, top, right, bottom = board.box_around(centre_x + board.WEAKNESS_OFFSET[0],
                                                centre_y + board.WEAKNESS_OFFSET[1], board.WEAKNESS_HALF)
    frame[int(top * height):int(bottom * height), int(left * width):int(right * width)] = in_hue(hue)
    return frame


class TestWeaknessBadges(unittest.TestCase):
    """The attribute an enemy is weak to, read off the badge beside its action counter."""

    def test_the_instinct_badge_is_recognised(self):
        # The one reading confirmed against the game itself.
        self.assertEqual(board.attribute_of(fixture("weakness_instinct")), "Instinct")

    def test_the_other_two_colours_seen_so_far(self):
        self.assertEqual(board.attribute_of(fixture("weakness_order")), "Order")
        self.assertEqual(board.attribute_of(fixture("weakness_void")), "Void")

    def test_a_patch_with_no_badge_in_it_says_nothing(self):
        self.assertIsNone(board.attribute_of(np.full((18, 33, 3), 60, dtype=np.uint8)))

    def test_the_counters_own_magenta_is_not_an_attribute(self):
        # Magenta sits next to red on the hue wheel, so a patch that catches the counter itself - or any of
        # the effects the game draws in that colour - would otherwise read as a confident Passion.
        magenta = np.full((18, 33, 3), in_hue(170, 230, 200), dtype=np.uint8)
        self.assertIsNone(board.attribute_of(magenta))

    def test_a_fight_where_every_enemy_shares_a_weakness(self):
        frame = flat(0)
        paint_enemy(frame, 0.50, 0.25, board.ATTRIBUTE_HUES["ORANGE"])
        paint_enemy(frame, 0.70, 0.30, board.ATTRIBUTE_HUES["ORANGE"])
        self.assertEqual(board.weakness(FakeTask(frame)), "Instinct")

    def test_enemies_that_disagree_give_no_preference(self):
        # The attribute is only ever a tie-break, so a majority would be defensible, but no capture so far
        # shows a mixed fight to check one against. Having no opinion is the answer that cannot be wrong.
        frame = flat(0)
        paint_enemy(frame, 0.50, 0.25, board.ATTRIBUTE_HUES["ORANGE"])
        paint_enemy(frame, 0.70, 0.30, board.ATTRIBUTE_HUES["GREEN"])
        self.assertIsNone(board.weakness(FakeTask(frame)))

    def test_a_magenta_flash_is_not_an_enemy(self):
        # An attack landing throws up a magenta burst the same colour as a counter but many times its size.
        frame = flat(0)
        paint_enemy(frame, 0.50, 0.25, board.ATTRIBUTE_HUES["ORANGE"])
        frame[int(0.30 * HEIGHT):int(0.50 * HEIGHT), int(0.60 * WIDTH):int(0.90 * WIDTH)] = in_hue(170, 230, 200)
        self.assertEqual(len(board.enemy_counters(frame)), 1)

    def test_an_enemy_at_the_frame_edge_is_not_guessed_at(self):
        # Its badge would sit off screen, and sampling what little is left reads as a confident answer about
        # the scenery rather than about an enemy.
        frame = paint_enemy(flat(0), 0.985, 0.30, board.ATTRIBUTE_HUES["ORANGE"])
        self.assertIsNone(board.weakness(FakeTask(frame)))

    def test_no_enemies_found_means_no_preference(self):
        self.assertIsNone(board.weakness(FakeTask(flat(0))))

    def test_no_frame_means_no_preference(self):
        self.assertIsNone(board.weakness(FakeTask.__new__(FakeTask)))


class TestRealEnemies(unittest.TestCase):
    """The same reading against the game's own rendering, which is what the sizes were measured from.

    The painted frames above would still pass if the counter size, the badge offset and the badge size all
    drifted together. These would not, so this is where those four constants are actually held.
    """

    def test_a_real_counter_is_found(self):
        self.assertEqual(len(board.enemy_counters(pasted("enemy_instinct", *ENEMY_AT))), 1)

    def test_a_real_enemy_reads_its_weakness(self):
        self.assertEqual(board.weakness(FakeTask(pasted("enemy_instinct", *ENEMY_AT))), "Instinct")

    def test_the_boss_is_targeted_over_its_summons(self):
        # Live, a fight was lost attacking minions the boss summoned again every turn.
        task = FakeTask(pasted("summoned_minions", *SUMMONED_AT))
        task.all_texts = [FakeBox(text, x, y) for text, x, y in SUMMONED_HEALTH]
        self.assertEqual(0.725, round(board.boss_x(task), 3))

    def test_the_boss_is_targeted_over_an_unmarked_enemy_far_weaker_than_it(self):
        # Live, an unmarked 659 beside a 9312 boss left every attack unaimed. An unmarked enemy close to the boss's HP still leaves it to the game.
        for health, expected in (("659", 0.709), ("4000", None)):
            with self.subTest(health=health):
                task = FakeTask(pasted("boss_with_ward", *WARD_AT))
                task.all_texts = [FakeBox(health if text == "659" else text, x, y) for text, x, y in WARD_HEALTH]
                found = board.boss_x(task)
                self.assertEqual(expected, found if found is None else round(found, 3))

    def test_a_reticle_lines_up_with_its_enemys_health(self):
        for name, at, health in RETICLES:
            with self.subTest(name):
                self.assertAlmostEqual(board.reticle_x(pasted(name, *at)), health, delta=0.01)
        # The same enemies with no card raised.
        self.assertIsNone(board.reticle_x(pasted("summoned_minions", *SUMMONED_AT)))

    def test_round_scenery_is_no_reticle(self):
        for name, at in RETICLE_SCENERY:
            with self.subTest(name):
                self.assertIsNone(board.reticle_x(pasted(name, *at)))
        # Beside a real reticle it no longer makes two rings, so the card can still be aimed.
        name, at, health = RETICLES[0]
        frame = pasted(name, *at)
        scenery, (left, top) = RETICLE_SCENERY[1]
        patch = fixture(scenery)
        frame[top:top + patch.shape[0], left:left + patch.shape[1]] = patch
        self.assertAlmostEqual(board.reticle_x(frame), health, delta=0.01)

    def test_a_reticle_is_over_the_enemy_whose_health_it_lines_up_with(self):
        # Rings and markers measured on saved frames: four common enemies, a boss whose wider bar puts its HP further right, and a ring
        # an Ego drew over the team.
        markers = (0.428, 0.563, 0.694, 0.825)
        for ring, enemy in zip((0.501, 0.633, 0.764, 0.895), markers):
            with self.subTest(ring=ring):
                self.assertEqual(enemy, board.aimed_at(ring, markers))
        self.assertEqual(0.664, board.aimed_at(0.763, (0.664,)))
        self.assertIsNone(board.aimed_at(0.324, (0.687, 0.818)))
        self.assertIsNone(board.aimed_at(0.6, ()))

    def test_a_raised_card_is_told_by_its_key_hint(self):
        self.assertTrue(board.card_raised(pasted("card_raised_hint", *CARD_RAISED_AT)))
        # With no card raised, the Ego slots and the EP bar stand there instead.
        frame = pasted("ego_slot_used", *EGO_SLOTS_AT)
        left, top = EP_BAR_AT
        bar = fixture("ep_bar_six")
        frame[top:top + bar.shape[0], left:left + bar.shape[1]] = bar
        self.assertFalse(board.card_raised(frame))
        self.assertFalse(board.card_raised(flat(0)))
        self.assertFalse(board.card_raised(None))

    def test_a_real_attack_flash_is_not_an_enemy(self):
        # It is the right colour, well over the minimum area and within the squareness band, so the height is
        # the only thing keeping a hit landing from being counted as another enemy.
        self.assertEqual(board.enemy_counters(pasted("attack_flash", *FLASH_AT)), [])


class TestBossWeakness(unittest.TestCase):
    """The Sortie boss pick, against the boss select screen's own badges."""

    def test_each_boss_reads_its_weakness(self):
        # The Passion badge is drawn inside the battle counter's magenta band, so a read that keeps that check loses it.
        # Live, the Order badge was paler than any battle badge and read as no weakness at all.
        for name, expected in (("boss_weakness", ["Passion", "Void"]), ("boss_weakness_order", ["Passion", "Order"])):
            with self.subTest(name=name):
                frame = pasted(name, *BOSS_BADGES_AT)
                self.assertEqual([boss.weakness(frame, entry) for entry in BOSSES], expected)

    def test_the_pick_follows_the_damage_dealers(self):
        frame = pasted("boss_weakness", *BOSS_BADGES_AT)
        # Rei is a Void healer, so does not pull the pick towards the Void boss.
        cases = {("Owen", "Khalipe", "Chizuru"): ["Shadow Collector", "Cold, Sweet Dream"], ("Khalipe", "Chizuru"): ["Cold, Sweet Dream"],
                 ("Owen", "Rei"): ["Shadow Collector"], ("Khalipe",): ["Shadow Collector", "Cold, Sweet Dream"]}
        for party, expected in cases.items():
            with self.subTest(party=party):
                task = FakeTask(frame)
                setattr(task, PARTY, frozenset(party))
                # Handing the candidates straight back shows which bosses the random pick is left choosing between.
                chosen = boss.WeakBoss(type("Candidates", (), {"choice": staticmethod(list)}), task).choice(BOSSES)
                self.assertEqual([entry["name"] for entry in chosen], expected)


class TestFightState(unittest.TestCase):
    """The reads the Ego planner judges a turn on, against the game's own rendering."""

    def test_a_fired_partner_leaves_its_slot_empty(self):
        # Live, the empty frame a fired partner left in F1 was previewed every turn as an Ego that would not read.
        frame = pasted("ego_slot_used", *EGO_SLOTS_AT)
        self.assertEqual([board.ego_in_slot(frame, key) for key in board.EGO_KEYS], [False, True, True])

    def test_the_ep_bar_counts_its_lit_segments(self):
        # The seventh segment is still filling, so this also holds the line between lit and filling.
        self.assertEqual(board.banked_points(pasted("ep_bar_six", *EP_BAR_AT)), 6)

    def test_the_team_bar_says_where_the_next_hit_leaves_it(self):
        self.assertAlmostEqual(board.team_after_hit(pasted("team_bar_hit", *TEAM_BAR_AT)), 0.36, delta=0.02)

    def test_the_invulnerability_badge_is_told_from_other_statuses(self):
        for name, invulnerable in (("enemy_invulnerable", True), ("enemy_statuses", False)):
            with self.subTest(name=name):
                self.assertEqual(board.enemy_invulnerable(pasted(name, *STATUSES_AT)), invulnerable)


if __name__ == "__main__":
    unittest.main()
