"""Check that Story started on the Lobby opens the Story hub and the newest chapter, and that every other Lobby still stops.

The screens are the boxes OCR read off the Global client, as the bot sees them once the catalog has mapped them, with the
player's name left out. What must never happen: a key under a tutorial guide; a second key in one run; the Battle Missions tap
on the hub after the Lobby key; the entry in another mode's list or on any screen but the Lobby and the hub; a press on a
spend screen.
"""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import cv2

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import battle_missions, dashboard, skip_tutorial, story_entry  # noqa: E402
from tests.TestStoryBanner import GO_NOW, LOBBY, Case, ChaosMode, SortieMode, StoryMode, answering, installed_lists, tapped_on  # noqa: E402
from tests.TestStoryScreens import HEIGHT, IMAGES, WIDTH, spend_screens  # noqa: E402

# The Lobby Story was started on, with Chapter 3 next, and the hub its key opened.
LOBBY_CHAPTER_3 = (
    ("等级", 0.055, 0.049), ("N", 0.136, 0.033), ("32", 0.055, 0.09), ("240/240+", 0.698, 0.049), ("FT", 0.777, 0.076), ("★", 0.777, 0.054),
    ("82%", 0.107, 0.084), ("F2", 0.836, 0.077), ("F3", 0.898, 0.076), ("Q", 0.959, 0.076), ("Act 1-Chapter 3, Episode 1", 0.823, 0.194),
    ("故事", 0.884, 0.156), ("he Ark City Research Facility", 0.139, 0.234), ("0/1", 0.065, 0.263), ("Operational Command", 0.828, 0.267),
    ("Simulation", 0.874, 0.353), ("F4", 0.036, 0.397), ("I-C4C>", 0.898, 0.379), ("LIVE", 0.078, 0.453), ("Chaos", 0.891, 0.442),
    ("方舟城市", 0.883, 0.521), ("05:23:51", 0.888, 0.553), ("Combatants", 0.868, 0.617), ("N", 0.049, 0.737), ("营救", 0.886, 0.705),
    ("3d20h", 0.936, 0.832), ("Dahlia", 0.161, 0.926), ("Rate up", 0.161, 0.892), ("Uponthe SnW", 0.889, 0.925), ("APromrse", 0.895, 0.887),
)
HUB_CHAPTER_3 = (
    ("故事", 0.108, 0.047), ("?", 0.147, 0.046), ("N", 0.973, 0.031), ("Promotion Mission available", 0.755, 0.182),
    ("Chaos Operations Assessment", 0.768, 0.216), ("故事", 0.331, 0.772), ("N", 0.452, 0.732), ("N", 0.546, 0.732),
    ("Battle Missions", 0.714, 0.773), ("Act 1- Chapter 3, Episode 1", 0.27, 0.816), ("Chapter 3 B6", 0.662, 0.817),
)
# The same hub with the card's episode line missed, which leaves its title.
HUB_TITLE_ONLY = tuple(row for row in HUB_CHAPTER_3 if not row[0].startswith("Act"))
# The chapter map the card opened.
CHAPTER_3_MAP = (
    ("√", 0.042, 0.045), ("故事", 0.106, 0.047), ("Chapter 2", 0.397, 0.04), ("Chapter 3", 0.601, 0.04), ("N", 0.644, 0.023), ("企", 0.899, 0.049),
    ("D3 Holy City Haven", 0.17, 0.427), ("Progress: 0%", 0.115, 0.472), ("Holy City Haven", 0.464, 0.437), ("#01", 0.536, 0.503),
    ("#02", 0.803, 0.503), ("purpose.", 0.099, 0.663),
)
# The Lobby with the Trauma Code guide up, read with and without `Skip Tutorial` (OCR reads `Act` as `Aot` here).
GUIDE_LOBBY = (
    ("等级", 0.054, 0.049), ("240/240十", 0.698, 0.05), ("Skip Tutorial", 0.879, 0.056), ("Aot 1-Chapter 3, Episode1", 0.822, 0.193),
    ("故事", 0.884, 0.156), ("Operational Command", 0.828, 0.267), ("Simulation", 0.876, 0.352), ("Chaos", 0.89, 0.442),
    ("Please proceed to the Epione Center.", 0.572, 0.552), ("Access to Trauma Code, approved.", 0.567, 0.519), ("方舟城市", 0.883, 0.522),
    ("Combatants", 0.868, 0.617), ("营救", 0.886, 0.705), ("3d21h", 0.937, 0.832),
)
GUIDE_LOBBY_UNSKIPPABLE = tuple(row for row in GUIDE_LOBBY if row[0] != "Skip Tutorial")
# The same guide with neither cue read, which only the Skip Tutorial button's outline on the frame gives away.
GUIDE_LOBBY_UNREAD = tuple(row for row in GUIDE_LOBBY_UNSKIPPABLE if not row[0].startswith("Please proceed"))
# The Lobby with a season guide up, which has no Skip Tutorial button and no `Please proceed to the` line, read with an episode
# line where the capture read `Chapter 4 Completed`.
SEASON_GUIDE_LOBBY = (
    ("等级", 0.054, 0.049), ("240/240十", 0.698, 0.05), ("35", 0.055, 0.09), ("13%", 0.107, 0.085), ("E1", 0.776, 0.077),
    ("Act 1-Chapter 5, Episode 1", 0.844, 0.194), ("故事", 0.883, 0.157), ("le Ark City Research Facility", 0.138, 0.235),
    ("Operational Command", 0.827, 0.267), ("Simulation", 0.876, 0.353), ("Chaos", 0.891, 0.442), ("Awaiting policies", 0.853, 0.556),
    ("方舟城市", 0.883, 0.521), ("Combatants", 0.868, 0.617), ("营救", 0.886, 0.705), ("CORONOMICON", 0.142, 0.888), ("GIFT", 0.166, 0.921),
    ("the banner and Events page.", 0.492, 0.898), ("You can enter Galactic Disaster through", 0.533, 0.863), ("3d 11h", 0.937, 0.833),
    ("Upon theSnW", 0.889, 0.925), ("APromrse", 0.894, 0.887),
)
# The same Lobby once the guide is gone.
SEASON_LOBBY = tuple(row for row in SEASON_GUIDE_LOBBY if not row[0].startswith(("the banner", "You can enter")))
# The Lobby with its Story entry read and the episode line under it missed.
LOBBY_NO_EPISODE = tuple(row for row in LOBBY_CHAPTER_3 if not row[0].startswith("Act"))
# The hub with a purchase box read over the Story card's episode line.
HUB_UNDER_PURCHASE = (*HUB_CHAPTER_3, ("Purchase", 0.27, 0.816))
# An idle Lobby with its menu hidden reads only the speech bubble, which the dialogue tap wakes.
IDLE_LOBBY = (("If I were born in a peaceful era, I'd probably have", 0.227, 0.247),)
# The Lobby of an account whose story is finished, and the hub its key opened, with Battle Missions' Chapter 4 B1 waiting.
LOBBY_FINISHED = (
    ("等级", 0.055, 0.049), ("36", 0.056, 0.09), ("N", 0.136, 0.032), ("28%", 0.107, 0.084), ("2/240÷", 0.708, 0.049), ("目", 0.846, 0.03),
    ("N", 0.972, 0.03), ("FT", 0.777, 0.076), ("★", 0.777, 0.055), ("F2", 0.836, 0.076), ("F3", 0.898, 0.076), ("Q", 0.959, 0.076),
    ("Chapter 4 Completed", 0.844, 0.194), ("故事", 0.884, 0.156), ("ark City Research Facility", 0.129, 0.234), ("0/1", 0.064, 0.263),
    ("Operational Command", 0.828, 0.266), ("N", 0.047, 0.336), ("Simulation", 0.874, 0.353), ("F4", 0.035, 0.397), ("Chaos", 0.891, 0.442),
    ("Awaiting policies", 0.85, 0.554), ("方舟城市", 0.883, 0.521), ("Combatants", 0.867, 0.617), ("营救", 0.886, 0.705), ("N", 0.049, 0.738),
    ("3d7h", 0.94, 0.832), ("CORONOMICON", 0.135, 0.887), ("GIFT", 0.16, 0.921), ("Uponthe SnW", 0.889, 0.925), ("APromrse", 0.895, 0.887),
)
HUB_FINISHED = (
    ("故事", 0.108, 0.047), ("?", 0.147, 0.047), ("N", 0.973, 0.031), ("Chapter 4 Completed", 0.291, 0.817), ("故事", 0.33, 0.772),
    ("N", 0.546, 0.732), ("Battle Missions", 0.713, 0.773), ("Chapter 4 B1", 0.661, 0.817),
)
# The same Lobby and hub with the finished line missed.
LOBBY_FINISHED_NO_LINE = tuple(row for row in LOBBY_FINISHED if row[0] != "Chapter 4 Completed")
HUB_FINISHED_TITLE_ONLY = tuple(row for row in HUB_FINISHED if row[0] != "Chapter 4 Completed")
LOBBIES = {"chapter 3": LOBBY_CHAPTER_3, "chapter 2": LOBBY, "story finished": LOBBY_FINISHED}

ENTRY = story_entry.handle_lobby_story_entry.__name__
CARD = story_entry.handle_hub_story_card.__name__


class Clock:
    """A monotonic clock the test moves by hand."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


def lobby_frame(outlined=False):
    """Give a Lobby capture, with the Skip Tutorial button's outline drawn where a tutorial guide shows it."""
    frame = cv2.imread(str(IMAGES / "main.png"))
    if outlined:
        left, top, right, bottom = skip_tutorial.OUTLINE
        cv2.rectangle(frame, (round(left * WIDTH), round(top * HEIGHT)), (round(right * WIDTH), round(bottom * HEIGHT)), (235, 235, 235), 2)
    return frame


class Entry(Case):

    def setUp(self):
        self.clock = Clock()
        patch = mock.patch.object(story_entry, "time", types.SimpleNamespace(monotonic=self.clock.monotonic))
        patch.start()
        self.addCleanup(patch.stop)

    def entered(self, rows=LOBBY_CHAPTER_3):
        """Start Story on a Lobby and let it press the key."""
        task = StoryMode(rows)
        self.assertTrue(story_entry.handle_lobby_story_entry(task))
        self.assertEqual([story_entry.STORY_KEY], task.keys)
        task.keys.clear()
        return task


class TestLobbyKey(Entry):

    def test_story_started_on_the_lobby_presses_its_story_key_once_and_taps_nothing(self):
        for name, rows in LOBBIES.items():
            with self.subTest(lobby=name):
                task = StoryMode(rows)
                self.assertTrue(story_entry.handle_lobby_story_entry(task))
                self.assertEqual(["1"], task.keys)
                self.assertEqual([], task.taps)
                self.assertEqual(0, task.stops)
                self.assertIn("Story starts on the Lobby, opening the Story hub", task.logged)

    def test_the_lobby_still_showing_is_waited_on_with_nothing_pressed_then_stops_after_five_seconds(self):
        task = self.entered()
        self.clock.now += story_entry.WAIT_SECONDS - 0.1
        self.assertTrue(story_entry.handle_lobby_story_entry(task))
        self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))
        self.clock.now += 0.1
        self.assertTrue(story_entry.handle_lobby_story_entry(task))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertStoppedFailed(task, story_entry.LOBBY_STOP)

    def test_a_lobby_after_another_screen_is_left_to_the_lobby_stop_with_no_second_key(self):
        task = self.entered()
        self.assertFalse(story_entry.handle_lobby_story_entry(task.show(HUB_CHAPTER_3)))
        self.clock.now += 60
        self.assertFalse(story_entry.handle_lobby_story_entry(task.show(LOBBY_CHAPTER_3)))
        self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))

    def test_a_tutorial_guide_on_the_lobby_stops_failed_with_no_key(self):
        for name, rows in (("skip tutorial", GUIDE_LOBBY), ("guide line only", GUIDE_LOBBY_UNSKIPPABLE)):
            with self.subTest(name):
                task = StoryMode(rows)
                self.assertTrue(story_entry.handle_lobby_story_entry(task))
                self.assertEqual(([], []), (task.keys, task.taps))
                self.assertStoppedFailed(task, story_entry.GUIDE_STOP)

    def test_a_tutorial_guide_shown_only_by_its_outline_stops_failed_with_no_key(self):
        task = StoryMode(GUIDE_LOBBY_UNREAD)
        task.frame = lobby_frame(outlined=True)
        self.assertTrue(story_entry.handle_lobby_story_entry(task))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertStoppedFailed(task, story_entry.GUIDE_STOP)
        self.assertTrue(getattr(task, dashboard.GAVE_UP))

    def test_a_lobby_capture_without_the_outline_still_gets_the_key(self):
        task = StoryMode(GUIDE_LOBBY_UNREAD)
        task.frame = lobby_frame()
        self.assertTrue(story_entry.handle_lobby_story_entry(task))
        self.assertEqual((["1"], [], 0), (task.keys, task.taps, task.stops))

    def test_a_guide_without_a_skip_button_stops_failed_with_no_key(self):
        task = StoryMode(SEASON_GUIDE_LOBBY)
        self.assertTrue(story_entry.handle_lobby_story_entry(task))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertStoppedFailed(task, story_entry.GUIDE_STOP)
        self.assertTrue(getattr(task, dashboard.GAVE_UP))

    def test_the_same_lobby_without_the_guide_still_gets_the_key(self):
        task = StoryMode(SEASON_LOBBY)
        self.assertTrue(story_entry.handle_lobby_story_entry(task))
        self.assertEqual((["1"], [], 0), (task.keys, task.taps, task.stops))

    def test_the_lobby_read_without_its_episode_line_is_still_waited_on_then_stops_after_five_seconds(self):
        task = self.entered()
        self.assertTrue(story_entry.handle_lobby_story_entry(task.show(LOBBY_NO_EPISODE)))
        self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))
        self.clock.now += story_entry.WAIT_SECONDS
        self.assertTrue(story_entry.handle_lobby_story_entry(task.show(LOBBY_NO_EPISODE)))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertStoppedFailed(task, story_entry.LOBBY_STOP)

    def test_a_story_that_has_been_on_a_chapter_map_never_presses_the_lobby_key(self):
        task = StoryMode(CHAPTER_3_MAP)
        self.assertFalse(story_entry.handle_lobby_story_entry(task))
        self.assertFalse(story_entry.handle_lobby_story_entry(task.show(LOBBY_CHAPTER_3)))
        self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))

    def test_other_modes_on_the_lobby_are_left_to_their_stop(self):
        for mode in (ChaosMode, SortieMode):
            with self.subTest(mode.__name__):
                task = mode(LOBBY_CHAPTER_3)
                self.assertFalse(story_entry.handle_lobby_story_entry(task))
                self.assertEqual(([], []), (task.keys, task.taps))
                self.assertNotIn(story_entry.ENTRY, vars(task))

    def test_screens_that_are_not_the_lobby_are_not_taken(self):
        for name, rows in (("idle lobby", IDLE_LOBBY), ("hub", HUB_CHAPTER_3), ("chapter map", CHAPTER_3_MAP), ("banner", GO_NOW)):
            with self.subTest(name):
                task = StoryMode(rows)
                self.assertFalse(story_entry.handle_lobby_story_entry(task))
                self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))

    def test_spend_screens_are_not_taken(self):
        for name, screen_of in spend_screens():
            for pressed in (False, True):
                with self.subTest(screen=name, after_the_key=pressed):
                    screen = screen_of()
                    task = StoryMode()
                    task.all_texts, task.frame = screen.all_texts, screen.frame
                    if pressed:
                        # The hub card is looked for only after the Lobby key.
                        setattr(task, story_entry.ENTRY, (self.clock.now, False))
                    self.assertFalse(story_entry.handle_lobby_story_entry(task))
                    self.assertFalse(story_entry.handle_hub_story_card(task))
                    self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))


class TestFinishedStory(Entry):
    """An account whose story is finished reads `Chapter 4 Completed` where the episode line was, on the Lobby and the hub."""

    def test_the_lobby_with_a_finished_story_is_the_lobby_and_without_either_line_is_not(self):
        self.assertTrue(story_entry.lobby_shown(StoryMode(LOBBY_FINISHED)))
        for name, rows in (("finished, line missed", LOBBY_FINISHED_NO_LINE), ("episode line missed", LOBBY_NO_EPISODE)):
            with self.subTest(name):
                self.assertFalse(story_entry.lobby_shown(StoryMode(rows)))

    def test_the_finished_line_counts_only_under_the_story_entry(self):
        rows = tuple(("Chapter 4 Completed", 0.291, 0.817) if row[0] == "Chapter 4 Completed" else row for row in LOBBY_FINISHED)
        self.assertFalse(story_entry.lobby_shown(StoryMode(rows)))

    def test_the_lobby_without_either_line_gets_no_key(self):
        task = StoryMode(LOBBY_FINISHED_NO_LINE)
        self.assertFalse(story_entry.handle_lobby_story_entry(task))
        self.assertEqual(([], []), (task.keys, task.taps))

    def test_after_the_key_the_hub_of_a_finished_story_is_left_to_battle_missions(self):
        for name, hub in (("read whole", HUB_FINISHED), ("card line missed", HUB_FINISHED_TITLE_ONLY)):
            with self.subTest(hub=name):
                task = self.entered(LOBBY_FINISHED)
                self.assertTrue(vars(task)[story_entry.FINISHED])
                self.assertFalse(story_entry.handle_hub_story_card(task.show(hub)))
                self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))
                self.assertNotIn(story_entry.CARD, vars(task))

    def test_a_hub_card_that_reads_finished_is_left_alone_after_any_lobby_key(self):
        task = self.entered()
        self.assertNotIn(story_entry.FINISHED, vars(task))
        self.assertFalse(story_entry.handle_hub_story_card(task.show(HUB_FINISHED)))
        self.assertFalse(story_entry.handle_hub_story_card(task.show(HUB_FINISHED_TITLE_ONLY)))
        self.assertEqual(([], 0), (task.taps, task.stops))


class TestHubCard(Entry):

    def test_after_the_lobby_key_the_hub_opens_the_story_card_not_battle_missions(self):
        task = self.entered()
        self.assertTrue(story_entry.handle_hub_story_card(task.show(HUB_CHAPTER_3)))
        tapped_on(self, task, HUB_CHAPTER_3, "Act 1- Chapter 3, Episode 1")
        self.assertIn("Story hub, opening the newest chapter", task.logged)
        self.assertEqual(0, task.stops)

    def test_a_card_read_without_its_episode_line_is_tapped_on_its_title(self):
        task = self.entered()
        self.assertTrue(story_entry.handle_hub_story_card(task.show(HUB_TITLE_ONLY)))
        x, y = task.taps.pop()
        self.assertLess(x / task.width, battle_missions.HUB_CARD_REGION[0])
        self.assertAlmostEqual(0.772, y / task.height, delta=0.02)

    def test_a_purchase_read_over_the_story_card_stops_failed_with_nothing_pressed(self):
        task = self.entered()
        self.assertTrue(story_entry.handle_hub_story_card(task.show(HUB_UNDER_PURCHASE)))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertStoppedFailed(task, "Purchase", "Story card")
        self.assertNotIn(story_entry.CARD, vars(task))

    def test_without_the_lobby_key_the_hub_is_left_to_battle_missions(self):
        task = StoryMode(HUB_CHAPTER_3)
        self.assertFalse(story_entry.handle_hub_story_card(task))
        self.assertEqual([], task.taps)

    def test_the_hub_still_showing_is_waited_on_then_stops_after_five_seconds(self):
        task = self.entered()
        story_entry.handle_hub_story_card(task.show(HUB_CHAPTER_3))
        task.taps.clear()
        self.clock.now += story_entry.WAIT_SECONDS - 0.1
        self.assertTrue(story_entry.handle_hub_story_card(task))
        self.assertEqual(([], 0), (task.taps, task.stops))
        self.clock.now += 0.1
        self.assertTrue(story_entry.handle_hub_story_card(task))
        self.assertEqual([], task.taps)
        self.assertStoppedFailed(task, story_entry.HUB_STOP)

    def test_a_hub_after_the_chapter_opened_is_left_to_battle_missions(self):
        task = self.entered()
        story_entry.handle_hub_story_card(task.show(HUB_CHAPTER_3))
        task.taps.clear()
        self.assertFalse(story_entry.handle_hub_story_card(task.show(CHAPTER_3_MAP)))
        self.clock.now += 60
        self.assertFalse(story_entry.handle_hub_story_card(task.show(HUB_CHAPTER_3)))
        self.assertEqual(([], 0), (task.taps, task.stops))


class TestRunMarks(unittest.TestCase):

    def test_a_stop_or_a_start_forgets_the_presses(self):
        from ok.task.task import BaseTask

        originals = BaseTask.enable, BaseTask.disable
        calls = []
        try:
            BaseTask.disable = BaseTask.enable = lambda task: calls.append(task)
            with mock.patch.object(story_entry, "_patched", False), mock.patch.object(story_entry, "register") as register:
                story_entry.apply()
            for method in (BaseTask.disable, BaseTask.enable):
                task = types.SimpleNamespace(**{name: 1 for name in story_entry.MARKS})
                setattr(task, story_entry.ON_CHAPTER, True)
                method(task)
                self.assertEqual({}, vars(task))
        finally:
            BaseTask.enable, BaseTask.disable = originals
        self.assertEqual(2, len(calls))
        register.assert_called_once_with(story_entry.install)


class TestWholeList(Entry):
    """Story's list, and the other modes', after every install the app runs."""

    @classmethod
    def setUpClass(cls):
        cls.lists = installed_lists()
        cls.story = cls.lists["utils_story"]
        cls.names = [handler.__name__ for handler in cls.story]

    def test_the_lobby_key_sits_once_right_ahead_of_the_lobby_stop_and_the_card_right_ahead_of_battle_missions(self):
        self.assertEqual(1, self.names.count(ENTRY))
        self.assertEqual(self.names.index("handle_non_battle_page") - 1, self.names.index(ENTRY))
        self.assertEqual(1, self.names.count(CARD))
        self.assertEqual(self.names.index("handle_story_hub") - 1, self.names.index(CARD))
        for earlier in ("stop_when_stuck", "handle_mission_stop", "handle_story_unlock_banner", "handle_center_confirm"):
            with self.subTest(earlier):
                self.assertLess(self.names.index(earlier), self.names.index(ENTRY))

    def test_no_other_list_holds_either(self):
        for name, entries in self.lists.items():
            if name != "utils_story":
                with self.subTest(name):
                    self.assertFalse({ENTRY, CARD} & {handler.__name__ for handler in entries})

    def test_story_started_on_the_lobby_plays_on_through_the_hub_into_the_chapter(self):
        task = StoryMode(LOBBY_CHAPTER_3)
        self.assertEqual(ENTRY, answering(self.story, task))
        self.assertEqual((["1"], [], 0), (task.keys, task.taps, task.stops))
        self.assertEqual(CARD, answering(self.story, task.show(HUB_CHAPTER_3)))
        tapped_on(self, task, HUB_CHAPTER_3, "Act 1- Chapter 3, Episode 1")
        # No handler takes a chapter map's first frame: the map's pan waits for it to settle.
        self.assertIsNone(answering(self.story, task.show(CHAPTER_3_MAP)))
        self.assertIn(story_entry.ON_CHAPTER, vars(task))
        self.assertEqual(0, task.stops)

    def test_story_started_on_a_finished_lobby_opens_the_hub_and_then_battle_missions(self):
        task = StoryMode(LOBBY_FINISHED)
        self.assertEqual(ENTRY, answering(self.story, task))
        self.assertEqual((["1"], [], 0), (task.keys, task.taps, task.stops))
        self.assertIn("Story starts on the Lobby, opening the Story hub", task.logged)
        task.keys.clear()
        self.assertEqual("handle_story_hub", answering(self.story, task.show(HUB_FINISHED)))
        tapped_on(self, task, HUB_FINISHED, "Battle Missions")
        self.assertEqual(([], 0), (task.keys, task.stops))

    def test_a_finished_lobby_reached_later_in_the_run_still_stops_story(self):
        task = StoryMode(LOBBY_FINISHED)
        answering(self.story, task)
        answering(self.story, task.show(HUB_FINISHED))
        task.taps.clear()
        self.assertEqual("handle_non_battle_page", answering(self.story, task.show(LOBBY_FINISHED)))
        self.assertEqual((["1"], []), (task.keys, task.taps))
        self.assertEqual(1, task.stops)

    def test_a_lobby_reached_later_in_the_run_still_stops_story(self):
        task = StoryMode(LOBBY_CHAPTER_3)
        answering(self.story, task)
        answering(self.story, task.show(HUB_CHAPTER_3))
        answering(self.story, task.show(CHAPTER_3_MAP))
        task.taps.clear()
        self.assertEqual("handle_non_battle_page", answering(self.story, task.show(LOBBY_CHAPTER_3)))
        self.assertEqual((["1"], []), (task.keys, task.taps))
        self.assertEqual(1, task.stops)

    def test_a_lobby_after_a_chapter_map_stops_story_with_no_key(self):
        """Also how a relayed run hands Story back: started again on the chapter map."""
        task = StoryMode(CHAPTER_3_MAP)
        answering(self.story, task)
        task.taps.clear()
        self.assertEqual("handle_non_battle_page", answering(self.story, task.show(LOBBY_CHAPTER_3)))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertEqual(1, task.stops)

    def test_a_guide_without_a_skip_button_stops_story_with_nothing_pressed(self):
        task = StoryMode(SEASON_GUIDE_LOBBY)
        self.assertEqual(ENTRY, answering(self.story, task))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertStoppedFailed(task, story_entry.GUIDE_STOP)

    def test_a_hub_after_a_chapter_map_still_opens_battle_missions(self):
        task = StoryMode(CHAPTER_3_MAP)
        answering(self.story, task)
        task.taps.clear()
        self.assertEqual("handle_story_hub", answering(self.story, task.show(HUB_CHAPTER_3)))
        tapped_on(self, task, HUB_CHAPTER_3, "Battle Missions")

    def test_the_lobby_read_without_its_episode_line_after_the_key_is_held_then_stops_failed(self):
        task = StoryMode(LOBBY_CHAPTER_3)
        self.assertEqual(ENTRY, answering(self.story, task))
        task.keys.clear()
        self.assertEqual(ENTRY, answering(self.story, task.show(LOBBY_NO_EPISODE)))
        self.assertEqual(([], [], 0), (task.keys, task.taps, task.stops))
        self.clock.now += story_entry.WAIT_SECONDS
        self.assertEqual(ENTRY, answering(self.story, task.show(LOBBY_CHAPTER_3)))
        self.assertEqual(([], []), (task.keys, task.taps))
        self.assertStoppedFailed(task, story_entry.LOBBY_STOP)

    def test_the_hub_without_the_lobby_key_still_opens_battle_missions(self):
        task = StoryMode(HUB_CHAPTER_3)
        self.assertEqual("handle_story_hub", answering(self.story, task))
        tapped_on(self, task, HUB_CHAPTER_3, "Battle Missions")

    def test_chaos_and_sortie_keep_their_lobby_stop(self):
        for mode, module in ((ChaosMode, "utils_chaos"), (SortieMode, "utils_sortie")):
            with self.subTest(mode.__name__):
                task = mode(LOBBY_CHAPTER_3)
                (lobby_stop,) = [handler for handler in self.lists[module] if handler.__name__ == "handle_non_battle_page"]
                self.assertTrue(lobby_stop(task))
                self.assertEqual(([], []), (task.keys, task.taps))
                self.assertEqual(1, task.stops)


if __name__ == "__main__":
    unittest.main()
