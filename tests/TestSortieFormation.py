"""Sortie's formation as the Global client titles it, "Combatant Formation", read through the OCR catalog.

Upstream's `handle_battle_member_config` claims the formation by its title and presses Enter, or the empty slot when no
combatant is set. The readings below are OCR of two stills of the page (a combatant set, and none) and of the Risk
Modifiers page its bar opens, scaled to 1920x1080. Each is read the way the app reads a frame, through `ocr.po` and the
normalising retry in `src/en/ocr_text.py`, once with the catalog as it is and once without the "Combatant Formation" line,
which is how the page read before it.

Sortie presses that Enter only while the Aether counter covers the cost beside it: short of Aether, the press opens
Recharge Aether, whose Confirm spends Aether Cells or Crystals. That dialog's Confirm is never pressed, in any mode. A pass
on which either number does not read presses nothing, and Sortie stops only once they have stayed unread for a few seconds.
"""

import gettext
import inspect
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from ok.task.task import OCR  # noqa: E402
from utils import find_box_at_point  # noqa: E402

from src.en import daily, ocr_text, reason, sortie_cost  # noqa: E402
from src.en.overrides import HARDCORE  # noqa: E402
from src.en.sortie_loop import HARDCORE_CLOSE, HARDCORE_SWITCH, KNOB_END  # noqa: E402
from tests.TestDailyLeave import UNKNOWN_STOP  # noqa: E402
from tests.TestDailyMode import Daily, run_pass  # noqa: E402
from tests.TestSpendGuard import RECHARGE_AETHER, RECHARGE_METHOD, RECHARGE_SENTENCE, without  # noqa: E402
from tests.TestWholeAppGuards import replay  # noqa: E402
from tests.fakes import FakeBox  # noqa: E402

I18N = REPO_ROOT / "i18n"
TITLE = "主战员配置"
NEW_TITLE = "Combatant Formation"
# `(text, centre x, centre y, width px, height px)` as OCR read each screen.
FILLED = (
    ("Combatant Formation", 0.180, 0.048, 378, 41),
    ("231/240十", 0.807, 0.047, 159, 42),
    ("0/9+", 0.961, 0.048, 94, 42),
    ("Sortie", 0.702, 0.139, 100, 43),
    ("LV.80", 0.708, 0.191, 123, 50),
    ("Recommended", 0.738, 0.252, 188, 28),
    ("LV.60", 0.948, 0.254, 108, 50),
    ("Available Loot", 0.738, 0.314, 177, 28),
    ("Q", 0.967, 0.309, 27, 30),
    ("5,953", 0.725, 0.441, 71, 30),
    ("446", 0.798, 0.441, 52, 30),
    ("3,600", 0.860, 0.439, 69, 28),
    ("Drafted Combatants", 0.109, 0.666, 261, 36),
    ("LV", 0.055, 0.746, 50, 28),
    ("60", 0.055, 0.781, 60, 62),
    ("Core", 0.183, 0.799, 84, 43),
    ("Cannot obtain Save Data", 0.793, 0.816, 315, 32),
    ("0%", 0.305, 0.914, 61, 40),
    ("0%", 0.389, 0.913, 61, 37),
    ("Risk MDdifiers", 0.500, 0.914, 234, 40),
    ("Stage 0", 0.606, 0.914, 125, 41),
    ("Enter", 0.723, 0.914, 98, 43),
    ("X", 0.270, 0.922, 54, 30),
    ("10", 0.948, 0.914, 42, 33),
)
# No combatant set: nothing reads under the slot, and OCR ran the title together.
EMPTY = (
    ("CombatantFormation", 0.179, 0.046, 380, 40),
    ("49/240+", 0.811, 0.047, 146, 42),
    ("6/9+", 0.961, 0.048, 94, 42),
    ("Sortie", 0.703, 0.141, 104, 42),
    ("LV.40", 0.708, 0.191, 123, 50),
    ("Recommended", 0.738, 0.252, 188, 28),
    ("Lv.40", 0.947, 0.254, 111, 50),
    ("Available Loot", 0.738, 0.314, 182, 28),
    ("Q", 0.968, 0.310, 40, 33),
    ("3:402", 0.726, 0.441, 69, 30),
    ("255", 0.798, 0.441, 46, 30),
    ("3.600", 0.860, 0.441, 69, 30),
    ("Canncl otiin Save Data", 0.795, 0.814, 313, 36),
    ("Risk Modifiers", 0.499, 0.913, 232, 46),
    ("Enter", 0.724, 0.914, 102, 50),
    ("10", 0.949, 0.914, 40, 33),
)
# The page the formation's Risk Modifiers bar opens, with its own Enter on the round button.
RISK_MODIFIERS = (
    ("Risk Modifiers", 0.147, 0.044, 263, 52),
    ("231/240+", 0.684, 0.044, 165, 53),
    ("0/9+", 0.845, 0.045, 134, 64),
    ("企」三", 0.922, 0.046, 202, 65),
    ("Modifier List", 0.084, 0.114, 205, 40),
    ("Time until list reset", 0.315, 0.114, 284, 40),
    ("11d 19h", 0.517, 0.116, 117, 36),
    ("Change Damage Amount taken by", 0.236, 0.209, 468, 40),
    ("+3 Stages", 0.427, 0.225, 123, 46),
    ("monsters to 1 (1 time per battle)", 0.225, 0.243, 432, 33),
    ("O", 0.502, 0.338, 117, 239),
    ("Risk Modifiers", 0.773, 0.270, 221, 53),
    ("Stage 0/30", 0.759, 0.318, 271, 64),
    ("Decrease Turn Draw by 1", 0.205, 0.377, 353, 40),
    ("+3 Stages", 0.428, 0.376, 125, 42),
    ("Extended Modifiers", 0.682, 0.429, 357, 45),
    (":Additional penalties will be activated based on the", 0.771, 0.462, 682, 44),
    ("risk modifier level.", 0.682, 0.493, 232, 33),
    ("□", 0.983, 0.487, 36, 33),
    ("When a monster's HP drops to 30% or", 0.249, 0.509, 526, 44),
    ("+3 stages", 0.426, 0.525, 129, 46),
    ("less, gain 2 Fortitude", 0.188, 0.543, 296, 42),
    ("Gradually decrease Shield Gain and Heal", 0.797, 0.534, 505, 33),
    ("Stage 0", 0.610, 0.554, 134, 50),
    ("Amount of cards by 15% as turns pass.", 0.792, 0.562, 492, 37),
    ("Unable to recover Stress through Heals +4 stages", 0.285, 0.673, 668, 45),
    ("Increase monsters' Damage Amount by 10%", 0.808, 0.687, 553, 40),
    ("and Health by 25%", 0.727, 0.714, 246, 33),
    ("+ Stage 4", 0.601, 0.737, 165, 46),
    ("Increase Black Mass and Tactical Data gain", 0.805, 0.743, 549, 40),
    ("O", 0.505, 0.808, 119, 153),
    ("amounts by 2%", 0.717, 0.769, 204, 33),
    ("On Ravage, unable to gain AP", 0.219, 0.826, 415, 48),
    ("+3 Stages", 0.427, 0.825, 125, 44),
    ("Enter", 0.931, 0.913, 111, 50),
    ("Increase all nrices in the Safe Zones and", 0.250, 0.943, 524, 40),
)
# The filled formation under the title every other formation carries, which the catalog already knew.
TEAM_FORMATION = (("Team Formation", *FILLED[0][1:]),) + FILLED[1:]


def replaced(readings, old, new):
    """Give a screen with one reading's text swapped, or dropped when `new` is None."""
    return tuple((new, *place) if text == old else (text, *place) for text, *place in readings if not (text == old and new is None))


COUNTER, COST = "231/240十", "10"
SCREENS = {"filled": FILLED, "empty": EMPTY, "risk modifiers": RISK_MODIFIERS, "team formation": TEAM_FORMATION,
           "short": replaced(FILLED, COUNTER, "5/240+"), "just enough": replaced(FILLED, COUNTER, "10/240+"),
           "no counter": replaced(FILLED, COUNTER, None), "no cost": replaced(FILLED, COST, None),
           "empty and short": replaced(EMPTY, "49/240+", "5/240+"),
           # The counter's plus sign as OCR read it on two saved frames, and a cost misread as nothing to pay.
           "minus sign": replaced(FILLED, COUNTER, "66/240-"), "zero cost": replaced(FILLED, COST, "0")}
# The screens titled "Combatant Formation".
FORMATIONS = ("filled", "empty", "short", "just enough", "no counter", "no cost", "empty and short", "minus sign", "zero cost")
# Recharge Aether as OCR read it over a formation with Crystals picked; `RECHARGE_AETHER` is the same with Aether Cells.
RECHARGE_CRYSTALS = [
    ("5,259", 0.826, 0.048), ("6/240+", 0.954, 0.046), ("Recharge Aether", 0.502, 0.138), ("Select recharging method", 0.501, 0.220),
    ("In Possession", 0.255, 0.450), ("99", 0.359, 0.451), ("0", 0.454, 0.452), ("7", 0.549, 0.450), ("5259", 0.644, 0.449),
    ("The required Crystals consumed for recharging increases at set intervals.", 0.503, 0.561),
    ("Consume50 Crystals to recharge 60 Aether", 0.501, 0.529), ("Remaining", 0.407, 0.625), ("8/8", 0.615, 0.624),
    ("8", 0.711, 0.693), ("+", 0.752, 0.694), ("取消", 0.352, 0.804), ("确认", 0.666, 0.804), ("Until fullrecharge", 0.263, 0.905),
    ("23:23:59", 0.445, 0.903), ("I Until next recharge", 0.580, 0.905), ("00:05:59", 0.768, 0.903),
]
# Each with lines lost as a pass can lose them, and once over the formation it opened from.
RECHARGES = {
    "cells": RECHARGE_AETHER,
    "crystals": RECHARGE_CRYSTALS,
    "cells, no method line": without(RECHARGE_AETHER, RECHARGE_METHOD),
    "cells, no sentence": without(RECHARGE_AETHER, RECHARGE_SENTENCE),
    "cells, neither line": without(RECHARGE_AETHER, RECHARGE_METHOD, RECHARGE_SENTENCE),
    "crystals, neither line": without(RECHARGE_CRYSTALS, RECHARGE_METHOD, "Consume50 Crystals to recharge 60 Aether",
                                      "The required Crystals consumed for recharging increases at set intervals."),
    "cells, no cancel": without(RECHARGE_AETHER, "取消"),
    "cells, neither button": without(RECHARGE_AETHER, "取消", "确认"),
    "cells over the formation": [*RECHARGE_AETHER, (TITLE, 0.180, 0.048), ("Core", 0.183, 0.799)],
}
RECHARGE_CONFIRM = (0.666, 0.804)
MODES = ("SortieMode", "ChaosMode", "StoryMode")
# `handle_battle_member_config`'s two taps: Enter on the bar, and the empty slot.
FORMATION_ENTER = [0.719, 0.914, "tap"]
EMPTY_SLOT = [0.315, 0.475, "tap"]
# What `handle_enter` presses on the Risk Modifiers page, as it did before the line.
RISK_ENTER = [0.931, 0.913, "进入"]
RISK_SCROLL = [0.25, 0.6, "scroll -3"]
# The Sortie lobby as `sortie_loop` places it: the clears counter, and its centre Enter, then the round button's corner instead.
LOBBY_CLEARS = ("Cumulative Sortie Clears", 0.111, 0.244, 330, 32)
LOBBIES = {"lobby": (LOBBY_CLEARS, ("Enter", 0.499, 0.902, 100, 44)),
           "lobby, corner enter": (LOBBY_CLEARS, ("Enter", 0.931, 0.913, 111, 50)),
           "lobby, no counter": (("Enter", 0.499, 0.902, 100, 44),)}
LOBBY_ENTER = [0.499, 0.902, "进入"]
# Charge Reason as the guard tests place it, over whatever page Obtain was pressed on.
CHARGE_REASON = (("补充理性", 0.5, 0.17), ("确认", 0.664, 0.774), ("取消", 0.352, 0.774))
CHARGE_CONFIRM = (0.664, 0.774)
# The player's Claim Chaos Loot setting, which upstream's `handle_rational_supply` switches off on that dialog.
CLAIMING = "领取奖励"
# The Settlement page as a run's capture read it, and the Reason counter top right, as `TestRewardQuality` places them.
SETTLEMENT = (("结算", 0.590, 0.065, 259, 54), ("获得", 0.857, 0.386, 108, 36))
REASON_COUNTER_AT = (0.880, 0.051)
OBTAIN = [0.857, 0.386, "获得"]
# `(screen, counter or None, Claim Chaos Loot, the run already declined Charge Reason)`.
SETTLEMENTS = (("settlement, reason 0", "0/9", True, False), ("settlement, reason 3", "3/9", True, False),
               ("settlement, reason unread", None, True, False), ("settlement, reason 0, no claims", "0/9", False, False),
               ("settlement, declined", "3/9", True, True))
# A bare "Clear" in the band Story's Complete tap reads, which `ocr.po` now turns into that tap's 完成. No saved capture shows one there.
CLEAR_STAMP = ("Clear", 0.900, 0.930, 90, 40)


def catalog(language="en_US", without=()):
    """Load an OCR catalog as the app does.

    Args:
        language: The catalog's folder under `i18n`.
        without: Msgids to leave out, to read a screen as the catalog did before they were added.

    Returns:
        The gettext translation.
    """
    translation = gettext.translation("ocr", str(I18N), languages=[language])
    if without:
        # gettext hands out shallow copies of one cached translation, so the catalog is replaced rather than edited.
        translation._catalog = {key: value for key, value in translation._catalog.items() if key not in without}
        vars(translation).pop("_en_normalised_lookup", None)
    return translation


def read(readings, translation):
    """Rewrite a screen's readings the way the app's OCR pass does, through `fix_texts` and its normalising retry.

    Args:
        readings: The `(text, x, y, width, height)` boxes as OCR read them.
        translation: The catalog to read them through.

    Returns:
        The boxes as lists, each text as the handlers see it.
    """
    ocr_text.apply()
    boxes = [SimpleNamespace(name=text) for text, *_ in readings]
    OCR.fix_texts(SimpleNamespace(executor=SimpleNamespace(config={}, ocr_po_translation=translation, text_fix={})), boxes)
    return [[box.name, *place] for box, (_, *place) in zip(boxes, readings)]


def readings_now_and_before():
    """Read every screen with the catalog as it is and without the new title.

    Returns:
        `{(screen, "now" or "before"): boxes}`.
    """
    now, before = catalog(), catalog(without=(NEW_TITLE,))
    return {(screen, side): read(readings, translation) for screen, readings in SCREENS.items()
            for side, translation in (("now", now), ("before", before))}


def run_cases():
    """Build the cases of a chained run's own screens: the lobby, the Hardcore Mode switch on the formation, and Charge Reason.

    Returns:
        The cases, keyed `mode|screen|now` like the rest.
    """
    now = catalog()
    cases = {}
    for screen, readings in LOBBIES.items():
        cases[f"SortieMode|{screen}|now"] = {"kind": "list", "mode": "SortieMode", "texts": read(readings, now)}
    for wanted in (True, False):
        for knob in ("on", "off"):
            case = {"kind": "list", "mode": "SortieMode", "texts": read(FILLED, now), "config": {HARDCORE: wanted}}
            if knob == "on":
                case.update(zone=list(KNOB_END), colour=[255, 255, 255])
            cases[f"SortieMode|hardcore {wanted}, knob {knob}|now"] = case
    cases["SortieMode|short, hardcore on|now"] = {"kind": "list", "mode": "SortieMode", "texts": read(SCREENS["short"], now),
                                                  "config": {HARDCORE: True}}
    for mode in MODES:
        cases[f"{mode}|charge reason|now"] = {"kind": "list", "mode": mode, "texts": [list(text) for text in CHARGE_REASON], "config": {CLAIMING: True}}
    for screen, counter, claiming, status in SETTLEMENTS:
        texts = [list(text) for text in SETTLEMENT] + ([[counter, *REASON_COUNTER_AT]] if counter else [])
        for mode in ("SortieMode", "ChaosMode"):
            cases[f"{mode}|{screen}|now"] = {"kind": "list", "mode": mode, "texts": texts, "config": {CLAIMING: claiming},
                                             "status": {reason.OUT_OF_REASON: True} if status else {}}
    # Story's short-team wait, with one pass in it where OCR missed the formation's title.
    untitled = tuple(box for box in EMPTY if box[0] != "CombatantFormation")
    cases["StoryMode|short, title missed, short|now"] = {"kind": "list", "mode": "StoryMode", "frame_seconds": 1,
                                                        "screens": [[read(EMPTY, now), 1], [read(untitled, now), 1], [read(EMPTY, now), 2]]}
    for side, translation in (("now", now), ("before", catalog(without=("CLEAR", "FAIL")))):
        cases[f"StoryMode|clear stamp|{side}"] = {"kind": "list", "mode": "StoryMode", "texts": read((CLEAR_STAMP,), translation)}
    return cases


def replay_on_story_clock(spec):
    """Run `replay` with Story's clock on the replay's own, which each frame of a case moves on by its `frame_seconds`.

    Args:
        spec: The cases, as `whole_lists` builds them.

    Returns:
        What `replay` returns.
    """
    import sys

    sys.path[:0] = [spec["root"], spec["root"] + "/ok_tasks"]
    from src.en import shop_price, story

    # `replay` swaps `shop_price.time` for its clock once the patches are in, so it is looked up on every reading.
    story.time = type("Clock", (), {"monotonic": staticmethod(lambda: shop_price.time.monotonic())})
    return replay(spec)


def whole_lists(readings):
    """Run every screen, read both ways, through Sortie's, Chaos's and Story's whole lists in a fresh interpreter.

    Args:
        readings: What `readings_now_and_before` returns.

    Returns:
        What `replay` returns, its cases keyed `mode|screen|side`.
    """
    cases = {f"{mode}|{screen}|{side}": {"kind": "list", "mode": mode, "texts": texts}
             for (screen, side), texts in readings.items() for mode in MODES}
    cases.update({f"{mode}|recharge {name}|now": {"kind": "list", "mode": mode, "texts": [list(text) for text in texts]}
                  for name, texts in RECHARGES.items() for mode in MODES})
    cases.update(run_cases())
    code = (f"import json, sys\n{inspect.getsource(replay)}\n{inspect.getsource(replay_on_story_clock)}\n"
            "print('REPLAY ' + json.dumps(replay_on_story_clock(json.load(sys.stdin))))\n")
    done = subprocess.run([sys.executable, "-I", "-B", "-c", code], input=json.dumps({"root": str(REPO_ROOT), "cases": cases}),
                          capture_output=True, text=True, encoding="utf-8", timeout=600, cwd=str(REPO_ROOT),
                          env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    lines = [line for line in done.stdout.splitlines() if line.startswith("REPLAY ")]
    if done.returncode != 0 or not lines:
        raise AssertionError(f"replay failed ({done.returncode}): {done.stderr[-2000:]}")
    return json.loads(lines[-1][len("REPLAY "):])


class TestCatalog(unittest.TestCase):

    def test_both_catalogs_read_the_title_both_ways_ocr_spells_it(self):
        for language in ("en_US", "zh_CN"):
            for title in FILLED[0], EMPTY[0]:
                with self.subTest(language=language, title=title[0]):
                    self.assertEqual(TITLE, read([title], catalog(language))[0][0])

    def test_the_team_formation_title_still_reads_as_before(self):
        for language in ("en_US", "zh_CN"):
            with self.subTest(language=language):
                self.assertEqual(TITLE, read([TEAM_FORMATION[0]], catalog(language))[0][0])

    def test_without_the_line_the_title_stayed_english(self):
        self.assertEqual(NEW_TITLE, read([FILLED[0]], catalog(without=(NEW_TITLE,)))[0][0])

    def test_only_the_title_reads_differently(self):
        readings = readings_now_and_before()
        for screen in SCREENS:
            with self.subTest(screen=screen):
                now, before = readings[screen, "now"], readings[screen, "before"]
                changed = [box[0] for box, old in zip(now, before) if box != old]
                self.assertEqual([TITLE] if screen in FORMATIONS else [], changed)


class TestWholeLists(unittest.TestCase):
    """Each screen through Sortie's, Chaos's and Story's lists, shaped by every patch in the app's order."""

    @classmethod
    def setUpClass(cls):
        cls.shown = whole_lists(readings_now_and_before())

    def result(self, mode, screen, side="now"):
        return self.shown["results"][f"{mode}|{screen}|{side}"]

    def test_every_patch_installed_and_no_handler_failed(self):
        self.assertEqual([], self.shown["failed"])
        self.assertEqual([], self.shown["errors"])

    def test_sortie_presses_enter_once_on_a_filled_formation(self):
        shown = self.result("SortieMode", "filled")
        self.assertEqual([FORMATION_ENTER], shown["inputs"])
        self.assertEqual(["handle_battle_member_config"], shown["claims"])
        self.assertFalse(shown["disabled"])

    def test_sortie_taps_the_slot_once_on_an_empty_formation(self):
        shown = self.result("SortieMode", "empty")
        self.assertEqual([EMPTY_SLOT], shown["inputs"])
        self.assertEqual(["handle_battle_member_config"], shown["claims"])

    def test_sortie_presses_enter_with_just_enough_aether(self):
        self.assertEqual([FORMATION_ENTER], self.result("SortieMode", "just enough")["inputs"])

    def test_sortie_stops_with_nothing_pressed_when_aether_is_short(self):
        shown = self.result("SortieMode", "short")
        self.assertEqual([], shown["inputs"])
        self.assertEqual(["handle_sortie_cost"], shown["claims"])
        self.assertTrue(shown["disabled"])
        self.assertEqual(1, len(shown["notifications"]))
        self.assertIn("costs 10 Aether and you have 5", shown["notifications"][0])

    def test_a_pass_where_either_number_does_not_read_presses_nothing_and_does_not_stop(self):
        for screen in ("no counter", "no cost", "zero cost"):
            with self.subTest(screen=screen):
                shown = self.result("SortieMode", screen)
                self.assertEqual([], shown["inputs"])
                self.assertEqual(["handle_sortie_cost"], shown["claims"])
                self.assertFalse(shown["disabled"])
                self.assertEqual([], shown["notifications"])

    def test_sortie_presses_enter_on_a_counter_whose_plus_reads_as_a_minus(self):
        shown = self.result("SortieMode", "minus sign")
        self.assertEqual([FORMATION_ENTER], shown["inputs"])
        self.assertFalse(shown["disabled"])

    def test_an_empty_slot_with_aether_short_stops_with_nothing_pressed(self):
        # Ours leaves an empty slot alone, since its tap spends nothing, so upstream's own Aether stop takes the page.
        shown = self.result("SortieMode", "empty and short")
        self.assertEqual([], shown["inputs"])
        self.assertEqual(["handle_out_of_aether"], shown["claims"])
        self.assertTrue(shown["disabled"])

    def test_the_formation_handlers_run_ours_first_and_enter_last(self):
        names = self.shown["names"]["SortieMode"]
        formation = ["handle_sortie_cost", "handle_out_of_aether", "handle_slot_check", "handle_hardcore_mode", "handle_battle_member_config"]
        self.assertEqual(formation, [name for name in names if name in formation])
        self.assertEqual(1, names.count("handle_sortie_cost"))
        for name in ("handle_sortie_lobby", "handle_risk_modifiers"):
            with self.subTest(name=name):
                self.assertLess(names.index(name), names.index("handle_enter"))

    def test_no_hardcore_setting_taps_the_notice_close_on_the_formation(self):
        # The close sits inside the Reason counter's box at the top right, so on the formation itself it would press the counter.
        for wanted in (True, False):
            for knob in ("on", "off"):
                with self.subTest(wanted=wanted, knob=knob):
                    shown = self.result("SortieMode", f"hardcore {wanted}, knob {knob}")
                    self.assertFalse(any(x is not None and abs(x - HARDCORE_CLOSE[0]) < 0.02 and abs(y - HARDCORE_CLOSE[1]) < 0.02
                                         for x, y, _ in shown["inputs"]), shown["inputs"])
                    flips = wanted != (knob == "on")
                    self.assertEqual([[*HARDCORE_SWITCH, "tap"]] if flips else [FORMATION_ENTER], shown["inputs"])

    def test_short_aether_with_hardcore_set_on_touches_nothing_and_says_so(self):
        shown = self.result("SortieMode", "short, hardcore on")
        self.assertEqual([], shown["inputs"])
        self.assertEqual(["handle_sortie_cost"], shown["claims"])
        self.assertTrue(shown["disabled"])
        self.assertIn("costs 10 Aether and you have 5", shown["notifications"][0])

    def test_the_lobby_enter_is_pressed_once_with_the_clears_counter_beside_it(self):
        shown = self.result("SortieMode", "lobby")
        self.assertEqual([LOBBY_ENTER], shown["inputs"])
        self.assertEqual(["handle_sortie_lobby"], shown["claims"])

    def test_the_lobby_handler_presses_nothing_without_the_counter_or_off_the_centre(self):
        for screen in ("lobby, corner enter", "lobby, no counter"):
            with self.subTest(screen=screen):
                shown = self.result("SortieMode", screen)
                self.assertNotEqual(["handle_sortie_lobby"], shown["claims"])
                self.assertNotIn(LOBBY_ENTER, shown["inputs"])

    def test_story_taps_a_bare_clear_in_its_complete_band_where_it_pressed_nothing_before(self):
        now, before = self.result("StoryMode", "clear stamp"), self.result("StoryMode", "clear stamp", "before")
        self.assertEqual(([], [None]), (before["inputs"], before["claims"]))
        self.assertEqual([[CLEAR_STAMP[1], CLEAR_STAMP[2], "tap"]], now["inputs"])
        self.assertEqual(["handle_story_complete"], now["claims"])

    def test_sortie_stops_on_charge_reason_with_nothing_pressed_and_the_claim_setting_kept(self):
        # Declining it would leave the chain running on Aether for runs whose loot is given up.
        shown = self.result("SortieMode", "charge reason")
        self.assertEqual([], shown["inputs"])
        self.assertEqual(["handle_sortie_out_of_reason"], shown["claims"])
        self.assertTrue(shown["disabled"])
        self.assertIn("out of Reason", shown["notifications"][0])
        self.assertIs(True, shown["config"][CLAIMING])

    def test_sortie_stops_on_the_settlement_page_with_reason_at_0_or_already_declined(self):
        for screen in ("settlement, reason 0", "settlement, declined"):
            with self.subTest(screen=screen):
                shown = self.result("SortieMode", screen)
                self.assertEqual([], shown["inputs"])
                self.assertEqual(["handle_sortie_settlement_out_of_reason"], shown["claims"])
                self.assertTrue(shown["disabled"])
                self.assertIn("out of Reason", shown["notifications"][0])
                self.assertIs(True, shown["config"][CLAIMING])

    def test_sortie_obtains_with_reason_left_or_a_counter_that_does_not_read(self):
        # An unread counter is not 0: Obtain goes ahead, and the Charge Reason stop catches a claim that cannot be paid.
        for screen in ("settlement, reason 3", "settlement, reason unread"):
            with self.subTest(screen=screen):
                shown = self.result("SortieMode", screen)
                self.assertEqual([OBTAIN], shown["inputs"])
                self.assertEqual(["handle_sortie_reward_settlement"], shown["claims"])
                self.assertFalse(shown["disabled"])

    def test_sortie_chains_on_without_reason_when_claims_are_off(self):
        shown = self.result("SortieMode", "settlement, reason 0, no claims")
        self.assertNotIn(OBTAIN, shown["inputs"])
        self.assertNotEqual(["handle_sortie_settlement_out_of_reason"], shown["claims"])
        self.assertFalse(shown["disabled"])
        self.assertIs(False, shown["config"][CLAIMING])

    def test_chaos_never_stops_on_a_settlement_page_out_of_reason(self):
        self.assertNotIn("handle_sortie_settlement_out_of_reason", self.shown["names"]["ChaosMode"])
        for screen, *_ in SETTLEMENTS:
            with self.subTest(screen=screen):
                shown = self.result("ChaosMode", screen)
                self.assertFalse(shown["disabled"])
                self.assertEqual([], shown["notifications"])

    def test_chaos_and_story_still_decline_charge_reason_and_run_on(self):
        for mode in ("ChaosMode", "StoryMode"):
            with self.subTest(mode=mode):
                shown = self.result(mode, "charge reason")
                self.assertEqual([[*reason.DECLINE_POINT, "tap"]], shown["inputs"])
                self.assertEqual(["handle_charge_reason"], shown["claims"])
                self.assertFalse(shown["disabled"])
                self.assertIs(True, shown["config"][CLAIMING])

    def test_sorties_reason_stop_runs_just_ahead_of_the_decline(self):
        names = self.shown["names"]["SortieMode"]
        self.assertEqual(names.index("handle_charge_reason") - 1, names.index("handle_sortie_out_of_reason"))
        self.assertEqual(names.index("handle_sortie_reward_settlement") - 1, names.index("handle_sortie_settlement_out_of_reason"))
        for mode in ("ChaosMode", "StoryMode"):
            with self.subTest(mode=mode):
                self.assertNotIn("handle_sortie_out_of_reason", self.shown["names"][mode])

    def test_charge_reasons_confirm_is_never_pressed_in_any_mode(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                shown = self.result(mode, "charge reason")
                self.assertFalse(any(label == "确认" or (x is not None and abs(x - CHARGE_CONFIRM[0]) < 0.02 and abs(y - CHARGE_CONFIRM[1]) < 0.02)
                                     for x, y, label in shown["inputs"]), shown["inputs"])

    def test_before_the_line_sortie_pressed_nothing_on_either_formation(self):
        for screen in FORMATIONS:
            with self.subTest(screen=screen):
                shown = self.result("SortieMode", screen, "before")
                self.assertEqual([], shown["inputs"])
                self.assertEqual([None], shown["claims"])

    def test_sorties_risk_modifiers_page_scrolls_its_list_before_any_enter(self):
        # Every toggle reads off and nothing is picked, so the rows below the first screen are read before the Enter handler gets the page.
        for side in ("now", "before"):
            with self.subTest(side=side):
                shown = self.result("SortieMode", "risk modifiers", side)
                self.assertEqual([RISK_SCROLL], shown["inputs"])
                self.assertEqual(["handle_risk_modifiers"], shown["claims"])
                self.assertFalse(shown["disabled"])

    def test_the_risk_modifiers_page_gets_only_the_enter_it_got_before_in_chaos_and_story(self):
        for mode in ("ChaosMode", "StoryMode"):
            with self.subTest(mode=mode):
                now, before = self.result(mode, "risk modifiers"), self.result(mode, "risk modifiers", "before")
                self.assertEqual([RISK_ENTER], before["inputs"])
                self.assertEqual(["handle_enter"], before["claims"])
                self.assertEqual((before["inputs"], before["claims"]), (now["inputs"], now["claims"]))

    def test_chaos_presses_nothing_on_either_formation_as_before(self):
        for screen in FORMATIONS:
            with self.subTest(screen=screen):
                now, before = self.result("ChaosMode", screen), self.result("ChaosMode", screen, "before")
                self.assertEqual([], now["inputs"])
                self.assertEqual((before["inputs"], before["claims"], before["disabled"]), (now["inputs"], now["claims"], now["disabled"]))

    def test_story_holds_the_formation_where_it_pressed_enter_before(self):
        # Story has one slot of three to fill here, so its short-team stop takes the page ahead of `handle_enter`. It waits
        # with nothing pressed until the reading holds, which the formation tests in `TestDialogue` run to the stop.
        for screen in FORMATIONS:
            with self.subTest(screen=screen):
                now, before = self.result("StoryMode", screen), self.result("StoryMode", screen, "before")
                x = 0.724 if screen.startswith("empty") else 0.723
                self.assertEqual([[x, 0.914, "进入"]], before["inputs"])
                self.assertEqual([], now["inputs"])
                self.assertEqual(["handle_team_formation"], now["claims"])
                self.assertFalse(now["disabled"])
                self.assertEqual([], now["notifications"])

    def test_story_presses_nothing_when_one_pass_of_its_wait_misses_the_title(self):
        """Upstream's Enter takes any pass the short-team stop declines, and would press it on the short team."""
        now = self.result("StoryMode", "short, title missed, short")
        self.assertEqual([], now["inputs"])
        self.assertEqual(["handle_team_formation"] * 4, now["claims"])
        self.assertTrue(now["disabled"])
        self.assertEqual(1, len(now["notifications"]))
        self.assertIn("Team Formation has", now["notifications"][0])

    def test_the_team_formation_title_is_handled_as_before_in_every_mode(self):
        for mode in MODES:
            with self.subTest(mode=mode):
                now, before = self.result(mode, "team formation"), self.result(mode, "team formation", "before")
                self.assertEqual((before["inputs"], before["claims"], before["disabled"], before["notifications"]),
                                 (now["inputs"], now["claims"], now["disabled"], now["notifications"]))
        self.assertEqual([FORMATION_ENTER], self.result("SortieMode", "team formation")["inputs"])

    def test_recharge_aethers_confirm_is_never_pressed_in_any_mode(self):
        for name, texts in RECHARGES.items():
            cancel = next(([x, y] for text, x, y in texts if text == "取消"), None)
            confirm = any(text == "确认" for text, _, _ in texts)
            for mode in MODES:
                with self.subTest(recharge=name, mode=mode):
                    shown = self.result(mode, f"recharge {name}")
                    self.assertFalse(any(label == "确认" or (x is not None and abs(x - RECHARGE_CONFIRM[0]) < 0.02
                                                             and abs(y - RECHARGE_CONFIRM[1]) < 0.02)
                                         for x, y, label in shown["inputs"]), shown["inputs"])
                    # Cancelled once and stopped where both buttons read, otherwise nothing pressed.
                    if cancel is not None and confirm:
                        self.assertEqual([[*cancel, "取消"]], shown["inputs"])
                        self.assertTrue(shown["disabled"])
                    else:
                        self.assertEqual([], shown["inputs"])


class Clock:
    """Monotonic time the test moves by hand."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


class FormationTask:
    """Sortie on its formation, recording each press, notice and stop."""

    width, height = 1920, 1080

    def __init__(self):
        self.name = "Sortie"
        self.all_texts = []
        self.pressed, self.notifications = [], []
        self.disabled = 0

    def show(self, readings):
        self.all_texts = [FakeBox(text, x, y, width=w, height=h) for text, x, y, w, h in readings]
        return self

    def log_info(self, message, *args, **kwargs):
        pass

    def notification(self, message, *args, **kwargs):
        self.notifications.append(message)

    def disable(self):
        self.disabled += 1


def upstream_enter(task):
    """Stand in for `handle_battle_member_config` behind the stop, which presses Enter on any frame that reaches it."""
    task.pressed.append("Enter")
    return True


class TestUnreadNumbers(unittest.TestCase):
    """The stop on Sortie's formation pass by pass, upstream's Enter behind it, over a clock the test moves."""

    def setUp(self):
        self.clock = Clock()
        patcher = mock.patch.object(sortie_cost, "time", self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        upstream = SimpleNamespace(find_box_at_point=find_box_at_point, _get_game_text=lambda task, text: text)
        self.handlers = (sortie_cost.cost_handler(upstream), upstream_enter)
        self.task = FormationTask()
        self.screens = {name: read(SCREENS[name], catalog()) for name in ("filled", "short", "no counter", "no cost", "zero cost")}
        self.screens["off the formation"] = self.screens["filled"][1:]
        self.screens["empty slot"] = read(replaced(FILLED, "Core", None), catalog())

    def run_pass(self, screen, seconds=1):
        """Show a screen for one pass through the stop and the Enter behind it, then move the clock on."""
        task = self.task.show(self.screens[screen])
        for handler in self.handlers:
            if handler(task):
                break
        self.clock.now += seconds

    def numbers(self, counter=COUNTER, cost=COST):
        """Read the Aether and the cost off the filled formation with its counter and cost replaced."""
        readings = read(replaced(replaced(FILLED, COUNTER, counter), COST, cost), catalog())
        return sortie_cost.aether_and_cost(FormationTask().show(readings))

    def test_the_counter_reads_with_any_one_sign_after_it(self):
        for counter in ("66/240-", "66/240+", "66/240十", "66/240÷", "66/240"):
            with self.subTest(counter=counter):
                self.assertEqual((66, 10), self.numbers(counter))

    def test_a_counter_with_two_signs_or_a_letter_in_it_stays_unread(self):
        for counter in ("66/240--", "6O/240+", "66/24O+", "66240+"):
            with self.subTest(counter=counter):
                self.assertEqual((None, 10), self.numbers(counter))

    def test_a_cost_of_zero_is_unread(self):
        self.assertEqual((231, None), self.numbers(cost="0"))

    def test_one_unread_pass_presses_nothing_and_does_not_stop(self):
        for screen in ("no counter", "no cost", "zero cost"):
            with self.subTest(screen=screen):
                self.task = FormationTask()
                self.run_pass(screen)
                self.assertEqual(([], [], 0), (self.task.pressed, self.task.notifications, self.task.disabled))

    def test_numbers_unread_for_the_whole_wait_stop_sortie_with_nothing_pressed(self):
        for _ in range(sortie_cost.UNREAD_SECONDS):
            self.run_pass("no counter")
        self.assertEqual(0, self.task.disabled)
        self.run_pass("no counter")
        self.assertEqual([], self.task.pressed)
        self.assertEqual(1, self.task.disabled)
        self.assertEqual(1, len(self.task.notifications))
        self.assertIn("could not read", self.task.notifications[0])

    def test_numbers_that_read_within_the_wait_press_enter_once(self):
        for _ in range(sortie_cost.UNREAD_SECONDS - 1):
            self.run_pass("no cost")
        self.run_pass("filled")
        self.assertEqual((["Enter"], [], 0), (self.task.pressed, self.task.notifications, self.task.disabled))

    def test_the_wait_starts_again_after_a_read_a_page_left_or_a_gap(self):
        for between, seconds in (("filled", 1), ("off the formation", 1), ("empty slot", 1), ("no counter", sortie_cost.UNREAD_GAP_SECONDS)):
            with self.subTest(between=between, seconds=seconds):
                self.task = FormationTask()
                for _ in range(sortie_cost.UNREAD_SECONDS - 1):
                    self.run_pass("no counter")
                self.run_pass(between, seconds)
                for _ in range(sortie_cost.UNREAD_SECONDS - 1):
                    self.run_pass("no counter")
                self.assertEqual((0, []), (self.task.disabled, self.task.notifications))

    def test_the_wait_is_five_seconds(self):
        """The changelog tells players the stop comes after 5 seconds."""
        self.assertEqual(5, sortie_cost.UNREAD_SECONDS)

    def test_at_a_slow_pace_sortie_stops_on_the_first_pass_past_the_wait(self):
        for seconds in (6, 31):
            with self.subTest(seconds=seconds):
                self.task = FormationTask()
                self.run_pass("no counter", seconds)
                self.assertEqual(0, self.task.disabled)
                self.run_pass("no counter", seconds)
                self.assertEqual([], self.task.pressed)
                self.assertEqual(1, self.task.disabled)
                self.assertEqual(1, len(self.task.notifications))
                self.assertIn("could not read", self.task.notifications[0])

    def test_a_gap_over_a_minute_starts_the_wait_afresh(self):
        self.run_pass("no counter", sortie_cost.UNREAD_GAP_SECONDS + 1)
        for _ in range(sortie_cost.UNREAD_SECONDS):
            self.run_pass("no counter")
        self.assertEqual(0, self.task.disabled)
        self.run_pass("no counter")
        self.assertEqual(1, self.task.disabled)

    def test_the_pass_after_a_stop_waits_afresh(self):
        for _ in range(sortie_cost.UNREAD_SECONDS + 1):
            self.run_pass("no counter")
        self.assertEqual(1, self.task.disabled)
        self.run_pass("no counter")
        self.assertEqual(([], 1, 1), (self.task.pressed, self.task.disabled, len(self.task.notifications)))

    def test_short_aether_still_stops_on_the_first_pass(self):
        self.run_pass("short")
        self.assertEqual([], self.task.pressed)
        self.assertEqual(1, self.task.disabled)
        self.assertEqual(1, len(self.task.notifications))
        self.assertIn("costs 10 Aether and you have 5", self.task.notifications[0])


class TestStart(unittest.TestCase):
    """A Start drops the wait a stopped run left on the task."""

    def test_start_forgets_the_wait(self):
        class Mode:
            def enable(self):
                self.started = True

        with mock.patch("ok.task.task.BaseTask", Mode), mock.patch.object(sortie_cost, "_patched", False), \
                mock.patch.object(sortie_cost, "register", lambda install: None):
            sortie_cost.apply()
            task = Mode()
            setattr(task, sortie_cost.UNREAD, (1000.0, 1004.0))
            task.enable()
        self.assertNotIn(sortie_cost.UNREAD, vars(task))
        self.assertTrue(task.started)


class TestDaily(Daily):
    """Daily's own list on the formation, which it does not know, for as long as it waits before stopping."""

    def shown(self, readings):
        """Show a screen until Daily stops, and return what it pressed and announced."""
        texts = [(name, x, y) for name, x, y, *_ in readings]
        for _ in range(daily.UNKNOWN_SECONDS + 2):
            if self.task.disabled:
                break
            run_pass(self.task.show(texts))
            self.tick()
        return list(self.task.clicks), list(self.task.keys), list(self.task.notifications), self.task.disabled

    def test_daily_does_the_same_on_either_formation_with_or_without_the_line(self):
        readings = readings_now_and_before()
        for screen in FORMATIONS:
            with self.subTest(screen=screen):
                self.task = type(self.task)()
                before = self.shown(readings[screen, "before"])
                self.task = type(self.task)()
                now = self.shown(readings[screen, "now"])
                self.assertEqual(before, now)
                self.assertEqual(([], []), now[:2])
                self.assertEqual([UNKNOWN_STOP], now[2])

    def test_daily_never_presses_recharge_aethers_confirm(self):
        for name, texts in RECHARGES.items():
            with self.subTest(recharge=name):
                self.task = type(self.task)()
                clicks = self.shown(texts)[0]
                self.assertFalse(any(abs(x - RECHARGE_CONFIRM[0]) < 0.02 and abs(y - RECHARGE_CONFIRM[1]) < 0.02 for x, y in clicks), clicks)

    def test_the_formation_is_not_a_daily_formation(self):
        readings = readings_now_and_before()["filled", "now"]
        self.assertFalse(daily.formation_header(self.task.show([(name, x, y) for name, x, y, *_ in readings])))


if __name__ == "__main__":
    unittest.main()
