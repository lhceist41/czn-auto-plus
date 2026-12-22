"""Check that Story hands a chapter's Chaos stage to Chaos mode and gets the chapter back, and that the run spends nothing.

The screens are the boxes OCR read off the tutorial's own Chaos stage, Battle Missions, chapter map and lobby, as the
bot sees them once the catalog has mapped them. What the relay must never do: hand over on a battle or a short team,
hand a run the player started to Story, leave two modes running, or let a relayed run read a setting that spends.
"""

import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402
from ok.task.TaskExecutor import TaskExecutor  # noqa: E402

from src.en import dashboard, guard_health, handlers, loot_cards, reobserve, shell, story, story_relay, stuck, stuck_stop, zero_system  # noqa: E402
from src.en.runs import forgetting  # noqa: E402
from tests.fakes import HEIGHT, WIDTH, FakeBox  # noqa: E402

INSTALLS = 3
START = 1_000_000.0

# The Chaos stage's Team Formation (Eye of the Storm #05): OCR read the level label under two of the three filled cards.
CHAOS_FORMATION = (
    ("主战员配置", 0.155, 0.047), ("Chaos Missions", 0.741, 0.139), ("The Blue Pot", 0.744, 0.189), ("Rescue Renoa", 0.757, 0.253),
    ("推荐", 0.74, 0.577), ("等级", 0.906, 0.579), ("First Achievement Reward", 0.776, 0.636), ("Deep Trauma", 0.085, 0.722),
    ("等级", 0.056, 0.766), ("等级", 0.271, 0.766), ("存储数据保存上限", 0.789, 0.815), ("110pt 0", 0.946, 0.813),
    ("Preset", 0.143, 0.919), ("进入", 0.93, 0.912),
)
# Battle Missions B1's Team Formation: a full team, one label read, and no Chaos captions.
BATTLE_FORMATION = (
    ("主战员配置", 0.156, 0.047), ("Chapter 1. Black Rose", 0.765, 0.141), ("#B1 Battle Missions", 0.778, 0.189), ("推荐", 0.74, 0.254),
    ("Monsters That Appear", 0.763, 0.314), ("Win the battle", 0.761, 0.494), ("等级", 0.271, 0.606),
    ("First Achievement Reward", 0.776, 0.705), ("15000 TB", 0.167, 0.807), ("15000 TB", 0.382, 0.808), ("15000 TB", 0.596, 0.807),
    ("Preset", 0.142, 0.919), ("进入", 0.93, 0.912),
)
# Another Chaos stage's Team Formation: the same Chaos with another mission.
OTHER_CHAOS_FORMATION = tuple(("Find the Signal", x, y) if name == "Rescue Renoa" else (name, x, y) for name, x, y in CHAOS_FORMATION)
# Chapter 2's Chaos stage on the Global client: it grants no Save Data, so the formation says so where Chapter 1's shows the limit.
CHAPTER_2_CHAOS_FORMATION = (
    ("主战员配置", 0.155, 0.046), ("Chaos Missions", 0.741, 0.14), ("日", 0.195, 0.188), ("日", 0.41, 0.188),
    ("Twin Star's Shadow", 0.777, 0.189), ("巫", 0.487, 0.238), ("Rescue the Wolf Platoon Member", 0.822, 0.251),
    ("The Captain wishes to save those who have", 0.827, 0.311), ("been betrayed by the Empire.", 0.777, 0.344),
    ("推荐", 0.739, 0.575), ("LV.15", 0.904, 0.577), ("First Achievement Reward", 0.776, 0.638), ("Q", 0.968, 0.635),
    ("故事", 0.061, 0.721), ("故事", 0.277, 0.721), ("故事", 0.492, 0.722), ("等级", 0.057, 0.766), ("等级", 0.271, 0.766),
    ("等级", 0.487, 0.765), (",200", 0.73, 0.763), ("50", 0.802, 0.763), ("14", 0.87, 0.762), ("14", 0.937, 0.763),
    ("35", 0.056, 0.8), ("35", 0.271, 0.808), ("35", 0.487, 0.801), ("无法获得存储数据", 0.793, 0.815), ("回", 0.056, 0.917),
    ("1.0", 0.081, 0.917), ("进入", 0.93, 0.913),
)
# The chapter map the Chaos run returned to, and the one Story started on.
MAP_AFTER_CHAOS = (
    ("Chapter 1", 0.467, 0.04), ("Return", 0.967, 0.436), ("Eye of the Storm", 0.562, 0.494), ("#05", 0.659, 0.494),
    ("The Blue Pot", 0.371, 0.631), ("Chaos Observation Results", 0.39, 0.683),
)
MAP_AT_START = (
    ("Chapter 1", 0.47, 0.04), ("A Promise Unkept", 0.472, 0.436), ("01", 0.024, 0.503), ("#02", 0.271, 0.502), ("#03", 0.535, 0.503),
)
# Chapter 2's map after its Chaos stage, as two passes read it: OCR joined the node number to the end of its title both times.
MAP_AFTER_CHAPTER_2_CHAOS = (
    ("故事", 0.106, 0.047), ("Chapter 2", 0.465, 0.041), ("N", 0.508, 0.023), ("△", 0.745, 0.041), ("企", 0.899, 0.049),
    ("N", 0.973, 0.031), ("otten", 0.017, 0.437), ("当We Ar", 0.966, 0.435), ("06", 0.011, 0.503), ("🌟✨", 0.478, 0.494),
    ("Ope #07", 0.64, 0.494), ("Twin Star's Shadow", 0.422, 0.631), ("Exploration Archive Lv.01", 0.385, 0.683), ("Medium", 0.334, 0.73),
)
MAP_AFTER_CHAPTER_2_CHAOS_LATER = (
    ("故事", 0.106, 0.047), ("Chapter 2", 0.465, 0.04), ("N", 0.508, 0.023), ("△", 0.745, 0.041), ("企", 0.899, 0.049),
    ("N", 0.973, 0.029), ("otten", 0.017, 0.437), ("当We Ar", 0.966, 0.435), ("06", 0.012, 0.504),
    ("on: Saving Wolf Pla #07", 0.586, 0.493), ("Twin Star's Shadow", 0.41, 0.631), ("7", 0.519, 0.631),
    ("Exploration Archive Lv.01", 0.384, 0.683), ("Medium", 0.335, 0.73),
)
# Battle Missions' list carries the chapter title in the same place, with B1 and B2 for nodes.
BATTLE_MISSIONS = (("Chapter1", 0.603, 0.04), ("B1", 0.25, 0.5), ("B2", 0.5, 0.5))
# The lobby, whose Story button upstream's stop reads.
LOBBY = (("等级", 0.054, 0.049), ("故事", 0.884, 0.156), ("Act 1-Chapter 1, Episode 7", 0.824, 0.194))

# The Chaos Exploration popup on the chapter map after a hand-back, as `(name, x, y, width in pixels)`: settled, and dimmed a
# moment earlier, when OCR missed its Confirm. The bot must press Confirm and never Head to Chaos, which starts a Chaos run.
EXPLORATION_POPUP = (
    ("Chaos Exploration", 0.5, 0.098, 270), ("Swamp of Judgment", 0.501, 0.145, 370),
    ("You can explore 'Swamp of Judgment' in [Chaos Manifestation].", 0.5, 0.825, 943), ("确认", 0.44, 0.925, 131), ("D", 0.529, 0.922, 20),
    ("Head to Chaos", 0.677, 0.924, 240),
)
EXPLORATION_POPUP_DIMMED = (
    ("Chaos Exploration", 0.5, 0.098, 270), ("Swamp of Judgment", 0.501, 0.147, 370), ("7", 0.301, 0.497, 20),
    ("You can explore'Swamp of Judgment' in [Chaos Manifestation].", 0.5, 0.824, 943), ("Head to Chaos", 0.676, 0.922, 240),
)
# The popup's buttons as pixel `(left, top, right, bottom)`: Confirm, and Head to Chaos.
CONFIRM_BUTTON = (462, 957, 946, 1038)
HEAD_TO_CHAOS_BUTTON = (970, 957, 1462, 1038)
# Where the popup's button crops in `tests/images/` were cut from, as the pixel at their top left.
BUTTON_BAND_CORNER = (440, 940)
# Where the slot bands in `tests/images/` were cut from, as the pixel row at their top. Both span x 0-1114.
BANDS = {"team_chaos_dimmed": 798, "team_battle_dimmed": 625}
# Each slot's column in those bands, as pixel x ranges, for blanking one out.
SLOT_COLUMNS = ((0, 307), (326, 710), (730, 1114))
# How a relayed run must read each setting that spends, deletes, abandons or stops the run, written out here rather than read
# from the module under test, so dropping a key there fails a test.
RELAYED_SETTINGS = {
    "Re-observe Bad Modifiers": False,
    "存储数据保存上限大于多少": 0,
    "领取奖励(只使用验证卡)": False,
    "治疗崩溃": False,
    "Codex Merge": "Never",
    "Enter End of Memory": False,
    "保留大于多少TB的存档": 0,
    "刷空档": False,
    "刷初始卡牌": "",
    "首层刷特定闪光": False,
    "只打第一层": False,
    "几轮后停止(0为不停止)": 0,
}
# A stand-in `utils_chaos`: it binds `utils`'s reader at import, as upstream's does, and its handlers read that binding.
UTILS_CHAOS = (
    "from utils import _get_config_value\n"
    "def heals_breakdowns(task):\n"
    "    return _get_config_value(task, '治疗崩溃', False)\n"
)
# More passes than a freeze needs to reach the stop, so a run loop that never ends fails instead of hanging.
PASS_LIMIT = 1000


def frame_with(band, empty=()):
    """Put a capture's band of level plates back into an otherwise black frame.

    Args:
        band: The base name of the crop in `tests/images/`, a key of `BANDS`.
        empty: Indexes of slots to paint over with the formation's grey, as a card with no level plate.

    Returns:
        A `(height, width, 3)` BGR array.
    """
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    patch = cv2.imread(str(REPO_ROOT / "tests" / "images" / f"{band}.png"))
    top = BANDS[band]
    frame[top:top + patch.shape[0], :patch.shape[1]] = patch
    for slot in empty:
        left, right = SLOT_COLUMNS[slot]
        frame[top:top + patch.shape[0], left:right] = (52, 52, 52)
    return frame


def without_label(texts, x):
    """Drop the level label OCR read under one slot.

    Args:
        texts: `(name, x, y)` triples.
        x: The slot's label column.

    Returns:
        The triples without that slot's label.
    """
    return tuple(box for box in texts if not (box[0] == "等级" and abs(box[1] - x) < 0.01))


class Executor:
    """Holds the app's modes the way ok-script's executor does once `shell.to_task` has moved them to the one-time list."""

    # ok-script's own lookup, which searches both lists.
    get_task_by_class_name = TaskExecutor.get_task_by_class_name

    def __init__(self):
        self.trigger_tasks = []
        self.onetime_tasks = []

    def reset_scene(self):
        pass


class Mode:
    """A mode of the app, recording into a shared journal when it starts and stops."""

    width, height = WIDTH, HEIGHT
    trigger_interval = 0

    def __init__(self, journal, executor, saved=None):
        """Build a stopped mode.

        Args:
            journal: The list every mode records `(event, mode name)` into, in order.
            executor: The executor, whose one-time list this mode joins.
            saved: The mode's saved settings.
        """
        self.name = type(self).__name__
        self.journal = journal
        self.executor = executor
        executor.onetime_tasks.append(self)
        self.config = dict(saved or {})
        self.default_config = {}
        self.enabled = False
        self.all_texts = []
        self.frame = None
        self.logged = []
        self.notifications = []

    def show(self, texts, frame=None):
        """Put a screen in front of the mode.

        Args:
            texts: `(name, x, y)` triples, placed as fractions of the screen.
            frame: The capture, or None.

        Returns:
            The mode.
        """
        self.all_texts = [FakeBox(name, x, y) for name, x, y in texts]
        self.frame = frame
        return self

    def enable(self):
        # What `stuck.restarting` does at every start, so a carried clock has to be put back afterwards.
        stuck.forget(self)
        self.enabled = True
        self.journal.append(("enable", self.name))

    def _disable(self):
        self.enabled = False
        self.journal.append(("disable", self.name))

    # As `apply` wraps `BaseTask.disable` in the app.
    disable = forgetting(story_relay.MARKS, _disable)

    def is_adb(self):
        # The run loop checks an emulator's display first; the game here is a Windows window.
        return False

    def log_info(self, message, notify=False):
        self.logged.append(message)

    def notification(self, message, title=None, error=False, tray=False, **kwargs):
        self.notifications.append(message)


class StoryMode(Mode):
    pass


class ChaosMode(Mode):
    pass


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


def names(module):
    """Read a mode's handler names in order.

    Args:
        module: The stand-in mode.

    Returns:
        A list of names.
    """
    return [handler.__name__ for handler in module.PAGE_HANDLERS]


class Modules:
    """Put stand-in modules in `sys.modules` under the real modes' names, and the real ones back afterwards."""

    def __init__(self, **modules):
        self.modules = modules
        self.held = {}

    def __enter__(self):
        for name, module in self.modules.items():
            self.held[name] = sys.modules.get(name)
            sys.modules[name] = module
        return self.modules

    def __exit__(self, *exc):
        for name, original in self.held.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


def module(name, handler_list, **attributes):
    """Build a stand-in mode module.

    Args:
        name: The module name.
        handler_list: Its `PAGE_HANDLERS`.
        **attributes: Anything else it carries.

    Returns:
        The module.
    """
    stand_in = types.ModuleType(name)
    stand_in.PAGE_HANDLERS = handler_list
    for key, value in attributes.items():
        setattr(stand_in, key, value)
    return stand_in


def modules_from_guards(omit=None):
    """Build stand-in `utils`, `utils_chaos` and `utils_story` holding every need `guard_health.GUARDS` lists.

    Args:
        omit: Optional `(mode_module, need)` pair to leave out so `guard_health.missing` reports it.

    Returns:
        A `Modules` context manager for `utils`, `utils_chaos` and `utils_story`.
    """
    attrs = {
        "utils": {"_get_config_value": utils._get_config_value},
        guard_health.CHAOS: {"_get_config_value": utils._get_config_value},
        guard_health.STORY: {},
    }
    lists = {}
    for mode in (guard_health.CHAOS, guard_health.STORY):
        tags = {}
        functions = {}
        before = []
        order = []
        for guard in guard_health.GUARDS:
            if mode not in guard.modes:
                continue
            for need in guard.needs.get(mode, ()):
                if omit == (mode, need):
                    continue
                if need.on is not None:
                    on_attrs = attrs.setdefault(need.on, {})
                    target = on_attrs.get(need.handler) or named(need.handler)
                    if need.tag is not None:
                        setattr(target, handlers.WRAPS, (*getattr(target, handlers.WRAPS, ()), need.tag))
                    on_attrs[need.handler] = target
                    continue
                if need.handler not in order:
                    order.append(need.handler)
                if need.function is not None:
                    functions[need.handler] = need.function
                if need.tag is not None:
                    tags.setdefault(need.handler, []).append(need.tag)
                if need.before is not None:
                    if need.before not in order:
                        order.append(need.before)
                    before.append((need.handler, need.before))
        for anchor in ("handle_enter", "handle_auto_stop") if mode == guard_health.CHAOS else ("handle_enter",):
            if anchor not in order:
                order.append(anchor)
        for _ in range(len(order)):
            moved = False
            for first, second in before:
                if order.index(first) > order.index(second):
                    order.remove(first)
                    order.insert(order.index(second), first)
                    moved = True
            if not moved:
                break
        entries = []
        for name in order:
            entry = functions.get(name) or named(name)
            if name in tags:
                setattr(entry, handlers.WRAPS, tuple(tags[name]))
            entries.append(entry)
        lists[mode] = entries
    return Modules(
        utils=module("utils", [], **attrs["utils"]),
        utils_chaos=module(guard_health.CHAOS, lists[guard_health.CHAOS], **attrs[guard_health.CHAOS]),
        utils_story=module(guard_health.STORY, lists[guard_health.STORY], **attrs[guard_health.STORY]),
    )


class Relay(unittest.TestCase):

    def setUp(self):
        self._guards_patch = mock.patch.object(guard_health, "missing", lambda task: [])
        self._guards_patch.start()
        self.addCleanup(self._guards_patch.stop)
        self._settings_patch = mock.patch.object(story_relay, "missing_settings", lambda: [])
        self._settings_patch.start()
        self.addCleanup(self._settings_patch.stop)
        self.reset_modes()

    def reset_modes(self):
        self.journal = []
        executor = Executor()
        self.story = StoryMode(self.journal, executor)
        self.chaos = ChaosMode(self.journal, executor, saved={key: True for key in RELAYED_SETTINGS})
        self.story.enabled = True

    def relayed(self):
        """Hand the tutorial's Chaos stage over, and forget the hand-over's own journal lines."""
        self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
        self.journal.clear()


class TestHandOver(Relay):

    def test_a_full_chaos_formation_goes_to_chaos_mode_with_story_stopped_first(self):
        """Two modes enabled at once take turns on one screen, and Chaos's own start leaves Story running."""
        self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertFalse(self.story.enabled)
        self.assertTrue(self.chaos.enabled)
        self.assertIs(True, getattr(self.chaos, story_relay.RELAYED))

    def test_the_hand_over_finds_chaos_in_the_one_time_list_where_the_app_keeps_it(self):
        """`shell.to_task` moves every mode out of the trigger list at launch."""
        self.assertEqual([], self.story.executor.trigger_tasks)
        self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertEqual([], self.story.notifications)

    def test_a_chaos_stage_that_grants_no_save_data_goes_to_chaos_mode_with_story_stopped_first(self):
        self.story.show(CHAPTER_2_CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertFalse(self.story.enabled)
        self.assertTrue(self.chaos.enabled)
        self.assertIs(True, getattr(self.chaos, story_relay.RELAYED))
        self.assertEqual(("rescuethewolfplatoonmember", "twinstar'sshadow"), getattr(self.chaos, story_relay.STAGE))

    def test_a_battle_formation_is_left_to_story(self):
        """`Chaos Missions` alone keeps a battle with Story, whichever Save Data caption OCR reads beside it."""
        for screen in (BATTLE_FORMATION, (*BATTLE_FORMATION, ("无法获得存储数据", 0.793, 0.815))):
            with self.subTest(boxes=len(screen)):
                self.story.show(screen, frame_with("team_battle_dimmed"))
                self.assertFalse(story_relay.handle_story_chaos_stage(self.story))
                self.assertEqual([], self.journal)
                self.assertFalse(hasattr(self.chaos, story_relay.RELAYED))

    def test_a_formation_missing_one_chaos_caption_is_held_with_nothing_pressed(self):
        """Held, the frame never reaches the formation's Enter, and a read that stays partial ends at the stuck stop."""
        stages = (
            ("Chapter 1", CHAOS_FORMATION, ("Chaos Missions", "存储数据保存上限")),
            ("Chapter 2", CHAPTER_2_CHAOS_FORMATION, ("无法获得存储数据",)),
        )
        for chapter, screen, captions in stages:
            for caption in captions:
                with self.subTest(chapter=chapter, missing=caption):
                    self.story.show([box for box in screen if box[0] != caption], frame_with("team_chaos_dimmed"))
                    self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
                    self.assertEqual([], self.journal)
                    self.assertFalse(hasattr(self.chaos, story_relay.RELAYED))

    def test_a_formation_reading_only_the_no_save_data_line_is_left_to_story(self):
        """A battle's formation can read that line too, so it alone is no Chaos stage."""
        self.story.show([box for box in CHAPTER_2_CHAOS_FORMATION if box[0] != "Chaos Missions"], frame_with("team_chaos_dimmed"))
        self.assertFalse(story_relay.handle_story_chaos_stage(self.story))
        self.assertEqual([], self.journal)

    def test_a_short_chaos_team_is_stopped_by_story_and_never_handed_over(self):
        """The short-team stop runs first, and the hand-over would decline the frame even if it did not."""
        texts = without_label(CHAOS_FORMATION, 0.271)
        self.story.show(texts, frame_with("team_chaos_dimmed", empty=(1,)))
        self.assertFalse(story_relay.handle_story_chaos_stage(self.story))
        story_list = [story.handle_team_formation, story_relay.handle_story_chaos_stage]
        now = [START]
        with mock.patch.object(time, "monotonic", lambda: now[0]):
            for _ in range(int(story.SHORT_TEAM_SETTLE)):
                self.assertTrue(any(handler(self.story) for handler in story_list))
                self.assertEqual([], self.journal)
                now[0] += 1
            self.assertTrue(any(handler(self.story) for handler in story_list))
        self.assertEqual([("disable", "StoryMode")], self.journal)
        self.assertIn("Team Formation has 2 of 3 combatants", self.story.notifications[0])
        self.assertFalse(self.chaos.enabled)

    def test_a_chaos_team_read_short_while_it_loads_is_handed_over_once_it_reads_full(self):
        story_list = [story.handle_team_formation, story_relay.handle_story_chaos_stage]
        now = [START]
        with mock.patch.object(time, "monotonic", lambda: now[0]):
            self.story.show(without_label(CHAOS_FORMATION, 0.271), frame_with("team_chaos_dimmed", empty=(1,)))
            self.assertTrue(any(handler(self.story) for handler in story_list))
            self.assertEqual([], self.journal)
            now[0] += 1
            self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
            self.assertTrue(any(handler(self.story) for handler in story_list))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertEqual([], self.story.notifications)
        self.assertTrue(self.chaos.enabled)

    def test_without_chaos_mode_story_stops_instead_of_entering_a_run_it_cannot_play(self):
        self.story.executor.onetime_tasks.remove(self.chaos)
        self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
        self.assertEqual([("disable", "StoryMode")], self.journal)
        self.assertEqual([story_relay.NO_CHAOS], self.story.notifications)


class TestHandBack(Relay):

    def test_a_relayed_run_back_on_the_chapter_map_goes_to_story(self):
        self.relayed()
        for screen in (MAP_AFTER_CHAOS, MAP_AT_START):
            with self.subTest(screen=screen[0]):
                self.chaos.enabled, self.story.enabled = True, False
                setattr(self.chaos, story_relay.RELAYED, True)
                self.journal.clear()
                self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(screen)))
                self.assertEqual([("disable", "ChaosMode"), ("enable", "StoryMode")], self.journal)
                self.assertFalse(hasattr(self.chaos, story_relay.RELAYED))

    def test_a_relayed_run_goes_to_story_where_ocr_joined_the_node_number_to_its_title(self):
        for name, screen in (("Ope #07", MAP_AFTER_CHAPTER_2_CHAOS), ("on: Saving Wolf Pla #07", MAP_AFTER_CHAPTER_2_CHAOS_LATER)):
            with self.subTest(node=name):
                self.reset_modes()
                self.relayed()
                self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(screen)))
                self.assertEqual([("disable", "ChaosMode"), ("enable", "StoryMode")], self.journal)
                self.assertFalse(hasattr(self.chaos, story_relay.RELAYED))

    def test_a_run_the_player_started_never_goes_to_story(self):
        for node, screen in (("#05", MAP_AFTER_CHAOS), ("Ope #07", MAP_AFTER_CHAPTER_2_CHAOS), ("on: Saving Wolf Pla #07", MAP_AFTER_CHAPTER_2_CHAOS_LATER)):
            with self.subTest(node=node):
                self.reset_modes()
                self.chaos.enabled, self.story.enabled = True, False
                self.assertFalse(story_relay.handle_story_chapter_map(self.chaos.show(screen)))
                self.assertEqual([], self.journal)

    def test_a_node_number_of_more_or_fewer_than_two_digits_is_no_chapter_map(self):
        """Only the node number's own two digits count, so a longer number read inside a title does not end the run."""
        for node in ("#050", "#5", "Eye of the Storm #050", "Ope #7"):
            with self.subTest(node=node):
                self.reset_modes()
                self.relayed()
                screen = tuple((node, x, y) if name == "#05" else (name, x, y) for name, x, y in MAP_AFTER_CHAOS)
                self.assertFalse(story_relay.handle_story_chapter_map(self.chaos.show(screen)))
                self.assertEqual([], self.journal)

    def test_once_a_relayed_run_stops_the_next_start_is_the_players_own(self):
        """Any stop drops the relay, so a run the player starts later neither returns to Story nor reads the relayed settings."""
        self.relayed()
        self.chaos.disable()
        self.chaos.enable()
        self.journal.clear()
        self.assertFalse(story_relay.handle_story_chapter_map(self.chaos.show(MAP_AFTER_CHAOS)))
        self.assertEqual([], self.journal)
        reader = story_relay.relayed_settings(utils._get_config_value)
        self.assertIs(True, reader(self.chaos, reobserve.REOBSERVE, True))

    def test_screens_that_are_not_the_chapter_map_keep_the_run_with_chaos(self):
        self.relayed()
        cut_node_only = tuple(box for box in MAP_AFTER_CHAPTER_2_CHAOS if box[0] != "Ope #07")
        for screen in (BATTLE_MISSIONS, CHAOS_FORMATION, CHAPTER_2_CHAOS_FORMATION, LOBBY, MAP_AFTER_CHAOS[:1], MAP_AFTER_CHAOS[3:4], cut_node_only):
            with self.subTest(screen=screen[0][0], boxes=len(screen)):
                self.assertFalse(story_relay.handle_story_chapter_map(self.chaos.show(screen)))
        self.assertEqual([], self.journal)

    def test_the_lobby_during_a_relayed_run_stops_chaos_and_leaves_story_off(self):
        """Upstream's lobby stop ends the run, and with it the relay."""
        self.relayed()
        chaos_list = [story_relay.handle_story_chapter_map, utils.handle_non_battle_page]
        self.assertTrue(any(handler(self.chaos.show(LOBBY)) for handler in chaos_list))
        self.assertEqual([("disable", "ChaosMode")], self.journal)
        self.assertFalse(self.story.enabled)
        self.assertFalse(hasattr(self.chaos, story_relay.RELAYED))

    def test_without_story_mode_the_run_stops_on_the_chapter_map(self):
        self.relayed()
        self.chaos.executor.onetime_tasks.remove(self.story)
        self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(MAP_AFTER_CHAOS)))
        self.assertEqual([("disable", "ChaosMode")], self.journal)
        self.assertEqual([story_relay.NO_STORY], self.chaos.notifications)


class TestTargetGuardCheck(Relay):
    """A relay into a mode missing a safety guard stops the source as Failed instead of disabling it as Done first."""

    @staticmethod
    def stamped(task):
        task.info = {}
        task.start_time = START
        task.executor.is_executor_thread = lambda: True
        task.info_set = lambda key, value: task.info.__setitem__(key, value)
        orig_disable = task.disable
        wrapped = dashboard.stamping_elapsed(lambda running: orig_disable(), lambda _: "stamped")
        task.disable = lambda: wrapped(task)
        return task

    def test_missing_guard_on_target_fails_source_and_never_enables_target(self):
        # Story -> Chaos with Chaos missing a safety guard.
        with self.subTest(direction="story to chaos"):
            self.stamped(self.story)
            self.stamped(self.chaos)
            with mock.patch.object(guard_health, "missing", lambda task: ["stuck stop (stop_when_stuck)"] if task is self.chaos else []):
                self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
            expected = guard_health.MESSAGE.format(names="stuck stop (stop_when_stuck)")
            self.assertEqual([("disable", "StoryMode")], self.journal)
            self.assertFalse(self.story.enabled)
            self.assertFalse(self.chaos.enabled)
            self.assertEqual([expected], self.story.notifications)
            self.assertEqual([], self.chaos.notifications)
            self.assertEqual(["Failed in stamped", expected], self.story.info[dashboard.RESULT].splitlines())

        # Chaos -> Story with Story missing a safety guard.
        with self.subTest(direction="chaos to story"):
            self.reset_modes()
            self.relayed()
            self.stamped(self.story)
            self.stamped(self.chaos)
            with mock.patch.object(guard_health, "missing", lambda task: ["stuck stop (stop_when_stuck)"] if task is self.story else []):
                self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(MAP_AFTER_CHAOS)))
            expected = guard_health.MESSAGE.format(names="stuck stop (stop_when_stuck)")
            self.assertEqual([("disable", "ChaosMode")], self.journal)
            self.assertFalse(self.chaos.enabled)
            self.assertFalse(self.story.enabled)
            self.assertEqual([expected], self.chaos.notifications)
            self.assertEqual([], self.story.notifications)
            self.assertEqual(["Failed in stamped", expected], self.chaos.info[dashboard.RESULT].splitlines())

    def test_all_guards_present_relays_both_directions_with_source_reading_done(self):
        self.stamped(self.story)
        self.stamped(self.chaos)
        self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertEqual("Done in stamped", self.story.info[dashboard.RESULT])
        self.assertEqual([], self.story.notifications)

        self.journal.clear()
        self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(MAP_AFTER_CHAOS)))
        self.assertEqual([("disable", "ChaosMode"), ("enable", "StoryMode")], self.journal)
        self.assertEqual("Done in stamped", self.chaos.info[dashboard.RESULT])
        self.assertEqual([], self.chaos.notifications)

    def test_missing_relay_settings_wrap_fails_story_and_never_enables_chaos(self):
        self._settings_patch.stop()
        for unwrapped in story_relay.READERS:
            with self.subTest(unwrapped=unwrapped):
                self.reset_modes()
                self.stamped(self.story)
                self.stamped(self.chaos)
                with Modules(
                    utils_story=module("utils_story", [named("handle_enter")]),
                    utils_chaos=module("utils_chaos", [named("handle_auto_stop")], _get_config_value=utils._get_config_value),
                    utils=module("utils", [], _get_config_value=utils._get_config_value),
                ) as loaded:
                    story_relay.install()
                    loaded[unwrapped]._get_config_value = utils._get_config_value
                    self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
                    self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
                expected = guard_health.MESSAGE.format(names=f"{story_relay.TAG} ({unwrapped})")
                self.assertEqual([("disable", "StoryMode")], self.journal)
                self.assertFalse(self.story.enabled)
                self.assertFalse(self.chaos.enabled)
                self.assertEqual([expected], self.story.notifications)
                self.assertEqual([], self.chaos.notifications)
                self.assertEqual(["Failed in stamped", expected], self.story.info[dashboard.RESULT].splitlines())

        with self.subTest(unwrapped="none"):
            self.reset_modes()
            self.stamped(self.story)
            self.stamped(self.chaos)
            with Modules(
                utils_story=module("utils_story", [named("handle_enter")]),
                utils_chaos=module("utils_chaos", [named("handle_auto_stop")], _get_config_value=utils._get_config_value),
                utils=module("utils", [], _get_config_value=utils._get_config_value),
            ):
                story_relay.install()
                self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
            self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
            self.assertEqual("Done in stamped", self.story.info[dashboard.RESULT])
            self.assertEqual([], self.story.notifications)

        with self.subTest(unwrapped="both"):
            self.reset_modes()
            self.stamped(self.story)
            self.stamped(self.chaos)
            with Modules(
                utils_story=module("utils_story", [named("handle_enter")]),
                utils_chaos=module("utils_chaos", [named("handle_auto_stop")], _get_config_value=utils._get_config_value),
                utils=module("utils", [], _get_config_value=utils._get_config_value),
            ) as loaded:
                story_relay.install()
                for name in story_relay.READERS:
                    loaded[name]._get_config_value = utils._get_config_value
                self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
            expected = guard_health.MESSAGE.format(names="; ".join(f"{story_relay.TAG} ({name})" for name in story_relay.READERS))
            self.assertEqual([("disable", "StoryMode")], self.journal)
            self.assertFalse(self.story.enabled)
            self.assertFalse(self.chaos.enabled)
            self.assertEqual([expected], self.story.notifications)
            self.assertEqual([], self.chaos.notifications)
            self.assertEqual(["Failed in stamped", expected], self.story.info[dashboard.RESULT].splitlines())

        with self.subTest(unwrapped="guard and reader"):
            self._guards_patch.stop()
            self.reset_modes()
            self.stamped(self.story)
            self.stamped(self.chaos)
            with mock.patch.object(handlers, "failed", set()), modules_from_guards(omit=(guard_health.CHAOS, guard_health.RESCUE)) as loaded:
                story_relay.install()
                loaded["utils_chaos"]._get_config_value = utils._get_config_value
                self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
            expected = guard_health.MESSAGE.format(names="; ".join((guard_health.RESCUE.label, f"{story_relay.TAG} (utils_chaos)")))
            self.assertEqual([("disable", "StoryMode")], self.journal)
            self.assertFalse(self.story.enabled)
            self.assertFalse(self.chaos.enabled)
            self.assertEqual([expected], self.story.notifications)
            self.assertEqual([], self.chaos.notifications)
            self.assertEqual(["Failed in stamped", expected], self.story.info[dashboard.RESULT].splitlines())

    def test_story_to_chaos_checks_real_guard_list_from_guards(self):
        self._guards_patch.stop()
        self._settings_patch.stop()
        with mock.patch.object(handlers, "failed", set()):
            with self.subTest(state="all present"):
                self.reset_modes()
                self.stamped(self.story)
                self.stamped(self.chaos)
                with modules_from_guards():
                    story_relay.install()
                    self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
                    self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
                self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
                self.assertEqual("Done in stamped", self.story.info[dashboard.RESULT])
                self.assertEqual([], self.story.notifications)

            with self.subTest(state="one need removed"):
                self.reset_modes()
                self.stamped(self.story)
                self.stamped(self.chaos)
                with modules_from_guards(omit=(guard_health.CHAOS, guard_health.RESCUE)):
                    story_relay.install()
                    self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))
                    self.assertTrue(story_relay.handle_story_chaos_stage(self.story))
                expected = guard_health.MESSAGE.format(names=guard_health.RESCUE.label)
                self.assertEqual([("disable", "StoryMode")], self.journal)
                self.assertFalse(self.story.enabled)
                self.assertFalse(self.chaos.enabled)
                self.assertEqual([expected], self.story.notifications)
                self.assertEqual([], self.chaos.notifications)
                self.assertEqual(["Failed in stamped", expected], self.story.info[dashboard.RESULT].splitlines())

    def test_chaos_to_story_checks_real_guard_list_from_guards(self):
        self._guards_patch.stop()
        self._settings_patch.stop()
        with mock.patch.object(handlers, "failed", set()):
            with self.subTest(state="all present"):
                self.reset_modes()
                self.story.enabled, self.chaos.enabled = False, True
                setattr(self.chaos, story_relay.RELAYED, True)
                self.stamped(self.story)
                self.stamped(self.chaos)
                with modules_from_guards():
                    story_relay.install()
                    self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(MAP_AFTER_CHAOS)))
                self.assertEqual([("disable", "ChaosMode"), ("enable", "StoryMode")], self.journal)
                self.assertEqual("Done in stamped", self.chaos.info[dashboard.RESULT])
                self.assertEqual([], self.chaos.notifications)

            with self.subTest(state="one need removed"):
                self.reset_modes()
                self.story.enabled, self.chaos.enabled = False, True
                setattr(self.chaos, story_relay.RELAYED, True)
                self.stamped(self.story)
                self.stamped(self.chaos)
                with modules_from_guards(omit=(guard_health.STORY, guard_health.RESCUE)):
                    story_relay.install()
                    self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(MAP_AFTER_CHAOS)))
                expected = guard_health.MESSAGE.format(names=guard_health.RESCUE.label)
                self.assertEqual([("disable", "ChaosMode")], self.journal)
                self.assertFalse(self.chaos.enabled)
                self.assertFalse(self.story.enabled)
                self.assertEqual([expected], self.chaos.notifications)
                self.assertEqual([], self.story.notifications)
                self.assertEqual(["Failed in stamped", expected], self.chaos.info[dashboard.RESULT].splitlines())


class TestStuckClockAcrossTheSwitch(Relay):
    """A freeze that spans the switch stops within five minutes in total, with each mode started by the app's own run loop."""

    def setUp(self):
        super().setUp()
        self.now = START
        patcher = mock.patch("time.time", lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)

        def is_frame_stuck(task, stuck_threshold_seconds=30):
            # Seeds itself from absence as upstream does, and never sees the picture change.
            if "_last_change_time" not in vars(task):
                task._last_change_time = time.time()
            return time.time() - task._last_change_time >= stuck_threshold_seconds

        stop = stuck_stop.stopping(types.SimpleNamespace(is_frame_stuck=is_frame_stuck))
        modules = Modules(
            utils_story=module("utils_story", [stop, named("handle_team_formation"), named("handle_enter")]),
            utils_chaos=module("utils_chaos", [stop, named("handle_auto_stop"), named("handle_enter")]),
            utils=module("utils", [], _get_config_value=utils._get_config_value),
        )
        self.loaded = modules.__enter__()
        self.addCleanup(modules.__exit__, None, None, None)
        for _ in range(INSTALLS):
            story_relay.install()
        self.formation = frame_with("team_chaos_dimmed")
        self.passes = 0

    def run_loop(self, mode, screen):
        """Start a mode as the app does: through the run loop `shell.to_task` gives it, which starts the mode again first.

        Args:
            mode: The mode, already enabled as the relay leaves it.
            screen: Takes how many passes the test has run and returns the `(texts, frame)` on screen.
        """
        handler_list = self.loaded["utils_story" if mode is self.story else "utils_chaos"].PAGE_HANDLERS

        def one_pass():
            self.passes += 1
            self.assertLess(self.passes, PASS_LIMIT)
            mode.show(*screen(self.passes))
            for handler in handler_list:
                if handler(mode):
                    break
            self.now += 1

        mode.run = one_pass
        shell.looping(mode)()

    def test_a_freeze_that_spans_the_hand_over_stops_within_five_minutes_in_total(self):
        """Chaos's clock is cleared twice in the app, by the relay's start and the run loop's, and must still count Story's frozen time."""
        self.run_loop(self.story, lambda passes: (CHAOS_FORMATION, self.formation) if passes > 200 else ((), None))
        self.assertTrue(self.chaos.enabled)
        self.run_loop(self.chaos, lambda passes: (CHAOS_FORMATION, self.formation))
        self.assertFalse(self.chaos.enabled)
        self.assertEqual([stuck_stop.MESSAGE], self.chaos.notifications)
        self.assertLessEqual(self.now - START, stuck_stop.STOP_SECONDS + 1)

    def test_a_freeze_that_spans_the_hand_back_stops_within_five_minutes_in_total(self):
        self.relayed()
        self.run_loop(self.chaos, lambda passes: (MAP_AFTER_CHAOS, None) if passes > 200 else ((), None))
        self.assertTrue(self.story.enabled)
        self.run_loop(self.story, lambda passes: (MAP_AFTER_CHAOS, None))
        self.assertFalse(self.story.enabled)
        self.assertEqual([stuck_stop.MESSAGE], self.story.notifications)
        self.assertLessEqual(self.now - START, stuck_stop.STOP_SECONDS + 1)


class TestSameStageAgain(Relay):
    """A run that ends on the chapter map without clearing its stage would send Story back into the same stage forever."""

    def handed_back(self):
        """Hand the tutorial's Chaos stage over and back, and forget both hand-overs' journal lines."""
        self.relayed()
        self.assertTrue(story_relay.handle_story_chapter_map(self.chaos.show(MAP_AFTER_CHAOS)))
        self.journal.clear()

    def test_the_same_stage_after_a_hand_back_stops_story_without_handing_it_over(self):
        respaced = tuple(("TheBlue Pot", x, y) if name == "The Blue Pot" else (name, x, y) for name, x, y in CHAOS_FORMATION)
        for screen in (CHAOS_FORMATION, respaced):
            with self.subTest(name=screen[2][0]):
                self.story.enabled = True
                self.handed_back()
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(screen, frame_with("team_chaos_dimmed"))))
                self.assertEqual([("disable", "StoryMode")], self.journal)
                self.assertEqual([story_relay.SAME_STAGE], self.story.notifications[-1:])
                self.assertFalse(self.chaos.enabled)
                self.assertFalse(hasattr(self.chaos, story_relay.RELAYED))

    def test_another_stage_after_a_hand_back_goes_to_chaos_mode(self):
        self.handed_back()
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(OTHER_CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertEqual([], self.story.notifications)

    def test_a_story_the_player_starts_again_hands_the_same_stage_over_once_more(self):
        """Any stop forgets the stage, so pressing Start is how the player asks for another try."""
        self.handed_back()
        self.story.disable()
        self.story.enable()
        self.journal.clear()
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)


class TestRelayedSettings(unittest.TestCase):
    """A relayed run reads every setting that spends, deletes or abandons the run as off, and the saved file never changes."""

    def setUp(self):
        self.task = ChaosMode([], Executor(), saved={
            reobserve.REOBSERVE: True, reobserve.SAVE_LIMIT_KEY: 120, loot_cards.CLAIMING: True, "治疗崩溃": True,
            zero_system.CODEX_MERGE: zero_system.CHAOS_MERGE, zero_system.MAX_MERGES: 3, "Enter End of Memory": True,
            "保留大于多少TB的存档": 62000, "刷空档": True, "刷初始卡牌": "Sword", "首层刷特定闪光": True, "只打第一层": True,
            "几轮后停止(0为不停止)": 3, reobserve.MODIFIER_BLACKLIST: ["Plague"], "游戏语言": "English",
        })
        self.saved = dict(self.task.config)
        self.reader = story_relay.relayed_settings(utils._get_config_value)
        self.chaos_module = types.SimpleNamespace(_get_config_value=self.reader)

    def test_every_relayed_setting_reads_off_and_nothing_else_changes(self):
        self.assertEqual(RELAYED_SETTINGS, story_relay.RELAYED_SETTINGS)
        setattr(self.task, story_relay.RELAYED, True)
        for key, value in RELAYED_SETTINGS.items():
            with self.subTest(key=key):
                self.assertEqual(value, self.reader(self.task, key, True))
        self.assertEqual(["Plague"], self.reader(self.task, reobserve.MODIFIER_BLACKLIST, []))
        self.assertEqual("English", self.reader(self.task, "游戏语言", ""))
        self.assertEqual(self.saved, self.task.config)

    def test_a_run_story_did_not_start_reads_the_saved_settings(self):
        for key in RELAYED_SETTINGS:
            with self.subTest(key=key):
                self.assertEqual(self.saved[key], self.reader(self.task, key, None))

    def test_a_relayed_run_never_re_observes_for_event_currency(self):
        """The story Chaos offered a Storage Limit of 110 against the default minimum of 120, which re-observes on its own."""
        self.task.show((("Season Info Chaos", 0.19, 0.05), ("Save Data Storage Limit 110", 0.83, 0.40), ("[Plague 1] Decrease Max HP", 0.83, 0.45)))
        self.assertEqual(2, len(reobserve.reasons_to_reobserve(self.task, self.chaos_module, None)))
        setattr(self.task, story_relay.RELAYED, True)
        self.assertEqual([], reobserve.reasons_to_reobserve(self.task, self.chaos_module, None))

    def test_a_relayed_run_never_spends_a_loot_certification_card(self):
        """The Settlement only opens the claim dialog when the setting reads on, and no card is spent without the dialog."""
        seen = []
        chaos_module = types.ModuleType("utils_chaos")
        chaos_module._get_config_value = self.reader
        chaos_module.find_box_at_point = lambda task, x, y: None

        def settlement(task):
            seen.append(chaos_module._get_config_value(task, loot_cards.CLAIMING, False))
            return False

        self.task.node_status = {}
        wrapped = loot_cards.with_cards_only(settlement, chaos_module)
        wrapped(self.task)
        setattr(self.task, story_relay.RELAYED, True)
        wrapped(self.task)
        self.assertEqual([True, False], seen)

    def test_a_relayed_run_never_pays_for_a_zero_system_merge(self):
        hunt = {"broke": False, "merges": 0}
        self.assertTrue(zero_system.merges_left(self.task, hunt, self.chaos_module))
        setattr(self.task, story_relay.RELAYED, True)
        self.assertFalse(zero_system.merges_left(self.task, hunt, self.chaos_module))


class TestStoryStopsOffTheStory(Relay):

    def test_story_runs_the_lobby_stop_ahead_of_every_handler_that_taps(self):
        """A relay that ends in the lobby, or a Story started there, stops rather than tapping templates on it."""
        lobby_stop = named("handle_non_battle_page")
        modules = Modules(
            utils_story=module("utils_story", [named("handle_center_confirm"), named("handle_story_complete"), named("handle_enter_story_or_battle"), named("handle_enter")]),
            utils_chaos=module("utils_chaos", [named("handle_center_confirm"), named("handle_next_step"), lobby_stop]),
            utils=module("utils", [], handle_non_battle_page=lobby_stop),
            utils_sortie=module("utils_sortie", [named("handle_center_confirm"), lobby_stop]),
        )
        with modules as loaded:
            for _ in range(INSTALLS):
                story.install()
        self.assertEqual(["handle_fast_forward", "handle_center_confirm", "handle_non_battle_page", "handle_story_complete", "handle_enter_story_or_battle",
                          "handle_team_formation", "handle_enter"], names(loaded["utils_story"]))
        self.assertEqual(["handle_fast_forward", "handle_center_confirm", "handle_next_step", "handle_non_battle_page"], names(loaded["utils_chaos"]))

    def test_story_stops_in_the_lobby(self):
        self.assertTrue(utils.handle_non_battle_page(self.story.show(LOBBY)))
        self.assertEqual([("disable", "StoryMode")], self.journal)
        self.assertFalse(utils.handle_non_battle_page(self.story.show(MAP_AT_START)))


def button_frame(band):
    """Put a capture's crop of the popup's buttons back into an otherwise black frame.

    Args:
        band: The base name of the crop in `tests/images/`.

    Returns:
        A `(height, width, 3)` BGR array.
    """
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    patch = cv2.imread(str(REPO_ROOT / "tests" / "images" / f"{band}.png"))
    left, top = BUTTON_BAND_CORNER
    frame[top:top + patch.shape[0], left:left + patch.shape[1]] = patch
    return frame


def popup_box(name, x, y, width):
    """Place an OCR box on whole pixels, as OCR returns them and upstream's button check slices the frame by them.

    Args:
        name: The text read.
        x: The centre across the screen, as a fraction.
        y: The centre down the screen, as a fraction.
        width: The width in pixels.

    Returns:
        The box.
    """
    box = FakeBox(name, x, y, width=width)
    box.x, box.y = round(box.x), round(box.y)
    return box


def inside_button(press, button):
    """Say whether a press landed on a button.

    Args:
        press: `(x, y)` in pixels.
        button: Pixel `(left, top, right, bottom)`.

    Returns:
        True when it landed there.
    """
    return button[0] <= press[0] <= button[2] and button[1] <= press[1] <= button[3]


class TestExplorationPopup(Relay):

    def setUp(self):
        super().setUp()
        self.presses = []
        self.story.click_box = self.press
        self.now = [START]
        clock = mock.patch.object(story_relay, "time", types.SimpleNamespace(monotonic=lambda: self.now[0]))
        clock.start()
        self.addCleanup(clock.stop)

    def press(self, box, *args, **kwargs):
        self.presses.append((box.x + box.width / 2, box.y + box.height / 2))

    def show(self, texts, band):
        self.story.all_texts = [popup_box(*text) for text in texts]
        self.story.frame = button_frame(band)
        return self.story

    def test_the_settled_popup_gets_one_press_on_confirm_and_none_on_head_to_chaos(self):
        for _ in range(3):
            self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
            self.now[0] += 1
        self.assertEqual(1, len(self.presses))
        self.assertTrue(inside_button(self.presses[0], CONFIRM_BUTTON))
        self.assertFalse(any(inside_button(press, HEAD_TO_CHAOS_BUTTON) for press in self.presses))
        self.assertEqual([], self.journal)

    def test_a_popup_still_up_half_a_minute_later_is_pressed_on_confirm_again(self):
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.now[0] += 30
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.assertEqual(2, len(self.presses))
        self.assertTrue(all(inside_button(press, CONFIRM_BUTTON) for press in self.presses))

    def test_a_popup_still_up_is_pressed_again_ten_seconds_after_the_press_and_not_before(self):
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.now[0] = START + 9.9
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.assertEqual(1, len(self.presses))
        self.now[0] = START + 10.1
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.assertEqual(2, len(self.presses))

    def test_the_ten_seconds_count_from_when_the_press_returns(self):
        def slow_press(box, *args, **kwargs):
            self.press(box)
            self.now[0] += 2

        self.story.click_box = slow_press
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.now[0] = START + 2 + 9.9
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.assertEqual(1, len(self.presses))

    def test_a_frame_without_the_popup_between_two_with_it_still_gives_one_press(self):
        """OCR can miss the popup for a frame while it closes; a second press then could land on the map behind."""
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.now[0] += 1
        self.assertFalse(story_relay.handle_exploration_popup(self.show((), "chaos_exploration_buttons")))
        self.now[0] += 1
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.assertEqual(1, len(self.presses))

    def test_a_stop_forgets_the_wait_and_the_press(self):
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP_DIMMED, "chaos_exploration_buttons_dimmed")))
        self.story.disable()
        self.story.enable()
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP_DIMMED, "chaos_exploration_buttons_dimmed")))
        self.assertEqual(2, sum("waiting for its Confirm" in line for line in self.story.logged))
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.story.disable()
        self.story.enable()
        self.now[0] += 1
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.assertEqual(2, len(self.presses))

    def test_a_confirm_box_reaching_past_its_button_is_waited_for_and_never_pressed(self):
        """A press lands anywhere in the box read, so a wide box centred on Confirm could reach Head to Chaos at x 970."""
        without = tuple(text for text in EXPLORATION_POPUP if text[0] != "确认")
        for name, x in (("past the right edge", 0.484), ("past the left edge", 0.26)):
            with self.subTest(name):
                self.reset_modes()
                self.story.click_box = self.press
                self.assertTrue(story_relay.handle_exploration_popup(self.show(without + (("确认", x, 0.925, 132),), "chaos_exploration_buttons")))
                self.assertEqual([], self.presses)
                self.assertEqual(1, sum("waiting for its Confirm" in line for line in self.story.logged))

    def test_the_dimmed_popup_with_confirm_unread_is_held_with_nothing_pressed(self):
        """Head to Chaos reads where Confirm does not: nothing is tapped, and the stuck stop ends a wait that never settles."""
        for _ in range(3):
            self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP_DIMMED, "chaos_exploration_buttons_dimmed")))
            self.now[0] += story_relay.CONFIRM_RETRY
        self.assertEqual([], self.presses)
        self.assertEqual(1, sum("waiting for its Confirm" in line for line in self.story.logged))

    def test_a_confirm_read_on_the_dimmed_popup_waits_until_it_lights_up(self):
        dimmed = EXPLORATION_POPUP_DIMMED + (("确认", 0.44, 0.925, 131),)
        self.assertTrue(story_relay.handle_exploration_popup(self.show(dimmed, "chaos_exploration_buttons_dimmed")))
        self.assertEqual([], self.presses)
        self.assertTrue(story_relay.handle_exploration_popup(self.show(EXPLORATION_POPUP, "chaos_exploration_buttons")))
        self.assertEqual(1, len(self.presses))
        self.assertTrue(inside_button(self.presses[0], CONFIRM_BUTTON))

    def test_a_confirm_read_on_head_to_chaos_is_never_pressed(self):
        misread = tuple(text for text in EXPLORATION_POPUP if text[0] != "确认") + (("确认", 0.677, 0.924, 131),)
        self.assertTrue(story_relay.handle_exploration_popup(self.show(misread, "chaos_exploration_buttons")))
        self.assertEqual([], self.presses)

    def test_the_popup_is_told_by_its_title_and_either_head_to_chaos_or_its_line(self):
        title, line, head = EXPLORATION_POPUP[0], EXPLORATION_POPUP[2], EXPLORATION_POPUP[5]
        cases = {
            (title, line, head): True,
            (title, head): True,
            (title, line): True,
            (title,): False,
            (line, head): False,
        }
        for texts, popup in cases.items():
            with self.subTest(texts=[text[0] for text in texts]):
                self.assertIs(popup, story_relay.exploration_popup(self.show(texts, "chaos_exploration_buttons")))

    def test_other_screens_are_left_to_the_handlers_behind(self):
        for name, texts in (("map after chaos", MAP_AFTER_CHAOS), ("map at start", MAP_AT_START), ("chaos formation", CHAOS_FORMATION),
                            ("lobby", LOBBY)):
            with self.subTest(name):
                self.assertFalse(story_relay.handle_exploration_popup(self.story.show(texts)))
        self.assertEqual([], self.presses)

    def test_the_popup_goes_ahead_of_upstreams_confirm_in_story_only(self):
        modules = Modules(
            utils_story=module("utils_story", [named("handle_center_confirm"), named("handle_confirm"), named("handle_enter"), named("handle_event_task")]),
            utils_chaos=module("utils_chaos", [named("handle_auto_stop"), named("handle_confirm"), named("handle_event_task")],
                               _get_config_value=utils._get_config_value),
            utils=module("utils", [named("handle_confirm")], _get_config_value=utils._get_config_value),
            utils_sortie=module("utils_sortie", [named("handle_auto_stop"), named("handle_confirm"), named("handle_event_task")]),
        )
        with modules as loaded:
            for _ in range(INSTALLS):
                story_relay.install()
        self.assertEqual(["handle_center_confirm", "handle_exploration_popup", "handle_confirm", "handle_story_chaos_stage", "handle_enter",
                          "handle_event_task"], names(loaded["utils_story"]))
        for name in ("utils_chaos", "utils_sortie"):
            with self.subTest(name):
                self.assertNotIn("handle_exploration_popup", names(loaded[name]))


class TestInstall(unittest.TestCase):

    def lists(self):
        story_list = [named("stop_when_stuck"), named("handle_center_confirm"), named("handle_story_complete"), named("handle_team_formation"), named("handle_enter")]
        chaos_list = [named("handle_remote"), named("stop_when_stuck"), named("handle_auto_stop"), named("handle_save_target_member"), named("handle_enter")]
        reader = utils._get_config_value
        return Modules(
            utils_story=module("utils_story", story_list),
            utils_chaos=module("utils_chaos", chaos_list, _get_config_value=reader),
            utils=module("utils", [named("handle_center_confirm")], _get_config_value=reader),
            utils_sortie=module("utils_sortie", [named("handle_auto_stop"), named("handle_enter")], _get_config_value=reader),
        )

    def test_the_hand_over_follows_the_short_team_stop_and_the_hand_back_follows_the_stuck_stop(self):
        with self.lists() as loaded:
            for _ in range(INSTALLS):
                story_relay.install()
        self.assertEqual(["restore_stuck_clock", "stop_when_stuck", "handle_center_confirm", "handle_story_complete", "handle_team_formation",
                          "handle_story_chaos_stage", "handle_enter"], names(loaded["utils_story"]))
        self.assertEqual(["handle_remote", "restore_stuck_clock", "stop_when_stuck", "handle_story_chapter_map", "handle_auto_stop", "handle_save_target_member",
                          "handle_enter"], names(loaded["utils_chaos"]))
        self.assertEqual(["handle_auto_stop", "handle_enter"], names(loaded["utils_sortie"]))

    def test_the_readers_chaos_reaches_carry_the_relayed_settings_once(self):
        with self.lists() as loaded:
            for _ in range(INSTALLS):
                story_relay.install()
        for name in ("utils", "utils_chaos"):
            with self.subTest(module=name):
                reader = loaded[name]._get_config_value
                self.assertEqual((story_relay.TAG,), getattr(reader, handlers.WRAPS))
                task = ChaosMode([], Executor(), saved={reobserve.REOBSERVE: True})
                self.assertIs(True, reader(task, reobserve.REOBSERVE, True))
                setattr(task, story_relay.RELAYED, True)
                self.assertIs(False, reader(task, reobserve.REOBSERVE, True))
        self.assertIs(utils._get_config_value, loaded["utils_sortie"]._get_config_value)

    def test_a_chaos_handler_reads_the_relayed_settings_through_its_own_import(self):
        """Upstream's `utils_chaos` binds `utils`'s reader at import, before any install runs, so wrapping `utils` alone would miss it."""
        with self.lists() as loaded:
            chaos_module = loaded["utils_chaos"]
            exec(UTILS_CHAOS, vars(chaos_module))
            for _ in range(INSTALLS):
                story_relay.install()
            task = ChaosMode([], Executor(), saved={"治疗崩溃": True})
            self.assertIs(True, chaos_module.heals_breakdowns(task))
            setattr(task, story_relay.RELAYED, True)
            self.assertIs(False, chaos_module.heals_breakdowns(task))

    def test_every_stop_drops_the_relay(self):
        """Wrapped on `BaseTask.disable`, the one call every way a run ends goes through."""
        from ok.task.task import BaseTask

        original = BaseTask.disable
        stopped = []
        try:
            BaseTask.disable = lambda task: stopped.append(task)
            with mock.patch.object(story_relay, "_patched", False), mock.patch.object(story_relay, "register") as register:
                story_relay.apply()
            marks = (story_relay.RELAYED, story_relay.CARRIED, story_relay.STAGE, story_relay.RETURNED)
            task = types.SimpleNamespace(**{name: True for name in marks})
            BaseTask.disable(task)
        finally:
            BaseTask.disable = original
        self.assertEqual([task], stopped)
        self.assertEqual({}, vars(task))
        register.assert_called_once_with(story_relay.install)


if __name__ == "__main__":
    unittest.main()
