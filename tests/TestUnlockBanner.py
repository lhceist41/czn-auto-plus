"""Check that Daily and Chaos close an unlock banner on its `Tap the screen.` and stop on one with a button, pressing nothing else.

The screens are the boxes OCR read off the Global client's unlock banners, over the Lobby and over the Story map, a Team
Formation and a mission result, as the bot sees them once the catalog has mapped them, with the player's name and level
left out. What must never happen: a press on `Proceed with Tutorial` or `Go Now`, which start a tutorial or a story move;
a press on a banner still fading in; the Lobby's Menu or Chaos pressed into a banner; a banner read off a screen that only
shares one of its captions, such as Items Obtained's `Tap to close the window.`.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import chaos_entry, daily, notify, skip_tutorial, unlock_banner  # noqa: E402
from src.en.screen import centre_of  # noqa: E402
from src.en.story_relay import RELAYED  # noqa: E402
from tests.fakes import HEIGHT, WIDTH, FakeBox  # noqa: E402
from tests.TestChaosEntry import ChaosMode, SortieMode, WalkCase, installed_lists, recording  # noqa: E402
from tests.TestChaosScreens import ENTRY_GUIDE, OTHER_SCREENS, RECORD_CARD, RECORD_ENCOURAGEMENT  # noqa: E402
from tests.TestDailyMode import ITEMS, LOBBY, NOTICE, OWN, PRISTINE, SKIP_TUTORIAL, TUTORIAL_LOBBY, Daily, Task, run_pass  # noqa: E402
from tests.TestDailySkip import NEW_POPUP, Skip  # noqa: E402
from tests.TestDreamPark import RANK_AFTER, RANK_READY, RANK_RESULT  # noqa: E402

# What the Lobby reads around a banner, the same on every capture below.
LOBBY_TOP = (
    ("U", 0.079, 0.023), ("N", 0.137, 0.032), ("日", 0.854, 0.031), ("★", 0.777, 0.054), ("N", 0.973, 0.03), ("0%", 0.103, 0.084),
    ("F1", 0.777, 0.076), ("F2", 0.836, 0.076), ("F3", 0.897, 0.076), ("Q", 0.959, 0.077), ("Act 1-Chapter 2, Episode 2", 0.823, 0.194),
    ("故事", 0.884, 0.155), ("Sortie", 0.884, 0.266), ("6d 16h", 0.051, 0.333), ("Simulation", 0.874, 0.351),
    ("Nightmare Carnival", 0.101, 0.395),
)
LOBBY_BOTTOM = (("EVENT", 0.823, 0.704), ("营救", 0.886, 0.705), ("N", 0.049, 0.736), ("27d 16h", 0.932, 0.832), ("Upon the SnW", 0.89, 0.925),
                ("APromrse", 0.893, 0.887))
# 082442, the button layout over the Lobby: Story and Combatants still read, Chaos does not.
MEMORY_BUTTON = LOBBY_TOP + (
    ("City Research Facility", 0.143, 0.234), ("0/1", 0.064, 0.263), ("3", 0.949, 0.388), ("Memory Fragments", 0.501, 0.467),
    ("[Memory Fragment] Simulation has been activated.", 0.501, 0.509), ("Proceed with Tutorial", 0.505, 0.635), ("Combatants", 0.868, 0.615),
) + LOBBY_BOTTOM + (("Seasonal", 0.164, 0.831), ("Rate Up", 0.16, 0.891))
# 083210, the tap layout over the Lobby: Story and Chaos read, Combatants does not, and the caption reads without its space.
MEMORY_TAP = LOBBY_TOP + (
    ("I took care of", 0.103, 0.245), ("N", 0.047, 0.44), ("Chaos", 0.89, 0.442), ("[Memory Fragment] Simulation has been activated.", 0.5, 0.564),
    ("Memory Fragments", 0.501, 0.521),
) + LOBBY_BOTTOM + (("Blazebell", 0.148, 0.925), ("Rate up", 0.163, 0.892), ("Tap thescreen.", 0.501, 0.937))
# 083233, the same banner 23 seconds on, the caption with its `∇` above it.
MEMORY_TAP_LATER = LOBBY_TOP + (
    ("City Research Facility", 0.115, 0.234), ("0/1", 0.064, 0.263), ("N", 0.047, 0.441), ("Chaos", 0.89, 0.442),
    ("[Memory Fragment] Simulation has been activated.", 0.501, 0.564), ("Memory Fragments", 0.501, 0.521), ("6", 0.949, 0.652),
) + LOBBY_BOTTOM + (("Crystal Bonuses", 0.132, 0.885), ("Reset!", 0.157, 0.918), ("∇", 0.499, 0.894), ("Tap the screen.", 0.5, 0.937))
# 083150, the tap layout fading in: its caption reads before its title and line, over a Lobby that still reads Combatants.
MEMORY_FADING = LOBBY_TOP + (
    ("time(s) at the Ark City Resear", 0.144, 0.234), ("0/1", 0.064, 0.263), ("3", 0.95, 0.389), ("N", 0.047, 0.441), ("Chaos", 0.891, 0.442),
    ("Combatants", 0.868, 0.619), ("6", 0.951, 0.652),
) + LOBBY_BOTTOM + (("Rate up", 0.154, 0.889), ("∇", 0.499, 0.894), ("Tap the screen.", 0.501, 0.937))
# 325, the button layout over the Story map.
CHAOS_BUTTON = (
    ("故事", 0.106, 0.048), ("Chapter1", 0.444, 0.040), ("N", 0.490, 0.023), ("N", 0.973, 0.030), ("Stragglers", 0.317, 0.281),
    ("VLife Core", 0.711, 0.280), ("#06-1", 0.395, 0.347), ("#07-1", 0.797, 0.347), ("Chaos", 0.501, 0.467),
    ("A new Chaos Manifestation has been unlocked.", 0.501, 0.510), ("Proceed with Tutorial", 0.505, 0.636),
)
# The button layout after a Promotion Mission's result, which offers Go Now instead.
STORY_GO_NOW = (("Next Mission", 0.700, 0.917), ("Story", 0.501, 0.467), ("A new story has been unlocked.", 0.501, 0.510),
                ("Go Now", 0.505, 0.635))
# 543, 633, 911 and 912, the tap layout over a Team Formation and the Story map; 911's title arrives folded by the catalog.
POTENTIAL_TAP = (
    ("主战员配置", 0.155, 0.045), ("Growth", 0.709, 0.103), ("Partner Level Up Materials", 0.810, 0.154), ("Difficulty", 0.831, 0.215),
    ("Monsters That Appear", 0.763, 0.442), ("Potential", 0.500, 0.521), ("[Potential] Simulation has been activated.", 0.501, 0.564),
    ("Combat Efficiency:6", 0.832, 0.788), ("Preset", 0.143, 0.919), ("∇", 0.499, 0.894), ("Tap the screen.", 0.501, 0.936),
    ("进入", 0.723, 0.914),
)
PROMOTION_TAP = (("故事", 0.106, 0.048), ("Chapter1", 0.402, 0.040), ("A Prophecy of Discord", 0.355, 0.281), ("Promotion Missions", 0.500, 0.522),
                 ("You can enter Promotion Missions through Battle Missions.", 0.500, 0.564), ("∇", 0.499, 0.894), ("Tap the screen.", 0.501, 0.936))
LOCATION_TAP = (("故事", 0.106, 0.048), ("Chapter2", 0.536, 0.040), ("Bound Memories", 0.868, 0.281), ("方舟城市", 0.499, 0.522),
                ("A new location has been unlocked.", 0.499, 0.563), ("#02-2", 0.929, 0.659), ("Tap the screen.", 0.501, 0.936))
UNIGRAM_TAP = (("故事", 0.106, 0.048), ("Chapter2", 0.536, 0.040), ("Unigram has been unlocked.", 0.500, 0.566), ("Unigram", 0.500, 0.525),
               ("∇", 0.499, 0.894), ("Tap the screen.", 0.501, 0.936))
TAP_SCREENS = {"Memory Fragments": MEMORY_TAP, "Memory Fragments later": MEMORY_TAP_LATER, "Potential": POTENTIAL_TAP,
               "Promotion Missions": PROMOTION_TAP, "Ark City": LOCATION_TAP, "Unigram": UNIGRAM_TAP}
BUTTON_SCREENS = {"Memory Fragments": MEMORY_BUTTON, "Chaos": CHAOS_BUTTON, "Story": STORY_GO_NOW}
# Screens sharing one of a banner's captions or words, none of them a banner.
DICE = (("Tap the screen to roll the dice.", 0.501, 0.500), ("点击屏幕投掷骰子", 0.501, 0.935))
SKIP_TUTORIAL_DIALOG = (("You will be unable to view the tutorial again once it is skipped.", 0.500, 0.480), ("Cancel", 0.347, 0.633),
                        ("Confirm", 0.660, 0.633))
NOT_BANNERS = {"Items Obtained": ITEMS, "dice": DICE, "Rank Up": RANK_READY, "Rank screen": RANK_AFTER, "Rank result": RANK_RESULT,
               "record notice": RECORD_CARD, "record Encouragement": RECORD_ENCOURAGEMENT, "Entry Guide": ENTRY_GUIDE,
               "Skip Tutorial dialog": SKIP_TUTORIAL_DIALOG, "Lobby": LOBBY, "tutorial Lobby": TUTORIAL_LOBBY, "Notice board's Go Now": NOTICE,
               **OTHER_SCREENS}
CAPTION_POINT = (0.501, 0.937)
# Chaos's list as every install leaves it, taken at import while the mode modules are still in `sys.modules`: later tests
# stand their own in and leave `utils_chaos` out.
CHAOS_LIST = installed_lists()["utils_chaos"]
# Where the button layout's button sits on every capture, as its box, which no press may land in.
BUTTON_BOX = (0.40, 0.60, 0.61, 0.67)


def without(texts, *names):
    return tuple(entry for entry in texts if entry[0] not in names)


def with_line(texts, line):
    """Give a tap banner with another line in place of its own."""
    return tuple((line, x, y) if unlock_banner.TAP_LINE_REGION[1] <= y <= unlock_banner.TAP_LINE_REGION[3] and 0.4 < x < 0.6 else (text, x, y)
                 for text, x, y in texts)


def assertOnCaption(case, clicks, count):
    """Check the taps were `count` presses, each on the tap layout's caption."""
    case.assertEqual(count, len(clicks), clicks)
    for x, y in clicks:
        case.assertAlmostEqual(CAPTION_POINT[0], x, delta=0.002)
        case.assertAlmostEqual(CAPTION_POINT[1], y, delta=0.002)


class Screen:
    width, height = WIDTH, HEIGHT

    def __init__(self, texts):
        self.all_texts = [FakeBox(text, x, y) for text, x, y in texts]


class TestRead(unittest.TestCase):

    def test_every_tap_banner_reads_with_its_caption_as_the_control(self):
        for label, texts in TAP_SCREENS.items():
            with self.subTest(label):
                banner = unlock_banner.read(Screen(texts))
                self.assertEqual(unlock_banner.TAP, banner.layout)
                x, y = centre_of(banner.control, WIDTH, HEIGHT)
                self.assertAlmostEqual(0.500, x, delta=0.002)
                self.assertAlmostEqual(0.937, y, delta=0.002)

    def test_every_button_banner_reads_with_its_button_as_the_control(self):
        for label, texts in BUTTON_SCREENS.items():
            with self.subTest(label):
                banner = unlock_banner.read(Screen(texts))
                self.assertEqual(unlock_banner.BUTTON, banner.layout)
                self.assertIn(banner.control.name, ("Proceed with Tutorial", "Go Now"))

    def test_no_screen_sharing_a_caption_or_a_word_reads_as_a_banner(self):
        for label, texts in NOT_BANNERS.items():
            with self.subTest(label):
                screen = Screen(texts)
                self.assertIsNone(unlock_banner.read(screen))
                self.assertFalse(unlock_banner.fading_in(screen))

    def test_a_banner_reads_only_with_its_control_title_and_line_on_the_same_pass(self):
        """The one-pass guard: each of the three missing leaves no banner, on both layouts."""
        cases = {"tap": (MEMORY_TAP_LATER, ("Tap the screen.", "Memory Fragments", "[Memory Fragment] Simulation has been activated.")),
                 "button": (MEMORY_BUTTON, ("Proceed with Tutorial", "Memory Fragments", "[Memory Fragment] Simulation has been activated."))}
        for layout, (texts, parts) in cases.items():
            self.assertIsNotNone(unlock_banner.read(Screen(texts)))
            for part in parts:
                with self.subTest(layout=layout, missing=part):
                    self.assertIsNone(unlock_banner.read(Screen(without(texts, part))))

    def test_a_control_read_out_of_its_place_is_no_banner(self):
        for name, texts, caption, x, y in (("caption higher", MEMORY_TAP_LATER, "Tap the screen.", 0.501, 0.85),
                                           ("caption aside", MEMORY_TAP_LATER, "Tap the screen.", 0.60, 0.937),
                                           ("button lower", MEMORY_BUTTON, "Proceed with Tutorial", 0.505, 0.70)):
            with self.subTest(name):
                self.assertIsNone(unlock_banner.read(Screen(without(texts, caption) + ((caption, x, y),))))

    def test_only_the_tap_caption_itself_counts_not_a_longer_caption_holding_it(self):
        for text in ("Tap the screen to roll the dice.", "Tap to close the window.", "点击屏幕关闭窗口"):
            with self.subTest(text):
                self.assertIsNone(unlock_banner.read(Screen(without(MEMORY_TAP_LATER, "Tap the screen.") + ((text, 0.501, 0.937),))))

    def test_the_fading_caption_alone_reads_as_fading_in_and_not_as_a_banner(self):
        screen = Screen(MEMORY_FADING)
        self.assertIsNone(unlock_banner.read(screen))
        self.assertTrue(unlock_banner.fading_in(screen))

    def test_a_title_folded_by_the_catalog_is_named_by_the_line(self):
        self.assertEqual("A new location has been unlocked.", unlock_banner.name_of(unlock_banner.read(Screen(LOCATION_TAP))))
        self.assertEqual("Memory Fragments", unlock_banner.name_of(unlock_banner.read(Screen(MEMORY_TAP))))


class DailyBanner(Daily):

    def run_screens(self, screens):
        for texts in screens:
            if not self.task.enabled:
                break
            run_pass(self.task.show(texts))
            self.tick()

    def assertCaptionPresses(self, count):
        assertOnCaption(self, self.task.clicks, count)


class TestDaily(DailyBanner):

    def test_the_tap_layout_over_the_lobby_gets_one_press_on_its_caption_and_no_menu(self):
        for label, texts in (("083210", MEMORY_TAP), ("083233, Rescue readable", MEMORY_TAP_LATER)):
            with self.subTest(label):
                self.task = Task()
                self.assertTrue(run_pass(self.task.show(texts)))
                self.assertCaptionPresses(1)
                self.assertEqual(0, self.task.disabled)
                self.assertEqual(1, self.state()["taps"][daily.UNLOCK_CLOSE])
                self.assertEqual(0, self.state()["taps"][daily.MENU])
                self.assertIn("closing the unlock banner 'Memory Fragments': [Memory Fragment] Simulation has been activated.", self.task.logged)

    def test_after_the_banner_closes_the_lobby_gets_its_menu_press(self):
        self.run_screens([MEMORY_TAP, LOBBY])
        self.assertEqual(2, len(self.task.clicks))
        self.assertEqual(1, self.state()["taps"][daily.MENU])

    def test_a_banner_fading_in_is_taken_with_nothing_pressed_though_the_lobby_reads(self):
        self.task.show(MEMORY_FADING)
        self.assertTrue(daily.on_lobby(self.task))
        self.assertTrue(run_pass(self.task))
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)

    def test_negative_control_the_fading_frame_without_its_caption_gets_the_menu(self):
        self.assertTrue(run_pass(self.task.show(without(MEMORY_FADING, "Tap the screen.", "∇"))))
        self.assertPressed(daily.MENU)

    def test_the_button_layout_stops_at_once_naming_the_banner_and_its_button(self):
        for label, texts, title, button in (("082442", MEMORY_BUTTON, "Memory Fragments", "Proceed with Tutorial"),
                                            ("325", CHAOS_BUTTON, "Chaos", "Proceed with Tutorial"), ("Go Now", STORY_GO_NOW, "Story", "Go Now")):
            with self.subTest(label):
                self.task = Task()
                self.assertTrue(run_pass(self.task.show(texts)))
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"the unlock banner '{title}' with '{button}'")
                self.assertIn("Press it and finish what it opens, then press Start again.", self.task.notifications[0])

    def test_negative_control_without_the_banner_check_082442_gets_the_menu_presses_and_the_old_stop(self):
        with mock.patch.object(unlock_banner, "read", return_value=None):
            self.run_screens([MEMORY_BUTTON] * 4)
        self.assertPressed(daily.MENU, daily.MENU, daily.MENU)
        self.assertStopped("the Lobby's Menu was pressed 3 times")

    def test_the_stop_names_a_chore_skipped_before_it(self):
        self.state()["skips"].append(("activity", None))
        run_pass(self.task.show(MEMORY_BUTTON))
        self.assertIn("Before this, Daily skipped", self.task.notifications[0])

    def test_two_banners_in_a_row_get_one_press_each(self):
        self.run_screens([MEMORY_TAP, UNIGRAM_TAP])
        self.assertCaptionPresses(2)
        self.assertEqual(0, self.task.disabled)

    def test_each_banner_gets_its_own_three_presses(self):
        """The per-banner count: a second banner after three presses of the first is still pressed."""
        self.run_screens([MEMORY_TAP] * 3 + [with_line(MEMORY_TAP, "The Event system has been unlocked.")] * 3)
        self.assertCaptionPresses(6)
        self.assertEqual(0, self.task.disabled)

    def test_the_same_line_after_three_presses_stops(self):
        self.run_screens([MEMORY_TAP] * 4)
        self.assertCaptionPresses(3)
        self.assertStopped("Stopped: the unlock banner 'Memory Fragments' did not close after 3 taps.")

    def test_the_line_is_compared_cleaned_so_a_dropped_space_is_the_same_banner(self):
        self.run_screens([MEMORY_TAP, MEMORY_TAP, with_line(MEMORY_TAP, "[Memory Fragment]Simulation has been activated"), MEMORY_TAP])
        self.assertCaptionPresses(3)
        self.assertStopped("did not close after 3 taps")

    def test_a_refused_word_under_the_caption_stops_without_a_press(self):
        self.assertTrue(run_pass(self.task.show(MEMORY_TAP + (("Shop", 0.501, 0.937),))))
        self.assertEqual([], self.task.clicks)
        self.assertStopped("would have pressed 'Shop'")

    def test_the_skip_tutorial_stop_still_comes_first(self):
        for texts in (MEMORY_TAP, MEMORY_BUTTON):
            with self.subTest(texts[-1][0]):
                self.task = Task()
                self.assertTrue(run_pass(self.task.show(texts + (SKIP_TUTORIAL,))))
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Skip Tutorial shows")

    def test_the_handler_runs_right_after_the_tutorial_stop_and_the_rescue_stop_first_behind_the_held_time_check(self):
        names = [handler.__name__ for handler in PRISTINE]
        self.assertEqual(
            ["handle_daily_held_time", "handle_rescue_screen", "handle_daily_tutorial", "handle_daily_content_download", "handle_daily_unlock_banner"],
            names[:5],
        )
        self.assertEqual([handler.__name__ for handler in OWN], names)


class TestNeverTheButton(DailyBanner):
    """No target and no press can land on `Proceed with Tutorial` or `Go Now`."""

    def test_no_fixed_point_of_daily_or_the_chaos_walk_lies_on_the_button(self):
        left, top, right, bottom = BUTTON_BOX
        points = {name: point for name, point in daily.TARGETS.items() if point is not None}
        points.update({"BACK": daily.BACK, "the Chaos wake": daily.TARGETS[daily.WAKE]})
        for name, (x, y) in points.items():
            with self.subTest(name):
                self.assertFalse(left <= x <= right and top <= y <= bottom)

    def test_the_skip_tutorial_guard_still_covers_its_pill(self):
        self.assertEqual((0.818, 0.020, 0.992, 0.091), skip_tutorial.OUTLINE)

    def test_no_button_banner_is_pressed_on_however_long_it_shows(self):
        for label, texts in BUTTON_SCREENS.items():
            for chore in (None, "activity"):
                with self.subTest(screen=label, chore=chore):
                    self.task = Task()
                    self.state()["entered"] = chore
                    self.run_screens([texts] * (daily.UNKNOWN_SECONDS + 2))
                    self.assertEqual([], self.task.clicks)
                    self.assertEqual([], self.task.keys)
                    self.assertEqual(1, self.task.disabled)

    def test_the_banner_module_names_no_point_and_taps_nothing(self):
        source = (REPO_ROOT / "src" / "en" / "unlock_banner.py").read_text(encoding="utf-8")
        for word in ("tap(", "click", "press(", "send_key"):
            self.assertNotIn(word, source)


class TestHardStopSign(Skip):
    """The Lobby's Rescue no longer rules out a skip; every other sign still does."""

    def test_an_unknown_popup_over_the_lobby_reading_its_rescue_rules_out_nothing(self):
        self.entered("activity")
        self.task.show(MEMORY_TAP)
        self.assertIsNotNone(daily.refused("营救"))
        self.assertIsNone(daily.hard_stop_sign(self.task))

    def test_a_dialog_button_beside_it_still_rules_out_the_skip(self):
        self.entered("activity")
        self.task.show(MEMORY_TAP + (("Cancel", 0.347, 0.633),))
        self.assertEqual("the screen reads 'Cancel'", daily.hard_stop_sign(self.task))

    def test_the_lobbys_crystal_bonuses_ad_still_rules_out_the_skip(self):
        """083233 also reads the Lobby's rotating `Crystal Bonuses` ad, which is left refused like every other Crystal word."""
        self.entered("activity")
        self.task.show(MEMORY_TAP_LATER)
        self.assertEqual("the screen reads 'Crystal Bonuses'", daily.hard_stop_sign(self.task))

    def test_rescue_anywhere_else_still_rules_out_the_skip(self):
        for label, box in (("Rescue's title", ("营救", 0.101, 0.046)), ("English title", ("Rescue", 0.101, 0.046)),
                           ("mid screen", ("营救", 0.500, 0.500)), ("just left of the button", ("营救", 0.84, 0.705)),
                           ("just below the button", ("营救", 0.886, 0.74))):
            with self.subTest(label):
                self.task.show(NEW_POPUP + (box,))
                self.assertEqual(f"the screen reads {box[0]!r}", daily.hard_stop_sign(self.task))

    def test_any_other_refused_word_in_the_buttons_spot_still_rules_out_the_skip(self):
        for word in ("Shop", "Spend 1600 Crystals", "Escape", "Rescue Anchor x1"):
            with self.subTest(word):
                self.task.show(NEW_POPUP + ((word, 0.886, 0.705),))
                self.assertIsNotNone(daily.hard_stop_sign(self.task))

    def test_a_chore_meeting_an_unknown_popup_over_the_lobby_is_skipped_instead_of_stopping(self):
        self.entered("activity")
        self.unknown_for(NEW_POPUP + (("故事", 0.884, 0.155), ("营救", 0.886, 0.705)))
        self.assertEqual(daily.SKIPPED, self.state()["steps"]["activity"])
        self.assertEqual(0, self.task.disabled)

    def test_a_press_onto_the_lobbys_rescue_is_still_refused(self):
        self.task.show(LOBBY)
        self.assertTrue(daily.press(self.task, daily.ITEMS_CLOSE, FakeBox("营救", 0.887, 0.705)))
        self.assertEqual([], self.task.clicks)
        self.assertStopped("would have pressed '营救'")


class TestChaos(WalkCase):

    def chain(self, texts):
        """Run Chaos's installed list over a screen, the walk live and upstream's handlers recorded, and give who took it."""
        live = {handler.__name__: handler for handler in chaos_entry.HANDLERS}
        reached = []
        chain = [live.get(name) or recording(name, reached) for name in CHAOS_LIST]
        task = ChaosMode(texts)
        claimed = next((handler.__name__ for handler in chain if handler(task)), None)
        return task, claimed, reached

    def test_082442_stops_on_the_banner_not_with_the_blue_pot_line(self):
        task, claimed, reached = self.chain(MEMORY_BUTTON)
        self.assertEqual("handle_unlock_banner", claimed)
        self.assertEqual([], task.clicks)
        self.assertStopped(task, "the unlock banner 'Memory Fragments' with 'Proceed with Tutorial'")
        self.assertNotIn(notify.LOBBY_STOPS["ChaosMode"], task.notifications)
        self.assertNotIn("handle_non_battle_page", reached)

    def test_083210_gets_one_press_on_its_caption(self):
        task, claimed, _ = self.chain(MEMORY_TAP)
        self.assertEqual("handle_unlock_banner", claimed)
        assertOnCaption(self, task.clicks, 1)
        self.assertEqual(0, task.stops)

    def test_a_run_story_handed_over_stops_on_the_button_but_is_never_tapped(self):
        task = ChaosMode(MEMORY_BUTTON)
        setattr(task, RELAYED, True)
        self.assertTrue(chaos_entry.handle_unlock_banner(task))
        self.assertStopped(task, "with 'Proceed with Tutorial'")
        task = ChaosMode(MEMORY_TAP)
        setattr(task, RELAYED, True)
        self.assertFalse(chaos_entry.handle_unlock_banner(task))
        self.assertEqual([], task.clicks)

    def test_every_button_banner_stops_with_nothing_pressed_on_any_screen_relayed_or_not(self):
        """Off the Lobby too, as on a run's own screen, and with `Go Now` as with `Proceed with Tutorial`."""
        for label, texts in BUTTON_SCREENS.items():
            button = next(text for text, _, _ in texts if text in ("Proceed with Tutorial", "Go Now"))
            for relayed in (False, True):
                with self.subTest(screen=label, relayed=relayed):
                    task = ChaosMode(texts)
                    if relayed:
                        setattr(task, RELAYED, True)
                    self.assertTrue(chaos_entry.handle_unlock_banner(task))
                    self.assertEqual([], task.clicks)
                    self.assertStopped(task, f"with '{button}'")

    def test_a_banner_fading_in_is_not_taken(self):
        task = ChaosMode(MEMORY_FADING)
        self.assertFalse(chaos_entry.handle_unlock_banner(task))
        self.assertEqual([], task.clicks)

    def test_no_other_mode_is_touched(self):
        for texts in (MEMORY_TAP, MEMORY_BUTTON):
            task = SortieMode(texts)
            self.assertFalse(chaos_entry.handle_unlock_banner(task))
            self.assertEqual(([], 0), (task.clicks, task.stops))

    def test_each_banner_gets_its_own_three_presses_and_the_same_line_stops_after_three(self):
        task = ChaosMode()
        for texts in [MEMORY_TAP] * 3 + [UNIGRAM_TAP] * 3:
            self.assertTrue(chaos_entry.handle_unlock_banner(task.show(texts)))
        assertOnCaption(self, task.clicks, 6)
        self.assertTrue(chaos_entry.handle_unlock_banner(task.show(UNIGRAM_TAP)))
        self.assertEqual(6, len(task.clicks))
        self.assertStopped(task, "Stopped: the unlock banner 'Unigram' did not close after 3 taps.")

    def test_a_stop_on_a_folded_title_stays_in_english(self):
        task = ChaosMode()
        for _ in range(chaos_entry.TAP_LIMIT + 1):
            chaos_entry.handle_unlock_banner(task.show(LOCATION_TAP))
        self.assertStopped(task, "'A new location has been unlocked.' did not close")

    def test_the_banner_is_forgotten_with_the_walk_on_every_start_and_stop(self):
        self.assertIn(chaos_entry.BANNER_LINE, chaos_entry.MARKS)

    def test_the_banner_runs_first_of_the_walk(self):
        self.assertEqual("handle_unlock_banner", chaos_entry.HANDLERS[0].__name__)

    def test_no_screen_of_a_run_or_sharing_a_caption_is_taken(self):
        for label, texts in NOT_BANNERS.items():
            with self.subTest(label):
                task = ChaosMode(texts)
                self.assertFalse(chaos_entry.handle_unlock_banner(task))
                self.assertEqual(([], 0), (task.clicks, task.stops))


if __name__ == "__main__":
    unittest.main()
