"""Check that the day's Chaos runs are counted from the daily reset, and that Story hands a Chaos stage over only below its limit.

What must never happen: a hand-over, and so a press on the stage's Enter, once the day's runs reach the limit; a count that
cannot be read taken as no runs; a limit of 0 or an unset one changing today's hand-over; a run counted twice, or a run of
Sortie counted at all.
"""

import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import polib

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import chaos_day, dashboard, overrides, story_relay  # noqa: E402
from tests.TestStoryBanner import installed_lists  # noqa: E402
from tests.TestStoryRelay import CHAOS_FORMATION, CHAPTER_2_CHAOS_FORMATION, Relay, frame_with  # noqa: E402

# 2026-12-19 is one game day from 18:00 UTC that day to 18:00 UTC the next.
BEFORE_RESET = datetime(2026, 12, 19, 17, 59, tzinfo=timezone.utc)
AT_RESET = datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc)
# The same moment in Central European Time, and a CET evening before it, already 2026-12-19 by the local date.
AT_RESET_CET = datetime.fromisoformat("2026-12-19T19:00:00+01:00")
BEFORE_RESET_CET = datetime.fromisoformat("2026-12-19T18:30:00+01:00")


def chaos_task(rounds):
    """Give a Chaos task whose run count stands at `rounds`."""
    return type("ChaosMode", (types.SimpleNamespace,), {})(node_status={"total_rounds": rounds})


class CountFile(unittest.TestCase):
    """Point the count at a file of its own in a scratch folder."""

    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.path = os.path.join(folder, "data", "chaos_runs.json")
        patch = mock.patch.object(chaos_day, "COUNT_FILE", self.path)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, text):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as file:
            file.write(text)

    def today(self, runs):
        self.write(json.dumps({"day": chaos_day.game_day(), "runs": runs}))


class TestGameDay(unittest.TestCase):

    def test_the_game_day_turns_at_18_utc(self):
        self.assertEqual("2026-12-18", chaos_day.game_day(BEFORE_RESET))
        self.assertEqual("2026-12-19", chaos_day.game_day(AT_RESET))
        self.assertEqual("2026-12-19", chaos_day.game_day(AT_RESET_CET))
        self.assertEqual("2026-12-18", chaos_day.game_day(BEFORE_RESET_CET))


class TestCount(CountFile):

    def test_no_file_is_no_run(self):
        self.assertEqual(0, chaos_day.runs_today())

    def test_runs_add_up_within_a_game_day_and_start_over_after_the_reset(self):
        chaos_day.note_finished(2, now=BEFORE_RESET)
        chaos_day.note_finished(1, now=BEFORE_RESET)
        self.assertEqual(3, chaos_day.runs_today(now=BEFORE_RESET))
        self.assertEqual(0, chaos_day.runs_today(now=AT_RESET))
        chaos_day.note_finished(1, now=AT_RESET)
        self.assertEqual(1, chaos_day.runs_today(now=AT_RESET))
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_a_failed_write_keeps_the_old_count_and_stops_nothing(self):
        self.today(2)
        with mock.patch.object(chaos_day.os, "replace", side_effect=OSError("disk full")):
            self.assertFalse(chaos_day.note_finished(1))
        self.assertEqual(2, chaos_day.runs_today())
        self.assertFalse(os.path.exists(self.path + ".tmp"))
        self.assertTrue(chaos_day.note_finished(1))
        self.assertEqual(3, chaos_day.runs_today())

    def test_a_run_whose_write_failed_is_counted_on_the_next_pass_with_one_warning(self):
        self.today(2)
        task = chaos_task(0)
        chaos_day.count_chaos_runs(task)
        task.node_status["total_rounds"] = 1
        with mock.patch.object(chaos_day.os, "replace", side_effect=OSError("disk full")), \
                mock.patch.object(chaos_day.logger, "warning") as warning:
            chaos_day.count_chaos_runs(task)
            chaos_day.count_chaos_runs(task)
        self.assertEqual(1, warning.call_count)
        self.assertEqual(2, chaos_day.runs_today())
        chaos_day.count_chaos_runs(task)
        self.assertEqual(3, chaos_day.runs_today())
        chaos_day.count_chaos_runs(task)
        self.assertEqual(3, chaos_day.runs_today())

    def test_a_run_whose_count_could_not_be_read_once_is_counted_on_the_next_pass(self):
        self.today(3)
        task = chaos_task(0)
        chaos_day.count_chaos_runs(task)
        task.node_status["total_rounds"] = 1
        with mock.patch.object(chaos_day, "open", create=True, side_effect=PermissionError("locked")):
            chaos_day.count_chaos_runs(task)
            self.assertIsNone(chaos_day.runs_today())
        self.assertEqual(3, chaos_day.runs_today())
        chaos_day.count_chaos_runs(task)
        self.assertEqual(4, chaos_day.runs_today())

    def test_a_file_that_cannot_be_read_as_a_count_is_left_as_it_is(self):
        text = json.dumps({"day": chaos_day.game_day(), "runs": "3"})
        self.write(text)
        self.assertFalse(chaos_day.note_finished(1))
        task = chaos_task(0)
        chaos_day.count_chaos_runs(task)
        task.node_status["total_rounds"] = 1
        chaos_day.count_chaos_runs(task)
        with open(self.path, encoding="utf-8") as file:
            self.assertEqual(text, file.read())
        self.assertIsNone(chaos_day.runs_today())
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_a_day_written_otherwise_or_later_than_the_game_day_reads_as_unknown(self):
        later = (datetime.strptime(chaos_day.game_day(BEFORE_RESET), "%Y-%m-%d") + timedelta(days=1)).date().isoformat()
        for day in ("garbage", "19.12.2026", "20261219", "2026-12-18 ", "2026-W51-5", later):
            with self.subTest(day=day):
                text = json.dumps({"day": day, "runs": 8})
                self.write(text)
                self.assertIsNone(chaos_day.runs_today(now=BEFORE_RESET))
                self.assertFalse(chaos_day.note_finished(1, now=BEFORE_RESET))
                with open(self.path, encoding="utf-8") as file:
                    self.assertEqual(text, file.read())

    def test_a_file_that_cannot_be_read_as_a_count_reads_as_unknown(self):
        for text in ("{", "[]", '{"day": "2026-12-19"}', '{"day": "2026-12-19", "runs": -1}', '{"day": "2026-12-19", "runs": true}',
                     '{"day": 20261219, "runs": 1}'):
            with self.subTest(text):
                self.write(text)
                self.assertIsNone(chaos_day.runs_today())

    def test_a_chaos_task_counts_each_rise_of_its_run_count_once(self):
        task = type("ChaosMode", (types.SimpleNamespace,), {})(node_status={"total_rounds": 0})
        self.assertFalse(chaos_day.count_chaos_runs(task))
        self.assertEqual(0, chaos_day.runs_today())
        task.node_status["total_rounds"] = 1
        chaos_day.count_chaos_runs(task)
        chaos_day.count_chaos_runs(task)
        self.assertEqual(1, chaos_day.runs_today())
        # A new start sets the run count back to 0.
        task.node_status["total_rounds"] = 0
        chaos_day.count_chaos_runs(task)
        task.node_status["total_rounds"] = 2
        chaos_day.count_chaos_runs(task)
        self.assertEqual(3, chaos_day.runs_today())

    def test_the_first_look_takes_the_run_count_as_it_stands(self):
        task = type("ChaosMode", (types.SimpleNamespace,), {})(node_status={"total_rounds": 4})
        chaos_day.count_chaos_runs(task)
        self.assertEqual(0, chaos_day.runs_today())

    def test_sortie_runs_are_not_counted(self):
        task = type("SortieMode", (types.SimpleNamespace,), {})(node_status={"total_rounds": 0})
        chaos_day.count_chaos_runs(task)
        task.node_status["total_rounds"] = 1
        chaos_day.count_chaos_runs(task)
        self.assertFalse(os.path.exists(self.path))

    def test_a_run_counted_on_the_last_pass_before_a_stop_is_counted_as_the_mode_stops(self):
        from ok.task.task import BaseTask

        original = BaseTask.disable
        stopped = []
        try:
            BaseTask.disable = lambda task: stopped.append(task)
            with mock.patch.object(chaos_day, "_patched", False), mock.patch.object(chaos_day, "register") as register:
                chaos_day.apply()
            task = type("ChaosMode", (types.SimpleNamespace,), {})(node_status={"total_rounds": 0})
            chaos_day.count_chaos_runs(task)
            task.node_status["total_rounds"] = 1
            BaseTask.disable(task)
        finally:
            BaseTask.disable = original
        self.assertEqual([task], stopped)
        self.assertEqual(1, chaos_day.runs_today())
        register.assert_called_once_with(chaos_day.install)


class TestLimitSetting(unittest.TestCase):

    def test_anything_but_a_whole_number_above_zero_is_no_limit(self):
        for value, limit in ((3, 3), (0, 0), (-1, 0), (True, 0), ("3", 0), (None, 0)):
            with self.subTest(value=value):
                self.assertEqual(limit, chaos_day.limit_of(types.SimpleNamespace(config={chaos_day.LIMIT_SETTING: value})))
        self.assertEqual(0, chaos_day.limit_of(types.SimpleNamespace(config={})))

    def test_story_gets_the_setting_at_0_and_no_other_mode_does(self):
        def task(name):
            return type(name, (types.SimpleNamespace,), {})(default_config={}, config_type={}, config_description={})

        story = task("StoryMode")
        overrides.reshape(story)
        self.assertEqual(0, story.default_config[chaos_day.LIMIT_SETTING])
        self.assertEqual({"min": 0}, story.config_type[chaos_day.LIMIT_SETTING])
        self.assertIn("0 means no limit", story.config_description[chaos_day.LIMIT_SETTING])
        for name in ("ChaosMode", "SortieMode"):
            with self.subTest(name):
                other = task(name)
                overrides.reshape(other)
                self.assertNotIn(chaos_day.LIMIT_SETTING, other.default_config)

    def test_the_english_catalog_names_the_setting(self):
        catalog = polib.pofile(str(REPO_ROOT / "i18n" / "en_US" / "LC_MESSAGES" / "ok.po"))
        self.assertEqual(chaos_day.LIMIT_SETTING, {entry.msgid: entry.msgstr for entry in catalog}.get(chaos_day.LIMIT_SETTING))


class TestRelayAtTheLimit(Relay):

    def setUp(self):
        super().setUp()
        self.count = CountFile("setUp")
        self.count.setUp()
        self.addCleanup(self.count.doCleanups)

    def limited(self, limit):
        self.story.config[chaos_day.LIMIT_SETTING] = limit

    def assertHandedOver(self):
        self.assertEqual([("disable", "StoryMode"), ("enable", "ChaosMode")], self.journal)
        self.assertTrue(self.chaos.enabled)

    def assertStoppedOnTheStage(self, *phrases):
        self.assertEqual([("disable", "StoryMode")], self.journal)
        self.assertFalse(self.chaos.enabled)
        self.assertEqual(1, len(self.story.notifications))
        for phrase in phrases:
            self.assertIn(phrase, self.story.notifications[0])

    def test_at_the_limit_story_stops_on_the_stage_without_handing_it_over(self):
        self.limited(3)
        self.count.today(3)
        for rows in (CHAOS_FORMATION, CHAPTER_2_CHAOS_FORMATION):
            with self.subTest(rows[2][0]):
                self.reset_modes()
                self.limited(3)
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(rows, frame_with("team_chaos_dimmed"))))
                self.assertStoppedOnTheStage("3 Chaos runs have finished since the daily reset", "Daily Chaos Run Limit is 3")
                self.assertFalse(getattr(self.story, dashboard.GAVE_UP, None))

    def test_below_the_limit_the_stage_is_handed_over(self):
        self.limited(3)
        self.count.today(2)
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
        self.assertHandedOver()

    def test_runs_of_an_earlier_game_day_do_not_count(self):
        self.limited(3)
        self.count.write(json.dumps({"day": "2000-01-01", "runs": 9}))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
        self.assertHandedOver()

    def test_with_no_limit_the_stage_is_handed_over_whatever_the_count(self):
        for limit in (0, None):
            with self.subTest(limit=limit):
                self.reset_modes()
                if limit is not None:
                    self.limited(limit)
                self.count.today(50)
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
                self.assertHandedOver()

    def test_a_count_that_cannot_be_read_stops_story_failed_on_the_stage(self):
        self.limited(3)
        self.count.write("{")
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
        self.assertStoppedOnTheStage("could not be read", "Daily Chaos Run Limit is 3")
        self.assertTrue(getattr(self.story, dashboard.GAVE_UP, None))

    def test_a_count_that_cannot_be_read_still_stops_story_failed_after_another_run_finishes(self):
        self.limited(3)
        self.count.write(json.dumps({"day": chaos_day.game_day(), "runs": "3"}))
        task = chaos_task(0)
        chaos_day.count_chaos_runs(task)
        task.node_status["total_rounds"] = 1
        chaos_day.count_chaos_runs(task)
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
        self.assertStoppedOnTheStage("could not be read", "Daily Chaos Run Limit is 3")
        self.assertTrue(getattr(self.story, dashboard.GAVE_UP, None))

    def test_a_count_seeded_with_a_later_day_stops_story_failed_on_the_stage(self):
        self.limited(3)
        later = (datetime.strptime(chaos_day.game_day(), "%Y-%m-%d") + timedelta(days=1)).date().isoformat()
        self.count.write(json.dumps({"day": later, "runs": 3}))
        self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(CHAOS_FORMATION, frame_with("team_chaos_dimmed"))))
        self.assertStoppedOnTheStage("could not be read", "Daily Chaos Run Limit is 3")
        self.assertTrue(getattr(self.story, dashboard.GAVE_UP, None))

    def test_at_the_limit_a_formation_missing_one_chaos_caption_is_held_with_nothing_pressed(self):
        self.limited(3)
        self.count.today(3)
        for rows, caption in ((CHAOS_FORMATION, "Chaos Missions"), (CHAOS_FORMATION, story_relay.SAVE_LIMIT),
                              (CHAPTER_2_CHAOS_FORMATION, story_relay.NO_SAVE_DATA)):
            with self.subTest(stage=rows[2][0], missing=caption):
                self.reset_modes()
                self.limited(3)
                screen = [row for row in rows if row[0] != caption]
                self.assertTrue(story_relay.handle_story_chaos_stage(self.story.show(screen, frame_with("team_chaos_dimmed"))))
                self.assertEqual([], self.journal)
                self.assertTrue(self.story.enabled)
                self.assertFalse(self.chaos.enabled)


class TestWholeList(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.lists = installed_lists()

    def test_the_count_sits_once_at_the_head_of_chaos_ahead_of_every_stop_and_hand_back(self):
        names = [handler.__name__ for handler in self.lists["utils_chaos"]]
        self.assertEqual(1, names.count("count_chaos_runs"))
        for later in ("stop_when_stuck", "handle_story_chapter_map", "finish_last_run", "handle_auto_stop", "handle_expedition_result_announcing"):
            with self.subTest(later):
                self.assertLess(names.index("count_chaos_runs"), names.index(later))

    def test_no_other_list_holds_it(self):
        for name, entries in self.lists.items():
            if name != "utils_chaos":
                with self.subTest(name):
                    self.assertNotIn("count_chaos_runs", [handler.__name__ for handler in entries])

    def test_the_limit_is_checked_ahead_of_the_formations_enter(self):
        names = [handler.__name__ for handler in self.lists["utils_story"]]
        self.assertLess(names.index("handle_story_chaos_stage"), names.index("handle_enter"))


if __name__ == "__main__":
    unittest.main()
