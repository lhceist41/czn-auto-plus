"""Check that Daily started on a Chaos Manifestation screen walks back to the Lobby by the back arrows, then runs its chores.

The screens are the boxes OCR read off the Global client where Chaos stops after a run (its formation, The Blue Pot's
detail, the Chaos Manifestation map and the Chaos hub), on the closing screens before them and on look-alikes, with the
player's name, ID and profile lines left out. The arrow pictures are the top-left corners of the same captures, x 0-172
and y 0-102 of 1080p, so they hold the back arrow and nothing of the account. What the way out must never do: press
anything but the four back arrows, press on a dialog, a dim arrow or any other Chaos screen, take over a chore's screens,
or press again once the Lobby has read.
"""

import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import daily, enter  # noqa: E402
from tests.TestChaosEntry import RESUME, RESUME_LINE  # noqa: E402
from tests.TestDailyMode import (ATTENDANCE, ATTENDANCE_ITEMS, ATTENDANCE_STAMPED, ITEMS, LOBBY, MAIL, MAIL_AFTER, MENU,  # noqa: E402
                                 NO_PARK_ROUTE, NOTHING_TO_CLAIM, Daily, Task, placed, run_pass)
from tests.TestExplorationClaim import (DETAIL_AFTER, EMPTY_FRAME, LOBBY_CHAOS, NEAR, NEAR_Y, NEVER, READY_FRAME, RECORD_EMPTY,  # noqa: E402
                                        SWEEP, Exploration)
from tests.TestSimulation import FORM  # noqa: E402

CORNER = (0.0, 0.0, 0.09, 0.095)
UNKNOWN_STOP = "Stopped: Daily does not know this screen and pressed nothing for 30s. Go back to the Lobby, then press Start again."

# Chaos Manifestation's formation, where Chaos stops after a run.
FORMATION = (
    ("主战员配置", 0.155, 0.045), ("0/4+", 0.961, 0.047), ("卡厄思显现", 0.76, 0.103), ("The Blue Pot", 0.744, 0.154), ("Q", 0.272, 0.239),
    ("Difficulty", 0.831, 0.214), ("日", 0.946, 0.266), ("推荐", 0.74, 0.376), ("LV.5", 0.908, 0.375), ("Monsters That Appear", 0.762, 0.436),
    ("LV.5", 0.928, 0.436), ("Q", 0.969, 0.433), ("Available Loot", 0.738, 0.607), ("Q", 0.968, 0.605), ("First", 0.832, 0.654),
    ("First", 0.899, 0.654), ("First", 0.967, 0.654), ("`", 0.341, 0.719), ("200", 0.73, 0.735), ("150", 0.802, 0.736), ("400", 0.866, 0.735),
    ("40", 0.935, 0.735), ("20", 0.056, 0.801), ("等级", 0.057, 0.765), ("20", 0.27, 0.8), ("等级", 0.271, 0.766), ("20", 0.485, 0.8),
    ("等级", 0.484, 0.766), ("存储数据保存上限", 0.789, 0.814), ("100pt0", 0.946, 0.814), ("Preset", 0.142, 0.918), (".9", 0.246, 0.916),
    ("免费", 0.645, 0.912), ("Delegate4", 0.735, 0.912), ("进入", 0.945, 0.913),
)
# The Blue Pot's detail, the map and the hub, as they showed on the walk back after a run.
DETAIL = (
    ("卡厄思显现", 0.176, 0.045), ("0/4+", 0.839, 0.047), ("The Blue Pot", 0.764, 0.216), ("by Chaos.", 0.745, 0.379),
    ("[Alert] Mutants are inhabiting this area.", 0.836, 0.448), ("[Alert]", 0.735, 0.49), ("this area.", 0.742, 0.523),
    ("The Chaos Order is inhabiting", 0.852, 0.49), ("ExplorationLv. 15", 0.122, 0.902), ("Reward Info", 0.332, 0.901), ("进入", 0.938, 0.9),
)
MAP = (
    ("卡厄思显现", 0.176, 0.047), ("0/4+", 0.838, 0.049), ("N", 0.973, 0.031), ("Content Introduction", 0.881, 0.136), ("Chaos", 0.499, 0.344),
    ("Unconfirmed", 0.52, 0.31), ("2.", 0.873, 0.306), ("Chaos", 0.92, 0.345), ("Unconfirmed", 0.941, 0.309), ("The Blue Pot", 0.32, 0.676),
    ("?", 0.663, 0.678), ("Unconfirmed", 0.731, 0.679), ("Exploration: 15", 0.304, 0.728), ("Chaos", 0.709, 0.715), ("Small", 0.268, 0.767),
    ("Chaos Size", 0.866, 0.922),
)
HUB = (("Chaos", 0.112, 0.047), ("卡厄思显现", 0.245, 0.8), ("零式系统", 0.71, 0.801))
# The detail on the first Chaos visit, the tutorial's dialogue across it and its `Space` hint where the Enter sits.
DETAIL_TUTORIAL = (
    ("卡厄思显现", 0.176, 0.044), ("4/4+", 0.839, 0.047), ("企", 0.899, 0.050), ("The Blue Pot", 0.761, 0.216), ("0", 0.967, 0.252),
    ("A street in a city completely consumed", 0.833, 0.348), ("by Chaos.", 0.744, 0.381), ("[Alert] Mutants are inhabiting this area.", 0.835, 0.450),
    ("· [Alert] The Chaos Order is inhabiting", 0.828, 0.491), ("this area.", 0.740, 0.522), ("Elaine", 0.121, 0.753),
    ("Iused the Zero System to recreate the Blue Pot Chaos, Captain.", 0.372, 0.835), ("Exploration Lv. 01", 0.115, 0.901),
    ("Reward Info", 0.334, 0.901), ("Space", 0.935, 0.912),
)
# The formation under the "Tap the screen." tip, its arrow dim, and the formation still drawing in.
FORMATION_TIP = (
    ("√", 0.042, 0.044), ("主战员配置", 0.155, 0.044), ("0/4+", 0.963, 0.047), ("卡厄思显现", 0.759, 0.103), ("The Blue Pot", 0.743, 0.153),
    ("Difficulty", 0.831, 0.214), ("1", 0.829, 0.281), ("2", 0.88, 0.291), ("日", 0.946, 0.266), ("推荐", 0.74, 0.375), ("Lv.5", 0.908, 0.374),
    ("-", 0.972, 0.358), ("Monsters That Appear", 0.762, 0.436), ("LV.5", 0.928, 0.435), ("Q.", 0.97, 0.434), ("Available Loot", 0.738, 0.609),
    ("Q.", 0.969, 0.606), ("First", 0.832, 0.653), ("First", 0.899, 0.653), ("First", 0.967, 0.653), ("200", 0.729, 0.735), ("150", 0.801, 0.735),
    ("400", 0.865, 0.735), ("40", 0.935, 0.734), ("存储数据保存上限", 0.787, 0.813), ("100pt", 0.947, 0.813), ("丝 Preset", 0.103, 0.917),
    ("回0.g", 0.255, 0.916), ("免费", 0.646, 0.912), ("Delegate", 0.735, 0.911), ("进入", 0.945, 0.912),
)
# The closing screens before them and a fight inside a run, which read no Chaos screen Daily knows.
CLOSING = {
    "Exploration Results": (("探险结果", 0.691, 0.121), ("MVP", 0.087, 0.209), ("Exploration Lv. 15", 0.657, 0.207), ("92/200", 0.95, 0.209),
                            ("No newly discovered entries.", 0.773, 0.336), ("进入", 0.818, 0.888), ("下一步", 0.94, 0.917)),
    "run result": (("Lv.24", 0.61, 0.114), ("+0", 0.876, 0.123), ("(500/4500)", 0.931, 0.122), ("MVP", 0.087, 0.202), ("The BlúePot", 0.681, 0.237),
                   ("Chaos Size I Small", 0.694, 0.273), ("Phase 1", 0.929, 0.277), ("Reward", 0.607, 0.627), ("200", 0.609, 0.747),
                   ("150", 0.673, 0.746), ("…", 0.226, 0.825), ("进入", 0.807, 0.887), ("确认", 0.917, 0.917)),
    "Save Data": (("存储数据收集完成", 0.501, 0.11), ("0/100pt", 0.108, 0.657), ("0/100pt", 0.427, 0.657), ("20/100pt", 0.746, 0.658),
                  ("21550 TB", 0.24, 0.783), ("25150 TB", 0.557, 0.783), ("18150 TB", 0.876, 0.783), ("日", 0.968, 0.732), ("进入", 0.815, 0.881),
                  ("下一步", 0.934, 0.918)),
    "fight": (("406/406", 0.213, 0.037), ("118", 0.7641, 0.0505), ("END", 0.0318, 0.4741)),
}
# Story's Chaos-stage formation: The Blue Pot named under Chaos Missions, no Difficulty caption.
STORY_FORMATION = (
    ("主战员配置", 0.155, 0.047), ("Chaos Missions", 0.741, 0.139), ("The Blue Pot", 0.743, 0.189), ("Q", 0.271, 0.239), ("Rescue Renoa", 0.757, 0.253),
    ("head back to Chaos, the Blue Pot. I hope", 0.814, 0.343), ("To rescue Vice Captain Renoa, We have to", 0.82, 0.311),
    ("we're not too late..", 0.743, 0.376), ("推荐", 0.74, 0.577), ("LV.1", 0.909, 0.58), ("First Achievement Reward", 0.776, 0.637),
    ("Q", 0.967, 0.631), ("Deep Trauma", 0.085, 0.722), ("等级", 0.057, 0.766), ("1,000", 0.728, 0.763), ("40", 0.802, 0.762), ("8", 0.873, 0.763),
    ("6", 0.94, 0.763), ("影", 0.697, 0.813), ("存储数据保存上限", 0.787, 0.815), ("110pt 0", 0.946, 0.815), ("Preset", 0.143, 0.919),
    ("回0.9", 0.244, 0.916), ("N", 0.301, 0.889), ("进入", 0.93, 0.912),
)
# The same with The Blue Pot drawn inside the region Chaos's formation names it in and a Difficulty caption: the gate's near miss.
STORY_NEAR_MISS = tuple(("The Blue Pot", 0.743, 0.150) if text == "The Blue Pot" else (text, x, y) for text, x, y in STORY_FORMATION
                        if text != "Rescue Renoa") + (("Difficulty", 0.831, 0.214),)
# Account Info, where one back press too many from a faded Lobby once landed.
ACCOUNT_INFO = (
    ("Account Info", 0.139, 0.044), ("ID Card", 0.066, 0.136), ("Edit ID Card", 0.89, 0.121), ("Display Case", 0.093, 0.22),
    ("Friend List", 0.086, 0.302), ("③ Find Friend", 0.087, 0.386), ("+ Received Invites", 0.099, 0.471), ("Block List", 0.084, 0.554),
    ("Representative Combatant", 0.3, 0.602), ("Featured Card", 0.652, 0.601), ("Share", 0.135, 0.938),
)


def corner(name):
    """Give a frame holding one saved capture's top-left corner, black elsewhere."""
    return placed(name, CORNER)


FORMATION_LIT = corner("daily_back_chaos_formation")
DETAIL_LIT = corner("daily_back_chaos_detail")
MAP_LIT = corner("daily_back_chaos_map")
HUB_LIT = corner("daily_back_chaos_hub")
TIP_DIM = corner("daily_back_chaos_formation_tip")
DRAWING_DIM = corner("daily_back_chaos_formation_drawing")
# Each screen of the way out with its own lit frame and the back arrow it gets.
WAY_OUT = (("formation", FORMATION, FORMATION_LIT, daily.CHAOS_FORMATION_BACK), ("detail", DETAIL, DETAIL_LIT, daily.DETAIL_BACK),
           ("map", MAP, MAP_LIT, daily.MAP_BACK), ("hub", HUB, HUB_LIT, daily.CHAOS_BACK))
# A whole Daily from the Lobby: mail, attendance, nothing to claim, no park.
WHOLE_RUN = ([LOBBY, MENU, MAIL, ITEMS, MAIL_AFTER, ATTENDANCE, ATTENDANCE_ITEMS] + [ATTENDANCE_STAMPED] * (daily.CLAIM_WAIT - 1)
             + [LOBBY] + NOTHING_TO_CLAIM + NO_PARK_ROUTE + [LOBBY])


class Passes:
    """Showing screens a second apart, and the checks on what was pressed."""

    def passes(self, texts, count=1, frame=None):
        """Show a screen for `count` passes, a second apart, stopping once Daily has stopped."""
        for _ in range(count):
            if self.task.disabled:
                return
            run_pass(self.task.show(texts, frame))
            self.tick()

    def run_screens(self, screens):
        for screen in screens:
            texts, frame = screen if isinstance(screen, tuple) and len(screen) == 2 and isinstance(screen[1], np.ndarray) else (screen, None)
            self.passes(texts, frame=frame)

    def assertNeverPressed(self):
        for x, y in self.task.clicks:
            left, top, right, bottom = enter.BUTTON
            self.assertFalse(left <= x <= right and top <= y <= bottom, f"pressed in enter.BUTTON at ({x:.3f}, {y:.3f})")
            for name, (never_x, never_y) in NEVER.items():
                self.assertFalse(abs(x - never_x) < NEAR and abs(y - never_y) < NEAR_Y, f"pressed {name} at ({x:.3f}, {y:.3f})")

    def assertNoPress(self):
        self.assertEqual([], self.task.clicks)
        self.assertEqual([], self.task.keys)


class Leave(Passes, Daily):
    """Daily started on a Chaos screen, the Exploration chore left out as in the other Daily tests."""


class TestWayOut(Leave):

    def test_the_four_screens_get_their_back_arrows_in_order_then_the_first_chore(self):
        """Every press of the way out is exactly at the back arrow, then the Lobby gets the first chore's Menu."""
        for _, texts, frame, _ in WAY_OUT:
            self.passes(texts, frame=frame)
        self.passes(LOBBY)
        self.assertPressed(daily.CHAOS_FORMATION_BACK, daily.DETAIL_BACK, daily.MAP_BACK, daily.CHAOS_BACK, daily.MENU)
        self.assertEqual([daily.BACK] * 4, self.task.clicks[:4])
        self.assertNeverPressed()
        self.assertEqual(0, self.task.disabled)

    def test_after_the_way_out_the_run_is_the_one_a_start_on_the_lobby_makes(self):
        for _, texts, frame, _ in WAY_OUT:
            self.passes(texts, frame=frame)
        state = self.state()
        self.assertIsNone(state["entered"])
        self.assertIsNone(state["leaving"])
        self.assertIsNone(state["exploration"]["screen"])
        self.run_screens(WHOLE_RUN)
        after_way_out = list(self.task.notifications)
        self.task = Task()
        self.run_screens(WHOLE_RUN)
        self.assertEqual(self.task.notifications, after_way_out)
        self.assertStopped("Daily finished: mail claimed; Dream Park is not running")

    def test_the_lobbys_own_rescue_does_not_hold_the_hub(self):
        self.passes(HUB + (("营救", 0.886, 0.705),), frame=HUB_LIT)
        self.assertPressed(daily.CHAOS_BACK)

    def test_a_press_that_lands_on_an_unknown_screen_presses_nothing_more(self):
        self.passes(FORMATION, frame=FORMATION_LIT)
        self.passes(ACCOUNT_INFO, count=daily.UNKNOWN_SECONDS + 1, frame=corner("daily_back_account_info"))
        self.assertPressed(daily.CHAOS_FORMATION_BACK)
        self.assertStopped(UNKNOWN_STOP)

    def test_the_handler_list_puts_the_formation_behind_the_resume_prompt_and_the_simulation_formation(self):
        handlers = daily.PAGE_HANDLERS
        index = handlers.index(daily.handle_daily_chaos_formation)
        self.assertLess(handlers.index(daily.handle_daily_resume_prompt), index)
        self.assertLess(handlers.index(daily.handle_daily_sim_formation), index)
        self.assertLess(index, handlers.index(daily.handle_daily_unknown_screen))


class TestLobbyEndsIt(Leave):

    def test_once_the_lobby_reads_the_four_screens_get_no_press_until_a_new_start(self):
        self.passes(LOBBY)
        self.assertPressed(daily.MENU)
        self.assertIsNone(self.state()["entered"])
        self.task.clicks = []
        for _, texts, frame, _ in WAY_OUT:
            self.passes(texts, count=daily.NAV_WAIT, frame=frame)
        self.assertEqual([], self.task.clicks)
        # A stop forgets the run, as `DailyMode.enable` does on the next start.
        self.task.disable()
        self.task.disabled = 0
        for _, texts, frame, _ in WAY_OUT:
            self.passes(texts, frame=frame)
        self.assertPressed(daily.CHAOS_FORMATION_BACK, daily.DETAIL_BACK, daily.MAP_BACK, daily.CHAOS_BACK)


class TestNothingElse(Leave):

    def test_the_closing_screens_and_a_fight_get_no_press_and_the_unknown_screen_stop(self):
        for label, texts in CLOSING.items():
            with self.subTest(label):
                self.task = Task()
                self.passes(texts, count=daily.UNKNOWN_SECONDS + 1, frame=FORMATION_LIT)
                self.assertNoPress()
                self.assertStopped(UNKNOWN_STOP)

    def test_a_dialog_word_or_a_refused_word_on_a_lit_screen_gets_no_press(self):
        """The resume prompt with its line misread over a readable map, a Cancel, a Confirm, a word no press may touch."""
        self.assertTrue(daily.refused("Delete"))
        resume = tuple(box for box in RESUME if box[0] != RESUME_LINE)
        cases = {"map under the prompt": (MAP + resume, MAP_LIT), "formation with Cancel": (FORMATION + (("取消", 0.400, 0.650),), FORMATION_LIT),
                 "detail with Confirm": (DETAIL + (("确认", 0.600, 0.650),), DETAIL_LIT), "hub with Delete": (HUB + (("Delete", 0.500, 0.500),), HUB_LIT)}
        for label, (texts, frame) in cases.items():
            with self.subTest(label):
                self.task = Task()
                self.passes(texts, count=daily.UNKNOWN_SECONDS + 1, frame=frame)
                self.assertNoPress()
                self.assertStopped(UNKNOWN_STOP)

    def test_the_first_visits_tutorial_dialogue_over_the_detail_gets_no_press(self):
        """The dialogue draws over the detail's Enter, so the detail reads but is not taken, its arrow lit."""
        self.passes(DETAIL_TUTORIAL, count=daily.UNKNOWN_SECONDS + 1, frame=DETAIL_LIT)
        self.assertNoPress()
        self.assertStopped(UNKNOWN_STOP)

    def test_a_missing_part_of_the_formation_or_a_dialog_word_with_anything_attached_gets_no_press(self):
        resume = tuple(("取消 Esc", x, y) if text == "取消" else ("Escap", x, y) if text == "Escape" else (text, x, y)
                       for text, x, y in RESUME if text != RESUME_LINE)
        cases = {"formation without the save limit line": tuple(box for box in FORMATION if box[0] != "存储数据保存上限"),
                 "formation without its header": tuple(box for box in FORMATION if box[0] != "主战员配置")}
        for word, x in (("确定", 0.600), ("Cancel", 0.400), ("Confirm", 0.600), ("Esc 取消", 0.400), ("取消确认", 0.500), ("OK", 0.500)):
            cases[f"formation with {word}"] = FORMATION + ((word, x, 0.650),)
        for label, texts in cases.items():
            with self.subTest(label):
                self.task = Task()
                self.passes(texts, count=daily.UNKNOWN_SECONDS + 1, frame=FORMATION_LIT)
                self.assertNoPress()
                self.assertStopped(UNKNOWN_STOP)
        with self.subTest("map under the prompt read with a key hint"):
            self.task = Task()
            self.passes(MAP + resume, count=daily.UNKNOWN_SECONDS + 1, frame=MAP_LIT)
            self.assertNoPress()
            self.assertStopped(UNKNOWN_STOP)

    def test_story_and_simulation_formations_are_not_chaos_manifestations(self):
        """The Story stage's formation, its near miss with The Blue Pot where Chaos names it, and a Simulation stage's."""
        self.task.show(STORY_NEAR_MISS)
        self.assertTrue(daily.formation_header(self.task))
        self.assertTrue(daily.chaos_formation(self.task))
        for label, texts in (("Story", STORY_FORMATION), ("near miss", STORY_NEAR_MISS), ("Simulation", FORM)):
            with self.subTest(label):
                self.task = Task()
                self.assertFalse(daily.chaos_manifestation_formation(self.task.show(texts)))
                self.passes(texts, count=daily.UNKNOWN_SECONDS + 1, frame=FORMATION_LIT)
                self.assertNoPress()
                self.assertStopped(UNKNOWN_STOP)


class TestArrow(Leave):

    def test_a_dim_arrow_declines_until_lit(self):
        """Under the tip the formation is held for the unknown-screen stop with one saved frame; lit, it gets its one press."""
        self.passes(FORMATION_TIP, count=daily.UNKNOWN_SECONDS + 1, frame=TIP_DIM)
        self.assertNoPress()
        self.assertStopped(UNKNOWN_STOP)
        self.assertEqual(1, len(list(self.unknown_folder.iterdir())))
        self.task = Task()
        self.passes(FORMATION_TIP, count=10, frame=TIP_DIM)
        self.assertIsNotNone(self.state()["unknown_since"])
        self.passes(FORMATION_TIP, frame=FORMATION_LIT)
        self.assertPressed(daily.CHAOS_FORMATION_BACK)
        self.assertIsNone(self.state()["unknown_since"])

    def test_the_saved_corners_read_lit_and_dim_as_the_screens_showed(self):
        for label, frame, lit in (("formation", FORMATION_LIT, True), ("detail", DETAIL_LIT, True), ("map", MAP_LIT, True), ("hub", HUB_LIT, True),
                                  ("formation under the tip", TIP_DIM, False), ("formation drawing in", DRAWING_DIM, False)):
            with self.subTest(label):
                self.assertEqual(lit, daily.back_arrow_lit(self.task.show((), frame)))


class TestCap(Leave):

    def test_a_screen_that_stays_gets_three_spaced_presses_then_the_cap_stop(self):
        for label, texts, frame, target in WAY_OUT:
            with self.subTest(label):
                self.task = Task()
                times = []
                for _ in range(4 * daily.NAV_WAIT + 1):
                    if self.task.disabled:
                        break
                    before = len(self.task.clicks)
                    self.passes(texts, frame=frame)
                    if len(self.task.clicks) > before:
                        times.append(self.clock.now)
                self.assertPressed(*[target] * daily.TAP_LIMITS[target])
                self.assertTrue(all(later - earlier >= daily.NAV_WAIT for earlier, later in zip(times, times[1:])), times)
                self.assertStopped(f"{target} was pressed 3 times")

    def test_each_back_arrow_of_the_way_out_has_a_cap_of_three(self):
        for _, _, _, target in WAY_OUT:
            self.assertEqual(3, daily.TAP_LIMITS[target])
            self.assertEqual(daily.BACK, daily.TARGETS[target])


class TestWithTheExplorationChore(Passes, Exploration):
    """The Exploration chore keeps its own screens, and its way home its whole allowance of presses."""

    def test_the_chore_in_play_takes_its_screens_before_the_way_out(self):
        """Exploration under way, the Lobby never read, every screen lit: the card, the planet and Reward Info, never a back arrow."""
        self.passes(HUB, frame=HUB_LIT)
        self.passes(MAP, frame=MAP_LIT)
        self.passes(DETAIL, frame=DETAIL_LIT)
        self.assertPressed(daily.CHAOS_CARD, daily.PLANET, daily.REWARD_INFO)

    def test_ignored_presses_on_the_way_out_leave_the_chores_way_home_its_own_allowance(self):
        self.task = Task()
        for _, texts, frame, _ in WAY_OUT:
            self.passes(texts, count=daily.NAV_WAIT + 1, frame=frame)
        self.passes(LOBBY_CHAOS)
        taps = self.state()["taps"]
        for _, _, _, target in WAY_OUT:
            self.assertEqual(0, taps[target])
        self.to_exploration()
        self.passes(LOBBY_CHAOS)
        self.passes(HUB, frame=HUB_LIT)
        self.passes(MAP, frame=MAP_LIT)
        self.passes(DETAIL, frame=DETAIL_LIT)
        self.passes(RECORD_EMPTY, count=daily.SETTLE + 2, frame=EMPTY_FRAME)
        for texts, frame in ((DETAIL_AFTER, DETAIL_LIT), (MAP, MAP_LIT), (HUB, HUB_LIT)):
            self.passes(texts, count=daily.NAV_WAIT + 1, frame=frame)
        self.passes(LOBBY_CHAOS)
        way_out = [target for _, _, _, target in WAY_OUT for _ in range(2)]
        self.assertPressed(*way_out, daily.MENU, daily.CHAOS_ENTRY, daily.CHAOS_CARD, daily.PLANET, daily.REWARD_INFO, daily.RECORD_CLOSE,
                           daily.DETAIL_BACK, daily.DETAIL_BACK, daily.MAP_BACK, daily.MAP_BACK, daily.CHAOS_BACK, daily.CHAOS_BACK)
        self.assertStopped("Daily finished")

    def test_no_screen_of_the_walk_gets_a_press_on_what_starts_or_abandons_a_run_with_the_arrow_lit(self):
        """The Exploration sweep again, every frame lit: in each step entered, the formation gets no click at all."""
        lit_ready = np.maximum(READY_FRAME, FORMATION_LIT)
        for index, step in enumerate(daily.STEPS):
            for label, texts in SWEEP.items():
                for frame in (FORMATION_LIT, lit_ready):
                    with self.subTest(step=step.name, screen=label, ready=frame is lit_ready):
                        self.task = Task()
                        self.task.config = {daily.SIM_SETTING: True}
                        steps = self.state()["steps"]
                        for earlier in daily.STEPS[:index]:
                            steps[earlier.name] = daily.DONE
                        self.state()["entered"] = step.name
                        self.passes(texts, count=daily.UNKNOWN_SECONDS + daily.LEAVE_SECONDS + 2, frame=frame)
                        self.assertNeverPressed()
                        if label in ("formation", "resume prompt"):
                            self.assertNoPress()


if __name__ == "__main__":
    unittest.main()
