"""Check that a card pinned by the user's build preset is the one taken.

The client draws a small orange pin in the top-right corner of any card a build preset names. Nothing in
`ok_tasks/` knows it exists, so the pick has always come down to the priority lists alone.

Every number here was measured off the captured screens rather than guessed. The pin sits a fixed distance
from the card's own type icon, which is the anchor the recognizer already works from, and the two card layouts
in use put it at two different offsets. Sampled at those offsets the pin filled about two thirds of the probe
and an unpinned card none of it, on a glittering screen as well as a plain one, so the threshold sits far from
both.
"""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402

from src.en import epiphany, handlers  # noqa: E402
from src.en.handlers import standing_in  # noqa: E402

from src.en.pins import (  # noqa: E402
    CHOOSERS, DECK_OFFSET, PICK_OFFSET, PROBE, RECOGNIZERS, ROW_OFFSET, install, is_pinned, marked,
    narrowing, only_pinned, probe_box, tagging, taking_marked, taking_on_sight, to_pinned_combatant, without_pinned,
)
from tests.fakes import FakeBox  # noqa: E402

WIDTH, HEIGHT = 1920, 1080
# The orange the pin is drawn in, and a colour from an unpinned card's corner, both sampled from the captures.
PIN_BGR = (41, 120, 239)
PLAIN_BGR = (115, 115, 113)
# Ignition Slash's art under the pin's spot, sampled from a 2026-11-08 run that read it as pinned.
DIM_ORANGE_BGR = (31, 60, 160)
# The card assign screen's three LEVEL tags down the screen, from a 2026-10-25 capture.
ROW_TAGS = (0.3171, 0.5407, 0.7611)


class FakeMatch:
    """A template match, positioned the way `find_feature` reports one, in pixels."""

    def __init__(self, center_x, center_y):
        self.width, self.height = 21, 21
        self.x = center_x - self.width / 2
        self.y = center_y - self.height / 2
        self.confidence = 0.93


class FakeTask:
    """A task holding one frame of a card screen."""

    width, height = WIDTH, HEIGHT

    def __init__(self):
        self.frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
        self.logged = []

    def paint(self, center_x, center_y, colour):
        """Fill a pin-sized patch of the frame.

        Args:
            center_x: Patch centre, in pixels.
            center_y: Patch centre, in pixels.
            colour: The BGR colour to fill it with.
        """
        half = 15
        self.frame[center_y - half:center_y + half, center_x - half:center_x + half] = colour

    def log_info(self, message):
        self.logged.append(message)


def card(center_x, center_y, name="Joker"):
    """Build the card dict the recognizer produces, anchored on its type icon.

    Args:
        center_x: The type icon's centre, in pixels.
        center_y: The type icon's centre, in pixels.
        name: The card's name.

    Returns:
        A dict carrying the feature box the pin is measured from.
    """
    return {"name": name, "x": center_x / WIDTH, "y": center_y / HEIGHT,
            "feature_box": FakeMatch(center_x, center_y)}


def screen_with(pinned, offset):
    """Build a frame where exactly the named cards carry a pin.

    Args:
        pinned: One bool per card, left to right.
        offset: The layout's pin offset.

    Returns:
        A `(task, cards)` pair.
    """
    task = FakeTask()
    cards = []
    for index, is_pin in enumerate(pinned):
        icon_x, icon_y = 400 + index * 320, 424
        cards.append(card(icon_x, icon_y, name=f"card{index}"))
        pin_x = round(icon_x + offset[0] * WIDTH)
        pin_y = round(icon_y + offset[1] * HEIGHT)
        task.paint(pin_x, pin_y, PIN_BGR if is_pin else PLAIN_BGR)
    return task, cards


class TestProbeBox(unittest.TestCase):
    """Where the pin is looked for."""

    def test_sits_at_the_measured_offset_from_the_icon(self):
        # Within a pixel: an odd-sized patch cannot centre exactly on every point, and the pin it sits in
        # is 29 across, so a pixel of slack costs nothing.
        x, y = probe_box(FakeTask(), card(400, 424)["feature_box"], DECK_OFFSET)
        self.assertAlmostEqual(400 + DECK_OFFSET[0] * WIDTH, x + PROBE / 2, delta=1)
        self.assertAlmostEqual(424 + DECK_OFFSET[1] * HEIGHT, y + PROBE / 2, delta=1)

    def test_is_clamped_to_the_frame(self):
        x, y = probe_box(FakeTask(), card(WIDTH - 4, 20)["feature_box"], PICK_OFFSET)
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)
        self.assertLessEqual(x + PROBE, WIDTH)
        self.assertLessEqual(y + PROBE, HEIGHT)


class TestIsPinned(unittest.TestCase):
    """Reading the pin off the frame."""

    def test_reads_a_pin(self):
        task, cards = screen_with([True], DECK_OFFSET)
        self.assertTrue(is_pinned(task, cards[0], DECK_OFFSET))

    def test_reads_a_plain_corner(self):
        task, cards = screen_with([False], DECK_OFFSET)
        self.assertFalse(is_pinned(task, cards[0], DECK_OFFSET))

    def test_reads_the_larger_layout(self):
        task, cards = screen_with([True], PICK_OFFSET)
        self.assertTrue(is_pinned(task, cards[0], PICK_OFFSET))

    def test_a_speck_of_orange_is_not_a_pin(self):
        # Glitter on the Epiphany screen puts a few amber pixels almost anywhere.
        task, cards = screen_with([False], DECK_OFFSET)
        x, y = probe_box(task, cards[0]["feature_box"], DECK_OFFSET)
        task.frame[y:y + 3, x:x + 3] = PIN_BGR
        self.assertFalse(is_pinned(task, cards[0], DECK_OFFSET))

    def test_dim_orange_card_art_is_not_a_pin(self):
        # Read as a pin, it put Ignition Slash ahead of the real pinned cards on an Epiphany and a removal.
        task, cards = screen_with([False], DECK_OFFSET)
        x, y = probe_box(task, cards[0]["feature_box"], DECK_OFFSET)
        task.frame[y:y + PROBE, x:x + PROBE] = DIM_ORANGE_BGR
        self.assertFalse(is_pinned(task, cards[0], DECK_OFFSET))

    def test_declines_without_a_frame(self):
        task, cards = screen_with([True], DECK_OFFSET)
        task.frame = None
        self.assertFalse(is_pinned(task, cards[0], DECK_OFFSET))


class TestOnlyPinned(unittest.TestCase):
    """Narrowing the candidates to the pinned ones."""

    def narrowed(self, pinned):
        """Mark a screen and narrow it.

        Args:
            pinned: One bool per card, left to right.

        Returns:
            The names that survived, and the marks that were recorded.
        """
        task, cards = screen_with(pinned, DECK_OFFSET)
        marked(task, cards, DECK_OFFSET)
        return [c["name"] for c in only_pinned(cards)], [c["pinned"] for c in cards]

    def test_narrowing_keeps_the_pinned_cards_or_the_whole_screen(self):
        """A screen with nothing pinned, or everything pinned, has to be handed over untouched."""
        for description, pinned, expected in (
            ("keeps only the pinned cards", [False, True, True], ["card1", "card2"]),
            ("nothing pinned leaves the list alone", [False, False], ["card0", "card1"]),
            ("everything pinned leaves the list alone", [True, True], ["card0", "card1"]),
        ):
            with self.subTest(description):
                self.assertEqual(expected, self.narrowed(pinned)[0])

    def test_marks_each_card(self):
        self.assertEqual([False, True], self.narrowed([False, True])[1])

    def test_handles_an_empty_screen(self):
        self.assertEqual([], only_pinned([]))

    def test_treats_an_unmarked_card_as_unpinned(self):
        # Cards reach this from paths the marker never wrapped, and those must not all vanish.
        cards = [{"name": "a"}, {"name": "b"}]
        self.assertEqual(cards, only_pinned(cards))


class TestWithoutPinned(unittest.TestCase):
    """Setting the pinned cards aside on a removal."""

    def test_keeps_the_unpinned_cards_or_the_whole_screen(self):
        """With nothing pinned, or everything pinned, there is nothing to set aside, and upstream still needs a card to take."""
        for description, pinned, expected in (
            ("keeps only the unpinned cards", [False, True, False], ["card0", "card2"]),
            ("nothing pinned leaves the list alone", [False, False], ["card0", "card1"]),
            ("everything pinned leaves the list alone", [True, True], ["card0", "card1"]),
            ("an empty screen", [], []),
        ):
            with self.subTest(description):
                task, cards = screen_with(pinned, DECK_OFFSET)
                self.assertEqual(expected, [c["name"] for c in without_pinned(marked(task, cards, DECK_OFFSET))])


class TestTagging(unittest.TestCase):
    """Marking every card a recognizer returns."""

    def test_marks_without_withholding(self):
        # Several callers count what they were handed, so the recognizer itself must never narrow.
        task, cards = screen_with([False, True], DECK_OFFSET)
        wrapped = tagging(lambda task_, **kwargs: cards, DECK_OFFSET)
        got = wrapped(task)
        self.assertEqual(["card0", "card1"], [c["name"] for c in got])
        self.assertEqual([False, True], [c["pinned"] for c in got])

    def test_passes_its_arguments_through(self):
        seen = {}

        def recognise(task_, region=None, page=""):
            seen["region"] = region
            seen["page"] = page
            return []

        tagging(recognise, DECK_OFFSET)(FakeTask(), region=(0.1, 0.2, 0.3, 0.4), page="x")
        self.assertEqual({"region": (0.1, 0.2, 0.3, 0.4), "page": "x"}, seen)

    def test_survives_a_card_with_no_feature_box(self):
        # `handle_stuck_log` builds cards from a different path, so the anchor is not guaranteed.
        wrapped = tagging(lambda task_, **kwargs: [{"name": "odd", "x": 0.5, "y": 0.5}], DECK_OFFSET)
        self.assertEqual([False], [c["pinned"] for c in wrapped(FakeTask())])


class TestNarrowing(unittest.TestCase):
    """Withholding the unpinned cards for the length of one choice."""

    @staticmethod
    def utils_stub(cards):
        """Build a stand-in carrying the recognizer a chooser reads through.

        Args:
            cards: What that recognizer returns.

        Returns:
            A namespace with `recognize_cards_in_deck`.
        """
        return types.SimpleNamespace(recognize_cards_in_deck=lambda *a, **k: cards)

    def test_the_chooser_sees_only_pinned_cards(self):
        task, cards = screen_with([False, True], DECK_OFFSET)
        marked(task, cards, DECK_OFFSET)
        utils = self.utils_stub(cards)
        seen = []

        def chooser(task_):
            seen.append([c["name"] for c in utils.recognize_cards_in_deck(task_)])
            return True

        narrowing(chooser, utils, "recognize_cards_in_deck")(task)
        self.assertEqual([["card1"]], seen)

    def test_passes_arguments_and_result_through(self):
        utils = self.utils_stub([])
        wrapped = narrowing(lambda task_, names, count=1, action="": (names, count, action),
                            utils, "recognize_cards_in_deck")
        self.assertEqual((["a"], 2, "移除"), wrapped(FakeTask(), ["a"], count=2, action="移除"))

    def test_a_removal_sees_only_the_unpinned_cards(self):
        task, cards = screen_with([False, True], DECK_OFFSET)
        marked(task, cards, DECK_OFFSET)
        utils = self.utils_stub(cards)

        def chooser(task_, names, count=1, action=""):
            return [c["name"] for c in utils.recognize_cards_in_deck(task_)]

        wrapped = narrowing(chooser, utils, "recognize_cards_in_deck")
        for description, args, kwargs, expected in (
            ("an Epiphany", (task, []), {"action": "闪光"}, ["card1"]),
            ("a removal", (task, []), {"action": "移除"}, ["card0"]),
            ("a removal named by position", (task, [], 1, "移除"), {}, ["card0"]),
        ):
            with self.subTest(description):
                self.assertEqual(expected, wrapped(*args, **kwargs))

    def test_only_the_choosing_sites_narrow(self):
        # The counting callers - handle_mask_card above all - must not be on this list.
        self.assertEqual({"select_card", "handle_card_reward"}, set(CHOOSERS))


def deck_card(name, y, pinned, kind=""):
    """Build a card as the marked deck recognizer reads it.

    Args:
        name: The card's name.
        y: Its centre down the screen, normalised.
        pinned: Whether the build preset pinned it.
        kind: Its type as upstream reads it, `基础攻击` being a Basic one.

    Returns:
        A card dict.
    """
    return {"name": name, "x": 0.4, "y": y, "selected": False, "pinned": pinned,
            "feature_name": "attack_in_deck", "type": kind, "description": ""}


def run_deck(chooser, pages, action, count=1):
    """Run a wrapped upstream `select_card` over a deck grid of one or more pages, with no Skip button.

    Args:
        chooser: Upstream's `select_card` under the wrappers being checked.
        pages: Per page, the cards the recognizer reads there.
        action: The card operation.
        count: How many cards the screen asks for.

    Returns:
        The names of the cards tapped, the page the deck was left on, and what `select_card` returned.
    """
    page, clicks = [0], []

    def scroll(*args):
        page[0] += 1

    def tap(task_, x, y):
        clicks.append(next(c["name"] for c in pages[min(page[0], len(pages) - 1)] if (c["x"], c["y"]) == (x, y)))

    task = types.SimpleNamespace(ocr=lambda: [], box_of_screen=lambda *a: None, log_info=lambda m: None,
                                 sleep=lambda s: None, feature_exists=lambda n: False, all_texts=[])
    with standing_in(utils, recognize_cards_in_deck=lambda *a, **k: [dict(c) for c in pages[min(page[0], len(pages) - 1)]],
                     _simplify_texts=lambda texts: texts, region_white_ratio=lambda *a: 0.05 if len(pages) > 1 else 0.0,
                     _point_is_white=lambda *a: page[0] >= len(pages) - 1, _scroll_card_page=scroll, _move_and_click=tap,
                     _get_config_value=lambda task_, key, default: default, _get_card_list=lambda task_, key: [],
                     _get_game_text=lambda task_, key: key):
        result = chooser(task, [], count=count, action=action)
    return clicks, page[0], result


class TestTakingOnSight(unittest.TestCase):
    """A pinned card is taken on the page it shows up on, rather than after scrolling to the bottom, except by a removal."""

    def test_upstream_takes_the_pinned_card_without_scrolling(self):
        # Real upstream `select_card`, so this breaks if it ever stops clicking priority names mid-scroll.
        pages = [[deck_card("Strike", 0.3, False), deck_card("Mealtime", 0.6, True)], [deck_card("Defend", 0.3, False, "基础攻击")]]
        self.assertEqual((["Mealtime"], 0, True), run_deck(taking_on_sight(utils.select_card, utils), pages, "闪光"))

    def test_a_removal_leaves_the_pinned_card_where_it_is(self):
        pages = [[deck_card("Strike", 0.3, False), deck_card("Mealtime", 0.6, True)], [deck_card("Defend", 0.3, False, "基础攻击")]]
        self.assertEqual(["Defend"], run_deck(taking_on_sight(utils.select_card, utils), pages, "移除")[0])


class TestRemovalKeepsPinnedCards(unittest.TestCase):
    """Real upstream `select_card` under both pin wrappers, in the order `install` puts them on: a pinned card stays while an unpinned one shows with it."""

    @staticmethod
    def removed(*pages, count=1):
        chooser = taking_on_sight(narrowing(utils.select_card, utils, "recognize_cards_in_deck"), utils)
        return run_deck(chooser, list(pages), "移除", count=count)[0]

    def test_a_basic_card_goes_before_a_pinned_one(self):
        self.assertEqual(["Strike"], self.removed([deck_card("Strike", 0.3, False, "基础攻击"), deck_card("Mealtime", 0.6, True)]))

    def test_upstreams_last_fallback_takes_an_unpinned_card(self):
        # No Basic card and no Skip button, so upstream falls back to the bottom-most card, here the pinned one.
        self.assertEqual(["Blade Resonance"], self.removed([deck_card("Blade Resonance", 0.3, False), deck_card("Mealtime", 0.6, True)]))

    def test_with_every_card_pinned_one_still_goes(self):
        self.assertEqual(["Mealtime"], self.removed([deck_card("Blade Resonance", 0.3, True), deck_card("Mealtime", 0.6, True)]))

    def test_the_protection_holds_per_read(self):
        # Upstream's Basic pass starts on the last page, and a read of only pinned cards is handed over whole, so the
        # pinned Basic card there goes although page 1 has an unpinned one. An empty read instead would stop the removal.
        first = [deck_card("Mika Basic", 0.3, False, "基础攻击"), deck_card("Mika Key", 0.6, False)]
        last = [deck_card("Pin Basic", 0.3, True, "基础攻击"), deck_card("Pin Key", 0.6, True)]
        self.assertEqual(["Pin Basic"], self.removed(first, last))


def named(name):
    """Build a stand-in handler carrying a given name.

    Args:
        name: The `__name__` the handler should report.

    Returns:
        A function that declines every frame.
    """
    def handler(task):
        return False

    handler.__name__ = name
    return handler


class TestPinnedCombatant(unittest.TestCase):
    """Handing a granted card to the combatant the build preset pinned, through upstream's own handler."""

    def test_the_card_goes_to_the_pinned_row(self):
        """Upstream falls back to the top row, which once gave Memory: Desire away while the pin sat on row 3. A save-data combatant still wins."""
        top, middle, bottom = ROW_TAGS
        for pinned, saver, expected in ((None, None, top), (middle, None, middle), (bottom, None, bottom), (bottom, middle, middle)):
            with self.subTest(pinned=pinned, saver=saver):
                task = FakeTask()
                task.all_texts = [FakeBox("请选择要接受卡牌的主战员", 0.863, 0.133)]
                task.default_config, task.sleep = {"刷存档主战员": "(none)"}, lambda seconds: None
                tags = [FakeBox("LEVEL", 0.4495, y, width=40, height=20) for y in ROW_TAGS]
                # Upstream binds the save-data combatant by position, so it is found in whatever order the rows arrive.
                bind = lambda task_, rows, *a, **k: next((i for i, row in enumerate(rows) if saver and row is tags[ROW_TAGS.index(saver)]), None)
                if pinned is not None:
                    task.paint(round((0.4495 + ROW_OFFSET[0]) * WIDTH), round((pinned + ROW_OFFSET[1]) * HEIGHT), PIN_BGR)
                clicked = []
                with standing_in(utils, _get_game_text=lambda task_, text: text, _get_card_list=lambda *a: [],
                                 _get_card_reward_priority=lambda *a: [], _find_target_member_index=bind,
                                 recognize_cards=lambda *a, **k: [{"name": "Memory: Desire", "description": ""}],
                                 _find_member_level_tags=lambda *a, **k: tags,
                                 _move_and_click=lambda task_, x, y: clicked.append(round(y, 4))):
                    to_pinned_combatant(utils.handle_card_assign, utils)(task)
                self.assertEqual([expected], clicked)


class TestMarkedReward(unittest.TestCase):
    """Taking the card a mark singles out on the three-card reward, through upstream's own handler."""

    # Each card's type icon and its name, from the 2026-11-08 reward screen that offered Execution Rite.
    ICONS = ((0.2313, "Camouflage"), (0.4609, "Execution Rite"), (0.6906, "Sacred Strike"))
    ICON_Y = 0.3481
    # Where OCR read that screen's N badge.
    BADGE = (0.594, 0.273)

    def taken(self, new=False, pin=None, listed=()):
        task = FakeTask()
        task.sleep = lambda seconds: None
        task.all_texts = [FakeBox("N", *self.BADGE, width=20, height=20)] if new else []
        offered = [{"name": name, "x": x, "y": 0.5, "feature_box": FakeMatch(x * WIDTH, self.ICON_Y * HEIGHT)} for x, name in self.ICONS]
        if pin is not None:
            task.paint(round((self.ICONS[pin][0] + PICK_OFFSET[0]) * WIDTH), round((self.ICON_Y + PICK_OFFSET[1]) * HEIGHT), PIN_BGR)
        clicked = []
        with standing_in(utils, _get_region_text=lambda *a: "卡牌奖励", recognize_cards=tagging(lambda *a, **k: [dict(card) for card in offered], PICK_OFFSET),
                         find_target_card=lambda task_: ([], []), _get_card_reward_priority=lambda task_: list(listed), _get_config_value=lambda task_, key, default: "",
                         _move_and_click=lambda task_, x, y: clicked.append(next((name for at, name in self.ICONS if at == x), "skip"))):
            taking_marked(narrowing(utils.handle_card_reward, utils, "recognize_cards"), utils)(task)
        return clicked

    def test_a_marked_card_is_taken_rather_than_skipped(self):
        """Upstream skips what its list does not name, so narrowing to a pinned card alone skipped that card, and every other with it."""
        for reason, kwargs, expected in (
            ("New beats the list", {"new": True, "listed": ["Camouflage"]}, "Execution Rite"),
            ("New beats a pin", {"new": True, "pin": 0}, "Execution Rite"),
            ("a pin nothing lists", {"pin": 2}, "Sacred Strike"),
            ("nothing marked is skipped", {}, "skip"),
        ):
            with self.subTest(reason):
                self.assertEqual([expected], self.taken(**kwargs))


class TestInstall(unittest.TestCase):
    """Putting the wrappers where the run will actually reach them."""

    def setUp(self):
        self.recognizers = {"recognize_cards": lambda *a, **k: [],
                            "recognize_cards_in_deck": lambda *a, **k: []}
        self.utils = types.SimpleNamespace(
            recognize_cards=self.recognizers["recognize_cards"],
            recognize_cards_in_deck=self.recognizers["recognize_cards_in_deck"],
            select_card=named("select_card"),
            handle_card_reward=named("handle_card_reward"),
            handle_view_original=named("handle_view_original"),
            handle_card_assign=named("handle_card_assign"),
        )
        self.module = types.ModuleType("fake_mode_for_pins_test")
        self.module.PAGE_HANDLERS = [named("handle_card_reward"), named("handle_view_original")]
        sys.modules[self.module.__name__] = self.module

    def tearDown(self):
        sys.modules.pop(self.module.__name__, None)

    def names(self):
        """Report the handler list as names.

        Returns:
            A list of `__name__`.
        """
        return [h.__name__ for h in self.module.PAGE_HANDLERS]

    def test_marks_both_recognizers(self):
        install(self.utils)
        for name in RECOGNIZERS:
            with self.subTest(name=name):
                self.assertEqual([], getattr(self.utils, name)(FakeTask()))
                self.assertIsNot(getattr(self.utils, name), self.recognizers[name])


class TestEpiphanyVariant(unittest.TestCase):
    """Which variant an Epiphany takes and when, where a Divine Epiphany outranks the pin."""

    def setUp(self):
        self.clock = [1000.0]

    def screen_task(self, screen=()):
        """Make a task showing an Epiphany screen.

        Args:
            screen: The OCR boxes on the screen besides the variants, such as a god's caption.

        Returns:
            A stand-in task carrying what `handle_view_original` and `god_of` read.
        """
        return types.SimpleNamespace(log_info=lambda message: None, all_texts=list(screen), width=WIDTH, height=HEIGHT)

    def pick(self, offers, screen=(), task=None, cadence=1.0):
        """Run real upstream `handle_view_original` through `choosing_variant`, so this breaks if it stops reading through `recognize_cards`.

        Args:
            offers: The card dicts the recognizer returns, one list per frame.
            screen: The other OCR boxes on the screen, such as a god's caption.
            task: The task an earlier call ran on, to carry on from it. A new one when None.
            cadence: Seconds from one frame to the next. A second is the mode's trigger interval; a slower PC took 3.2-6.5s a pass.

        Returns:
            The x of every card tapped, and whether each frame was claimed.
        """
        caption = FakeBox("查看原件", 0.890, 0.051)
        task = task or self.screen_task(screen)
        frames, clicks, claims = iter(offers), [], []
        with standing_in(utils, find_box_at_point=lambda *a: caption, _get_game_text=lambda task_, text: text,
                         recognize_cards=lambda *a, **k: [dict(card) for card in next(frames)], _get_card_list=lambda *a: [],
                         find_target_card=lambda task_: ([], []), _matching_meditation_card_names=lambda *a: [],
                         _move_and_click=lambda task_, x, y: clicks.append(x)), \
                mock.patch.object(epiphany.time, "monotonic", lambda: self.clock[0]):
            for _ in offers:
                claims.append(epiphany.choosing_variant(utils.handle_view_original, utils)(task))
                self.clock[0] += cadence
        return clicks, claims

    def test_a_divine_variant_beats_a_pin_and_the_most_ap_beats_a_random_pick(self):
        # The 10:31 Chaos screen, whose middle card carried Vytor's "Draw 1 card(s) of this unit".
        divine = ("Tactical Analysis", ("+50% Heal Amount for2Waveturn", "Heal164%+50% Heal Amount for1Wave2 turns* Draw 1 card(s) of thisunit",
                                        "of this unit is activated,For 1 turn, when a card1 Wave"), (True, False, False))
        ap = ("Ignition Slash", ("500% Damage2 Tenacity Damage", "400% DamageGain 1 APDraw 1 2-Cost or higher card(s)", "450% Damage2 Tenacity DamageGain 2 AP"),
              (False, False, False))
        vytor = [FakeBox("Epiphany: Vytor", 0.5, 0.886, width=380)]
        # Without the god's caption the screen is an ordinary Epiphany, where shared wording like "Gain 1 AP" read as Divine on a live run.
        for case, (name, texts, pinned), screen, expected in (("divine over pinned", divine, vytor, 0.5), ("no god, so the pin", divine, [], 0.2),
                                                              ("most AP", ap, [], 0.7)):
            with self.subTest(case=case):
                offer = [{"name": name, "description": text, "pinned": pin, "x": x, "y": 0.3} for text, pin, x in zip(texts, pinned, (0.2, 0.5, 0.7))]
                self.assertEqual([expected], self.pick([offer] * 2, screen)[0])

    def test_a_second_tap_waits_for_the_screen_to_answer(self):
        # A second tap 1.5s after the first landed above the Faint Memory notice as it opened, and dismissed it.
        offer = [{"name": "Ignition Slash", "description": "450% Damage2 Tenacity DamageGain 2 AP", "pinned": False, "x": 0.7, "y": 0.3}]
        self.assertEqual([0.7], self.pick([offer] * 3)[0])

    def test_the_variants_are_waited_on_until_they_have_all_dealt_in(self):
        # A re-roll's first read caught no variants, and Skip then threw the re-roll away. The pinned one draws in last here.
        offer = [{"name": "Spirit of the Aromata", "description": "", "pinned": pin, "x": x, "y": 0.3} for pin, x in ((False, 0.2), (False, 0.5), (True, 0.7))]
        clicks, claims = self.pick([[], offer[:2], offer, offer])
        self.assertEqual([0.7], clicks)
        self.assertEqual([True] * 4, claims)

    def test_a_screen_that_never_reads_is_left_to_skip_and_the_next_one_still_waits(self):
        task = self.screen_task()
        frames = int(epiphany.MAX_DEAL_SECONDS) + 1
        self.assertEqual(([], [True] * (frames - 1) + [False]), self.pick([[]] * frames, task=task))
        self.clock[0] += 60
        card = {"name": "Ignition Slash", "description": "", "pinned": False, "x": 0.2, "y": 0.3}
        self.assertEqual(([], [True]), self.pick([[card]], task=task))

    def offer(self, text="", pinned=1):
        """Build three variants of one card, as an Epiphany screen deals them.

        Args:
            text: Their description.
            pinned: The index of the pinned one, which is the one tapped.

        Returns:
            Card dicts at x 0.2, 0.5 and 0.7.
        """
        return [{"name": "Flicker Blade", "description": text, "pinned": index == pinned, "x": x, "y": 0.3} for index, x in enumerate((0.2, 0.5, 0.7))]

    def test_slow_passes_still_settle_on_two_agreeing_reads(self):
        # On a PC taking 3.2-6.5s a pass every read counted as a new screen, so no variant was ever chosen.
        for cadence in (4.4, 6.5):
            with self.subTest(cadence=cadence):
                self.assertEqual(([0.5], [True, True]), self.pick([self.offer()] * 2, cadence=cadence))

    def test_a_slow_screen_that_never_reads_is_left_to_skip_after_the_cap_and_the_next_one_still_waits(self):
        card = {"name": "Ignition Slash", "description": "", "pinned": False, "x": 0.2, "y": 0.3}
        for cadence in (4.4, 6.5):
            with self.subTest(cadence=cadence):
                task = self.screen_task()
                self.assertEqual(([], [True, True, False]), self.pick([[]] * 3, task=task, cadence=cadence))
                self.assertEqual(([], [True]), self.pick([[card]], task=task, cadence=cadence))

    def test_a_re_roll_waits_for_its_own_variants(self):
        # The first read after the re-roll still counts the three old variants as they leave.
        task = self.screen_task()
        self.assertEqual(([], [True]), self.pick([self.offer("old", pinned=0)], task=task))
        self.assertFalse(epiphany.rerolling(lambda task_: False)(task))
        self.assertIsNotNone(getattr(task, epiphany.DEALING))
        self.assertTrue(epiphany.rerolling(lambda task_: True)(task))
        self.assertEqual(([], [True]), self.pick([self.offer("old", pinned=0)], task=task))
        self.assertEqual(([0.5], [True]), self.pick([self.offer("new")], task=task))

    def test_install_waits_afresh_after_the_re_roll_button(self):
        with mock.patch.object(epiphany, "wrap") as wrap:
            epiphany.install(utils)
        for name in ("handle_reflash", "handle_flash"):
            with self.subTest(name=name):
                self.assertIn(mock.call(utils, name, epiphany.rerolling, epiphany.REROLL_TAG), wrap.call_args_list)

    def test_the_re_roll_button_tapped_by_the_epiphany_button_handler_waits_afresh(self):
        # Upstream's `handle_flash` runs before `handle_reflash` and taps "重新闪光" itself, since that caption holds "闪光".
        installed, taps = types.SimpleNamespace(handle_flash=utils.handle_flash), []
        with mock.patch.object(handlers, "replace"):
            epiphany.install(installed)
        task = types.SimpleNamespace(all_texts=[FakeBox("重新闪光", 0.945, 0.918)], width=WIDTH, height=HEIGHT, log_info=lambda message: None,
                                     click_box=taps.append, sleep=lambda seconds: None)
        setattr(task, epiphany.DEALING, epiphany.Offer(3, self.clock[0], self.clock[0]))
        with standing_in(utils, _get_game_text=lambda task_, text: text, is_button_active=lambda task_, box: True):
            self.assertTrue(installed.handle_flash(task))
        self.assertEqual(1, len(taps))
        self.assertIsNone(getattr(task, epiphany.DEALING))

    def test_a_tap_makes_the_next_screen_wait_for_its_own_variants(self):
        # Within NEW_SCREEN_SECONDS the next screen's partial first read would otherwise pass the cap counted from the last screen.
        task = self.screen_task()
        self.assertEqual(([0.5], [True, True]), self.pick([self.offer("A")] * 2, task=task))
        self.clock[0] += 10
        self.assertEqual(([], [True]), self.pick([self.offer("B")[:2]], task=task))

    def test_reads_too_far_apart_to_settle_are_logged_once(self):
        # Past NEW_SCREEN_SECONDS every read is a new screen, the loop a 3s window made of 4.4s passes.
        with mock.patch.object(epiphany.logger, "info") as info:
            self.assertEqual(([], [True] * 5), self.pick([self.offer()] * 5, cadence=25))
        self.assertEqual(1, sum("waiting" in call.args[0] for call in info.call_args_list))

if __name__ == "__main__":
    unittest.main()
