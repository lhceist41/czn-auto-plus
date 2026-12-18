"""Check that Story closes a tap banner, follows `Go Now` and stops on `Proceed with Tutorial`, pressing nothing else.

The screens are the boxes OCR read off the Global client after a chapter clear, as the bot sees them once the catalog has
mapped them, with the player's name and level left out. What must never happen: a press on `Proceed with Tutorial`; a press
on a banner still fading in; Story's dialogue or entrance tap reaching a banner; the handler in another mode's list, or
taking a chapter map, the Lobby, the hub, a dialog's Confirm or a spend screen.
"""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import daily, dashboard, handlers, story_banner, unlock_banner  # noqa: E402
from tests.TestChaosEntry import upstream_handlers  # noqa: E402
from tests.TestDailyMode import INSTALLS, registered_installs, stand_in  # noqa: E402
from tests.TestDialogTicks import COMPACT  # noqa: E402
from tests.TestStoryScreens import Screen, labels, spend_screens  # noqa: E402

# A new story unlocked after Chapter 2's last episode, over its map: the title arrives folded by the catalog.
GO_NOW = (
    ("故事", 0.106, 0.049), ("Chapter2", 0.403, 0.04), ("Chapter3", 0.606, 0.04), ("N", 0.65, 0.023), ("N", 0.76, 0.023),
    ("You Reap What You Sow", 0.361, 0.281), ("#08-1", 0.396, 0.346), ("A new story has been unlocked.", 0.5, 0.511), ("故事", 0.499, 0.468),
    ("Go Now", 0.505, 0.636),
)
# The tap layout a moment before it, read off the frame alone.
SORTIE_TAP = (("Sortie", 0.500, 0.522), ("[Sortie] has been unlocked.", 0.500, 0.564), ("Tap the screen.", 0.499, 0.936))
# The tutorial banner over the same map.
TRAUMA_CODE = (
    ("故事", 0.106, 0.048), ("Chapter2", 0.403, 0.04), ("Chapter3", 0.606, 0.04), ("N", 0.65, 0.023), ("N", 0.76, 0.023), ("N", 0.973, 0.03),
    ("You Reap What You Sow", 0.36, 0.281), ("#08-", 0.393, 0.347), ("Trauma Code", 0.501, 0.467),
    ("Access to Trauma Code has been activated.", 0.5, 0.51), ("Proceed with Tutorial", 0.505, 0.635),
)
# The question `Go Now` raises.
MOVE_QUESTION = (
    ("故事", 0.106, 0.046), ("Chapter2", 0.403, 0.04), ("N", 0.446, 0.021), ("Chapter 3", 0.606, 0.04), ("N", 0.65, 0.023), ("N", 0.76, 0.023),
    ("You Reap What You Sow", 0.361, 0.281), ("Would you like to move to the selected story node?", 0.501, 0.442), ("ESC", 0.215, 0.592),
    ("取消", 0.348, 0.631), ("进入", 0.536, 0.594), ("确认", 0.667, 0.631),
)
# Chapter 2's map after the question was cancelled, and the map a later run started on.
MAP_AFTER_CANCEL = (
    ("故事", 0.106, 0.047), ("Chapter 2", 0.403, 0.04), ("N", 0.447, 0.022), ("Chapter 3", 0.606, 0.04), ("N", 0.65, 0.023), ("N", 0.76, 0.023),
    ("企", 0.899, 0.049), ("😜", 0.973, 0.031), ("You Reap What You Sow", 0.361, 0.282), ("N", 0.461, 0.306), ("#08-1", 0.395, 0.347),
    ("We Are Wolf Platoon!", 0.084, 0.436), ("#08", 0.14, 0.503), ("03", 0.903, 0.469), ("Holy City Haven", 0.838, 0.533), ("创伤中心", 0.46, 0.591),
    ("N", 0.593, 0.617), ("EP", 0.538, 0.657),
)
MAP_RETEST = (
    ("√", 0.042, 0.045), ("故事", 0.106, 0.047), ("Chapter2", 0.452, 0.038), ("N", 0.496, 0.023), ("Chapter 3", 0.656, 0.04), ("N", 0.699, 0.022),
    ("N", 0.76, 0.023), ("企", 0.899, 0.049), ("We Are Wolf Platoon!", 0.82, 0.436), ("ition: Saving Wolf P #07", 0.397, 0.492), ("#08", 0.878, 0.505),
    ("Twin Star's Shadow [", 0.226, 0.631), ("Exploration Archive Lv.01", 0.194, 0.683), ("Medium", 0.143, 0.73),
)
# The Lobby, and the Story hub its card opens.
LOBBY = (
    ("N", 0.136, 0.032), ("240/240+", 0.698, 0.049), ("★", 0.777, 0.054), ("😜", 0.917, 0.031), ("94%", 0.107, 0.084), ("FT", 0.777, 0.076),
    ("F2", 0.835, 0.076), ("F3", 0.898, 0.076), ("Q", 0.959, 0.076), ("Act 1-Chapter 2, Episode 8", 0.823, 0.194), ("故事", 0.884, 0.156),
    ('apter 2. #07 "Operation: Savir', 0.143, 0.234), ("1/1✔", 0.072, 0.263), ("Operational Command", 0.828, 0.267), ("N", 0.047, 0.336),
    ("Simulation", 0.874, 0.353), ("F4", 0.035, 0.397), ("Chaos", 0.891, 0.442), ("Awaiting policies 3", 0.854, 0.554), ("方舟城市", 0.883, 0.521),
    ("Combatants", 0.867, 0.616), ("营救", 0.885, 0.704), ("N", 0.049, 0.736), ("6d 22h", 0.936, 0.832), ("CORONOMICON", 0.141, 0.886),
    ("GIFT", 0.166, 0.921), ("Upon the SnW", 0.89, 0.925), ("APromrse", 0.895, 0.887),
)
HUB = (
    ("故事", 0.108, 0.047), ("?", 0.147, 0.046), ("HEC0CI-22IC-LI01·", 0.098, 0.155), ("Promotion Mission available", 0.755, 0.182),
    ("Chaos Operations Assessment", 0.768, 0.216), ("故事", 0.331, 0.772), ("N", 0.452, 0.733), ("N", 0.546, 0.732),
    ("Act 1- Chapter 2, Episode 8", 0.269, 0.816), ("Battle Missions", 0.713, 0.772), ("Chapter 3 B6", 0.662, 0.817),
)
NOT_BANNERS = {"move question": MOVE_QUESTION, "map after cancel": MAP_AFTER_CANCEL, "map at a later start": MAP_RETEST, "lobby": LOBBY,
               "hub": HUB, "skip confirm": tuple(COMPACT)}

HANDLER = story_banner.handle_story_unlock_banner.__name__


class Mode(Screen):
    """A mode looking at one screen, recording its taps, what it says and whether it stopped."""

    name = "Story"

    def __init__(self, rows=()):
        super().__init__(labels(rows))
        self.enabled = True
        self.notifications = []
        self.stops = 0
        self.info = {}
        self.keys = []

    def send_key(self, key, *args, **kwargs):
        self.keys.append(key)

    def show(self, rows):
        self.all_texts = labels(rows)
        return self

    def notification(self, message, *args, **kwargs):
        self.notifications.append(message)

    def disable(self):
        self.stops += 1
        self.enabled = False

    def info_set(self, key, value):
        self.info[key] = value

    def info_get(self, key, default=None):
        return self.info.get(key, default)


class StoryMode(Mode):
    pass


class ChaosMode(Mode):
    pass


class SortieMode(Mode):
    pass


def tapped_on(test, task, rows, text):
    """Assert the one tap since the last check landed on the box reading `text`."""
    box = next(box for box in labels(rows) if box.name == text)
    test.assertEqual(1, len(task.taps), task.taps)
    x, y = task.taps.pop()
    test.assertTrue(box.x <= x <= box.x + box.width and box.y <= y <= box.y + box.height, f"tap {(x, y)} off {text!r}")


class Case(unittest.TestCase):

    def assertStoppedFailed(self, task, *phrases):
        self.assertEqual(1, task.stops)
        self.assertEqual(1, len(task.notifications))
        self.assertEqual(task.notifications[0], getattr(task, dashboard.GAVE_UP))
        for phrase in phrases:
            self.assertIn(phrase, task.notifications[0])

    def assertUntouched(self, task):
        self.assertEqual([], task.taps)
        self.assertEqual(0, task.stops)

    def assertStoppedRefusing(self, task, *phrases):
        """Assert the handler stopped Failed with nothing pressed and the press neither counted nor logged."""
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        self.assertEqual([], task.taps)
        self.assertEqual([], task.keys)
        self.assertStoppedFailed(task, *phrases)
        self.assertNotIn(story_banner.PRESSES, vars(task))
        self.assertFalse([line for line in task.logged if line.startswith(("following", "closing"))], task.logged)


class TestLimits(unittest.TestCase):

    def test_a_tap_banner_takes_three_presses_and_go_now_two(self):
        self.assertEqual((3, 2), (story_banner.TAP_LIMIT, story_banner.GO_NOW_LIMIT))


class TestGoNow(Case):

    def test_go_now_is_pressed_and_the_move_is_logged(self):
        task = StoryMode(GO_NOW)
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        tapped_on(self, task, GO_NOW, "Go Now")
        self.assertEqual(0, task.stops)
        self.assertIn("following the unlock banner 'A new story has been unlocked.': A new story has been unlocked.", task.logged)

    def test_the_third_offer_of_the_same_line_stops_with_the_stuck_line(self):
        task = StoryMode(GO_NOW)
        for _ in range(story_banner.GO_NOW_LIMIT):
            self.assertTrue(story_banner.handle_story_unlock_banner(task))
            tapped_on(self, task, GO_NOW, "Go Now")
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        self.assertEqual([], task.taps)
        self.assertStoppedFailed(task, unlock_banner.stuck_stop(unlock_banner.read(task), story_banner.GO_NOW_LIMIT))

    def test_a_banner_with_another_line_counts_afresh(self):
        task = StoryMode(GO_NOW)
        for _ in range(story_banner.GO_NOW_LIMIT):
            story_banner.handle_story_unlock_banner(task)
        task.taps.clear()
        self.assertTrue(story_banner.handle_story_unlock_banner(task.show(SORTIE_TAP)))
        tapped_on(self, task, SORTIE_TAP, "Tap the screen.")
        self.assertTrue(story_banner.handle_story_unlock_banner(task.show(GO_NOW)))
        tapped_on(self, task, GO_NOW, "Go Now")
        self.assertEqual(0, task.stops)

    def test_a_word_no_press_may_touch_under_the_button_stops_instead(self):
        rows = GO_NOW + (("Purchase", 0.505, 0.636),)
        self.assertTrue(daily.refused("Purchase"))
        self.assertStoppedRefusing(StoryMode(rows), "'Purchase'")

    def test_a_refused_press_leaves_the_count_of_the_line_as_it_was(self):
        task = StoryMode(GO_NOW)
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        tapped_on(self, task, GO_NOW, "Go Now")
        task.logged.clear()
        self.assertTrue(story_banner.handle_story_unlock_banner(task.show(GO_NOW + (("Purchase", 0.505, 0.636),))))
        self.assertEqual([], task.taps)
        self.assertEqual(1, getattr(task, story_banner.PRESSES))
        self.assertFalse([line for line in task.logged if line.startswith("following")], task.logged)

    def test_a_tutorial_button_read_at_go_now_stops_whichever_ocr_lists_first(self):
        tutorial = ("Proceed with Tutorial", 0.505, 0.635)
        for name, rows in (("go now first", GO_NOW + (tutorial,)), ("tutorial first", GO_NOW[:-1] + (tutorial, GO_NOW[-1]))):
            with self.subTest(name):
                self.assertStoppedRefusing(StoryMode(rows), "'Proceed with Tutorial'")


class TestTapLayout(Case):

    def test_the_caption_is_pressed(self):
        task = StoryMode(SORTIE_TAP)
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        tapped_on(self, task, SORTIE_TAP, "Tap the screen.")
        self.assertIn(unlock_banner.closing(unlock_banner.read(task)), task.logged)
        self.assertEqual(0, task.stops)

    def test_the_fourth_offer_of_the_same_line_stops(self):
        task = StoryMode(SORTIE_TAP)
        for _ in range(story_banner.TAP_LIMIT):
            self.assertTrue(story_banner.handle_story_unlock_banner(task))
            tapped_on(self, task, SORTIE_TAP, "Tap the screen.")
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        self.assertEqual([], task.taps)
        self.assertStoppedFailed(task, "'Sortie'", f"after {story_banner.TAP_LIMIT} taps")

    def test_a_word_no_press_may_touch_under_the_caption_stops_instead(self):
        self.assertStoppedRefusing(StoryMode(SORTIE_TAP + (("Purchase", 0.499, 0.936),)), "'Purchase'")

    def test_a_caption_fading_in_alone_is_held_with_nothing_pressed(self):
        task = StoryMode(GO_NOW[:7] + SORTIE_TAP[2:])
        self.assertIsNone(unlock_banner.read(task))
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        self.assertUntouched(task)


class TestTutorial(Case):

    def test_proceed_with_tutorial_stops_failed_naming_the_banner_and_pressing_nothing(self):
        task = StoryMode(TRAUMA_CODE)
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        self.assertEqual([], task.taps)
        self.assertStoppedFailed(task, "'Trauma Code'", "'Proceed with Tutorial'")


class TestLeftAlone(Case):

    def test_other_modes_are_left_alone_on_every_banner(self):
        for mode in (ChaosMode, SortieMode):
            for name, rows in (("go now", GO_NOW), ("tap", SORTIE_TAP), ("tutorial", TRAUMA_CODE), ("fading", SORTIE_TAP[2:])):
                with self.subTest(mode=mode.__name__, screen=name):
                    task = mode(rows)
                    self.assertFalse(story_banner.handle_story_unlock_banner(task))
                    self.assertUntouched(task)

    def test_maps_the_lobby_the_hub_and_dialogs_are_not_taken(self):
        for name, rows in NOT_BANNERS.items():
            with self.subTest(screen=name):
                task = StoryMode(rows)
                self.assertFalse(story_banner.handle_story_unlock_banner(task))
                self.assertUntouched(task)

    def test_spend_screens_are_not_taken(self):
        for name, screen_of in spend_screens():
            with self.subTest(screen=name):
                screen = screen_of()
                task = StoryMode()
                task.all_texts, task.frame = screen.all_texts, screen.frame
                self.assertFalse(story_banner.handle_story_unlock_banner(task))
                self.assertUntouched(task)


class TestRunMarks(Case):

    def test_a_stop_or_a_start_forgets_the_presses(self):
        from ok.task.task import BaseTask

        originals = BaseTask.enable, BaseTask.disable
        calls = []
        try:
            BaseTask.disable = BaseTask.enable = lambda task: calls.append(task)
            with mock.patch.object(story_banner, "_patched", False), mock.patch.object(story_banner, "register") as register:
                story_banner.apply()
            for method in (BaseTask.disable, BaseTask.enable):
                task = types.SimpleNamespace(**{name: 1 for name in story_banner.MARKS})
                method(task)
                self.assertEqual({}, vars(task))
        finally:
            BaseTask.enable, BaseTask.disable = originals
        self.assertEqual(2, len(calls))
        register.assert_called_once_with(story_banner.install)

    def test_after_the_presses_are_forgotten_the_same_line_is_pressed_again(self):
        task = StoryMode(GO_NOW)
        for _ in range(story_banner.GO_NOW_LIMIT):
            story_banner.handle_story_unlock_banner(task)
        task.taps.clear()
        for name in story_banner.MARKS:
            vars(task).pop(name, None)
        self.assertTrue(story_banner.handle_story_unlock_banner(task))
        tapped_on(self, task, GO_NOW, "Go Now")
        self.assertEqual(0, task.stops)


def installed_lists():
    """Run every handler-list edit the app registers, in the order `src/globals.py` applies them, on copies of the real modes.

    Returns:
        Each copied mode's handler list, by module name.
    """
    real = {name: sys.modules[name] for name, _ in handlers.each_list()}
    real.update({name: sys.modules[name] for name in ("utils", "utils_chaos", "utils_sortie", "utils_story", daily.__name__)})
    copies = {name: stand_in(module) for name, module in real.items()}
    for name in ("utils_chaos", "utils_sortie", "utils_story"):
        copies[name].PAGE_HANDLERS = upstream_handlers(real[name])
    with mock.patch.dict(sys.modules, copies):
        for _ in range(INSTALLS):
            for install in registered_installs():
                install()
    return {name: copy.PAGE_HANDLERS for name, copy in copies.items() if hasattr(copy, handlers.HANDLER_LIST)}


def answering(entries, task):
    """Run a handler list on one frame the way a mode's run loop does, and name the entry that took it, or None."""
    for handler in entries:
        if handler(task):
            return handler.__name__
    return None


class TestWholeList(Case):
    """Story's list after every install the app runs."""

    @classmethod
    def setUpClass(cls):
        cls.lists = installed_lists()
        cls.story = cls.lists["utils_story"]
        cls.names = [handler.__name__ for handler in cls.story]

    def test_the_handler_sits_once_behind_the_stops_and_ahead_of_the_centred_confirm_and_every_story_tap(self):
        self.assertEqual(1, self.names.count(HANDLER))
        at = self.names.index(HANDLER)
        for earlier in ("handle_remote", "stop_when_stuck", "handle_mission_stop"):
            with self.subTest(earlier):
                self.assertLess(self.names.index(earlier), at)
        for later in ("handle_center_confirm", "handle_enter", "handle_close_page", "handle_enter_story_or_battle", "handle_dialogue",
                      "handle_chapter_map_idle"):
            with self.subTest(later):
                self.assertGreater(self.names.index(later), at)

    def test_no_other_list_holds_it(self):
        for name, entries in self.lists.items():
            if name != "utils_story":
                with self.subTest(name):
                    self.assertNotIn(HANDLER, [handler.__name__ for handler in entries])

    def test_each_banner_goes_to_the_handler(self):
        for name, rows, pressed in (("go now", GO_NOW, "Go Now"), ("tap", SORTIE_TAP, "Tap the screen."), ("tutorial", TRAUMA_CODE, None),
                                    ("fading", SORTIE_TAP[2:], None)):
            with self.subTest(screen=name):
                task = StoryMode(rows)
                self.assertEqual(HANDLER, answering(self.story, task))
                if pressed:
                    tapped_on(self, task, rows, pressed)
                else:
                    self.assertEqual([], task.taps)

    def test_the_move_question_goes_to_the_centred_confirm_which_presses_confirm(self):
        task = StoryMode(MOVE_QUESTION)
        self.assertEqual("handle_center_confirm", answering(self.story, task))
        tapped_on(self, task, MOVE_QUESTION, "确认")

    def test_a_screen_that_is_no_banner_passes_the_handler(self):
        at = self.names.index(HANDLER)
        for name, rows in NOT_BANNERS.items():
            with self.subTest(screen=name):
                task = StoryMode(rows)
                self.assertIsNone(answering(self.story[:at + 1], task))
                self.assertUntouched(task)


if __name__ == "__main__":
    unittest.main()
