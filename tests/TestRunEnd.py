"""Check that Chaos passes the closing screens of the run that reaches the run limit, then stops on a Chaos start screen.

The screens are the boxes OCR read off the Global client after a won run and a lost one, as the bot logged them once
the catalog had mapped them: Exploration Results, the run result before and after its Confirm draws, Saving battle
data, the Save Data collection with its Next, Save complete, a blank frame, then The Blue Pot's detail or the Team
Formation. After a lost run a TIP page follows Save Data, which the closing does not pass. A position the log did not
give is placed where the screen shows that line. What the closing must never do: press anything on a Save
Data screen but its Next, press a box outside the Next button, delete a save, act on a dialog, or stop a run Story relayed.
"""

import ast
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402
import utils_chaos  # noqa: E402

from src.en import handlers, run_end, story_relay  # noqa: E402
from src.en.screen import centre_of  # noqa: E402
from tests.fakes import HEIGHT, WIDTH, FakeBox  # noqa: E402
from tests.TestChaosEntry import DETAIL, FORMATION, HUB, LOBBY, MAP, installed_lists  # noqa: E402
from tests.TestChaosScreens import SETTLEMENT  # noqa: E402
from tests.TestSpendGuard import CHAOS_INFO, whole_list_replay  # noqa: E402

START = 1_000.0
LIMIT = 3

# Exploration Results: title and Next as logged, the other lines where the page prints them.
RESULT_PAGE = [("探险结果", 0.625, 0.122), ("Exploration Lv. 15", 0.20, 0.20), ("MVP", 0.087, 0.30), ("92/200", 0.30, 0.25),
               ("No newly discovered entries.", 0.50, 0.70), ("进入", 0.815, 0.885), ("下一步", 0.940, 0.917)]
# The run result, before its Confirm draws and after.
RUN_RESULT_EARLY = [("Lv.24", 0.6104, 0.1139), ("+0", 0.876, 0.1231), ("(500/4500)", 0.9302, 0.1222), ("MVP", 0.087, 0.2023),
                    ("The Blue Pot", 0.6854, 0.237), ("Chaos Size I Small", 0.6969, 0.2731), ("Phase 1", 0.9323, 0.2769), ("Reward", 0.624, 0.6259)]
RUN_RESULT = RUN_RESULT_EARLY + [("200", 0.60, 0.72), ("150", 0.66, 0.72), ("进入", 0.807, 0.887), ("确认", 0.917, 0.917)]
# A won run's result and a lost one's, which reads no `MVP`, as logged.
WON_RESULT = [("Lv.12", 0.610, 0.114), ("+0", 0.867, 0.123), ("(1800/2600)", 0.926, 0.122), ("MVP", 0.087, 0.202), ("The BlúePot", 0.681, 0.237),
              ("Chaos Size I Small", 0.694, 0.274), ("Phase 1", 0.929, 0.277), ("Reward", 0.607, 0.627), ("1,200", 0.609, 0.747),
              ("150", 0.673, 0.747), ("进入", 0.807, 0.887), ("确认", 0.917, 0.917)]
LOST_RESULT = [("Lv.13", 0.610, 0.114), ("+0(400/2700)", 0.920, 0.122), ("The BlúePot", 0.682, 0.237), ("Chaos Size I Small", 0.694, 0.274),
               ("Phase 1", 0.929, 0.277), ("Reward", 0.604, 0.625), ("Battle failed", 0.299, 0.717), ("Sync failed", 0.298, 0.760),
               ("600", 0.613, 0.747), ("进入", 0.807, 0.887), ("确认", 0.918, 0.918)]
# What followed both lost runs on file: Save Data, then a TIP page with two `Move` buttons and its own Next, then the Team
# Formation once a hand pressed that Next. The second loss's result too.
SAVE_DATA_AFTER_LOSS = [("存储数据收集完成", 0.501, 0.110), ("日", 0.210, 0.604), ("0/100pt", 0.109, 0.657), ("0/100pt", 0.427, 0.658),
                        ("20/100pt", 0.746, 0.658), ("▼12500 TB", 0.228, 0.782), ("18600TB", 0.555, 0.783), ("21150 TB", 0.876, 0.783),
                        ("日", 0.968, 0.732), ("进入", 0.815, 0.881), ("下一步", 0.934, 0.918)]
TIP = [("TIP", 0.501, 0.287), ("The Blue Pot", 0.501, 0.345), ("推荐", 0.411, 0.395), ("Lv.5", 0.622, 0.395), ("推荐", 0.411, 0.460),
       ("Enemy Info", 0.398, 0.523), ("Details", 0.587, 0.522), ("Q", 0.628, 0.519),
       ("You can further upgrade your Agents through the methods below.", 0.499, 0.597), ("Combatant Promotion Materials", 0.431, 0.671),
       ("D", 0.627, 0.670), ("Move", 0.666, 0.672), ("Partner Promotion Materials", 0.419, 0.744), ("∇", 0.625, 0.740), ("Move", 0.665, 0.745),
       ("进入", 0.813, 0.881), ("下一步", 0.934, 0.917), ("1-101J- 1-1E5-1DC0DEH", 0.500, 0.969)]
LOST_RESULT_AGAIN = [("Lv.13", 0.609, 0.114), ("+0(1600/2700)", 0.915, 0.122), ("The Blúe Pot", 0.681, 0.237), ("Chaos Size | Small", 0.693, 0.272),
                     ("Phase 1", 0.929, 0.277), ("Reward", 0.604, 0.625), ("Battle failed", 0.299, 0.717), ("Sync failed", 0.298, 0.760),
                     ("600", 0.613, 0.747), ("进入", 0.807, 0.887), ("确认", 0.918, 0.918)]
SAVE_DATA_AFTER_LOSS_AGAIN = [("存储数据收集完成", 0.501, 0.110), ("0/100pt", 0.109, 0.657), ("0/100pt", 0.426, 0.658), ("0/100pt", 0.742, 0.657),
                              ("15500 TB", 0.239, 0.781), ("24020TB", 0.552, 0.781), ("日", 0.968, 0.732), ("▼ 11950 TB", 0.866, 0.784),
                              ("进入", 0.815, 0.881), ("下一步", 0.934, 0.918)]
TIP_AGAIN = [("0", 0.281, 0.030), ("000", 0.706, 0.029), ("TIP", 0.501, 0.287), ("The Blue Pot", 0.501, 0.345), ("推荐", 0.411, 0.395),
             ("Lv.5", 0.622, 0.394), ("推荐", 0.411, 0.460), ("Enemy Info", 0.398, 0.522), ("Details", 0.587, 0.522), ("Q", 0.628, 0.519),
             ("You can further upgrade your Agents through the methods below.", 0.499, 0.597), ("Combatant Promotion Materials", 0.431, 0.671),
             ("D", 0.627, 0.670), ("Move", 0.666, 0.672), ("Partner Promotion Materials", 0.420, 0.744), ("∇", 0.625, 0.741), ("Move", 0.665, 0.745),
             ("进入", 0.813, 0.881), ("下一步", 0.934, 0.917), ("1-101J- J1-155 -1DC 0DEH", 0.499, 0.969)]
# Story's Battle Mission results, as logged: `MVP`, `Reward` and the same Confirm, with the mission where Chaos reads its size.
BATTLE_MISSION_RESULTS = {
    "B1": [("Lv.06", 0.610, 0.114), ("+400", 0.868, 0.122), ("(800/1500)", 0.931, 0.122), ("MVP", 0.087, 0.200),
           ("Chapter 1. Black Rose", 0.713, 0.238), ("B1 Battle Missions", 0.693, 0.272), ("Win the battle", 0.662, 0.357),
           ("Win the battle within 15 turns", 0.710, 0.430), ("Win the battle within 12 turns", 0.711, 0.502), ("Reward", 0.606, 0.626),
           ("45", 0.615, 0.746), ("36,000", 0.779, 0.746), ("Next Mission", 0.693, 0.918), ("确认", 0.917, 0.917)],
    "B2": [("Lv. 06", 0.610, 0.114), ("+400", 0.859, 0.120), ("（1200/1500)", 0.927, 0.122), ("MVP", 0.087, 0.201),
           ("B2 Battle Missions", 0.694, 0.272), ("Chapter 1. Black'Rose", 0.714, 0.240), ("C", 0.244, 0.333), ("Win the battle", 0.662, 0.357),
           ("Win the battle within 15 turns", 0.710, 0.430), ("Win the battle within 12 turns", 0.711, 0.502), ("Reward", 0.607, 0.627),
           ("45", 0.615, 0.746), ("36,000", 0.779, 0.746), ("E1", 0.591, 0.887), ("Next Mission", 0.693, 0.918), ("进入", 0.807, 0.887),
           ("确认", 0.917, 0.917)],
    # B4's, its mission line read as two boxes.
    "B4 split": [("Lv. 09", 0.611, 0.114), ("+400", 0.866, 0.122), ("(400/2300)", 0.932, 0.122), ("MVP", 0.086, 0.200),
                 ("Chapter 1. Black Rose", 0.714, 0.240), ("B4 Battle", 0.664, 0.273), ("Missions", 0.723, 0.274), ("Win the battle", 0.662, 0.357),
                 ("Win the battle within 15 turns", 0.709, 0.430), ("Win the battle within 12 turns", 0.711, 0.502), ("Reward", 0.607, 0.627),
                 ("45", 0.615, 0.745), ("36,000", 0.779, 0.746), ("Next Mission", 0.693, 0.918), ("进入", 0.807, 0.887), ("确认", 0.917, 0.916)],
}
SAVING = [("Saving battle data", 0.5005, 0.112), ("20/100pt", 0.1115, 0.6565), ("0/100pt", 0.4245, 0.6583), ("40/100pt", 0.7448, 0.6546),
          ("1407 TB", 0.2474, 0.7833), ("1155 TB", 0.5698, 0.7833), ("1176 TB", 0.8849, 0.7833)]
# The Save Data collection: three saves, the `进入` key hint on the Next button's top edge, and Next.
SAVE_DATA = [("存储数据收集完成", 0.500, 0.112), ("M", 0.1826, 0.2079), ("20/100pt", 0.1115, 0.6574), ("0/100pt", 0.426, 0.6583),
             ("40/100pt", 0.7453, 0.6583), ("30250 TB", 0.2344, 0.7824), ("17400 TB", 0.5578, 0.7833), ("27870TB", 0.8693, 0.7833),
             ("进入", 0.815, 0.881), ("下一步", 0.934, 0.918)]
SAVE_COMPLETE = [("存储数据收集完成", 0.5005, 0.1102), ("A", 0.1828, 0.2065), ("20/100pt", 0.113, 0.6583), ("Save complete", 0.1823, 0.7602),
                 ("30250TB", 0.2349, 0.7824), ("Save complete", 0.501, 0.7602), ("400TB", 0.5682, 0.7824)]
BLANK = []
# What followed Save complete on a won last run, as logged: the Chaos title alone, the map with only its title, Content
# Introduction and Chaos Size drawn, then the Team Formation 6 s later with nothing pressed.
CHAOS_TITLE = [("Chaos", 0.499, 0.344)]
MAP_DRAWING = [("卡厄思显现", 0.176, 0.047), ("N", 0.973, 0.031), ("0/4+", 0.838, 0.049), ("Content Introduction", 0.881, 0.136),
               ("Chaos Size", 0.866, 0.922)]
SAVE_DIALOG = SAVE_DATA + [("Delete this Save Data?", 0.500, 0.450), ("取消", 0.400, 0.650), ("确认", 0.600, 0.650)]
SAVE_DETAILS = [("Save Data", 0.20, 0.15), ("Can Apply Mutation", 0.50, 0.50), ("下一步", 0.934, 0.918)]
# The Next button, as a crop of the Save Data collection bounds it, and the trash icons of the three saves, where upstream's
# `_archive_value_at` reads each save's value 0.107 left and 0.025 above the icon.
NEXT_BUTTON = (0.786, 0.883, 0.977, 0.954)
TRASH = [(0.2344 + 0.107, 0.7824 + 0.025), (0.5578 + 0.107, 0.7833 + 0.025), (0.8693 + 0.107, 0.7833 + 0.025)]
# Screens met inside a run: a card removal with a lit Confirm at the round button, a shop, Chaos Info, a battle and the Settlement.
CARD_REMOVAL = [("Remove", 0.50, 0.08), ("Strike", 0.30, 0.50), ("Defend", 0.50, 0.50), ("确认", 0.917, 0.917)]
SHOP = [("Dellang Shop", 0.15, 0.05), ("Refresh", 0.30, 0.90), ("120", 0.50, 0.55), ("Leave", 0.940, 0.917)]
BATTLE = [("406/406", 0.213, 0.037), ("118", 0.7641, 0.0505), ("END", 0.0318, 0.4741)]
IN_RUN = {"card removal": CARD_REMOVAL, "shop": SHOP, "Chaos Info": CHAOS_INFO, "battle": BATTLE, "Settlement": SETTLEMENT}

# The Team Formation for one pass more than the hold, which ends the closing on it.
HELD_FORMATION = [FORMATION] * (run_end.LANDING_HOLD + 1)

CLOSING_FRAMES = {"Exploration Results": RESULT_PAGE, "run result early": RUN_RESULT_EARLY, "run result": RUN_RESULT, "saving": SAVING,
                  "Save Data": SAVE_DATA, "Save complete": SAVE_COMPLETE, "blank": BLANK, "Save Data dialog": SAVE_DIALOG,
                  "Save Data details": SAVE_DETAILS, "detail": DETAIL, "formation": FORMATION, **IN_RUN}
# Upstream's handlers behind the closing one that press on these screens, the stuck taps and the deleting one among them.
BEHIND = ("handle_data_collected", "handle_save_data", "handle_center_confirm", "handle_enter", "handle_dialogue", "handle_event_task",
          "handle_stuck_log", "handle_next_step", "handle_confirm", "handle_expedition_result_announcing")


def upstream_copy(module, names, **overrides):
    """Copy a vendored module with fresh, unwrapped copies of some of its functions, as its source defines them.

    Earlier test modules in the same process leave the fork's wrappers on the real functions, and the closing handler
    must be checked against upstream's own box choice.

    Args:
        module: The real module.
        names: The functions to rebuild from source.
        **overrides: Names to set in the copy's namespace, which the rebuilt functions read.

    Returns:
        The copy.
    """
    copy = types.ModuleType(module.__name__)
    vars(copy).update(vars(module))
    vars(copy).update(overrides)
    source = Path(module.__file__).read_text(encoding="utf-8")
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            exec(compile(ast.Module([node], []), module.__file__, "exec"), vars(copy))  # noqa: S102
    return copy


def lit(task, box):
    return task.lit


UTILS = upstream_copy(utils, {"handle_next_step", "handle_confirm", "handle_auto_stop", "_get_config_value"}, is_button_active=lit)
CHAOS = upstream_copy(utils_chaos, {"handle_data_collected"}, _get_config_value=UTILS._get_config_value)


class Clock:
    """Monotonic time the test moves by hand."""

    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now


class Mode:
    """A mode looking at one screen, recording what it presses, says and whether it stopped."""

    def __init__(self, rounds=LIMIT - 1, **config):
        self.name = "自动卡厄思模式"
        self.width, self.height = WIDTH, HEIGHT
        self.config = {run_end.LIMIT: LIMIT, run_end.SAVE_THRESHOLD: 0, **config}
        self.node_status = {"total_rounds": rounds}
        self.clicks = []
        self.logged = []
        self.notifications = []
        self.feature_calls = []
        self.features = {}
        self.stops = 0
        self.lit = True
        self.all_texts = []

    def show(self, texts):
        self.all_texts = [FakeBox(text, x, y) for text, x, y in texts]
        return self

    def click_box(self, box, *args, **kwargs):
        x, y = centre_of(box, self.width, self.height)
        self.clicks.append((box.name, round(x, 3), round(y, 3), box))

    def click(self, x, y, *args, **kwargs):
        self.clicks.append((None, round(x, 3), round(y, 3), None))

    def sleep(self, seconds):
        pass

    def find_feature(self, feature_name=None, **kwargs):
        self.feature_calls.append(feature_name)
        return self.features.get(feature_name, [])

    def log_info(self, message, notify=False):
        self.logged.append(message)

    def notification(self, message, title=None, tray=False):
        self.notifications.append(message)

    def disable(self):
        # As `apply` wraps `BaseTask.disable` in the app.
        run_end.forgetting(run_end.MARKS, lambda task: None)(self)
        self.stops += 1

    def pressed(self):
        return [name for name, *_ in self.clicks]


class ChaosMode(Mode):
    pass


class SortieMode(Mode):
    pass


class StoryMode(Mode):
    pass


def recording(name, reached):
    def handler(task):
        reached.append(name)
        return False

    handler.__name__ = name
    return handler


class RunEndCase(unittest.TestCase):
    """Runs the closing handler over the vendored `utils` copy, on a clock the test moves."""

    def setUp(self):
        self.clock = Clock()
        patches = (mock.patch.dict(sys.modules, {"utils": UTILS}), mock.patch.object(run_end, "clock", self.clock))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def tick(self, seconds=1.0):
        self.clock.now += seconds

    def counted(self, mode=ChaosMode, **config):
        """Build a mode on the pass that counts its last run: the handler saw one run fewer, then upstream counted it."""
        task = mode(**config)
        task.show(RESULT_PAGE)
        self.assertIs(False, run_end.finish_last_run(task))
        task.node_status["total_rounds"] += 1
        self.tick()
        return task

    def run_on(self, task, texts):
        self.tick()
        return run_end.finish_last_run(task.show(texts))


class TestInactive(RunEndCase):
    """No closing without a limit reached by a run this handler saw counted, or in another mode."""

    def test_limit_off_or_not_reached_presses_nothing(self):
        for label, config, rounds in (("off", {run_end.LIMIT: 0}, 5), ("not reached", {}, LIMIT - 2)):
            with self.subTest(label):
                task = ChaosMode(rounds=rounds - 1, **config)
                self.assertIs(False, run_end.finish_last_run(task.show(RESULT_PAGE)))
                task.node_status["total_rounds"] += 1
                for texts in (RUN_RESULT, SAVE_DATA, FORMATION):
                    self.assertIs(False, self.run_on(task, texts))
                self.assertEqual([], task.clicks)
                self.assertEqual(0, task.stops)

    def test_sortie_and_story_are_left_to_upstream(self):
        for mode in (SortieMode, StoryMode):
            with self.subTest(mode.__name__):
                task = mode()
                self.assertIs(False, run_end.finish_last_run(task.show(RESULT_PAGE)))
                task.node_status["total_rounds"] += 1
                self.assertIs(False, self.run_on(task, RUN_RESULT))
                self.assertEqual([], task.clicks)

    def test_a_limit_lowered_mid_run_is_left_to_upstreams_stop_at_once(self):
        task = ChaosMode(rounds=2, **{run_end.LIMIT: 5})
        self.assertIs(False, run_end.finish_last_run(task.show(BATTLE)))
        task.config[run_end.LIMIT] = 2
        for texts in (BATTLE, RUN_RESULT):
            self.assertIs(False, self.run_on(task, texts))
            self.assertIs(True, UTILS.handle_auto_stop(task))
        self.assertEqual([], task.clicks)

    def test_a_limit_raised_mid_closing_gives_the_next_last_run_a_closing_of_its_own(self):
        task = self.counted(**{run_end.SAVE_THRESHOLD: 62000})
        for _ in range(run_end.PRESS_LIMIT):
            self.assertIs(True, self.run_on(task, SAVE_DATA))
        for _ in range(17):
            self.assertIs(True, self.run_on(task, BLANK))
        task.config[run_end.LIMIT] = LIMIT + 1
        self.assertIs(False, self.run_on(task, BATTLE))
        self.assertIs(False, self.run_on(task, RESULT_PAGE))
        task.node_status["total_rounds"] += 1
        self.assertIs(True, self.run_on(task, SAVE_DATA))
        self.assertEqual(["下一步"] * (run_end.PRESS_LIMIT + 1), task.pressed())
        self.assertEqual(0, task.stops)
        self.assertIn(f"run {LIMIT + 1} of {LIMIT + 1} done, passing its closing screens before stopping", task.logged)
        self.assertEqual(2, sum("not applied to the last run" in line for line in task.logged))
        for _ in range(run_end.CLOSING_SECONDS - 1):
            self.assertIs(True, self.run_on(task, BLANK))
        self.assertEqual(0, task.stops)
        self.assertIs(True, self.run_on(task, BLANK))
        self.assertEqual(1, task.stops)

    def test_a_limit_switched_off_mid_closing_and_on_again_is_left_to_upstreams_stop(self):
        task = self.counted()
        for _ in range(5):
            self.assertIs(True, self.run_on(task, BLANK))
        task.config[run_end.LIMIT] = 0
        self.assertIs(False, self.run_on(task, BATTLE))
        task.config[run_end.LIMIT] = LIMIT
        for texts in (BATTLE, SHOP):
            self.assertIs(False, self.run_on(task, texts))
        self.assertIs(True, UTILS.handle_auto_stop(task))
        self.assertEqual([], task.clicks)

    def test_a_first_pass_with_the_limit_already_reached_declines(self):
        task = ChaosMode(rounds=LIMIT)
        self.assertIs(False, run_end.finish_last_run(task.show(RUN_RESULT)))
        self.assertEqual([], task.clicks)


class TestWonRun(RunEndCase):
    """A won last run gets the result's Confirm and Save Data's Next, then stops on the landing."""

    def chain(self, task, frames):
        auto_stopped = []
        for texts in frames:
            claimed = self.run_on(task, texts)
            if not claimed and UTILS.handle_auto_stop(task):
                auto_stopped.append(texts)
        return auto_stopped

    def test_the_closing_screens_get_exactly_the_presses_every_run_gets_and_it_stops_on_the_landing(self):
        """The second chain is the logged end of a won last run: the detail, then the Team Formation 14 s later with nothing pressed."""
        for label, landing in (("formation", HELD_FORMATION), ("detail first", [DETAIL] * 14 + HELD_FORMATION)):
            with self.subTest(label):
                task = self.counted()
                frames = [RUN_RESULT_EARLY, RUN_RESULT_EARLY, RUN_RESULT, SAVING, SAVING, SAVE_DATA, SAVE_COMPLETE, BLANK, *landing]
                self.assertEqual([], self.chain(task, frames))
                self.assertEqual(["确认", "下一步"], task.pressed())
                self.assertEqual(1, task.stops)
                self.assertEqual([f"Stopped after {LIMIT} runs, on the Team Formation."], task.notifications)

    def test_exploration_results_still_up_gets_its_next_and_upstreams_result_handler_is_not_reached(self):
        task = self.counted()
        reached = []
        chain = [run_end.finish_last_run, recording("handle_expedition_result_announcing", reached)]
        self.tick()
        self.assertEqual("finish_last_run", next((handler.__name__ for handler in chain if handler(task.show(RESULT_PAGE))), None))
        self.assertEqual([], reached)
        self.assertEqual(LIMIT, task.node_status["total_rounds"])
        self.assertEqual([], self.chain(task, [RUN_RESULT, SAVE_DATA, *HELD_FORMATION]))
        self.assertEqual(["下一步", "确认", "下一步"], task.pressed())
        self.assertEqual(1, task.stops)

    def test_a_confirm_off_the_round_button_is_not_pressed(self):
        """Upstream takes a Confirm anywhere across the bottom band; only the round button's counts."""
        task = self.counted()
        self.assertIs(True, self.run_on(task, RUN_RESULT_EARLY + [("确认", 0.600, 0.917)]))
        self.assertEqual([], task.clicks)
        control = ChaosMode().show(RUN_RESULT_EARLY + [("确认", 0.600, 0.917)])
        self.assertIs(True, UTILS.handle_confirm(control))

    def test_a_grey_confirm_is_not_pressed(self):
        task = self.counted()
        task.lit = False
        self.assertIs(True, self.run_on(task, RUN_RESULT))
        self.assertEqual([], task.clicks)
        task.lit = True
        self.assertIs(True, self.run_on(task, RUN_RESULT))
        self.assertEqual(["确认"], task.pressed())


class TestLostRun(RunEndCase):
    """A lost last run's result, which reads `Chaos Size` but no `MVP`, gets the won result's Confirm, and Save Data its Next."""

    def test_a_lost_result_gets_its_confirm_save_data_its_next_and_the_tip_page_nothing(self):
        """Both losses on file showed a TIP page after Save Data, which the closing does not know: it waits, then stops."""
        for label, frames in (("first loss", [LOST_RESULT, SAVE_DATA_AFTER_LOSS, TIP]),
                              ("second loss", [LOST_RESULT_AGAIN, SAVE_DATA_AFTER_LOSS_AGAIN, TIP_AGAIN])):
            with self.subTest(label):
                task = self.counted()
                *closing, tip = frames
                for texts in closing:
                    self.assertIs(True, self.run_on(task, texts))
                self.assertEqual([("确认", 0.918, 0.918), ("下一步", 0.934, 0.918)], [click[:3] for click in task.clicks])
                for _ in range(run_end.CLOSING_SECONDS):
                    if task.stops:
                        break
                    self.assertIs(True, self.run_on(task, tip))
                self.assertEqual(["确认", "下一步"], task.pressed())
                self.assertEqual(1, task.stops)
                self.assertEqual(1, len(task.notifications))
                self.assertIn(f"Stopped after {LIMIT} runs. The last run's closing screens did not finish", task.notifications[0])

    def test_battle_mission_results_are_not_taken(self):
        for label, texts in BATTLE_MISSION_RESULTS.items():
            with self.subTest(label):
                self.assertIs(False, run_end.run_result(ChaosMode().show(texts)))
                task = self.counted()
                for _ in range(run_end.CLOSING_SECONDS + 1):
                    self.assertIs(True, self.run_on(task, texts))
                self.assertEqual([], task.clicks)
                self.assertEqual(1, task.stops)
                self.assertIn("did not finish", task.notifications[0])
                # Its mission line is what declines it: without that line it reads as a won result.
                bare = [entry for entry in texts if "Missions" not in entry[0]]
                self.assertIs(True, run_end.run_result(ChaosMode().show(bare)))

    def test_a_won_result_behaves_as_today(self):
        task = self.counted()
        for texts in (WON_RESULT, SAVE_DATA, *HELD_FORMATION):
            self.assertIs(True, self.run_on(task, texts))
        self.assertEqual(["确认", "下一步"], task.pressed())
        self.assertEqual([f"Stopped after {LIMIT} runs, on the Team Formation."], task.notifications)
        for dropped in ("MVP", "Chaos Size"):
            with self.subTest(f"without {dropped}"):
                self.assertIs(True, run_end.run_result(ChaosMode().show([entry for entry in WON_RESULT if not entry[0].startswith(dropped)])))
        self.assertIs(False, run_end.run_result(ChaosMode().show([entry for entry in WON_RESULT if not entry[0].startswith(("MVP", "Chaos Size"))])))


class TestSaveData(RunEndCase):
    """A Save Data screen gets its Next and nothing else, and a dialog stops the run."""

    def test_only_next_is_pressed_with_saves_under_a_threshold_and_upstreams_deletion_is_never_reached(self):
        """With 62000 TB set, upstream would delete all three saves; the closing presses only Next, inside its button."""
        def chain_on(task, chain):
            task.show(SAVE_DATA)
            task.features = {"deletecards": [FakeBox("trash", x, y, width=40, height=40) for x, y in TRASH]}
            with handlers.answering(CHAOS, run_end.SAVE_THRESHOLD, lambda task_, value: 62000):
                return next((handler.__name__ for handler in chain if handler(task)), None)

        control = ChaosMode()
        self.assertEqual("handle_data_collected", chain_on(control, [CHAOS.handle_data_collected, UTILS.handle_next_step]))
        self.assertEqual(["trash"], control.pressed())
        task = self.counted()
        self.tick()
        self.assertEqual("finish_last_run", chain_on(task, [run_end.finish_last_run, CHAOS.handle_data_collected, UTILS.handle_next_step]))
        self.assertEqual(["下一步"], task.pressed())
        self.assertEqual([], task.feature_calls)
        left, top, right, bottom = NEXT_BUTTON
        for _, _, _, box in task.clicks:
            self.assertGreaterEqual(box.x, left * WIDTH)
            self.assertLessEqual(box.x + box.width, right * WIDTH)
            self.assertGreaterEqual(box.y, top * HEIGHT)
            self.assertLessEqual(box.y + box.height, bottom * HEIGHT)
        self.assertNotIn("进入", task.pressed())

    def test_a_threshold_above_zero_is_said_once_not_to_apply_to_the_last_run(self):
        task = self.counted(**{run_end.SAVE_THRESHOLD: 62000})
        for texts in (RUN_RESULT, SAVE_DATA):
            self.run_on(task, texts)
        self.assertEqual(1, sum("not applied to the last run" in line for line in task.logged))
        quiet = self.counted()
        self.run_on(quiet, SAVE_DATA)
        self.assertFalse(any("not applied" in line for line in quiet.logged))

    def test_a_dialog_or_a_saves_details_stop_the_run_with_nothing_pressed(self):
        for label, texts in (("delete dialog", SAVE_DIALOG), ("details", SAVE_DETAILS)):
            with self.subTest(label):
                task = self.counted()
                self.assertIs(True, self.run_on(task, texts))
                self.assertEqual([], task.clicks)
                self.assertEqual(1, task.stops)
                self.assertEqual(1, len(task.notifications))

    def test_save_data_without_saves_gets_its_next_once(self):
        task = self.counted()
        self.assertIs(True, self.run_on(task, [("存储数据收集完成", 0.500, 0.112), ("下一步", 0.934, 0.918)]))
        self.assertEqual(["下一步"], task.pressed())

    def test_a_misread_next_or_one_reaching_above_the_button_is_never_pressed(self):
        """Upstream takes `下一` within its edit distance and tests the centre only."""
        title = [("存储数据收集完成", 0.500, 0.112)]
        misread = [FakeBox("下一", 0.900, 0.920)]
        tall = [FakeBox("下一步", 0.934, 0.910, height=100)]
        exact = [FakeBox("下一步", 0.934, 0.918)]
        for label, boxes, pressed in (("misread alone", misread, []), ("misread listed first", misread + exact, [exact[0]]),
                                      ("tall box", tall, [])):
            with self.subTest(label):
                task = self.counted()
                task.show(title)
                task.all_texts += boxes
                self.tick()
                self.assertIs(True, run_end.finish_last_run(task))
                self.assertEqual(pressed, [box for *_, box in task.clicks])
        control = ChaosMode().show(title)
        control.all_texts += misread + tall
        self.assertIs(True, UTILS.handle_next_step(control))
        self.assertEqual(["下一"], control.pressed())

    def test_save_data_wins_over_the_run_result_and_a_cancel_anywhere_stops(self):
        task = self.counted()
        self.assertIs(True, self.run_on(task, SAVE_DATA[:1] + RUN_RESULT))
        self.assertEqual([], task.clicks)
        self.assertEqual(1, task.stops)
        task = self.counted()
        self.assertIs(True, self.run_on(task, [("Something went wrong", 0.5, 0.45), ("确认", 0.6, 0.65), ("取消", 0.4, 0.65)]))
        self.assertEqual([], task.clicks)
        self.assertEqual(1, task.stops)


class TestStops(RunEndCase):
    """Anything else is held with nothing pressed until a stop."""

    def test_a_landing_the_game_rests_on_ends_the_closing_once_it_has_held(self):
        for texts, place in ((FORMATION, "the Team Formation"), (HUB, "the Chaos hub"), (LOBBY, "the Lobby")):
            with self.subTest(place):
                task = self.counted()
                for _ in range(run_end.LANDING_HOLD):
                    self.assertIs(True, self.run_on(task, texts))
                self.assertEqual(0, task.stops)
                self.assertIs(True, self.run_on(task, texts))
                self.assertEqual([], task.clicks)
                self.assertEqual([f"Stopped after {LIMIT} runs, on {place}."], task.notifications)

    def test_the_map_and_the_detail_are_held_until_closing_time_runs_out_and_then_named(self):
        for texts, place in ((MAP, "the Chaos Manifestation map"), (DETAIL, "The Blue Pot's detail")):
            with self.subTest(place):
                task = self.counted()
                for _ in range(run_end.CLOSING_SECONDS):
                    self.assertIs(True, self.run_on(task, texts))
                self.assertEqual(0, task.stops)
                self.assertIs(True, self.run_on(task, texts))
                self.assertEqual([], task.clicks)
                self.assertEqual([f"Stopped after {LIMIT} runs, on {place}."], task.notifications)

    def test_a_map_that_turns_into_the_team_formation_stops_on_the_team_formation(self):
        """The logged end of a won last run, the map shown 7 s. Negative control: the map taken as a landing the game rests
        on, with a hold of 6 s or less, names the map."""
        frames = [SAVE_COMPLETE, CHAOS_TITLE, MAP_DRAWING] + [BLANK] * 2 + [MAP_DRAWING] * 7 + HELD_FORMATION
        for passing, hold, place in ((run_end.PASSING, run_end.LANDING_HOLD, "the Team Formation"), ((), 6, "the Chaos Manifestation map"),
                                     ((), run_end.LANDING_HOLD, "the Chaos Manifestation map")):
            with self.subTest(passing=passing, hold=hold), mock.patch.object(run_end, "PASSING", passing), \
                    mock.patch.object(run_end, "LANDING_HOLD", hold):
                task = self.counted()
                for texts in frames:
                    self.run_on(task, texts)
                    if task.stops:
                        break
                self.assertEqual([], task.clicks)
                self.assertEqual([f"Stopped after {LIMIT} runs, on {place}."], task.notifications)

    def test_any_other_frame_restarts_the_hold(self):
        for label, between in (("blank", BLANK), ("another landing", HUB)):
            with self.subTest(label):
                task = self.counted()
                for texts in [FORMATION] * run_end.LANDING_HOLD + [between] + [FORMATION] * run_end.LANDING_HOLD:
                    self.assertIs(True, self.run_on(task, texts))
                self.assertEqual(0, task.stops)
                self.assertIs(True, self.run_on(task, FORMATION))
                self.assertEqual([f"Stopped after {LIMIT} runs, on the Team Formation."], task.notifications)

    def test_landings_that_keep_changing_end_at_the_closing_time(self):
        task = self.counted()
        for index in range(run_end.CLOSING_SECONDS):
            self.assertIs(True, self.run_on(task, (FORMATION, HUB)[index % 2]))
        self.assertEqual(0, task.stops)
        self.assertIs(True, self.run_on(task, FORMATION))
        self.assertEqual([], task.clicks)
        self.assertEqual([f"Stopped after {LIMIT} runs, on the Team Formation."], task.notifications)

    def test_closing_time_running_out_on_the_map_stops_on_the_map(self):
        task = self.counted()
        for _ in range(run_end.CLOSING_SECONDS - 2):
            self.run_on(task, BLANK)
        for _ in range(3):
            self.run_on(task, MAP)
        self.assertEqual([f"Stopped after {LIMIT} runs, on the Chaos Manifestation map."], task.notifications)

    def test_the_detail_still_drawing_in_is_held_until_it_names_the_planet(self):
        task = self.counted()
        self.assertIs(True, self.run_on(task, [entry for entry in DETAIL if entry[0] in ("卡厄思显现", "0/4+")]))
        self.assertIn("closing the last run: a screen between the closing screens, pressing nothing", task.logged)
        self.assertIs(True, self.run_on(task, DETAIL))
        self.assertIn("closing the last run: The Blue Pot's detail, which can still turn into the Team Formation, pressing nothing", task.logged)
        self.assertEqual(0, task.stops)

    def test_an_unknown_or_blank_screen_is_held_then_stopped_after_the_closing_time(self):
        """In-run screens, a lit Confirm among them, are never pressed while closing."""
        for label, texts in (("blank", BLANK), *IN_RUN.items()):
            with self.subTest(label):
                task = self.counted()
                for _ in range(run_end.CLOSING_SECONDS):
                    self.assertIs(True, self.run_on(task, texts))
                self.assertEqual(0, task.stops)
                self.assertIs(True, self.run_on(task, texts))
                self.assertEqual([], task.clicks)
                self.assertEqual(1, task.stops)
                self.assertIn("did not finish", task.notifications[0])

    def test_time_the_loop_was_not_looking_does_not_count(self):
        """A hold or a break between two passes must not end the closing."""
        task = self.counted()
        for _ in range(run_end.CLOSING_SECONDS - 5):
            self.run_on(task, BLANK)
        self.tick(run_end.GAP_SECONDS * 10)
        self.assertIs(True, run_end.finish_last_run(task.show(BLANK)))
        for _ in range(4):
            self.run_on(task, BLANK)
        self.assertEqual(0, task.stops)
        for _ in range(2):
            self.run_on(task, BLANK)
        self.assertEqual(1, task.stops)

    def test_a_next_that_never_leaves_stops_on_the_third_need(self):
        task = self.counted()
        for _ in range(run_end.PRESS_LIMIT):
            self.assertIs(True, self.run_on(task, SAVE_DATA))
        self.assertEqual(0, task.stops)
        self.assertIs(True, self.run_on(task, SAVE_DATA))
        self.assertEqual(["下一步"] * run_end.PRESS_LIMIT, task.pressed())
        self.assertEqual(1, task.stops)
        self.assertIn("stayed on screen", task.notifications[0])


class TestStray(RunEndCase):
    """While closing, every frame is claimed, so no handler behind it sees one."""

    def test_no_handler_behind_sees_a_closing_frame(self):
        for label, texts in CLOSING_FRAMES.items():
            with self.subTest(label):
                task = self.counted()
                reached = []
                chain = [run_end.finish_last_run] + [recording(name, reached) for name in ("handle_dialogue", "handle_event_task", "handle_stuck_log")]
                self.tick()
                self.assertTrue(any(handler(task.show(texts)) for handler in chain))
                self.assertEqual([], reached)


class TestRelay(RunEndCase):
    """A relayed run reads the limit as 0, so neither the closing nor upstream's stop acts on it."""

    def test_a_relayed_run_with_a_saved_limit_is_never_stopped_by_it(self):
        relayed = story_relay.relayed_settings(UTILS._get_config_value)
        with handlers.standing_in(UTILS, _get_config_value=relayed):
            control = ChaosMode(rounds=1, **{run_end.LIMIT: 1})
            self.assertIs(True, UTILS.handle_auto_stop(control.show(RUN_RESULT)))
            task = ChaosMode(rounds=0, **{run_end.LIMIT: 1})
            setattr(task, story_relay.RELAYED, True)
            self.assertIs(False, run_end.finish_last_run(task.show(RESULT_PAGE)))
            task.node_status["total_rounds"] = 1
            self.tick()
            self.assertIs(False, run_end.finish_last_run(task.show(RUN_RESULT)))
            self.assertIs(False, UTILS.handle_auto_stop(task))
        self.assertEqual([], task.clicks)
        self.assertEqual(0, task.stops)


class TestMarks(RunEndCase):
    """Every stop and every start forgets the closing."""

    def test_a_stop_mid_closing_forgets_it_and_a_fresh_start_counts_afresh(self):
        task = self.counted()
        self.run_on(task, SAVING)
        task.disable()
        self.assertEqual([], [name for name in run_end.MARKS if name in vars(task)])
        task.node_status["total_rounds"] = 0
        for texts in (FORMATION, RUN_RESULT, SAVE_DATA):
            self.assertIs(False, self.run_on(task, texts))
        self.assertEqual([], task.clicks)

    def test_a_stop_or_a_raised_limit_on_a_landing_forgets_its_hold(self):
        for label in ("dialog stop", "raised limit"):
            with self.subTest(label):
                task = self.counted()
                self.run_on(task, FORMATION)
                self.assertIn(run_end.LANDING_SINCE, vars(task))
                if label == "dialog stop":
                    self.run_on(task, FORMATION + [("取消", 0.400, 0.650)])
                    self.assertEqual(1, task.stops)
                else:
                    task.config[run_end.LIMIT] = LIMIT + 1
                    self.assertIs(False, self.run_on(task, FORMATION))
                self.assertNotIn(run_end.LANDING_SINCE, vars(task))

    def test_every_start_and_stop_forgets_the_closing(self):
        class Task:
            def enable(self):
                return "enabled"

            def disable(self):
                return "disabled"

        registered = []
        with mock.patch.object(run_end, "_patched", False), mock.patch.object(run_end, "register", registered.append), \
                mock.patch("ok.task.task.BaseTask", Task):
            run_end.apply()
        self.assertEqual([run_end.install], registered)
        for method in ("enable", "disable"):
            with self.subTest(method):
                task = Task()
                vars(task).update({name: 1 for name in run_end.MARKS})
                self.assertEqual(f"{method}d", getattr(task, method)())
                self.assertEqual([], [name for name in run_end.MARKS if name in vars(task)])


class TestInstall(unittest.TestCase):
    """The closing sits in Chaos's real list behind the hand-back and ahead of upstream's stop, and nothing behind it runs."""

    @classmethod
    def setUpClass(cls):
        cls.lists = installed_lists()

    def test_chaos_order_ahead_of_upstreams_stop(self):
        """The registered installs carry the debug hold, which the app's own apply sequence leaves out."""
        names = self.lists["utils_chaos"]
        self.assertEqual(1, names.count("finish_last_run"))
        self.assertEqual(["handle_remote", "restore_stuck_clock", "count_chaos_runs", "stop_when_stuck", "check_game_language", "handle_run_menu",
                          "handle_story_chapter_map", "finish_last_run", "handle_auto_stop"], names[:names.index("handle_auto_stop") + 1])
        replayed = whole_list_replay()
        self.assertEqual([], replayed["failed"])
        app = replayed["names"]["ChaosMode"]
        self.assertEqual(["restore_stuck_clock", "count_chaos_runs", "stop_when_stuck", "check_game_language", "handle_run_menu",
                          "handle_story_chapter_map", "finish_last_run", "handle_auto_stop"], app[:app.index("handle_auto_stop") + 1])
        for mode in ("SortieMode", "StoryMode"):
            with self.subTest(mode):
                self.assertNotIn("finish_last_run", replayed["names"][mode])

    def test_no_other_mode_gains_it(self):
        for module, names in self.lists.items():
            if module != "utils_chaos":
                with self.subTest(module):
                    self.assertNotIn("finish_last_run", names)

    def test_it_is_applied_after_the_relay_and_before_claims(self):
        source = (REPO_ROOT / "src" / "globals.py").read_text(encoding="utf-8")
        applied = re.findall(r"^\s*(\w+)\.apply\(\)", source, re.M)
        self.assertLess(applied.index("story_relay"), applied.index("run_end"))
        self.assertLess(applied.index("run_end"), applied.index("claims"))

    def test_nothing_behind_it_in_the_real_list_runs_on_a_closing_frame(self):
        names = self.lists["utils_chaos"]
        start = names.index("finish_last_run")
        for name in BEHIND:
            with self.subTest(behind=name):
                self.assertGreater(names.index(name), start)
        with mock.patch.dict(sys.modules, {"utils": UTILS}), mock.patch.object(run_end, "clock", Clock()):
            for label, texts in CLOSING_FRAMES.items():
                with self.subTest(label):
                    reached = []
                    chain = [run_end.finish_last_run if name == "finish_last_run" else recording(name, reached) for name in names]
                    task = ChaosMode()
                    run_end.finish_last_run(task.show(RESULT_PAGE))
                    task.node_status["total_rounds"] += 1
                    reached.clear()
                    claimed = next((handler.__name__ for handler in chain if handler(task.show(texts))), None)
                    self.assertEqual("finish_last_run", claimed)
                    self.assertEqual([], [name for name in reached if names.index(name) > start])


class TestRelayedSettings(unittest.TestCase):
    """The run limit is one of the settings a relayed run reads as off."""

    def test_the_run_limit_reads_as_zero(self):
        self.assertEqual(0, story_relay.RELAYED_SETTINGS[run_end.LIMIT])


if __name__ == "__main__":
    unittest.main()
