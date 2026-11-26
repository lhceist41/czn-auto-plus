"""Check that Story stops with nothing pressed on a Chaos Manifestation screen, and still plays its own screens.

The screens are the boxes OCR read off the Global client: a Chaos run's closing screens (Exploration Results, the run
result won and lost, Saving battle data, the Save Data collection), The Blue Pot's detail, the Manifestation's Team
Formation, its map and the Chaos hub. Story's own lookalikes are a Battle Mission's result, which reads `MVP`, `Reward`
and Confirm in the same places, a chapter's Chaos stage Formation, the chapter panel, a mission detail and the Lobby.
"""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402

from tests.TestRunEnd import ChaosMode, StoryMode, lit, recording, upstream_copy  # noqa: E402
from tests.TestChaosEntry import installed_lists  # noqa: E402
from tests.TestStoryRelay import CHAOS_FORMATION, Relay, frame_with  # noqa: E402
from src.en import story_guard, story_relay  # noqa: E402

# Chaos Manifestation screens, as read live.
EXPLORATION_RESULTS = (("探险结果", 0.691, 0.121), ("MVP", 0.087, 0.209), ("Exploration Lv. 15", 0.657, 0.207), ("92/200", 0.95, 0.209),
                       ("No newly discovered entries.", 0.773, 0.336), ("进入", 0.818, 0.888), ("下一步", 0.94, 0.917))
RUN_RESULT = (("Lv.24", 0.61, 0.114), ("+0", 0.876, 0.123), ("(500/4500)", 0.931, 0.122), ("MVP", 0.087, 0.202), ("The BlúePot", 0.681, 0.237),
              ("Chaos Size I Small", 0.694, 0.273), ("Phase 1", 0.929, 0.277), ("Reward", 0.607, 0.627), ("200", 0.609, 0.747),
              ("150", 0.673, 0.746), ("…", 0.226, 0.825), ("进入", 0.807, 0.887), ("确认", 0.917, 0.917))
# A lost run's result has no MVP.
LOST_RUN_RESULT = (("Lv.13", 0.61, 0.114), ("+0(400/2700)", 0.92, 0.122), ("The BlúePot", 0.682, 0.237), ("Chaos Size I Small", 0.694, 0.274),
                   ("Phase 1", 0.929, 0.277), ("Reward", 0.604, 0.625), ("Battle failed", 0.299, 0.717), ("Sync failed", 0.298, 0.76),
                   ("600", 0.613, 0.747), ("进入", 0.807, 0.887), ("确认", 0.918, 0.918))
SAVING = (("Saving battle data", 0.501, 0.111), ("Rising Drag", 0.13, 0.487), ("Drone Bombi", 0.456, 0.487), ("Blessing of", 0.764, 0.487),
          ("es", 0.838, 0.488), ("Unity of Attack and Defense", 0.182, 0.56), ("围", 0.401, 0.557), ("Tactical Maneuver", 0.468, 0.559),
          ("Tactical Analysis", 0.783, 0.561))
SAVE_DATA = (("存储数据收集完成", 0.501, 0.11), ("0/100pt", 0.108, 0.657), ("0/100pt", 0.427, 0.657), ("20/100pt", 0.746, 0.658),
             ("21550 TB", 0.24, 0.783), ("25150 TB", 0.557, 0.783), ("18150 TB", 0.876, 0.783), ("日", 0.968, 0.732), ("进入", 0.815, 0.881),
             ("下一步", 0.934, 0.918))
BLUE_POT_DETAIL = (("卡厄思显现", 0.176, 0.045), ("0/4+", 0.839, 0.047), ("The Blue Pot", 0.764, 0.216), ("by Chaos.", 0.745, 0.379),
                   ("[Alert] Mutants are inhabiting this area.", 0.836, 0.448), ("[Alert]", 0.735, 0.49), ("this area.", 0.742, 0.523),
                   ("The Chaos Order is inhabiting", 0.852, 0.49), ("ExplorationLv. 15", 0.122, 0.902), ("Reward Info", 0.332, 0.901),
                   ("进入", 0.938, 0.9))
MANIFESTATION_FORMATION = (
    ("√", 0.042, 0.044), ("主战员配置", 0.155, 0.044), ("0/4+", 0.963, 0.047), ("卡厄思显现", 0.759, 0.103), ("The Blue Pot", 0.743, 0.153),
    ("Difficulty", 0.831, 0.214), ("1", 0.829, 0.281), ("2", 0.88, 0.291), ("日", 0.946, 0.266), ("推荐", 0.74, 0.375), ("Lv.5", 0.908, 0.374),
    ("-", 0.972, 0.358), ("Monsters That Appear", 0.762, 0.436), ("LV.5", 0.928, 0.435), ("Q.", 0.97, 0.434), ("Available Loot", 0.738, 0.609),
    ("Q.", 0.969, 0.606), ("First", 0.832, 0.653), ("First", 0.899, 0.653), ("First", 0.967, 0.653), ("200", 0.729, 0.735), ("150", 0.801, 0.735),
    ("400", 0.865, 0.735), ("40", 0.935, 0.734), ("存储数据保存上限", 0.787, 0.813), ("100pt", 0.947, 0.813), ("丝 Preset", 0.103, 0.917),
    ("回0.g", 0.255, 0.916), ("免费", 0.646, 0.912), ("Delegate", 0.735, 0.911), ("进入", 0.945, 0.912),
)
MANIFESTATION_MAP = (("卡厄思显现", 0.176, 0.047), ("0/4+", 0.838, 0.049), ("N", 0.973, 0.031), ("Content Introduction", 0.881, 0.136),
                     ("Chaos", 0.499, 0.344), ("Unconfirmed", 0.52, 0.31), ("2.", 0.873, 0.306), ("Chaos", 0.92, 0.345), ("Unconfirmed", 0.941, 0.309),
                     ("The Blue Pot", 0.32, 0.676), ("?", 0.663, 0.678), ("Unconfirmed", 0.731, 0.679), ("Exploration: 15", 0.304, 0.728),
                     ("Chaos", 0.709, 0.715), ("Small", 0.268, 0.767), ("Chaos Size", 0.866, 0.922))
CHAOS_HUB = (("Chaos", 0.112, 0.047), ("HECOCI-22C-L1", 0.095, 0.155), ("卡厄思显现", 0.245, 0.8), ("零式系统", 0.71, 0.801))
# The stop lines, written out here so a change of wording fails a test. Save Data also opens from a story Formation, so its
# line names no mode.
SAVE_DATA_LINE = "Story stopped on a Save Data screen and pressed nothing. Open a Story chapter, then press Start again."
CHAOS_LINE = "Story stopped on {}, a Chaos Manifestation screen, and pressed nothing. Open a Story chapter, then press Start again."
CHAOS_SCREENS = {
    "Exploration Results": (EXPLORATION_RESULTS, CHAOS_LINE.format("Exploration Results")),
    "run result": (RUN_RESULT, CHAOS_LINE.format("a Chaos run's result")),
    "lost run result": (LOST_RUN_RESULT, CHAOS_LINE.format("a Chaos run's result")),
    "saving": (SAVING, SAVE_DATA_LINE),
    "Save Data": (SAVE_DATA, SAVE_DATA_LINE),
    "The Blue Pot's detail": (BLUE_POT_DETAIL, CHAOS_LINE.format("The Blue Pot's detail")),
    "Manifestation Formation": (MANIFESTATION_FORMATION, CHAOS_LINE.format("the Chaos Manifestation Team Formation")),
    "map": (MANIFESTATION_MAP, CHAOS_LINE.format("the Chaos Manifestation map")),
    "hub": (CHAOS_HUB, CHAOS_LINE.format("the Chaos hub")),
}

# Story's own screens. Battle Missions B1's and B2's results name the mission where a Chaos result names its size.
B1_RESULT = (("Lv.06", 0.61, 0.114), ("+400", 0.868, 0.122), ("(800/1500)", 0.931, 0.122), ("MVP", 0.087, 0.2), ("Chapter 1. Black Rose", 0.713, 0.238),
             ("B1 Battle Missions", 0.693, 0.272), ("Win the battle", 0.662, 0.357), ("Win the battle within 15 turns", 0.71, 0.43),
             ("Win the battle within 12 turns", 0.711, 0.502), ("Reward", 0.606, 0.626), ("45", 0.615, 0.746), ("36,000", 0.779, 0.746),
             ("Next Mission", 0.693, 0.918), ("确认", 0.917, 0.917))
B2_RESULT = (("Lv. 06", 0.61, 0.114), ("+400", 0.859, 0.12), ("（1200/1500)", 0.927, 0.122), ("MVP", 0.087, 0.201), ("B2 Battle Missions", 0.694, 0.272),
             ("Chapter 1. Black'Rose", 0.714, 0.24), ("C", 0.244, 0.333), ("Win the battle", 0.662, 0.357), ("Win the battle within 15 turns", 0.71, 0.43),
             ("Win the battle within 12 turns", 0.711, 0.502), ("Reward", 0.607, 0.627), ("45", 0.615, 0.746), ("36,000", 0.779, 0.746), ("E1", 0.591, 0.887),
             ("Next Mission", 0.693, 0.918), ("进入", 0.807, 0.887), ("确认", 0.917, 0.917))
STORY_CHAOS_STAGE_FORMATION = (
    ("主战员配置", 0.155, 0.047), ("Chaos Missions", 0.741, 0.139), ("The Blue Pot", 0.743, 0.189), ("Q", 0.271, 0.239), ("Rescue Renoa", 0.757, 0.253),
    ("head back to Chaos, the Blue Pot. I hope", 0.814, 0.343), ("To rescue Vice Captain Renoa, We have to", 0.82, 0.311),
    ("we're not too late..", 0.743, 0.376), ("推荐", 0.74, 0.577), ("LV.1", 0.909, 0.58), ("First Achievement Reward", 0.776, 0.637), ("Q", 0.967, 0.631),
    ("Deep Trauma", 0.085, 0.722), ("等级", 0.057, 0.766), ("1,000", 0.728, 0.763), ("40", 0.802, 0.762), ("8", 0.873, 0.763), ("6", 0.94, 0.763),
    ("影", 0.697, 0.813), ("存储数据保存上限", 0.787, 0.815), ("110pt 0", 0.946, 0.815), ("Preset", 0.143, 0.919), ("回0.9", 0.244, 0.916),
    ("N", 0.301, 0.889), ("进入", 0.93, 0.912),
)
CHAPTER_PANEL = (("故事", 0.106, 0.047), ("N", 0.276, 0.024), ("Chapter 1", 0.34, 0.04), ("N", 0.383, 0.022), ("Chapter 2", 0.544, 0.037),
                 ("#01| Uninvited Guests", 0.765, 0.175), ("Chapter 2.", 0.714, 0.142), ("① view Story", 0.684, 0.263), ("Crusaders.", 0.674, 0.367),
                 ("An unexpected transmission arrived from the Holy", 0.805, 0.335), ("ss: 0%", 0.023, 0.47), ("Uninvited Guests", 0.352, 0.436),
                 ("#01", 0.42, 0.503), ("Nightmare heads for the Holy", 0.101, 0.546), ("aven. Before passing through the", 0.109, 0.585),
                 ("s zone, Renoa sends word to an", 0.105, 0.623), ("兴Ark Cin", 0.584, 0.591), ("quaintance.", 0.036, 0.662), ("Reward", 0.665, 0.731),
                 ("600", 0.678, 0.854), ("30", 0.739, 0.854), ("8", 0.804, 0.854), ("42,000", 0.907, 0.854), ("进入", 0.817, 0.93))
MISSION_DETAIL = (("Battle Missions", 0.151, 0.046), ("Chapter1", 0.506, 0.04), ("Client information", 0.749, 0.144),
                  ("Chaos Expeditionary Alliance of Neutral Nations", 0.826, 0.181), ("expedition..! We need a Protos to provide backup", 0.803, 0.296),
                  ("We ran into a powerful enemy during a Chaos", 0.791, 0.264), ("pronto. It would be even better if you bring a strong", 0.809, 0.329),
                  ("Agent with you!", 0.691, 0.361), ("Battle Missions", 0.348, 0.436), ("Battle", 0.583, 0.436), ("Win the battle", 0.719, 0.441),
                  ("B4", 0.442, 0.503), ("Win the battle within 15 turns", 0.77, 0.544), ("Win the battle within 12 turns", 0.77, 0.647),
                  ("Reward", 0.665, 0.732), ("400", 0.68, 0.856), ("30", 0.741, 0.856), ("36,000", 0.908, 0.855), ("9/18", 0.358, 0.933),
                  ("NORMAL", 0.522, 0.932), ("进入", 0.817, 0.93))
# Battle Missions B1's Team Formation under the tutorial's hint, whose second line reads `Save Data` where a save's details do.
TUTORIAL_FORMATION = (
    ("主战员配置", 0.156, 0.047), ("Skip Tutorial", 0.879, 0.055), ("Before starting the battle, you can", 0.228, 0.156),
    ("Chapter 1. Black Rose", 0.765, 0.141), ("strengthen your forces by swapping the", 0.249, 0.192), ("Combatants.", 0.153, 0.259),
    ("Save Data equipped by your", 0.208, 0.225), ("#B1 Battle Missions", 0.778, 0.189), ("推荐", 0.74, 0.254), ("LV.1", 0.91, 0.254),
    ("Monsters That Appear", 0.763, 0.314), ("Lv.1Q", 0.943, 0.312), ("Win the battle", 0.761, 0.494), ("Win the battle within 15 turns", 0.81, 0.567),
    ("等级", 0.271, 0.606), ("Win the battle within 12 turns", 0.81, 0.639), ("First Achievement Reward", 0.776, 0.705), ("Q", 0.968, 0.704),
    ("15000 TB", 0.167, 0.807), ("15000 TB", 0.382, 0.808), ("15000 TB", 0.596, 0.807), ("400", 0.73, 0.832), ("30", 0.801, 0.831),
    ("3", 0.939, 0.831), ("38", 0.978, 0.831), ("Preset", 0.142, 0.919), ("回 1.0", 0.241, 0.917), ("N", 0.3, 0.888), ("进入", 0.93, 0.912),
)
LOBBY = (("等级", 0.054, 0.049), ("24", 0.055, 0.088), ("145/240+", 0.699, 0.049), ("1-Chapter 2, Episode 2", 0.838, 0.194), ("故事", 0.884, 0.156),
         ("Act", 0.744, 0.195), ("Sortie", 0.884, 0.266), ("Simulation", 0.874, 0.353), ("Chaos", 0.891, 0.442), ("Awaiting policies 3", 0.854, 0.555),
         ("方舟城市", 0.883, 0.521), ("Combatants", 0.867, 0.616), ("营救", 0.886, 0.705))

# Upstream's own Confirm, Enter and Next, the handlers behind the stop that press on these screens.
UPSTREAM = upstream_copy(utils, {"handle_confirm", "handle_enter", "handle_next_step"}, is_button_active=lit,
                         reset_mission_status=lambda task: None)


def story_list(reached):
    """Build a Story list as the install leaves it: the stop, then upstream's centred Confirm and the pressing handlers behind it.

    Args:
        reached: Collects the name of every handler a frame reaches behind the stop.

    Returns:
        The list, with `story_guard.install` run on it three times, as every task load runs it.
    """
    def behind(handler):
        def reaching(task):
            reached.append(handler.__name__)
            return handler(task)

        reaching.__name__ = handler.__name__
        return reaching

    stand_in = types.ModuleType("utils_story")
    stand_in.PAGE_HANDLERS = [recording("handle_center_confirm", reached), behind(UPSTREAM.handle_confirm), behind(UPSTREAM.handle_enter),
                              behind(UPSTREAM.handle_next_step)]
    with mock.patch.dict(sys.modules, {"utils_story": stand_in}):
        for _ in range(3):
            story_guard.install()
    return stand_in.PAGE_HANDLERS


def run(task, handler_list):
    """Run one frame through a list the way the run loop does: the first handler to claim it ends the pass.

    Returns:
        The name of the claiming handler, or None.
    """
    return next((handler.__name__ for handler in handler_list if handler(task)), None)


class TestChaosScreens(unittest.TestCase):

    def test_story_stops_on_every_chaos_screen_with_nothing_pressed_and_nothing_behind_reached(self):
        for case, (texts, line) in CHAOS_SCREENS.items():
            with self.subTest(case):
                reached = []
                handler_list = story_list(reached)
                task = StoryMode().show(texts)
                self.assertEqual("handle_chaos_screen", run(task, handler_list))
                self.assertEqual([], task.clicks)
                self.assertEqual([], reached)
                self.assertEqual(1, task.stops)
                self.assertEqual([line], task.notifications)

    def test_no_stop_line_sends_the_player_to_chaos(self):
        """A Chaos start on Save Data is not a run's closing: it deletes the saves under the threshold and begins a new run."""
        for case, (_, line) in CHAOS_SCREENS.items():
            with self.subTest(case):
                self.assertNotIn("start chaos", line.casefold())
                self.assertTrue(line.endswith("Open a Story chapter, then press Start again."))

    def test_chaos_mode_on_its_own_formation_is_left_alone(self):
        task = ChaosMode().show(MANIFESTATION_FORMATION)
        self.assertFalse(story_guard.handle_chaos_screen(task))
        self.assertEqual((0, [], []), (task.stops, task.notifications, task.clicks))


class TestStoryScreens(unittest.TestCase):

    def test_a_battle_mission_result_is_still_confirmed(self):
        for case, texts in (("B1", B1_RESULT), ("B2", B2_RESULT)):
            with self.subTest(case):
                reached = []
                task = StoryMode().show(texts)
                self.assertEqual("handle_confirm", run(task, story_list(reached)))
                self.assertEqual(["确认"], task.pressed())
                self.assertEqual((0.917, 0.917), task.clicks[0][1:3])
                self.assertEqual(0, task.stops)

    def test_the_chapter_panel_and_a_mission_detail_still_get_their_enter(self):
        for case, texts in (("chapter panel", CHAPTER_PANEL), ("mission detail", MISSION_DETAIL)):
            with self.subTest(case):
                task = StoryMode().show(texts)
                self.assertEqual("handle_enter", run(task, story_list([])))
                self.assertEqual([("进入", 0.817, 0.93)], [click[:3] for click in task.clicks])
                self.assertEqual(0, task.stops)

    def test_the_battle_missions_tutorial_formation_still_gets_its_enter(self):
        task = StoryMode().show(TUTORIAL_FORMATION)
        self.assertIsNone(story_guard.chaos_screen(task))
        self.assertEqual("handle_enter", run(task, story_list([])))
        self.assertEqual([("进入", 0.93, 0.912)], [click[:3] for click in task.clicks])
        self.assertEqual((0, []), (task.stops, task.notifications))

    def test_the_lobby_is_left_to_storys_own_stop(self):
        task = StoryMode().show(LOBBY)
        self.assertIsNone(story_guard.chaos_screen(task))
        self.assertFalse(story_guard.handle_chaos_screen(task))


class TestChapterChaosStage(Relay):

    def test_a_chapters_chaos_stage_formation_is_declined(self):
        self.assertIsNone(story_guard.chaos_screen(StoryMode().show(STORY_CHAOS_STAGE_FORMATION)))

    def test_a_chapters_chaos_stage_is_still_handed_to_chaos_mode(self):
        self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
        handler_list = [story_guard.handle_chaos_screen, story_relay.handle_story_chaos_stage]
        self.assertEqual("handle_story_chaos_stage", run(self.story, handler_list))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertEqual([], self.story.notifications)


class TestInstall(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.lists = installed_lists()

    def test_story_has_the_stop_once_right_before_upstreams_centred_confirm(self):
        names = self.lists["utils_story"]
        self.assertEqual(1, names.count("handle_chaos_screen"))
        at = names.index("handle_chaos_screen")
        self.assertEqual("handle_center_confirm", names[at + 1])
        for earlier in ("handle_remote", "restore_stuck_clock", "stop_when_stuck", "check_game_language", "handle_run_menu"):
            with self.subTest(earlier=earlier):
                self.assertLess(names.index(earlier), at)
        for later in ("handle_non_battle_page", "handle_view_event", "handle_confirm", "handle_team_formation", "handle_story_chaos_stage",
                      "handle_enter", "handle_next_step", "handle_run_summary", "handle_save_data"):
            with self.subTest(later=later):
                self.assertGreater(names.index(later), at)

    def test_chaos_and_sortie_lists_do_not_carry_it(self):
        for mode in ("utils_chaos", "utils_sortie"):
            with self.subTest(mode):
                self.assertNotIn("handle_chaos_screen", self.lists[mode])

    def test_apply_registers_the_install_once(self):
        registered = []
        with mock.patch.object(story_guard, "_patched", False), mock.patch.object(story_guard, "register", registered.append):
            story_guard.apply()
            story_guard.apply()
        self.assertEqual([story_guard.install], registered)


if __name__ == "__main__":
    unittest.main()
