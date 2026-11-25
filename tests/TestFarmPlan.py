"""Check that the Simulation planner farms what the goal list is short of, in the goal list's order, within the day's Aether.

The goal lines are shaped as the invest step writes them, with the counts and Units costs read off the Global client's
panels: a Combatant's 20 to 30 Promotion at 10/15 blue Manuals for 70,000 Units, a Partner's 10 to 20 at 0/6 brown
Certificates for 12,000 and its 20 to 30 at 8/12 blue ones for 28,000. Each rule's test has a negative control where one
input changes and the answer must change with it.
"""

import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import farm_plan  # noqa: E402

NOW = datetime(2026, 11, 25, 12, 0, 0)
STARTED = NOW
READ = (NOW - timedelta(hours=10)).isoformat(timespec="seconds")
UNITS = ["Mei Lin", "Selena", "Mika", "Rei"]
CONTROLLER = "Combatant Promotion Materials - Controller"
STRIKER = "Combatant Promotion Materials - Striker"
PARTNER_CONTROLLER = "Partner Promotion Materials - Controller"
PASSION = "Potential Materials - Passion"


def line(unit, action, have, need, units, stage, read_at=READ, caption="Obtain by Merging"):
    """Shape one goal line as `invest.goal_line` writes it."""
    return {"unit": unit, "action": action, "have": have, "need": need, "units": units, "caption": caption, "stage": stage, "read_at": read_at}


MIKA = line("Mika", "promotion", 10, 15, 70_000, CONTROLLER)
REI = line("Rei", "promotion", 10, 15, 70_000, CONTROLLER)
MEI_NODE = line("Mei Lin", "potential node 02", 2, 4, 12_000, PASSION)
MEI_STRIKER = line("Mei Lin", "promotion", 0, 32, 150_000, STRIKER)
MIKA_PARTNER = line("Mika", "partner promotion", 8, 12, 28_000, PARTNER_CONTROLLER)


def today(**changes):
    """Give a fresh day of entries."""
    state = {"entries": [], "locked": set(), "missing": set(), "notes": set()}
    state.update(changes)
    return state


def record(**results):
    """Give a record holding results as `stage|difficulty: {won/lost/entered: time}`."""
    return {"results": {key: {kind: moment.isoformat(timespec="seconds") for kind, moment in value.items()} for key, value in results.items()},
            "farmed": {}}


def won_hard(stage, days=1):
    """Give a record entry for a win at Difficulty 3 some days ago."""
    return {f"{stage}|3": {"won": NOW - timedelta(days=days)}}


def plan(lines, aether=240, keep=0, start=None, rec=None, day=None, units=UNITS):
    """Plan the next entry for a goal file holding these lines."""
    keys = farm_plan.material_keys(lines, units, NOW) if lines is not None else None
    return farm_plan.next_entry(keys, rec or record(), day or today(), aether, keep, aether if start is None else start, NOW, STARTED, units)


class TestEfficiency(unittest.TestCase):
    """Combat Efficiency is what the Aether above the keep pays for, at most 6, and none under one run."""

    def test_the_aether_cuts(self):
        rec = record(**won_hard(PASSION))
        for aether, keep, expected in ((0, 0, None), (19, 0, None), (20, 0, 1), (119, 0, 5), (120, 0, 6), (240, 0, 6), (240, 100, 6),
                                       (139, 100, 1), (119, 100, None)):
            with self.subTest(aether=aether, keep=keep):
                result = plan(None, aether, keep, rec=rec)
                self.assertEqual(expected, None if isinstance(result, str) else result.efficiency)

    def test_240_with_keep_100_gives_6_then_1(self):
        rec = record(**won_hard(PASSION))
        day = today()
        first = plan(None, 240, 100, rec=rec, day=day)
        day["entries"].append({"key": None, "stage": first.stage, "difficulty": 3, "efficiency": first.efficiency})
        second = plan(None, 120, 100, start=240, rec=rec, day=day)
        self.assertEqual((6, 1), (first.efficiency, second.efficiency))

    def test_aether_gained_mid_step_is_not_spent(self):
        """The bound is the Aether read at the step start minus the keep."""
        rec = record(**won_hard(PASSION))
        day = today(entries=[{"key": None, "stage": PASSION, "difficulty": 3, "efficiency": 6}])
        self.assertIsInstance(plan(None, 200, 0, start=120, rec=rec, day=day), str)
        self.assertEqual(4, plan(None, 200, 0, start=200, rec=rec, day=day).efficiency)


class TestMerge(unittest.TestCase):
    """Lines of one stage and tier share one stock."""

    def test_mika_and_rei_merge_into_a_shortfall_of_20(self):
        keys = farm_plan.material_keys([MIKA, REI], UNITS, NOW)
        self.assertEqual([(CONTROLLER, "blue", 30, 10, 20)], [(key.stage, key.tier, key.need, key.have, key.short) for key in keys])

    def test_70000_and_150000_merge_and_12000_never_merges_with_28000(self):
        keys = farm_plan.material_keys([line("Mika", "promotion", 10, 15, 70_000, STRIKER), dict(MEI_STRIKER, have=10),
                                        line("Rei", "partner promotion", 0, 6, 12_000, PARTNER_CONTROLLER), MIKA_PARTNER], UNITS, NOW)
        tiers = {(key.stage, key.tier): key.short for key in keys}
        self.assertEqual({(STRIKER, "blue"): 37, (PARTNER_CONTROLLER, "brown"): 6, (PARTNER_CONTROLLER, "blue"): 4}, tiers)

    def test_the_latest_reads_stock_counts(self):
        later = dict(REI, have=4, read_at=(NOW - timedelta(hours=1)).isoformat(timespec="seconds"))
        self.assertEqual(26, farm_plan.material_keys([MIKA, later], UNITS, NOW)[0].short)

    def test_negative_control_merged_by_unit_would_give_10(self):
        keys = farm_plan.material_keys([MIKA], UNITS, NOW)
        self.assertEqual(5, keys[0].short)


class TestTrust(unittest.TestCase):
    """Only lines worth farming count."""

    def test_a_gate_line_a_unit_off_the_list_and_a_met_line_are_ignored(self):
        lines = [line("Mei Lin", "promotion", 0, 32, 150_000, "", caption="Clear the Promotion Mission [Veteran Captain]"),
                 line("Owen", "promotion", 1, 15, 70_000, STRIKER), dict(MIKA, have=15)]
        self.assertEqual([], farm_plan.material_keys(lines, UNITS, NOW))

    def test_a_null_line_is_one_entry_after_the_counted_lines_of_its_unit(self):
        null = line("Mika", "partner promotion", None, None, 12_000, PARTNER_CONTROLLER)
        keys = farm_plan.material_keys([null, MIKA], UNITS, NOW)
        self.assertEqual([CONTROLLER, PARTNER_CONTROLLER], [key.stage for key in keys])
        self.assertTrue(keys[1].unknown)
        day = today(entries=[{"key": keys[1].id, "stage": PARTNER_CONTROLLER, "difficulty": 3, "efficiency": 1, "unknown": True}])
        rec = record(**won_hard(CONTROLLER), **won_hard(PASSION))
        rec["farmed"][keys[0].id] = {"dropped": (NOW + timedelta(days=1)).isoformat()}
        self.assertEqual(PASSION, plan([null, MIKA], rec=rec, day=day).stage)

    def test_a_premium_promotion_is_never_planned(self):
        self.assertEqual([], farm_plan.material_keys([line("Mei Lin", "promotion", 0, 40, 250_000, STRIKER)], UNITS, NOW))


class TestFile(unittest.TestCase):
    """A goal file that cannot be trusted means no file, and the fallback."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "farm_goals.json")

    def write(self, text, age_hours=1):
        with open(self.path, "w", encoding="utf-8") as file:
            file.write(text)
        stamp = time.mktime((NOW - timedelta(hours=age_hours)).timetuple())
        os.utime(self.path, (stamp, stamp))

    def test_missing_old_shape_bad_json_and_old_file_give_none(self):
        self.assertIsNone(farm_plan.load_goals(self.path, NOW))
        for text, age in (("[]", 1), ("{not json", 1), (json.dumps({"units": [], "lines": [MIKA]}), 73)):
            with self.subTest(text=text, age=age):
                self.write(text, age)
                self.assertIsNone(farm_plan.load_goals(self.path, NOW))

    def test_a_fresh_object_file_gives_its_lines(self):
        self.write(json.dumps({"units": [{"unit": "Mika", "read": "visited"}], "lines": [MIKA]}), 71)
        self.assertEqual([MIKA], farm_plan.load_goals(self.path, NOW))

    def test_a_damaged_line_reads_as_no_file_and_never_raises(self):
        """Its negative control is the fresh file above, whose line holds the same fields with the shapes written."""
        for name, damaged in (("stage a list", dict(MIKA, stage=[])), ("action a dict", dict(MIKA, action={})), ("unit a list", dict(MIKA, unit=[])),
                              ("read_at a list", dict(MIKA, read_at=[])), ("read_at with a zone", dict(MIKA, read_at=READ + "+00:00"))):
            with self.subTest(name):
                self.write(json.dumps({"units": [], "lines": [MIKA, damaged]}))
                self.assertIsNone(farm_plan.load_goals(self.path, NOW))
                self.assertEqual(PASSION, plan(farm_plan.load_goals(self.path, NOW)).stage)

    def test_a_zoned_time_is_no_time(self):
        self.assertIsNone(farm_plan.when(READ + "+01:00"))
        self.assertEqual(NOW - timedelta(hours=10), farm_plan.when(READ))

    def test_a_line_read_73_hours_ago_is_dropped(self):
        old = dict(MIKA, read_at=(NOW - timedelta(hours=73)).isoformat(timespec="seconds"))
        self.assertEqual([], farm_plan.material_keys([old], UNITS, NOW))

    def test_no_file_farms_the_first_units_stones_then_level_up_materials(self):
        result = plan(None)
        self.assertEqual((PASSION, None, "no fresh goal file"), (result.stage, result.key, result.why))
        self.assertEqual(farm_plan.LEVEL_UP_STAGE, plan(None, day=today(missing={PASSION})).stage)
        self.assertEqual(farm_plan.LEVEL_UP_STAGE, plan(None, units=[]).stage)


class TestOrder(unittest.TestCase):
    """The goal list's order wins; the action order only orders one unit's own needs."""

    def test_the_first_units_node_comes_before_the_third_units_promotion(self):
        rec = record(**won_hard(PASSION), **won_hard(CONTROLLER))
        self.assertEqual(PASSION, plan([MIKA, REI, MEI_NODE], rec=rec).stage)

    def test_inside_one_unit_its_promotion_comes_before_its_partner(self):
        rec = record(**won_hard(PARTNER_CONTROLLER), **won_hard(CONTROLLER))
        keys = farm_plan.material_keys([MIKA_PARTNER, MIKA], UNITS, NOW)
        self.assertEqual([CONTROLLER, PARTNER_CONTROLLER], [key.stage for key in keys])
        self.assertEqual(CONTROLLER, plan([MIKA_PARTNER, MIKA], rec=rec).stage)

    def test_negative_control_without_mei_lin_first_mika_leads(self):
        rec = record(**won_hard(PASSION), **won_hard(CONTROLLER))
        self.assertEqual(CONTROLLER, plan([MIKA, REI, MEI_NODE], rec=rec, units=["Mika", "Rei", "Mei Lin"]).stage)


class TestDifficulty(unittest.TestCase):
    """Difficulty 3 probed at Efficiency 1, full after a win, 2 after a loss for 7 days."""

    def test_no_record_probes_d3_at_e1(self):
        result = plan([MIKA, REI])
        self.assertEqual((3, 1), (result.difficulty, result.efficiency))

    def test_a_win_6_days_ago_gives_full_efficiency(self):
        result = plan([MIKA, REI], rec=record(**won_hard(CONTROLLER, 6)))
        self.assertEqual((3, 6), (result.difficulty, result.efficiency))

    def test_a_loss_6_days_ago_gives_d2_and_8_days_ago_the_probe_again(self):
        self.assertEqual(2, plan([MIKA], rec=record(**{f"{CONTROLLER}|3": {"lost": NOW - timedelta(days=6)}})).difficulty)
        result = plan([MIKA], rec=record(**{f"{CONTROLLER}|3": {"lost": NOW - timedelta(days=8)}}))
        self.assertEqual((3, 1), (result.difficulty, result.efficiency))

    def test_an_entry_without_an_outcome_counts_as_lost(self):
        """An earlier Daily that stopped inside the fight."""
        rec = record(**{f"{CONTROLLER}|3": {"won": NOW - timedelta(days=2), "entered": NOW - timedelta(days=1)}})
        self.assertEqual(2, plan([MIKA], rec=rec).difficulty)
        rec = record(**{f"{CONTROLLER}|3": {"entered": NOW - timedelta(days=2), "won": NOW - timedelta(days=1)}})
        self.assertEqual(3, plan([MIKA], rec=rec).difficulty)

    def test_a_stage_locked_today_goes_to_d2(self):
        self.assertEqual(2, plan([MIKA], day=today(locked={CONTROLLER})).difficulty)

    def test_the_recommended_level_tells_the_difficulty(self):
        self.assertEqual([1, 2, 3, 4, None, None], [farm_plan.difficulty_of_level(text) for text in ("LV.1", "LV.10", "LV.20", "LV.30", "LV.15", "5")])


class TestUnknownYield(unittest.TestCase):
    """An unknown yield takes one entry, the unknown ones 120 Aether together, and none where Difficulty 3 is out."""

    def test_blue_certificates_get_one_entry_at_d3(self):
        rec = record(**won_hard(PARTNER_CONTROLLER))
        result = plan([MIKA_PARTNER], rec=rec)
        self.assertEqual((PARTNER_CONTROLLER, 3, 6, True), (result.stage, result.difficulty, result.efficiency, result.unknown))
        day = today(entries=[{"key": result.key.id, "stage": PARTNER_CONTROLLER, "difficulty": 3, "efficiency": 6, "unknown": True}])
        self.assertEqual(PASSION, plan([MIKA_PARTNER], aether=120, start=240, rec=rec, day=day).stage)

    def test_blue_certificates_are_skipped_where_d3_is_out(self):
        day = today(locked={PARTNER_CONTROLLER})
        self.assertEqual(PASSION, plan([MIKA_PARTNER], day=day).stage)
        self.assertIn(f"{PARTNER_CONTROLLER} (blue) needs Difficulty 3", day["notes"])

    def test_the_unknown_keys_share_120_aether(self):
        other = line("Mei Lin", "partner promotion", 0, 12, 28_000, "Partner Promotion Materials - Striker")
        rec = record(**won_hard(PARTNER_CONTROLLER), **won_hard("Partner Promotion Materials - Striker"))
        keys = farm_plan.material_keys([other, MIKA_PARTNER], UNITS, NOW)
        day = today(entries=[{"key": keys[0].id, "stage": keys[0].stage, "difficulty": 3, "efficiency": 5, "unknown": True}])
        result = farm_plan.next_entry(keys, rec, day, 140, 0, 240, NOW, STARTED, UNITS)
        self.assertEqual((PARTNER_CONTROLLER, 1), (result.stage, result.efficiency))


class TestNoProgress(unittest.TestCase):
    """A material that does not move is dropped for 7 days, and one farmed since its last read waits."""

    def farmed(self, rec, have, hours_ago):
        key = farm_plan.material_keys([MIKA, REI], UNITS, NOW)[0]
        at = NOW - timedelta(hours=hours_ago)
        farm_plan.note_entered(rec, farm_plan.Plan(CONTROLLER, 3, 6, key, "", False), key._replace(have=have), at)
        return key

    def test_two_flat_reads_after_farming_drop_the_key(self):
        rec = record(**won_hard(CONTROLLER))
        key = self.farmed(rec, 10, 30)
        rec["farmed"][key.id]["read"] = (NOW - timedelta(hours=40)).isoformat()
        self.assertEqual([], farm_plan.observe(rec, [key], NOW))
        self.assertEqual(1, rec["farmed"][key.id]["flat"])
        self.assertEqual([], farm_plan.observe(rec, [key], NOW), "the same farming is judged once")
        rec["farmed"][key.id]["read"] = (NOW - timedelta(hours=20)).isoformat()
        words = farm_plan.observe(rec, [key], NOW)
        self.assertEqual(1, len(words))
        self.assertTrue(farm_plan.dropped(rec, key, NOW))
        self.assertEqual(PASSION, plan([MIKA, REI], rec=record(**won_hard(PASSION)) | {"farmed": rec["farmed"]}).stage)

    def test_negative_control_a_risen_count_clears_it(self):
        rec = record(**won_hard(CONTROLLER))
        key = self.farmed(rec, 8, 30)
        rec["farmed"][key.id]["read"] = (NOW - timedelta(hours=40)).isoformat()
        farm_plan.observe(rec, [key], NOW)
        self.assertEqual(0, rec["farmed"][key.id]["flat"])

    def test_a_key_farmed_after_its_last_read_is_skipped(self):
        rec = record(**won_hard(CONTROLLER), **won_hard(PASSION))
        self.farmed(rec, 10, 2)
        self.assertEqual(PASSION, plan([MIKA, REI], rec=rec).stage)
        rec["farmed"][f"{CONTROLLER}|blue"]["at"] = (NOW - timedelta(hours=11)).isoformat()
        self.assertEqual(CONTROLLER, plan([MIKA, REI], rec=rec).stage)


class TestBounds(unittest.TestCase):
    """Never more than 12 entries, and the runs a key needs end its entries."""

    def test_twelve_entries_end_the_day(self):
        day = today(entries=[{"key": None, "stage": PASSION, "difficulty": 3, "efficiency": 1}] * 12)
        self.assertEqual("12 entries made", plan(None, aether=240, start=1000, day=day))

    def test_a_key_takes_only_the_runs_it_needs(self):
        node = line("Mei Lin", "potential node 01", 1, 3, 3_000, PASSION)
        rec = record(**won_hard(PASSION))
        result = plan([node], rec=rec)
        self.assertEqual((PASSION, 1), (result.stage, result.efficiency))


class TestRecordFile(unittest.TestCase):
    """The record is written whole and read back; a malformed one reads as empty."""

    def test_round_trip_and_malformed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "data", "sim_record.json")
            rec = farm_plan.load_record(path)
            farm_plan.note_outcome(rec, CONTROLLER, 3, True, NOW)
            farm_plan.save_record(rec, path)
            self.assertEqual(rec, farm_plan.load_record(path))
            self.assertFalse(os.path.exists(path + ".tmp"))
            Path(path).write_text("[1]", encoding="utf-8")
            self.assertEqual({"results": {}, "farmed": {}}, farm_plan.load_record(path))

    def test_a_damaged_entry_reads_as_an_empty_record_and_never_raises(self):
        written = {"results": {f"{CONTROLLER}|3": {"won": READ, "entered": READ}},
                   "farmed": {f"{CONTROLLER}|blue": {"at": READ, "read": READ, "have": None, "flat": 1, "judged": READ}}}
        damaged = {
            "result entry a string": {"results": {f"{CONTROLLER}|3": "x"}, "farmed": {}},
            "farmed entry a list": {"results": {}, "farmed": {f"{CONTROLLER}|blue": []}},
            "a time a number": {"results": {f"{CONTROLLER}|3": {"lost": 5}}, "farmed": {}},
            "a time with a zone": {"results": {f"{CONTROLLER}|3": {"entered": READ + "+00:00"}}, "farmed": {}},
            "flat a string": {"results": {}, "farmed": {f"{CONTROLLER}|blue": {"flat": "1"}}},
        }
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sim_record.json")
            Path(path).write_text(json.dumps(written), encoding="utf-8")
            self.assertEqual(written, farm_plan.load_record(path))
            for name, data in damaged.items():
                with self.subTest(name):
                    Path(path).write_text(json.dumps(data), encoding="utf-8")
                    rec = farm_plan.load_record(path)
                    self.assertEqual({"results": {}, "farmed": {}}, rec)
                    keys = farm_plan.material_keys([MIKA], UNITS, NOW)
                    farm_plan.observe(rec, keys, NOW)
                    self.assertEqual(CONTROLLER, plan([MIKA], rec=rec).stage)


if __name__ == "__main__":
    unittest.main()
