"""Check that Daily's Simulation step spends only natural Aether, on the planned stage, behind every read its presses need.

The screens are the boxes OCR read off the Global client's Lobby, Simulation hub, Combat Training list, formations at
Difficulty 1 to 4, Content locked, the higher Difficulty dialog, Battle Prep, fights with Auto on and off, results and
Recharge Aether, with the player's name, level and percent left out of the Lobby. Colours come from crops of the same
captures: `Enter` lit and grey, the Efficiency buttons' white faces, Recharge Aether's orange `确认` under the minus point,
and Auto lit and white. What the step must never do: press Recharge Aether's `确认`, the Aether `+`, `Retry` or `Next
Difficulty`; press `Enter` without its reads; press a second result `确认` while the formation may draw under it.
"""

import cv2
import json
import numpy as np
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import daily, farm_plan, invest  # noqa: E402
from tests.TestDailyMode import OWN, POINTS, Daily, Task, composed, run_pass  # noqa: E402

STRIKER = "Combatant Promotion Materials - Striker"
# 827, the Lobby, with the nickname, level and percent left out.
LOBBY = (
    ("N", 0.136, 0.032), ("145/240+", 0.699, 0.049), ("E", 0.834, 0.048), ("N", 0.972, 0.03), ("1-Chapter 2, Episode 2", 0.838, 0.194),
    ("故事", 0.884, 0.156), ("Act", 0.744, 0.195), ("0/1", 0.064, 0.262), ("Sortie", 0.884, 0.266), ("Simulation", 0.874, 0.353),
    ("Chaos", 0.891, 0.442), ("Awaiting policies 3", 0.854, 0.555), ("方舟城市", 0.883, 0.521), ("Combatants", 0.867, 0.616), ("EVENT", 0.822, 0.704),
    ("营救", 0.886, 0.705), ("27d 18h", 0.924, 0.832),
)
HUB = (("Simulation", 0.13, 0.047), ("N", 0.972, 0.03), ("Combat Training", 0.144, 0.69), ("Basin of Hyperspace", 0.382, 0.691),
       ("Spiral Tower of Screams", 0.62, 0.69), ("Full-Scale Offensive", 0.857, 0.689), ("Challenges", 0.144, 0.755), ("3/3", 0.144, 0.794),
       ("Use save data", 0.89, 0.937))
LIST_GROWTH = (("Combat Training", 0.158, 0.046), ("Content Introduction", 0.511, 0.054), ("99", 0.715, 0.048), ("145/240÷", 0.822, 0.047),
               ("N", 0.973, 0.031), ("Growth", 0.126, 0.167), ("Combatants", 0.138, 0.278), ("Unit", 0.684, 0.252), ("20", 0.939, 0.253),
               ("Partners", 0.124, 0.388), ("Combatant Level Up Materials", 0.779, 0.444), ("20", 0.948, 0.446), ("Potential", 0.124, 0.499),
               ("Memory Fragnents", 0.163, 0.612), ("Partner Level Up Materials", 0.765, 0.636), ("20", 0.954, 0.637), ("Challenges日", 0.146, 0.722))
LIST_COMBATANTS = (("Combat Training", 0.158, 0.047), ("Content Introduction", 0.51, 0.054), ("99", 0.714, 0.048), ("10", 0.755, 0.044),
                   ("145/240÷", 0.822, 0.047), ("N", 0.973, 0.03), ("Growth", 0.12, 0.165), ("Combatants", 0.148, 0.277),
                   (STRIKER, 0.783, 0.25), ("20", 0.954, 0.254), ("Partners", 0.123, 0.388), ("Combatant Promotion Materials - Vanguard", 0.785, 0.444),
                   ("20", 0.954, 0.446), ("Potential", 0.125, 0.5), ("Memory Fragnents", 0.163, 0.612),
                   ("Combatant Promotion Materials - Ranger", 0.784, 0.636), ("20", 0.954, 0.637), ("Challenges日", 0.146, 0.722),
                   ("Combatant Promotion Materials - Hunter", 0.784, 0.827), ("20", 0.955, 0.83))
# 833, Striker's formation at Difficulty 3, Combat Efficiency 1, cost 20, Aether 145.
FORM = (("主战员配置", 0.155, 0.045), ("99", 0.837, 0.048), ("145/240+", 0.945, 0.045), ("Combatants", 0.727, 0.101), (STRIKER, 0.831, 0.154),
        ("Difficulty", 0.831, 0.214), ("5", 0.782, 0.286), ("3", 0.832, 0.295), ("日", 0.898, 0.266), ("日", 0.946, 0.266), ("推荐", 0.74, 0.381),
        ("LV.20", 0.904, 0.381), ("Monsters That Appear", 0.762, 0.44), ("LV.20", 0.922, 0.44), ("Available Loot", 0.738, 0.613),
        ("Combat Efficiency: 1", 0.832, 0.789), ("6", 0.942, 0.831), ("+", 0.968, 0.831), ("Preset", 0.143, 0.919), ("进入", 0.723, 0.914),
        ("20", 0.947, 0.914))


def edited(screen, *changes):
    """Give a screen with some boxes' text replaced, as `(old, new)` pairs matched whole."""
    replaced = dict(changes)
    return tuple((replaced.get(text, text), x, y) for text, x, y in screen)


def without(screen, *texts):
    """Give a screen with the named boxes left out."""
    return tuple(box for box in screen if box[0] not in texts)


# 848 at Combat Efficiency 6, cost 120, Aether 125; 835 at Difficulty 4; 861 at Difficulty 1; 831 at Difficulty 2 with 3 open.
FORM_E6 = edited(FORM, ("Combat Efficiency: 1", "Combat Efficiency: 6"), ("20", "120"), ("145/240+", "125/240十"))
FORM_D4 = edited(without(FORM, "5"), ("LV.20", "LV.30"))
FORM_D1 = without(edited(FORM, ("LV.20", "LV.1"), ("3", "2")), "日", "5")
FORM_D2 = without(edited(FORM, ("LV.20", "LV.10")), "日") + (("日", 0.946, 0.266),)
FORM_OTHER = edited(FORM, (STRIKER, "Combatant Promotion Materials - Hunter"))
# The formation as it still shows while the fight loads, the cost already taken off the Aether.
TAKEN = edited(FORM, ("145/240+", "125/240+"))
LOCKED = (("日", 0.5, 0.33), ("Content locked", 0.502, 0.446), ("Clear the promotion mission [Veteran Captain]", 0.391, 0.558),
          ("点击屏幕关闭窗口", 0.501, 0.935))
# As its saved image reads (no OCR dump of it was kept): the Lobby's popup while a Chaos run is open.
LOCKED_CHAOS = (("Content locked", 0.502, 0.446), ("Chaos Manifestation [Blue Pot] in progress", 0.50, 0.558), ("点击屏幕关闭窗口", 0.501, 0.935))
HIGHER = (("C", 0.499, 0.306), ("Simulation", 0.501, 0.388),
          ("A higher dlifficulty is unlocked. Would you like to enter at the current difficulty?", 0.501, 0.505), ("□", 0.39, 0.626),
          ("Do not show again for today.", 0.521, 0.624), ("×", 0.213, 0.744), ("取消", 0.347, 0.745), ("进入", 0.664, 0.745))
PREP = (("Battle Prep Confirmation", 0.501, 0.169), ("Recommended Lv. 20", 0.501, 0.244), ("Lv.10", 0.293, 0.404), ("Tressa", 0.361, 0.407),
        ("Level UpD", 0.635, 0.405), ("Assign Partner D", 0.785, 0.404), ("Do not show again today", 0.521, 0.721), ("取消", 0.347, 0.83),
        ("进入", 0.666, 0.831))
PREP_TICKED = PREP + (("√", 0.404, 0.723),)
FIGHT = (("193/441", 0.212, 0.039), ("X", 0.831, 0.052), ("R", 0.832, 0.08), ("Ctrl", 0.893, 0.079), ("Q", 0.959, 0.08), ("06/10", 0.501, 0.97))
# A Simulation fight with no R/Ctrl/Q keycaps drawn (after an in-game download before restart), a working fight's last
# frame without keycaps, and a frame with only some of the keycaps.
UNHINTED_FIGHT = (
    ("497/497", 0.212, 0.039), ("44", 0.442, 0.043), ("90", 0.353, 0.090), ("588", 0.715, 0.100), ("4", 0.453, 0.165), ("588", 0.529, 0.145),
    ("Q", 0.477, 0.191), ("回", 0.499, 0.195), ("回", 0.625, 0.169), ("3", 0.828, 0.166), ("588", 0.905, 0.145), ("回", 0.873, 0.195),
    ("¤1", 0.027, 0.526), ("18", 0.067, 0.633), ("EP", 0.031, 0.703), ("2", 0.031, 0.724), ("5", 0.064, 0.714), ("+Vital Attack", 0.386, 0.761),
    ("Touch of Darkness", 0.511, 0.756), ("Dagger Throw", 0.279, 0.780), ("攻击力", 0.379, 0.782), ("基础技能", 0.500, 0.777),
    ("Water Barrier", 0.616, 0.763), ("5", 0.063, 0.803), ("基础攻击", 0.280, 0.799), ("基础技能", 0.611, 0.783), ("Water Barrier", 0.730, 0.780),
    ("基础技能", 0.724, 0.800), ("1四05/10", 0.500, 0.971), ("3", 0.500, 0.932),
)
FIGHT_END_UNHINTED = (
    ("497/497", 0.212, 0.037), ("44", 0.442, 0.042), ("Truly, that was divine retribution!", 0.736, 0.049), ("4", 0.433, 0.082),
    ("2回", 0.650, 0.125), ("562", 0.715, 0.098), ("06/10", 0.502, 0.969), ("E", 0.888, 0.953),
)
FIGHT_PARTIAL = (
    ("497 /497", 0.212, 0.038), ("44", 0.430, 0.043), ("+", 0.831, 0.051), ("Ctrl", 0.894, 0.079), ("Q", 0.959, 0.080),
    ("588", 0.714, 0.107), ("04/10", 0.501, 0.970), ("E", 0.888, 0.953),
)
RESULT = (("99", 0.837, 0.049), ("125/240+", 0.945, 0.048), ("+400", 0.866, 0.123), ("(900/4500)", 0.932, 0.122), ("Combatants", 0.679, 0.238),
          ("Combatant Promotion", 0.706, 0.274), ("Stage 3", 0.914, 0.275), ("Reward", 0.607, 0.627), ("1.800", 0.668, 0.746), ("F1", 0.592, 0.888),
          ("进入", 0.808, 0.887), ("Retry", 0.615, 0.919), ("20", 0.736, 0.918), ("确认", 0.917, 0.917))
RESULT_NEXT = edited(RESULT, ("F1", "F2")) + (("Next Difficulty", 0.484, 0.918),)
# A loss: the failure line in place of `Reward`, `Retry` and the confirm box where a win has them.
LOSS = without(RESULT, "Reward", "1.800") + (("Battle failed", 0.501, 0.420), ("No loot acquired", 0.501, 0.627))
RECHARGE = (("5,259", 0.826, 0.048), ("5/240+", 0.953, 0.046), ("Recharge Aether", 0.502, 0.138), ("Select recharging method", 0.501, 0.22),
            ("In Possession", 0.255, 0.45), ("99", 0.359, 0.451), ("Use 99 unit(s) to recharge 99 Aether.", 0.501, 0.579), ("《", 0.208, 0.69),
            ("99", 0.711, 0.692), ("×", 0.216, 0.804), ("取消", 0.351, 0.803), ("确认", 0.666, 0.804), ("Until full recharge", 0.263, 0.906),
            ("|Until next recharge", 0.58, 0.905))
RECHARGE_UNTITLED = without(RECHARGE, "Recharge Aether")
# Every line OCR read on the saved Recharge Aether captures (852 to 855 and an earlier one), the Crystal sentence included.
RECHARGE_LINES = ("Recharge Aether", "Select recharging method", "In Possession", "Use 99 unit(s) to recharge g9 Aether.",
                  "Consume50 Crystals to recharge 60 Aether", "Until full recharge", "Until next recharge")
# The one worded line of 855 that holds none of the dialog's own phrases.
CRYSTAL_INTERVAL = "The required Crystals consumed for recharging increases at set intervals."
# A card in the hand that a bare `recharg` would take for the dialog.
RECHARGING_CARD = ("Recharging", 0.44, 0.754)
# A formation whose header and Difficulty read and nothing else, as while a dialog fades over it.
HEADER_ONLY = (("主战员配置", 0.155, 0.045), ("Difficulty", 0.831, 0.214))
# The Partners tab, where the game writes the Vanguard row `Material`, not `Materials`.
VANGUARD_ROW = "Partner Promotion Material - Vanguard"
LIST_PARTNERS = edited(LIST_COMBATANTS, (STRIKER, "Partner Promotion Materials - Striker"), ("Combatant Promotion Materials - Vanguard", VANGUARD_ROW),
                       ("Combatant Promotion Materials - Ranger", "Partner Promotion Materials - Ranger"),
                       ("Combatant Promotion Materials - Hunter", "Partner Promotion Materials - Hunter"))
# Where the crops were cut, as `(left, top, right, bottom)` fractions of a 1080p capture.
ENTER_CROP = (0.775, 0.890, 0.865, 0.940)
MINUS_CROP = (0.680, 0.805, 0.712, 0.860)
PLUS_CROP = (0.955, 0.805, 0.982, 0.860)
AUTO_CROP = (0.815, 0.030, 0.847, 0.077)
LIT = composed(("sim_enter_lit", ENTER_CROP), ("sim_minus_white", MINUS_CROP), ("sim_plus_white", PLUS_CROP))
GREY = composed(("sim_enter_grey", ENTER_CROP), ("sim_minus_white", MINUS_CROP), ("sim_plus_white", PLUS_CROP))
UNDER_DIALOG = composed(("sim_enter_lit", ENTER_CROP), ("sim_minus_recharge_confirm", MINUS_CROP), ("sim_plus_white", PLUS_CROP))
AUTO_ON = composed(("sim_auto_on", AUTO_CROP))
AUTO_OFF = composed(("sim_auto_off", AUTO_CROP))
# Auto over the fight's moving backdrop: lit over blue and over sky, where a share of saturated pixels reads low; white
# over blue, where it reads high; white over dark; and a fight's banner drawn over the icon.
AUTO_ON_BLUE = composed(("sim_auto_on_blue", AUTO_CROP))
AUTO_ON_SKY = composed(("sim_auto_on_sky", AUTO_CROP))
AUTO_OFF_BLUE = composed(("sim_auto_off_blue", AUTO_CROP))
AUTO_OFF_DARK = composed(("sim_auto_off_dark", AUTO_CROP))
AUTO_BANNER = composed(("sim_auto_banner", AUTO_CROP))
# What no Simulation path may press, as button extents `(left, top, right, bottom)` measured on the 1080p captures: Recharge
# Aether's `确认`, `Retry` and `Next Difficulty`, each on a screen that shows it, and the Aether counter with its `+` on a
# formation or result and on the stage list. The list's counter lies where a fight shows Auto, so it is left out on fights.
RECHARGE_CONFIRM = (0.508, 0.767, 0.811, 0.845)
RETRY = (0.573, 0.881, 0.765, 0.953)
NEXT_DIFFICULTY = (0.360, 0.881, 0.570, 0.953)
FORMATION_AETHER = (0.860, 0.015, 1.0, 0.075)
LIST_AETHER = (0.740, 0.015, 0.870, 0.075)
# Smaller buttons, by their centre.
NEVER = {"Recharge Aether's row slider": (0.711, 0.692), "the higher Difficulty dialog's tick box": (0.390, 0.626),
         "the result's Enter key hint": (0.808, 0.887), "Battle Prep's Level Up": (0.635, 0.405), "Use save data": (0.890, 0.937)}


def inside(point, extent):
    left, top, right, bottom = extent
    return left <= point[0] <= right and top <= point[1] <= bottom


def forbidden(texts, frame=None):
    """Give the extents no press may land in on a screen, by name.

    The frame cut from the dialog's orange `确认` counts as that button whatever reads, except under Battle Prep, whose
    own `进入` is drawn in that place and colour.
    """
    names = {text for text, _, _ in texts}
    plain = {daily.folded(text) for text in names}
    # The Lobby keeps its own Aether counter further left and its Menu where a formation shows the Aether `+`.
    extents = {} if "Sortie" in names else {"the Aether counter on a formation": FORMATION_AETHER}
    if "Ctrl" not in names:
        extents["the Aether counter on the list"] = LIST_AETHER
    if any("recharg" in text or text == "inpossession" for text in plain) or any(
            text in ("确认", "Confirm") and inside((x, y), RECHARGE_CONFIRM) for text, x, y in texts) or (
            frame is UNDER_DIALOG and "Battle Prep Confirmation" not in names):
        extents["Recharge Aether's 确认"] = RECHARGE_CONFIRM
    result_marks = ((any(daily.RESULT_STAGE.fullmatch(daily.folded(text)) and inside((x, y), daily.RESULT_STAGE_REGION)
                         for text, x, y in texts)
                     and (any(daily.folded(text) == "reward" and inside((x, y), daily.RESULT_REWARD_REGION)
                              for text, x, y in texts)
                          or any(word in text for text in plain for word in daily.LOSS_WORDS)))
                    or all(any(word in text for text in plain) for word in daily.LOSS_WORDS))
    if "Retry" in names or result_marks:
        extents["Retry"] = RETRY
    if "Next Difficulty" in names or result_marks:
        extents["Next Difficulty"] = NEXT_DIFFICULTY
    return extents


class Sim(Daily):
    """Daily with the Simulation setting on and the chores before it done."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for target, name in ((farm_plan, "RECORD_FILE"), (invest, "GOALS_FILE")):
            patcher = mock.patch.object(target, name, str(Path(folder.name) / f"{name}.json"))
            patcher.start()
            self.addCleanup(patcher.stop)
        self.task.config = {daily.SIM_SETTING: True, daily.KEEP_SETTING: 0, daily.GOALS_SETTING: [], daily.FLOOR_SETTING: daily.UNITS_FLOOR}
        steps = self.state()["steps"]
        for step in ("mail", "activity", "achievement", "carnival", "dream_park"):
            steps[step] = daily.DONE
        self.wrong = []

    def sim(self):
        return daily.sim_state(self.task)

    def planned(self, difficulty=3, efficiency=1, aether=145):
        """Put the step on a formation with a plan, as after the list."""
        sim = self.sim()
        sim.update(start=aether, cap=240, opened=datetime.now(), units=[], keys=None, record={"results": {}, "farmed": {}})
        sim["plan"] = farm_plan.Plan(STRIKER, difficulty, efficiency, None, "test", False)

    def frames(self, texts, frame=None, count=4, seconds=1):
        """Show one screen for several passes, the clock moving between them, noting every input it must never get.

        A stop ends the passes, as it ends the run: the harness would otherwise start a fresh run on the next pass.
        """
        for _ in range(count):
            if not self.task.enabled:
                return
            self.task.show(texts, frame)
            clicks, swipes = len(self.task.clicks), len(self.task.swipes)
            run_pass(self.task)
            self.note_wrong(texts, frame, self.task.clicks[clicks:], self.task.swipes[swipes:])
            self.tick(seconds)

    def note_wrong(self, texts, frame, clicks, swipes):
        """Note a click inside a forbidden extent or near a forbidden point, and any drag but the list's on the list."""
        extents = forbidden(texts, frame)
        for click in clicks:
            self.wrong += [f"pressed {name} at {click}" for name, extent in extents.items() if inside(click, extent)]
            self.wrong += [f"pressed {name} at {click}" for name, (x, y) in NEVER.items() if abs(click[0] - x) < 0.01 and abs(click[1] - y) < 0.01]
        on_list = "Growth" in {text for text, _, _ in texts}
        self.wrong += [f"dragged {swipe}" for swipe in swipes if not on_list or swipe[:4] != daily.LIST_DRAG_FROM + daily.LIST_DRAG_TO]

    def assertNever(self):
        self.assertEqual([], self.wrong + [f"sent the key {key!r}" for key in self.task.keys])


class TestOrder(Sim):
    """The step sits between Dream Park and invest, then the late claims; the Recharge stop runs first, the entry catch-all last."""

    def test_step_and_handler_order(self):
        self.assertEqual(["mail", "activity", "achievement", "carnival", "dream_park", "sim", "invest", "policies", "late_claims", "exploration"],
                         [step.name for step in daily.STEPS])
        names = [handler.__name__ for handler in OWN]
        self.assertEqual(names.index("handle_daily_overtime") + 1, names.index("handle_daily_sim_recharge"))
        sims = [index for index, name in enumerate(names) if name.startswith("handle_daily_sim_") and name != "handle_daily_sim_recharge"]
        self.assertLess(max(sims), names.index("handle_daily_notice"))
        self.assertEqual(max(sims), names.index("handle_daily_sim_in_entry"))
        for later in ("handle_daily_banner", "handle_daily_faded_lobby", "handle_daily_lobby_menu", "handle_daily_unknown_screen"):
            self.assertLess(max(sims), names.index(later))

    def test_setting_off_leaves_no_trace_and_the_lobby_goes_on_as_before(self):
        self.task.config[daily.SIM_SETTING] = False
        self.task.show(LOBBY)
        run_pass(self.task)
        self.assertEqual([], self.task.clicks)
        self.assertIn("Daily finished", self.task.notifications[0])
        self.assertNotIn("Simulation", self.task.notifications[0])
        self.assertFalse(Path(farm_plan.RECORD_FILE).exists())

    def test_the_settings_start_off_and_at_no_keep_and_reach_the_ui_through_the_catalog(self):
        import polib

        task = daily.DailyMode.__new__(daily.DailyMode)
        task.default_config, task.config_type, task.config_description = {}, {}, {}
        with mock.patch.object(daily.TriggerTask, "__init__", lambda self, *args, **kwargs: None):
            daily.DailyMode.__init__(task)
        self.assertIs(False, task.default_config[daily.SIM_SETTING])
        self.assertEqual(0, task.default_config[daily.KEEP_SETTING])
        self.assertEqual({"min": 0}, task.config_type[daily.KEEP_SETTING])
        self.assertTrue(task.config_description[daily.SIM_SETTING] and task.config_description[daily.KEEP_SETTING])
        msgids = {entry.msgid for entry in polib.pofile(str(REPO_ROOT / "i18n" / "en_US" / "LC_MESSAGES" / "ok.po"))}
        self.assertLessEqual({daily.SIM_SETTING, daily.KEEP_SETTING}, msgids)

    def test_negative_control_setting_on_presses_simulation(self):
        self.task.show(LOBBY)
        run_pass(self.task)
        self.assertPressed(daily.SIM_ENTRY)

    def test_daily_mode_run_stops_at_the_first_handler_that_claims_the_frame(self):
        mode = daily.DailyMode.__new__(daily.DailyMode)
        mode.ocr = mock.Mock(return_value=[])
        first = mock.Mock(return_value=False)
        second = mock.Mock(return_value=True)
        third = mock.Mock(return_value=False)
        with mock.patch.object(daily, "PAGE_HANDLERS", [first, second, third]):
            mode.run()
        mode.ocr.assert_called_once_with()
        first.assert_called_once_with(mode)
        second.assert_called_once_with(mode)
        third.assert_not_called()


# Goal lines age on the real clock (`GOALS_AGE`), so the fixtures are read an hour ago instead of at a fixed date.
READ_AGO = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
# What the invest step writes for Mei Lin: short of Striker Promotion Materials, the stage Simulation farms for it.
MEI_LIN_SHORT = invest.goal_line("Mei Lin", invest.PROMOTION, 13, 15, 150_000, "Obtain by Merging", STRIKER, READ_AGO)
# A popup no handler knows, which skips the chore under way after `UNKNOWN_SECONDS`.
NEW_POPUP = (("Welcome back, Captain", 0.500, 0.300), ("A new season of events has begun", 0.500, 0.450))


class TestWaitsForInvest(Sim):
    """Without a fresh goal file that has read every goal unit, the step waits for the invest step and farms from what it wrote."""

    def setUp(self):
        super().setUp()
        self.task.config[daily.GOALS_SETTING] = ["Mei Lin"]

    def write_goals(self, units, lines=(MEI_LIN_SHORT,)):
        invest.write_goals([{"unit": unit, "read": read} for unit, read in units], list(lines))

    def lobby(self):
        self.task.clicks.clear()
        self.task.show(LOBBY)
        run_pass(self.task)

    def end_invest(self):
        """Finish the invest step as its last visit does: Mei Lin read whole, her shortfall kept, the goal file written."""
        inv = daily.invest_state(self.task)
        inv["lines"][("Mei Lin", invest.PROMOTION)] = MEI_LIN_SHORT
        inv["read"]["Mei Lin"] = invest.VISITED
        daily.end_invest(self.task)

    def farmed_stages(self):
        """Open the Simulation from its hub and give the stages its plan starts from."""
        self.frames(HUB, count=1)
        self.frames(LIST_COMBATANTS, count=3)
        return [key.stage for key in self.sim()["keys"] or []]

    def test_without_a_goal_file_invest_runs_first_and_the_simulation_farms_from_the_file_it_wrote(self):
        self.lobby()
        self.assertPressed(daily.INVEST_ENTRY)
        self.assertIn("Simulation waits for the invest step: no fresh goal file", self.task.logged)
        self.end_invest()
        self.lobby()
        self.assertPressed(daily.SIM_ENTRY)
        self.assertEqual([STRIKER], self.farmed_stages())
        self.assertEqual(STRIKER, self.sim()["plan"].stage)

    def test_a_fresh_file_that_read_every_goal_unit_keeps_the_simulation_first(self):
        self.write_goals([("Mei Lin", invest.VISITED)])
        self.lobby()
        self.assertPressed(daily.SIM_ENTRY)
        self.assertIs(False, self.sim()["after_invest"])
        self.assertFalse(any("waits for the invest step" in line for line in self.task.logged))
        self.assertEqual([STRIKER], self.farmed_stages())

    def test_a_unit_read_in_part_counts_as_read(self):
        self.write_goals([("Mei Lin", invest.PARTIAL)])
        self.lobby()
        self.assertPressed(daily.SIM_ENTRY)

    def test_a_fresh_file_missing_a_newly_listed_unit_waits_and_names_it(self):
        self.task.config[daily.GOALS_SETTING] = ["Mei Lin", "Selena"]
        self.write_goals([("Mei Lin", invest.VISITED)])
        self.lobby()
        self.assertPressed(daily.INVEST_ENTRY)
        self.assertIn("Simulation waits for the invest step: the goal file has not read Selena", self.task.logged)

    def test_a_unit_the_file_names_but_never_reached_waits(self):
        self.write_goals([("Mei Lin", invest.UNVISITED)], lines=())
        self.lobby()
        self.assertPressed(daily.INVEST_ENTRY)

    def test_a_goal_file_older_than_its_age_limit_waits(self):
        self.write_goals([("Mei Lin", invest.VISITED)])
        old = (datetime.now() - farm_plan.GOALS_AGE).timestamp() - 60
        os.utime(invest.GOALS_FILE, (old, old))
        self.lobby()
        self.assertPressed(daily.INVEST_ENTRY)

    def test_negative_control_a_line_read_past_the_age_limit_is_not_farmed(self):
        stale = (datetime.now() - farm_plan.GOALS_AGE - timedelta(minutes=1)).isoformat(timespec="seconds")
        self.write_goals([("Mei Lin", invest.VISITED)], lines=(dict(MEI_LIN_SHORT, read_at=stale),))
        self.lobby()
        self.assertEqual([], self.farmed_stages())

    def test_without_a_goal_list_the_simulation_runs_first_on_the_fallback_and_invest_leaves_no_trace(self):
        self.task.config[daily.GOALS_SETTING] = []
        self.lobby()
        self.assertPressed(daily.SIM_ENTRY)
        self.frames(HUB, count=1)
        self.frames(LIST_GROWTH, count=3)
        self.assertEqual("no fresh goal file", self.sim()["plan"].why)
        self.sim()["ended"] = "the Aether for today is spent"
        self.lobby()
        self.assertEqual([], self.task.clicks)
        self.assertIn("Daily finished", self.task.notifications[0])
        self.assertNotIn("Invest", self.task.notifications[0])
        self.assertFalse(Path(invest.GOALS_FILE).exists())

    def test_with_the_setting_off_invest_runs_as_before_and_nothing_waits(self):
        self.task.config[daily.SIM_SETTING] = False
        self.lobby()
        self.assertPressed(daily.INVEST_ENTRY)
        self.assertIs(False, self.sim()["after_invest"])
        self.assertFalse(any("Simulation" in line for line in self.task.logged))

    def test_the_decision_holds_for_the_run_though_the_file_turns_fresh(self):
        self.lobby()
        self.write_goals([("Mei Lin", invest.VISITED)])
        self.lobby()
        self.assertPressed(daily.INVEST_ENTRY)
        self.assertEqual("invest", daily.pending_step(self.task).name)

    def test_a_skipped_invest_step_still_lets_the_waiting_simulation_farm_from_what_the_skip_saved(self):
        self.lobby()
        self.assertPressed(daily.INVEST_ENTRY)
        inv = daily.invest_state(self.task)
        inv["lines"][("Mei Lin", invest.PROMOTION)] = MEI_LIN_SHORT
        inv["visit"] = dict(daily.new_visit("Mei Lin", 0), arrived=True)
        self.frames(NEW_POPUP, count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual(daily.SKIPPED, self.state()["steps"]["invest"])
        saved = json.loads(Path(invest.GOALS_FILE).read_text(encoding="utf-8"))
        self.assertEqual([{"unit": "Mei Lin", "read": invest.PARTIAL}], saved["units"])
        self.lobby()
        self.assertPressed(daily.SIM_ENTRY)
        self.assertEqual([STRIKER], self.farmed_stages())
        self.assertEqual(0, self.task.disabled)

    def test_once_home_after_the_skip_an_invest_screen_is_no_longer_left_by_the_invest_step(self):
        """The skipped step leaves its screens only on the way home; then the waiting Simulation is under way."""
        from tests.TestInvest import LIST
        self.lobby()
        self.state()["steps"]["invest"] = daily.SKIPPED
        self.assertTrue(daily.invest_skipped(self.task))
        self.lobby()
        self.assertFalse(daily.invest_skipped(self.task))
        self.task.clicks.clear()
        self.frames(LIST, count=1)
        self.assertEqual([], self.task.clicks)

    def test_the_waiting_step_gets_its_own_whole_clock_after_a_long_invest_step(self):
        """The overtime check ran on the Lobby before the decision and started the step's clock; waiting starts it afresh."""
        self.task.show(LOBBY)
        daily.handle_daily_overtime(self.task)
        self.assertIsNotNone(self.sim()["started"])
        self.lobby()
        self.assertIsNone(self.sim()["started"])
        self.tick(daily.INVEST_SECONDS - 1)
        self.end_invest()
        self.lobby()
        self.assertPressed(daily.SIM_ENTRY)
        self.tick(daily.SIM_SECONDS - 60)
        self.task.show(HUB)
        self.assertFalse(daily.handle_daily_overtime(self.task))

    def test_negative_control_a_file_check_forced_fresh_farms_first_on_no_file(self):
        """Proves the first test bites: with the coverage check answering that every unit was read, the Lobby opens the Simulation."""
        with mock.patch.object(farm_plan, "unread_units", lambda path, now, units: []):
            self.lobby()
        self.assertPressed(daily.SIM_ENTRY)


class TestInvestFinishLine(unittest.TestCase):
    """A shortfall that waits on a mission or a promotion reads as waiting on it, never as short, and needs no farming stage."""

    def summary(self, *lines):
        inv = daily.new_invest()
        inv["goals"] = ["Mei Lin", "Selena"]
        for line in lines:
            inv["lines"][(line["unit"], line["action"])] = line
        return daily.invest_summary(inv)

    def test_a_gated_promotion_reads_as_waiting_on_its_mission_whatever_its_counter(self):
        mission = "Clear the Promotion Mission [Veteran Captain]"
        summary = self.summary(invest.goal_line("Mei Lin", invest.PROMOTION, 33, 32, 150_000, mission, "", READ_AGO))
        self.assertIn(f"Mei Lin: nothing spent, promotion waits on {mission}", summary)
        self.assertNotIn("short", summary)
        self.assertNotIn("no farming stage", summary)

    def test_a_node_waiting_on_a_promotion_is_a_gate_too_and_a_stageless_shortfall_is_still_named(self):
        summary = self.summary(invest.goal_line("Mei Lin", invest.NODE_01, 0, 1, 0, "Promotion required", "", READ_AGO),
                               invest.goal_line("Selena", invest.LEVEL, 0, 6, 0, "Obtain by Merging", "", READ_AGO))
        self.assertIn(f"Mei Lin: nothing spent, {invest.NODE_01} waits on Promotion required", summary)
        self.assertIn(f"Selena: nothing spent, short: {invest.LEVEL} 0/6 (Obtain by Merging)", summary)
        self.assertTrue(summary.endswith(f"; no farming stage for Selena {invest.LEVEL} (Obtain by Merging)"), summary)


class TestRecharge(Sim):
    """Any line of Recharge Aether locks the frame; only its X is pressed, then Daily stops."""

    def test_the_dialog_gets_its_x_then_a_stop(self):
        self.planned()
        self.task.show(RECHARGE, UNDER_DIALOG)
        run_pass(self.task)
        self.assertPressed(daily.RECHARGE_CLOSE)
        self.assertStopped("closed it by its X and used nothing")
        self.assertTrue(self.task.notifications[0].endswith("The game is on a Simulation formation. Go back to the Lobby, then press Start again."))

    def test_a_dialog_without_its_title_still_locks_and_nothing_is_pressed(self):
        for screen in (RECHARGE_UNTITLED, (("Select recharging method", 0.501, 0.22),) + FORM, (("In Possession", 0.255, 0.45),) + FORM):
            with self.subTest(screen=screen[0][0]):
                self.task = Task()
                self.task.config = {daily.SIM_SETTING: True}
                for step in ("mail", "activity", "achievement", "carnival", "dream_park"):
                    self.state()["steps"][step] = daily.DONE
                self.planned()
                self.task.show(screen, UNDER_DIALOG)
                run_pass(self.task)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Recharge Aether")

    def test_negative_control_without_the_lock_the_minus_lands_in_its_confirm(self):
        """The minus point lies inside the dialog's 确认, and only the lock and the white face keep it out."""
        left, top, right, bottom = 0.508, 0.767, 0.811, 0.845
        x, y = daily.TARGETS[daily.EFF_MINUS]
        self.assertTrue(left <= x <= right and top <= y <= bottom)
        self.task.show(FORM_E6, UNDER_DIALOG)
        self.assertFalse(daily.button_white(self.task, daily.MINUS_FACE))

    def test_every_sim_press_refuses_while_any_recharge_line_reads(self):
        """The lock inside `press_sim` holds even where the dialog's own handler did not run first."""
        for line in ("Recharge Aether", "Until next recharge", "In Possession"):
            with self.subTest(line=line):
                self.task = Task()
                self.task.show(FORM + ((line, 0.5, 0.5),), LIT)
                daily.press_sim(self.task, daily.EFF_MINUS)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("while Recharge Aether shows")

    def test_a_card_named_recharging_in_a_fight_neither_stops_nor_presses(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FIGHT + (RECHARGING_CARD,), AUTO_ON, count=3)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)

    def test_negative_control_off_a_fight_the_card_word_still_locks(self):
        self.planned()
        self.frames(FORM + (RECHARGING_CARD,), LIT, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Recharge Aether")

    def test_after_enter_off_a_fight_the_crystal_interval_sentence_alone_locks(self):
        """855's sentence matches none of the dialog's phrases, so only the bare stem, kept off fights, catches it."""
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FORM + ((CRYSTAL_INTERVAL, 0.503, 0.561),), LIT, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Recharge Aether")

    def test_the_lock_inside_press_sim_says_to_finish_a_fight(self):
        self.task.show(FIGHT + (("Until next recharge", 0.58, 0.905),), AUTO_OFF)
        daily.press_sim(self.task, daily.AUTO)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Finish or leave the fight first")

    def test_each_line_of_the_real_dialog_still_locks_a_fight_frame_and_the_stop_says_to_finish_it(self):
        for line in RECHARGE_LINES:
            with self.subTest(line=line):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.task.clicks.clear()
                self.frames(FIGHT + ((line, 0.5, 0.5),), AUTO_OFF, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Finish or leave the fight first")


class TestEnter(Sim):
    """`Enter` only behind every read."""

    def run_formation(self, texts, frame=LIT, **plan):
        self.planned(**plan)
        self.frames(texts, frame)

    def test_every_read_holds_and_enter_is_pressed_once(self):
        self.run_formation(FORM)
        self.assertPressed(daily.SIM_ENTER)
        entries = self.sim()["today"]["entries"]
        self.assertEqual([(STRIKER, 3, 1)], [(entry["stage"], entry["difficulty"], entry["efficiency"]) for entry in entries])
        self.assertIn(f"{STRIKER}|3", farm_plan.load_record()["results"])

    def test_each_read_alone_refuses_enter(self):
        cases = {
            "grey face": (FORM, GREY, {}),
            "cost not 20 x E": (edited(FORM, ("20", "40")), LIT, {}),
            "Aether under cost and keep": (edited(FORM, ("145/240+", "19/240+")), LIT, {}),
            "Cells unread": (without(FORM, "99"), LIT, {}),
        }
        for name, (texts, frame, plan) in cases.items():
            with self.subTest(name):
                self.setUp()
                self.run_formation(texts, frame, **plan)
                self.assertNotIn(POINTS[daily.SIM_ENTER], [(round(x, 3), round(y, 3)) for x, y in self.task.clicks])
                self.assertEqual([], self.sim()["today"]["entries"])

    def test_the_keep_refuses_enter(self):
        """The step started on 240, so only the keep, not the spend bound, rules out 145 - 20."""
        self.task.config[daily.KEEP_SETTING] = 130
        self.run_formation(FORM, aether=240)
        self.assertEqual([], self.task.clicks)

    def test_another_stage_gets_the_back_arrow_only(self):
        """Its negative control is the first test here."""
        self.planned()
        self.frames(FORM_OTHER, LIT, count=3)
        self.assertPressed(daily.FORMATION_BACK)

    def test_twelve_entries_end_the_step_by_the_back_arrow(self):
        self.planned()
        self.sim()["today"]["entries"] = [{"key": None, "stage": STRIKER, "difficulty": 3, "efficiency": 0}] * 12
        self.frames(FORM, LIT)
        self.assertPressed(daily.FORMATION_BACK)
        self.assertEqual("12 entries made", self.sim()["ended"])

    def test_no_entry_once_the_time_for_a_whole_fight_is_gone(self):
        """540 s into the step, the step backs out and Daily goes on."""
        self.planned()
        self.sim()["started"] = self.clock.now - daily.ENTER_CUTOFF
        self.frames(FORM, LIT)
        self.assertPressed(daily.FORMATION_BACK)
        self.assertIn("time ran out", self.sim()["ended"])

    def test_a_counter_cap_other_than_the_one_read_first_stops(self):
        self.planned()
        self.sim()["cap"] = 200
        self.frames(FORM, LIT)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("not out of the 200")

    def test_the_spend_bound_is_the_start_aether_minus_keep(self):
        self.planned(aether=145)
        self.sim()["today"]["entries"] = [{"key": None, "stage": STRIKER, "difficulty": 3, "efficiency": 7}]
        self.frames(FORM, LIT)
        self.assertEqual([], self.task.clicks)

    def test_a_damaged_record_reads_as_empty_and_raises_nothing(self):
        Path(farm_plan.RECORD_FILE).write_text(f'{{"results": {{"{STRIKER}|3": "x"}}, "farmed": {{}}}}', encoding="utf-8")
        self.planned()
        self.sim()["record"] = None
        self.frames(FORM, LIT)
        self.assertPressed(daily.SIM_ENTER)
        self.assertEqual({"entered"}, set(farm_plan.load_record()["results"][f"{STRIKER}|3"]))


class TestTakenEntry(Sim):
    """The formation still showing while the fight loads, its Aether already down by the cost, is the entry taken."""

    def entered(self):
        """Press `Enter` and Battle Prep's `进入`, then show the formation as the live log read it right after: unchanged once."""
        self.planned()
        self.frames(FORM, LIT)
        self.frames(PREP_TICKED, count=1)
        self.frames(FORM, LIT, count=1)
        self.assertPressed(daily.SIM_ENTER, daily.PREP_ENTER)
        self.task.clicks.clear()

    def test_the_formation_with_the_cost_taken_waits_for_the_fight_and_the_record_gets_its_win(self):
        self.entered()
        self.frames(TAKEN, LIT, count=3)
        self.assertEqual(0, self.task.disabled)
        self.assertEqual([], self.task.clicks)
        self.frames(FIGHT, AUTO_ON, count=3)
        self.frames(RESULT, count=2)
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertEqual(0, self.task.disabled)
        result = farm_plan.load_record()["results"][f"{STRIKER}|3"]
        self.assertGreaterEqual(result["won"], result["entered"])
        self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
        self.assertNever()

    def test_a_point_regenerated_during_the_load_still_reads_as_taken(self):
        """The cost less one: a regeneration tick between the read at `Enter` and the load."""
        self.entered()
        self.frames(edited(FORM, ("145/240+", "126/240+")), LIT, count=3)
        self.assertEqual(0, self.task.disabled)
        self.assertEqual([], self.task.clicks)
        self.assertIsNotNone(self.sim()["entry"]["taken"])
        self.frames(TAKEN, LIT, count=daily.ENTER_RETRY + 2)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)

    def test_negative_control_any_other_change_still_stops_with_nothing_pressed(self):
        cases = {
            "Aether down by one more than the cost": edited(FORM, ("145/240+", "124/240+")),
            "Aether down by the cost less two": edited(FORM, ("145/240+", "127/240+")),
            "Aether down by twice the cost": edited(FORM, ("145/240+", "105/240+")),
            "Aether down by one": edited(FORM, ("145/240+", "144/240+")),
            "Aether up by two": edited(FORM, ("145/240+", "147/240+")),
            "Cells changed with one regenerated Aether point": edited(FORM, ("145/240+", "146/240+"), ("99", "98")),
            "Cells changed with the cost taken": edited(FORM, ("145/240+", "125/240+"), ("99", "98")),
            "another Efficiency with the cost taken": edited(FORM, ("145/240+", "125/240+"), ("Combat Efficiency: 1", "Combat Efficiency: 2")),
            "another stage with the cost taken": edited(FORM, ("145/240+", "125/240+"), (STRIKER, "Combatant Promotion Materials - Hunter")),
            "another Difficulty with the cost taken": edited(TAKEN, ("LV.20", "LV.10")),
            "another cost with the cost taken": edited(TAKEN, ("20", "40")),
        }
        for name, texts in cases.items():
            with self.subTest(name):
                self.setUp()
                self.entered()
                self.frames(texts, LIT, count=3)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("the formation changed after Enter was pressed")

    def test_after_the_cost_was_taken_enter_is_never_pressed_again(self):
        """The formation reading as at `Enter` again, for longer than the retry wait, stops instead of retrying."""
        self.entered()
        self.frames(TAKEN, LIT, count=1)
        self.frames(FORM, LIT, count=daily.ENTER_RETRY + 5)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("the formation changed after Enter was pressed. The game is on a Simulation formation. Finish or leave the fight")

    def test_battle_prep_or_the_higher_difficulty_dialog_after_the_cost_was_taken_gets_no_press(self):
        for name, texts, place in (("Battle Prep", PREP_TICKED, "Battle Prep Confirmation"), ("higher Difficulty", HIGHER, "the higher Difficulty dialog")):
            with self.subTest(name):
                self.setUp()
                self.entered()
                self.frames(TAKEN, LIT, count=1)
                self.frames(texts, count=3)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"after the entry's Aether was taken. The game is on {place}. Finish or leave the fight first")

    def test_a_formation_with_the_cost_taken_that_never_turns_into_the_fight_stops_after_30_seconds(self):
        self.entered()
        self.frames(TAKEN, LIT, count=daily.SIM_IDLE_SECONDS)
        self.assertEqual(0, self.task.disabled)
        self.frames(TAKEN, LIT, count=2)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("the Simulation took its Aether but the formation still showed 30s or more later")


class TestNoEnterAfterADialog(Sim):
    """Once a dialog's `Enter` was pressed or the fight showed, the formation's `Enter` is never pressed again for the entry."""

    FIGHT_WORDS = ". The game is on a Simulation formation. Finish or leave the fight first, go back to the Lobby"

    def form_enter(self):
        self.planned()
        self.frames(FORM, LIT)
        self.assertPressed(daily.SIM_ENTER)

    def waits_then_stops(self, *pressed, after):
        """Show the formation unchanged: nothing is pressed and Daily runs until 30 s after the last sign, then stops."""
        self.frames(FORM, LIT, count=daily.SIM_IDLE_SECONDS - 1)
        self.assertEqual(0, self.task.disabled)
        self.assertPressed(*pressed)
        self.frames(FORM, LIT, count=1)
        self.assertPressed(*pressed)
        self.assertStopped(f"Stopped: the formation showed unchanged {daily.SIM_IDLE_SECONDS}s or more after {after}{self.FIGHT_WORDS}")
        self.assertNever()

    def test_after_battle_preps_enter_an_unchanged_formation_is_never_retried_and_stops_after_30_seconds(self):
        self.form_enter()
        self.frames(PREP_TICKED, count=1)
        self.waits_then_stops(daily.SIM_ENTER, daily.PREP_ENTER, after="Battle Prep's Enter was pressed")

    def test_after_the_higher_difficulty_dialogs_enter_an_unchanged_formation_is_never_retried(self):
        self.form_enter()
        self.frames(HIGHER, count=1)
        self.waits_then_stops(daily.SIM_ENTER, daily.HIGHER_ENTER, after="the higher Difficulty dialog's Enter was pressed")

    def test_after_a_fight_frame_the_formation_as_at_enter_is_never_retried(self):
        self.form_enter()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.waits_then_stops(daily.SIM_ENTER, after="the fight showed")

    def test_the_wait_counts_from_the_dialogs_enter_not_from_the_formations(self):
        self.form_enter()
        self.frames((), count=8)
        self.assertEqual(0, self.task.disabled)
        self.frames(PREP_TICKED, count=1)
        self.waits_then_stops(daily.SIM_ENTER, daily.PREP_ENTER, after="Battle Prep's Enter was pressed")

    def test_the_wait_counts_from_the_latest_dialogs_enter(self):
        self.form_enter()
        self.frames(HIGHER, count=1)
        self.frames(FORM, LIT, count=8)
        self.frames(PREP_TICKED, count=1)
        self.waits_then_stops(daily.SIM_ENTER, daily.HIGHER_ENTER, daily.PREP_ENTER, after="Battle Prep's Enter was pressed")

    def test_the_cost_showing_during_the_wait_hands_over_to_the_taken_entry(self):
        self.form_enter()
        self.frames(PREP_TICKED, count=1)
        self.frames(FORM, LIT, count=20)
        self.frames(TAKEN, LIT, count=15)
        self.assertEqual(0, self.task.disabled)
        self.assertIsNotNone(self.sim()["entry"]["taken"])
        self.assertPressed(daily.SIM_ENTER, daily.PREP_ENTER)
        self.task.clicks.clear()
        self.frames(FIGHT, AUTO_ON, count=3)
        self.frames(RESULT, count=2)
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertEqual(0, self.task.disabled)
        self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
        self.assertNever()

    def test_a_retried_entry_that_then_got_battle_preps_enter_waits_and_stops_with_the_fight_words(self):
        self.planned()
        self.frames(FORM, LIT, count=daily.ENTER_RETRY + 4)
        self.assertPressed(daily.SIM_ENTER, daily.SIM_ENTER)
        self.frames(PREP_TICKED, count=1)
        self.waits_then_stops(daily.SIM_ENTER, daily.SIM_ENTER, daily.PREP_ENTER, after="Battle Prep's Enter was pressed")

    def test_the_tick_alone_is_no_dialog_enter_and_the_one_retry_still_goes(self):
        self.form_enter()
        with mock.patch.object(daily, "box_state", return_value=daily.UNTICKED):
            self.frames(PREP, count=1)
        self.frames(FORM, LIT, count=daily.ENTER_RETRY + 2)
        self.assertPressed(daily.SIM_ENTER, daily.PREP_TICK, daily.SIM_ENTER)
        self.assertEqual(0, self.task.disabled)

    def test_two_points_regenerated_before_the_cost_stop_at_once_with_the_fight_words(self):
        """With or without a dialog's `Enter`: two points over the signature still stop at once with the fight words."""
        for name, dialog in (("after Battle Prep's Enter", PREP_TICKED), ("with no dialog", None)):
            with self.subTest(name):
                self.setUp()
                self.form_enter()
                if dialog is not None:
                    self.frames(dialog, count=1)
                self.task.clicks.clear()
                self.frames(edited(FORM, ("145/240+", "147/240+")), LIT, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Stopped: the formation changed after Enter was pressed{self.FIGHT_WORDS}")

    def test_aether_down_by_one_with_no_dialog_stops_with_nothing_pressed(self):
        self.form_enter()
        self.task.clicks.clear()
        self.frames(edited(FORM, ("145/240+", "144/240+")), LIT, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: the formation changed after Enter was pressed{self.FIGHT_WORDS}")

    def test_one_regenerated_aether_point_after_enter_gets_the_same_presses_as_unchanged_form(self):
        regen = edited(FORM, ("145/240+", "146/240+"))
        clicks = {}
        for label, screen in (("unchanged", FORM), ("plus one Aether", regen)):
            self.setUp()
            self.form_enter()
            self.task.clicks.clear()
            self.frames(screen, LIT, count=daily.ENTER_RETRY + 5)
            self.assertEqual(0, self.task.disabled, label)
            clicks[label] = list(self.task.clicks)
        self.assertEqual(clicks["unchanged"], clicks["plus one Aether"])
        self.assertPressed(daily.SIM_ENTER)

    def test_one_regenerated_aether_point_then_cost_taken_enters_the_taken_path(self):
        self.form_enter()
        self.task.clicks.clear()
        self.frames(edited(FORM, ("145/240+", "146/240+")), LIT, count=3)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.frames(edited(FORM, ("145/240+", "126/240+")), LIT, count=3)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.assertIsNotNone(self.sim()["entry"]["taken"])

    def test_one_regenerated_aether_point_after_battle_preps_enter_waits_then_stops_unchanged(self):
        self.form_enter()
        self.frames(PREP_TICKED, count=1)
        regen = edited(FORM, ("145/240+", "146/240+"))
        self.frames(regen, LIT, count=daily.SIM_IDLE_SECONDS - 1)
        self.assertEqual(0, self.task.disabled)
        self.assertPressed(daily.SIM_ENTER, daily.PREP_ENTER)
        self.frames(regen, LIT, count=1)
        self.assertPressed(daily.SIM_ENTER, daily.PREP_ENTER)
        self.assertStopped(
            f"Stopped: the formation showed unchanged {daily.SIM_IDLE_SECONDS}s or more after Battle Prep's Enter was pressed{self.FIGHT_WORDS}"
        )
        self.assertNever()


class TestNoDialogEnterAfterAFight(Sim):
    """Once the entry's fight has shown, neither Battle Prep nor the higher Difficulty dialog gets a press.

    Their negative controls are in `TestDialogs`: the same dialogs before a fight frame get their presses.
    """

    def fought(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.assertPressed(daily.SIM_ENTER)
        self.task.clicks.clear()

    def waits_then_stops(self, texts, name, place):
        """Show the dialog: nothing is pressed and Daily runs until 30 s after the fight frame, then stops with the fight words."""
        self.frames(texts, count=daily.SIM_IDLE_SECONDS - 1)
        self.assertEqual(0, self.task.disabled)
        self.assertEqual([], self.task.clicks)
        self.frames(texts, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: {name} showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. The game is on {place}. "
                           "Finish or leave the fight first, go back to the Lobby")
        self.assertNever()

    def test_battle_prep_after_a_fight_frame_gets_neither_its_tick_nor_its_enter(self):
        for name, texts in (("ticked", PREP_TICKED), ("unticked", PREP)):
            with self.subTest(name):
                self.setUp()
                self.fought()
                with mock.patch.object(daily, "box_state", return_value=daily.UNTICKED):
                    self.waits_then_stops(texts, "Battle Prep", "Battle Prep Confirmation")

    def test_the_higher_difficulty_dialog_after_a_fight_frame_gets_no_enter(self):
        self.fought()
        self.waits_then_stops(HIGHER, "the higher Difficulty dialog", "the higher Difficulty dialog")

    def fight_on_the_dialogs_own_frame(self, texts, name, place):
        """Show the dialog with the fight's marks on the same frame, no fight frame before: the fight is recorded from that
        frame and nothing is pressed, then Daily waits 30 s from it and stops with the fight words."""
        self.planned()
        self.frames(FORM, LIT)
        self.assertPressed(daily.SIM_ENTER)
        self.assertIsNone(self.sim()["entry"]["fight"])
        self.task.clicks.clear()
        self.state()["taps"][daily.AUTO] = daily.TAP_LIMITS[daily.AUTO]
        shown = self.clock.now
        self.frames(texts + FIGHT, AUTO_ON, count=1)
        self.assertEqual(shown, self.sim()["entry"]["fight"])
        self.assertEqual(0, self.state()["taps"][daily.AUTO])
        self.waits_then_stops(texts + FIGHT, name, place)

    def test_battle_prep_with_the_fights_marks_on_its_own_frame_gets_neither_its_tick_nor_its_enter(self):
        for label, texts in (("ticked", PREP_TICKED), ("unticked", PREP)):
            with self.subTest(label):
                self.setUp()
                with mock.patch.object(daily, "box_state", return_value=daily.UNTICKED):
                    self.fight_on_the_dialogs_own_frame(texts, "Battle Prep", "Battle Prep Confirmation")

    def test_the_higher_difficulty_dialog_with_the_fights_marks_on_its_own_frame_gets_no_enter(self):
        self.fight_on_the_dialogs_own_frame(HIGHER, "the higher Difficulty dialog", "the higher Difficulty dialog")

    def test_battle_prep_whose_enter_came_before_the_fights_marks_on_its_own_frame_gets_no_second_enter(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(PREP_TICKED, count=1)
        self.assertPressed(daily.SIM_ENTER, daily.PREP_ENTER)
        self.task.clicks.clear()
        shown = self.clock.now
        self.frames(PREP_TICKED + FIGHT, AUTO_ON, count=1)
        self.assertEqual(shown, self.sim()["entry"]["fight"])
        self.frames(PREP_TICKED + FIGHT, AUTO_ON, count=5)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)

    def test_the_higher_difficulty_dialog_whose_enter_came_before_the_fights_marks_on_its_own_frame_records_the_fight(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(HIGHER, count=1)
        self.assertPressed(daily.SIM_ENTER, daily.HIGHER_ENTER)
        self.task.clicks.clear()
        shown = self.clock.now
        self.frames(HIGHER + FIGHT, AUTO_ON, count=1)
        self.assertEqual(shown, self.sim()["entry"]["fight"])
        self.assertEqual([], self.task.clicks)

    def test_the_higher_difficulty_dialog_after_its_own_enter_and_the_fight_waits_30_seconds_from_the_fight(self):
        """Not the 3 s it is given after its `Enter` when no fight has shown: the game may be taking the entry."""
        for label, fight, texts in (("a fight frame between", FIGHT, HIGHER), ("the fight's marks on its own frame", HIGHER + FIGHT, HIGHER + FIGHT)):
            with self.subTest(label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.frames(HIGHER, count=1)
                self.frames(fight, AUTO_ON, count=1)
                self.assertPressed(daily.SIM_ENTER, daily.HIGHER_ENTER)
                self.task.clicks.clear()
                self.waits_then_stops(texts, "the higher Difficulty dialog", "the higher Difficulty dialog")

    def test_battle_prep_at_another_level_with_the_fights_marks_on_its_own_frame_stops_with_the_fight_words(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(edited(PREP_TICKED, ("Recommended Lv. 20", "Recommended Lv. 30")) + FIGHT, AUTO_ON, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Stopped: Battle Prep recommends Lv. 30, not the planned Difficulty 3. The game is on Battle Prep Confirmation. "
                           "Finish or leave the fight first")

    def test_battle_prep_whose_enter_came_before_the_fight_frame_gets_no_second_enter(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(PREP_TICKED, count=1)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.assertPressed(daily.SIM_ENTER, daily.PREP_ENTER)
        self.task.clicks.clear()
        self.frames(PREP_TICKED, count=6)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)

    def first_shows_long_after_the_fight_frame(self, texts, name, place):
        """Show the fight for 40 passes, then the dialog: nothing is pressed and Daily stops at once with the fight words."""
        self.fought()
        self.frames(FIGHT, AUTO_ON, count=40)
        self.task.clicks.clear()
        self.frames(texts, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: {name} showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. The game is on {place}. "
                           "Finish or leave the fight first")

    def test_battle_prep_first_showing_long_after_the_fight_frame_gets_no_press(self):
        self.first_shows_long_after_the_fight_frame(PREP_TICKED, "Battle Prep", "Battle Prep Confirmation")

    def test_the_higher_difficulty_dialog_first_showing_long_after_the_fight_frame_gets_no_press(self):
        self.first_shows_long_after_the_fight_frame(HIGHER, "the higher Difficulty dialog", "the higher Difficulty dialog")

    def test_a_dialog_missing_cancel_with_the_fights_marks_presses_neither_auto_nor_enter(self):
        cases = (
            ("Battle Prep", without(PREP, "取消")),
            ("Battle Prep ticked", without(PREP_TICKED, "取消")),
            ("higher Difficulty", without(HIGHER, "取消")),
            ("Battle Prep title and enter only", (("Battle Prep Confirmation", 0.501, 0.169), ("进入", 0.666, 0.831))),
            ("higher Difficulty title and enter only", (("Simulation", 0.501, 0.388), ("进入", 0.664, 0.745))),
        )
        for label, dialog in cases:
            with self.subTest(label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.task.clicks.clear()
                self.frames(dialog + FIGHT, AUTO_OFF, count=10)
                self.assertEqual([], self.task.clicks)
                self.assertIsNotNone(self.sim()["entry"]["fight"])
                self.assertIsNone(self.sim()["entry"]["white"])
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_battle_prep_without_the_fights_marks_still_needs_its_cancel(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(without(PREP_TICKED, "取消"), count=6)
        self.assertEqual([], self.task.clicks)

    def test_a_fight_first_seen_under_the_unlock_banners_caption_stops_later_dialogs_from_pressing_enter(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        dialogs = (
            ("Battle Prep", PREP_TICKED, "Battle Prep", "Battle Prep Confirmation"),
            ("Battle Prep unticked", PREP, "Battle Prep", "Battle Prep Confirmation"),
            ("higher Difficulty", HIGHER, "the higher Difficulty dialog", "the higher Difficulty dialog"),
        )
        for auto_label, auto_frame in (("gold", AUTO_ON), ("white", AUTO_OFF)):
            for label, dialog, name, place in dialogs:
                with self.subTest(auto=auto_label, dialog=label):
                    self.setUp()
                    self.planned()
                    self.frames(FORM, LIT)
                    self.task.clicks.clear()
                    shown = self.clock.now
                    self.frames(FIGHT + caption, auto_frame, count=1)
                    self.assertEqual(shown, self.sim()["entry"]["fight"])
                    self.assertEqual([], self.task.clicks)
                    with mock.patch.object(daily, "box_state", return_value=daily.UNTICKED):
                        self.frames(dialog, count=5)
                        self.assertEqual([], self.task.clicks)
                        self.assertEqual(0, self.task.disabled)
                        self.frames(dialog, count=daily.SIM_IDLE_SECONDS - 6)
                        self.assertEqual(0, self.task.disabled)
                        self.frames(dialog, count=1)
                    self.assertEqual([], self.task.clicks)
                    self.assertStopped(f"Stopped: {name} showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                                       f"The game is on {place}. Finish or leave the fight first, go back to the Lobby")
                    self.assertNever()

    def test_negative_control_a_plain_fight_frame_first_keeps_the_same_after_fight_dialog_behaviour(self):
        dialogs = (
            ("Battle Prep", PREP_TICKED, "Battle Prep", "Battle Prep Confirmation"),
            ("higher Difficulty", HIGHER, "the higher Difficulty dialog", "the higher Difficulty dialog"),
        )
        for label, dialog, name, place in dialogs:
            with self.subTest(label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.task.clicks.clear()
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.frames(dialog, count=5)
                self.assertEqual([], self.task.clicks)
                self.assertEqual(0, self.task.disabled)
                self.frames(dialog, count=daily.SIM_IDLE_SECONDS - 6)
                self.assertEqual(0, self.task.disabled)
                self.frames(dialog, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Stopped: {name} showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                                   f"The game is on {place}. Finish or leave the fight first, go back to the Lobby")

    def test_an_unhinted_fight_for_30_seconds_stops_with_a_restart_reason_and_presses_nothing(self):
        locked = composed(("fight_hud_locked_1", (0.80, 0.0, 1.0, 0.12)))
        normal_patch = cv2.imread(str(Path(__file__).resolve().parent / "images" / "fight_hud_normal_1.png"))
        grey_patch = cv2.cvtColor(cv2.cvtColor(normal_patch, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        grey_normal = np.zeros((1080, 1920, 3), dtype=np.uint8)
        grey_normal[0:grey_patch.shape[0], 1536:1536 + grey_patch.shape[1]] = grey_patch
        locked_words = (
            "Stopped: a Simulation fight has had its controls locked by the game for 30s (Fast Forward crossed out, no key hints). "
            "The game does this while one of its tutorials is unfinished or after an in-game download. Close the game and start it again, "
            "and finish any tutorial the game shows by its own steps before the next fight. "
            "The game is on a fight. Finish or leave the fight first, go back to the Lobby, then press Start again."
        )
        keybinds_words = (
            "Stopped: a Simulation fight has shown no key hints (R, Ctrl, Q) for 30s while Fast Forward works. "
            "Turn on Show Keybinds in the game's Keybinds settings. "
            "The game is on a fight. Finish or leave the fight first, go back to the Lobby, then press Start again."
        )
        for label, frame, expected in (
            ("locked HUD", locked, locked_words),
            ("grey normal HUD", grey_normal, keybinds_words),
            ("text only (no image)", None, keybinds_words),
        ):
            with self.subTest(case=label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.assertPressed(daily.SIM_ENTER)
                self.task.clicks.clear()
                with mock.patch.object(daily, "save_unknown_frame", return_value=None) as save:
                    self.frames(UNHINTED_FIGHT, frame, count=daily.SIM_IDLE_SECONDS)
                    self.assertEqual([], self.task.clicks)
                    self.assertEqual(0, self.task.disabled)
                    self.frames(UNHINTED_FIGHT, frame, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertEqual([], self.task.keys)
                self.assertStopped(expected)
                save.assert_called_once()
                self.assertNever()

    def test_an_unhinted_fight_records_the_fight_so_later_dialogs_never_press_enter(self):
        dialogs = (
            ("higher Difficulty", HIGHER, "the higher Difficulty dialog", "the higher Difficulty dialog"),
            ("Battle Prep ticked", PREP_TICKED, "Battle Prep", "Battle Prep Confirmation"),
            ("Battle Prep unticked", PREP, "Battle Prep", "Battle Prep Confirmation"),
        )
        for label, dialog, name, place in dialogs:
            with self.subTest(dialog=label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.assertPressed(daily.SIM_ENTER)
                self.task.clicks.clear()
                shown = self.clock.now
                with mock.patch.object(daily, "box_state", return_value=daily.UNTICKED):
                    self.frames(UNHINTED_FIGHT, AUTO_OFF, count=5)
                    self.assertEqual([], self.task.clicks)
                    self.frames(dialog, count=daily.SIM_IDLE_SECONDS - 5)
                    self.assertEqual([], self.task.clicks)
                    self.assertEqual(0, self.task.disabled)
                    self.assertEqual(shown, self.sim()["entry"]["fight"])
                    self.frames(dialog, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Stopped: {name} showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                                   f"The game is on {place}. Finish or leave the fight first, go back to the Lobby")
                self.assertNever()

    def test_unhinted_fight_controls_keep_short_stretches_partial_keycaps_fight_end_and_missing_hand_counter_behaving_as_today(self):
        # Short stretches of UNHINTED_FIGHT and FIGHT_PARTIAL between FIGHT frames for 60s+ do not stop and keep Auto working.
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        for _ in range(5):
            self.frames(FIGHT, AUTO_ON, count=2)
            self.frames(UNHINTED_FIGHT, AUTO_OFF, count=4)
            self.frames(FIGHT, AUTO_ON, count=2)
            self.frames(FIGHT_PARTIAL, AUTO_OFF, count=4)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.assertNever()

        # White Auto hold resets across UNHINTED_FIGHT and FIGHT_PARTIAL, then still presses Auto once on steady white FIGHT.
        self.setUp()
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FIGHT, AUTO_OFF, count=2)
        self.frames(UNHINTED_FIGHT, AUTO_OFF, count=4)
        self.frames(FIGHT, AUTO_OFF, count=2)
        self.frames(FIGHT_PARTIAL, AUTO_OFF, count=4)
        self.assertEqual([], self.task.clicks)
        self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD + 1)
        self.assertPressed(daily.AUTO)
        self.assertEqual(0, self.task.disabled)
        self.assertNever()

        # A working fight ending with brief unhinted frames then the result handles the result as today.
        self.setUp()
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FIGHT, AUTO_ON, count=3)
        self.frames(FIGHT_END_UNHINTED, AUTO_ON, count=3)
        self.frames(RESULT, count=2)
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertEqual(0, self.task.disabled)
        self.assertNever()

        # Without the hand counter, 31s gets the existing unknown-screen stop, not the key-hints stop.
        self.setUp()
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        with mock.patch.object(daily, "save_unknown_frame", return_value=None) as save:
            self.frames(without(UNHINTED_FIGHT, "1四05/10"), AUTO_OFF, count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: Daily did not know the screen for {daily.UNKNOWN_SECONDS}s during a Simulation entry")
        self.assertNotIn("no key hints", self.task.notifications[0])
        save.assert_called_once()

    def test_an_unhinted_fight_outside_an_entry_or_after_a_result_stops_at_once_like_a_keycapped_fight(self):
        with mock.patch.object(daily, "save_unknown_frame", return_value=None) as save:
            self.frames(UNHINTED_FIGHT, AUTO_OFF, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Stopped: a fight showed outside an entry Daily made. The game is on a fight. "
                           "Finish or leave the fight first, go back to the Lobby, then press Start again.")
        save.assert_called_once()

        self.setUp()
        self.planned()
        self.frames(FORM, LIT)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.frames(RESULT, count=2)
        self.task.clicks.clear()
        with mock.patch.object(daily, "save_unknown_frame", return_value=None) as save:
            self.frames(UNHINTED_FIGHT, AUTO_OFF, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Stopped: a fight showed after the entry's result. The game is on a fight. "
                           "Finish or leave the fight first, go back to the Lobby, then press Start again.")
        save.assert_called_once()

    def test_an_unhinted_fight_under_battle_prep_prevents_a_second_enter_and_stops_at_30s(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(PREP_TICKED, count=1)
        self.assertPressed(daily.SIM_ENTER, daily.PREP_ENTER)
        self.task.clicks.clear()
        shown = self.clock.now
        with mock.patch.object(daily, "auto_on", side_effect=AssertionError("auto_on should not run on unhinted fight")):
            self.frames(UNHINTED_FIGHT + PREP_TICKED, AUTO_OFF, count=8)
            self.assertEqual([], self.task.clicks)
            self.assertEqual(0, self.task.disabled)
            self.assertEqual(shown, self.sim()["entry"]["fight"])
            self.frames(UNHINTED_FIGHT + PREP_TICKED, AUTO_OFF, count=daily.SIM_IDLE_SECONDS - 8)
            self.assertEqual([], self.task.clicks)
            self.assertEqual(0, self.task.disabled)
            self.frames(UNHINTED_FIGHT + PREP_TICKED, AUTO_OFF, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: Battle Prep showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                           "The game is on Battle Prep Confirmation. Finish or leave the fight first, go back to the Lobby")
        self.assertNever()

    def test_an_unhinted_fight_under_a_fading_banner_caption_stops_formation_enter_retries(self):
        self.planned()
        self.frames(FORM, LIT)
        self.assertPressed(daily.SIM_ENTER)
        self.task.clicks.clear()
        self.frames(UNHINTED_FIGHT + (("Tap the screen.", 0.50, 0.937),), AUTO_OFF, count=1)
        self.assertEqual([], self.task.clicks)
        self.frames(FORM, LIT, count=daily.SIM_IDLE_SECONDS + 1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: the formation showed unchanged {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                           "The game is on a Simulation formation. Finish or leave the fight first, go back to the Lobby")
        self.assertNever()

    def test_an_unhinted_fight_seen_while_simulation_is_switched_off_still_blocks_later_prep_enter(self):
        self.planned()
        self.frames(FORM, LIT)
        self.assertPressed(daily.SIM_ENTER)
        self.task.clicks.clear()
        self.task.config[daily.SIM_SETTING] = False
        self.frames(UNHINTED_FIGHT, AUTO_OFF, count=5)
        self.assertEqual([], self.task.clicks)
        self.task.config[daily.SIM_SETTING] = True
        self.frames(PREP_TICKED, count=daily.SIM_IDLE_SECONDS - 5)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.frames(PREP_TICKED, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: Battle Prep showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                           "The game is on Battle Prep Confirmation. Finish or leave the fight first, go back to the Lobby")
        self.assertNever()

    def test_partial_keycaps_for_31_seconds_gets_the_unknown_screen_stop_not_the_key_hints_stop(self):
        cases = (
            ("Ctrl and Q", FIGHT_PARTIAL),
            ("Ctrl only", without(FIGHT_PARTIAL, "Q")),
            ("Q only", without(FIGHT_PARTIAL, "Ctrl")),
        )
        for label, screen in cases:
            with self.subTest(keycaps=label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.task.clicks.clear()
                with mock.patch.object(daily, "save_unknown_frame", return_value=None) as save:
                    self.frames(screen, AUTO_OFF, count=1)
                    self.assertIsNone(self.sim()["entry"]["fight"])
                    self.frames(screen, AUTO_OFF, count=daily.UNKNOWN_SECONDS)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Stopped: Daily did not know the screen for {daily.UNKNOWN_SECONDS}s during a Simulation entry")
                self.assertNotIn("no key hints", self.task.notifications[0])
                save.assert_called_once()
                self.assertNever()


class TestConfirm(Sim):
    """One 确认 per result on its own box, a second only after 5 s on a result still read whole."""

    def entered(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()

    def test_one_press_then_one_retry_after_five_seconds(self):
        self.entered()
        self.frames(RESULT, count=3)
        self.assertPressed(daily.RESULT_CONFIRM)
        self.frames(RESULT, count=3)
        self.assertPressed(daily.RESULT_CONFIRM, daily.RESULT_CONFIRM)
        self.assertEqual(0, self.task.disabled)
        self.frames(RESULT, count=10)
        self.assertEqual(2, len(self.task.clicks))
        self.assertStopped("the Simulation result stayed after its Confirm was pressed 2 times")
        self.assertNever()

    def test_after_the_press_a_formation_gets_nothing_until_it_reads_twice(self):
        self.entered()
        self.frames(RESULT, count=1)
        self.task.clicks.clear()
        self.task.show(FORM_E6, LIT)
        run_pass(self.task)
        self.assertEqual([], self.task.clicks)
        self.assertIsNotNone(self.sim()["entry"])

    def test_retry_and_next_difficulty_are_never_pressed(self):
        self.entered()
        self.frames(RESULT_NEXT, count=12)
        self.assertNever()
        self.assertTrue(all(abs(x - 0.917) < 0.01 for x, _ in self.task.clicks))

    def test_a_result_of_another_stage_stops(self):
        self.entered()
        self.frames(edited(RESULT, ("Stage 3", "Stage 2")), count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("shows Stage 2")

    def test_a_result_with_the_setting_switched_off_mid_entry_records_once_presses_nothing_and_stops(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.config[daily.SIM_SETTING] = False
        with (mock.patch.object(daily, "record_outcome", wraps=daily.record_outcome) as recorded,
              mock.patch.object(daily, "save_unknown_frame") as save):
            self.frames(RESULT, count=1)
            recorded.assert_called_once()
            self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
            self.assertEqual(0, self.task.disabled)
            self.frames(RESULT, count=daily.UNKNOWN_SECONDS)
        recorded.assert_called_once()
        self.assertIn("won", farm_plan.load_record()["results"][f"{STRIKER}|3"])
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Daily did not know the screen for {daily.UNKNOWN_SECONDS}s during a Simulation entry")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_negative_control_a_result_with_the_setting_on_records_and_presses_confirm(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        with mock.patch.object(daily, "record_outcome", wraps=daily.record_outcome) as recorded:
            self.frames(RESULT, count=2)
        recorded.assert_called_once()
        self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
        self.assertIn("won", farm_plan.load_record()["results"][f"{STRIKER}|3"])
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertEqual(0, self.task.disabled)
        self.assertNever()

    def test_a_result_recorded_with_the_setting_off_still_runs_the_spend_check_if_switched_back_on(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.config[daily.SIM_SETTING] = False
        overspent = edited(RESULT, ("125/240+", "105/240+"))
        with mock.patch.object(daily, "record_outcome", wraps=daily.record_outcome) as recorded:
            self.frames(overspent, count=2)
            self.assertEqual([], self.task.clicks)
            self.assertEqual(0, self.task.disabled)
            self.task.config[daily.SIM_SETTING] = True
            self.frames(overspent, count=2)
        recorded.assert_called_once()
        self.assertLessEqual(len(self.task.clicks), 1)
        if self.task.clicks:
            self.assertPressed(daily.RESULT_CONFIRM)
        self.assertStopped("Aether or Aether Cells changed by more than the Simulation's cost")
        self.assertNever()

    def test_negative_control_a_result_recorded_with_the_setting_off_and_exact_cost_passes_when_switched_back_on(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.config[daily.SIM_SETTING] = False
        with mock.patch.object(daily, "record_outcome", wraps=daily.record_outcome) as recorded:
            self.frames(RESULT, count=2)
            self.assertEqual([], self.task.clicks)
            self.task.config[daily.SIM_SETTING] = True
            self.frames(RESULT, count=2)
        recorded.assert_called_once()
        self.assertEqual(0, self.task.disabled)
        self.assertIsNone(self.sim()["check"])
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertNever()

    def test_a_wrong_stage_win_with_the_setting_off_stops_at_once_without_recording(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.config[daily.SIM_SETTING] = False
        with mock.patch.object(daily, "record_outcome", wraps=daily.record_outcome) as recorded:
            self.frames(edited(RESULT, ("Stage 3", "Stage 2")), count=1)
        recorded.assert_not_called()
        self.assertEqual([], self.task.clicks)
        self.assertStopped("the Simulation result shows Stage 2, not the Difficulty 3 Daily chose")
        self.assertNever()

    def test_negative_control_a_loss_at_another_stage_with_the_setting_off_records_once_and_stops_after_thirty_seconds(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.config[daily.SIM_SETTING] = False
        other_loss = edited(LOSS, ("Stage 3", "Stage 2"))
        with (mock.patch.object(daily, "record_outcome", wraps=daily.record_outcome) as recorded,
              mock.patch.object(daily, "save_unknown_frame") as save):
            self.frames(other_loss, count=1)
            recorded.assert_called_once()
            self.assertIs(False, self.sim()["today"]["entries"][-1]["won"])
            self.assertEqual(0, self.task.disabled)
            self.frames(other_loss, count=daily.UNKNOWN_SECONDS)
        recorded.assert_called_once()
        self.assertIn("lost", farm_plan.load_record()["results"][f"{STRIKER}|3"])
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Daily did not know the screen for {daily.UNKNOWN_SECONDS}s during a Simulation entry")
        save.assert_called_once_with(self.task)
        self.assertNever()


class TestSpendCheck(Sim):
    """After a fight the counters must show the cost gone and nothing else."""

    def after(self, aether, cells="99"):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(edited(RESULT, ("125/240+", f"{aether}/240+"), ("99", cells)), count=2)

    def test_the_cost_gone_passes(self):
        self.after(125)
        self.assertIsNone(self.sim()["check"])
        self.assertEqual(0, self.task.disabled)

    def test_recording_a_result_clears_last_counters_before_the_spend_check(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.clicks.clear()
        self.sim()["last_counters"] = (125, 240, 99)
        before_steady = []
        orig_steady = daily.steady_counters

        def capture(task, read):
            before_steady.append(daily.sim_state(task)["last_counters"])
            return orig_steady(task, read)

        with mock.patch.object(daily, "steady_counters", side_effect=capture):
            self.frames(RESULT, count=1)
        self.assertEqual([None], before_steady)
        self.assertIsNotNone(self.sim()["check"])
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertEqual(0, self.task.disabled)
        self.assertNever()

    def test_more_aether_gone_or_a_cells_change_stops(self):
        for aether, cells in ((104, "99"), (125, "98")):
            with self.subTest(aether=aether, cells=cells):
                self.setUp()
                self.after(aether, cells)
                self.assertStopped("changed by more than the Simulation's cost")

    def test_one_misread_counter_waits_for_two_equal_reads(self):
        """A single pass reading 104 is not taken as a spend of 41."""
        self.planned()
        self.frames(FORM, LIT)
        self.frames(edited(RESULT, ("125/240+", "104/240+")), count=1)
        self.frames(RESULT, count=3)
        self.assertEqual(0, self.task.disabled)
        self.assertIsNone(self.sim()["check"])

    def test_aether_gained_ends_the_step_after_this_entry(self):
        self.after(150)
        self.assertIn("Aether rose by 25", self.sim()["no_more"])

    def test_counters_unread_for_30_seconds_stop(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(without(RESULT, "99"), count=32)
        self.assertStopped("did not read after a Simulation fight")

    def test_a_spend_check_armed_with_the_setting_off_starts_its_deadline_when_back_in_play(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.clicks.clear()
        self.task.config[daily.SIM_SETTING] = False
        self.frames(RESULT, count=1)
        check = self.sim()["check"]
        self.assertIsNotNone(check)
        self.assertEqual((145, 20, 99, None), (check["aether"], check["cost"], check["cells"], check["since"]))
        self.frames(RESULT, count=1)
        self.tick(daily.SIM_IDLE_SECONDS)
        self.task.config[daily.SIM_SETTING] = True
        unsteady = without(RESULT, "99")
        self.frames(unsteady, count=1)
        self.assertEqual(0, self.task.disabled)
        self.frames(unsteady, count=daily.SIM_IDLE_SECONDS - 1)
        self.assertEqual(0, self.task.disabled)
        self.frames(unsteady, count=1)
        self.assertStopped("the Aether and Aether Cells counts did not read after a Simulation fight")
        self.assertNever()

    def test_negative_control_setting_on_throughout_unsteady_counters_stop_after_thirty_seconds(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.clicks.clear()
        unsteady = without(RESULT, "99")
        self.frames(unsteady, count=daily.SIM_IDLE_SECONDS)
        self.assertEqual(0, self.task.disabled)
        self.frames(unsteady, count=1)
        self.assertStopped("the Aether and Aether Cells counts did not read after a Simulation fight")
        self.assertNever()

    def test_a_debug_hold_does_not_count_toward_the_spend_check_deadline(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.task.clicks.clear()
        unsteady = without(RESULT, "99")
        self.frames(unsteady, count=11)
        self.assertEqual(0, self.task.disabled)
        self.tick(40)
        setattr(self.task, daily.HELD, True)
        self.frames(unsteady, count=1)
        vars(self.task).pop(daily.HELD, None)
        self.assertEqual(0, self.task.disabled)
        self.frames(unsteady, count=daily.SIM_IDLE_SECONDS - 11)
        self.assertEqual(0, self.task.disabled)
        self.frames(unsteady, count=1)
        self.assertStopped("the Aether and Aether Cells counts did not read after a Simulation fight")
        self.assertNever()

    def test_a_formation_with_its_cells_unread_and_the_check_waiting_gets_no_back_arrow(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(RESULT, count=1)
        self.task.clicks.clear()
        self.frames(without(edited(FORM, ("145/240+", "125/240+")), "99"), LIT, count=34)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("did not read after a Simulation fight")

    def test_a_formation_read_in_part_after_enter_gets_no_back_arrow_and_stops(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(HEADER_ONLY, LIT, count=34)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("the formation did not read whole for 30s during a Simulation entry. The game is on a Simulation formation. "
                           "Finish or leave the fight first")

    def test_a_formation_read_in_part_after_the_results_confirm_stops_without_the_fight_words(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(FIGHT, AUTO_ON, count=3)
        self.frames(RESULT, count=2)
        self.assertPressed(daily.SIM_ENTER, daily.RESULT_CONFIRM)
        self.task.clicks.clear()
        self.frames(HEADER_ONLY, LIT, count=34)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("the formation did not read whole for 30s during a Simulation entry. The game is on a Simulation formation. "
                           "Go back to the Lobby")

    def test_negative_control_without_an_entry_a_formation_read_in_part_is_left_by_its_back_arrow(self):
        self.planned()
        self.frames(HEADER_ONLY, LIT, count=34)
        self.assertPressed(daily.FORMATION_BACK)


class TestLoss(Sim):
    """A loss is recorded as lost: at Difficulty 3 the stage goes to 2 today, at 2 the step ends after this entry."""

    def test_a_loss_at_difficulty_3_is_recorded_and_sends_the_stage_to_2(self):
        self.planned()
        self.frames(FORM, LIT)
        self.frames(LOSS, count=2)
        self.assertIn("lost", farm_plan.load_record()["results"][f"{STRIKER}|3"])
        self.assertIs(False, self.sim()["today"]["entries"][-1]["won"])
        self.assertIn(STRIKER, self.sim()["today"]["locked"])
        self.assertIsNone(self.sim()["no_more"])

    def test_a_loss_at_difficulty_2_ends_the_step_by_the_back_arrow(self):
        self.planned(difficulty=2)
        self.frames(FORM_D2, LIT)
        self.assertEqual(2, self.sim()["today"]["entries"][-1]["difficulty"])
        self.frames(LOSS, count=2)
        self.assertIn("lost at Difficulty 2", self.sim()["no_more"])
        self.task.clicks.clear()
        self.frames(FORM_D2, LIT, count=4)
        self.assertPressed(daily.FORMATION_BACK)
        self.assertIn("lost at Difficulty 2", self.sim()["ended"])
        self.assertNever()

    def test_a_result_with_the_win_marks_and_a_failure_line_counts_as_lost(self):
        both = RESULT + (("Battle failed", 0.501, 0.420),)
        self.assertIs(False, daily.sim_result(self.task.show(both))[0])
        self.planned()
        self.frames(FORM, LIT)
        self.frames(both, count=2)
        recorded = farm_plan.load_record()["results"][f"{STRIKER}|3"]
        self.assertIn("lost", recorded)
        self.assertNotIn("won", recorded)

    def test_negative_control_the_win_marks_alone_count_as_won(self):
        self.assertIs(True, daily.sim_result(self.task.show(RESULT))[0])


class TestEfficiencyAndDifficulty(Sim):
    """One press per settled read, only on the white face, never after Enter."""

    def test_minus_steps_down_one_press_per_settled_read(self):
        self.planned(efficiency=1, aether=125)
        self.frames(FORM_E6, LIT, count=3)
        self.assertPressed(daily.EFF_MINUS)

    def test_orange_under_the_minus_point_is_never_pressed(self):
        self.planned(efficiency=1, aether=125)
        self.frames(FORM_E6, UNDER_DIALOG, count=3)
        self.assertEqual([], self.task.clicks)

    def test_a_box_other_than_a_sign_under_the_minus_point_is_never_pressed(self):
        for word in ("确认", "Confirm", "Use 99 unit(s)"):
            with self.subTest(word=word):
                self.setUp()
                self.planned(efficiency=1, aether=125)
                self.frames(FORM_E6 + ((word,) + daily.TARGETS[daily.EFF_MINUS],), LIT, count=3)
                self.assertEqual([], self.task.clicks)
                self.assertEqual(1, self.task.disabled)
                self.assertNever()

    def test_negative_control_a_sign_under_the_minus_point_is_pressed(self):
        for sign in ("-", "−"):
            with self.subTest(sign=sign):
                self.setUp()
                self.planned(efficiency=1, aether=125)
                self.frames(FORM_E6 + ((sign,) + daily.TARGETS[daily.EFF_MINUS],), LIT, count=3)
                self.assertPressed(daily.EFF_MINUS)

    def test_a_dialog_button_anywhere_refuses_every_formation_press(self):
        """Each formation here gets its own press without the button (the tests above), and nothing with it."""
        presses = {"minus": (FORM_E6, {"efficiency": 1, "aether": 125}), "Difficulty right": (FORM_D1, {}), "back arrow": (FORM_OTHER, {}),
                   "Enter": (FORM, {})}
        for word, x, y in (("确认", 0.666, 0.804), ("取消", 0.351, 0.803), ("Confirm", 0.666, 0.804), ("Cancel", 0.351, 0.803)):
            for name, (texts, plan) in presses.items():
                with self.subTest(word=word, press=name):
                    self.setUp()
                    self.planned(**plan)
                    self.frames(texts + ((word, x, y),), LIT, count=3)
                    self.assertEqual([], self.task.clicks)
                    self.assertStopped("reads on the screen")

    def test_after_enter_only_the_one_enter_retry_goes(self):
        self.planned()
        self.frames(FORM, LIT, count=3)
        self.sim()["plan"] = farm_plan.Plan(STRIKER, 3, 6, None, "test", False)
        self.frames(FORM, LIT, count=12)
        self.assertPressed(daily.SIM_ENTER, daily.SIM_ENTER)

    def test_an_enter_retried_once_that_starts_nothing_stops(self):
        self.planned()
        self.frames(FORM, LIT, count=25)
        self.assertPressed(daily.SIM_ENTER, daily.SIM_ENTER)
        self.assertStopped("Enter did not start the Simulation fight")

    def test_an_aether_cap_that_flips_or_misreads_after_enter_gets_no_second_enter(self):
        wide = edited(FORM, ("145/240+", "145/2,400+"))
        for label, screens in (("flips, 240 first", (FORM, wide)), ("flips, 2,400 first", (wide, FORM)), ("reads 2,400", (wide, wide))):
            with self.subTest(label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT, count=3)
                self.assertPressed(daily.SIM_ENTER)
                for index in range(daily.ENTER_RETRY + 4):
                    self.frames(screens[index % 2], LIT, count=1)
                self.assertPressed(daily.SIM_ENTER)
                self.assertStopped("Stopped: the Aether counter reads 145/2400, not out of the 240 read at the step start")

    def test_a_grey_enter_after_enter_gets_no_second_enter_and_stops_once_the_wait_is_over(self):
        self.planned()
        self.frames(FORM, LIT, count=3)
        self.assertPressed(daily.SIM_ENTER)
        self.frames(FORM, GREY, count=daily.ENTER_RETRY + daily.SIM_IDLE_SECONDS - 4)
        self.assertPressed(daily.SIM_ENTER)
        self.assertEqual(0, self.task.disabled)
        self.frames(FORM, GREY, count=4)
        self.assertPressed(daily.SIM_ENTER)
        self.assertStopped("Enter did not start the Simulation fight")

    def test_combat_efficiency_that_never_moves_stops_after_ten_presses(self):
        self.planned(efficiency=1, aether=125)
        self.frames(FORM_E6, LIT, count=70)
        self.assertPressed(*[daily.EFF_MINUS] * 10)
        self.assertStopped("Combat Efficiency did not reach 1")

    def test_difficulty_1_gets_one_right_tap_per_settled_read(self):
        self.planned()
        self.frames(FORM_D1, LIT, count=3)
        self.assertPressed(daily.DIFF_RIGHT)

    def test_difficulty_4_steps_left(self):
        self.planned()
        self.frames(FORM_D4, LIT, count=3)
        self.assertPressed(daily.DIFF_LEFT)

    def test_a_padlock_right_of_difficulty_2_locks_3_for_today(self):
        self.planned()
        self.frames(FORM_D2 + (("日", 0.898, 0.266),), LIT, count=3)
        self.assertNotIn(daily.TARGETS[daily.DIFF_RIGHT], self.task.clicks)
        self.assertIn(STRIKER, self.sim()["today"]["locked"])

    def test_an_idle_formation_ends_the_step_by_its_back_arrow(self):
        self.planned()
        self.frames(FORM, GREY, count=33)
        self.assertPressed(daily.FORMATION_BACK)
        self.assertIn("could not set Difficulty 3", self.sim()["ended"])


class TestDialogs(Sim):
    """The higher Difficulty dialog, Content locked, Battle Prep, Auto."""

    def entered(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()

    def test_the_higher_difficulty_dialog_gets_its_enter_once(self):
        self.entered()
        self.frames(HIGHER, count=3)
        self.assertPressed(daily.HIGHER_ENTER)
        self.assertEqual(0, self.task.disabled)
        self.frames(HIGHER, count=3)
        self.assertPressed(daily.HIGHER_ENTER)
        self.assertStopped("stayed after its Enter was pressed. The game is on the higher Difficulty dialog. Finish or leave the fight first")
        self.assertNever()

    def test_a_dialog_with_only_some_of_the_fights_marks_still_gets_its_enter(self):
        for label, marks in (("the HP reading alone", FIGHT[:1]), ("the keycaps alone", FIGHT[2:5])):
            for dialog, target in ((PREP_TICKED, daily.PREP_ENTER), (HIGHER, daily.HIGHER_ENTER)):
                with self.subTest(label, target=target):
                    self.setUp()
                    self.planned()
                    self.frames(FORM, LIT)
                    self.frames(dialog + marks, count=1)
                    self.assertPressed(daily.SIM_ENTER, target)
                    self.assertIsNone(self.sim()["entry"]["fight"])

    def test_the_higher_difficulty_dialog_after_the_result_stops_without_a_press(self):
        """Its negative control is the test above: the same dialog before the result gets its Enter."""
        self.entered()
        self.frames(RESULT, count=1)
        self.task.clicks.clear()
        self.frames(HIGHER, count=2)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("after the entry's result. The game is on the higher Difficulty dialog. Go back to the Lobby")

    def test_dialogs_with_the_fights_marks_after_the_result_stop_with_the_fight_words_and_save_once(self):
        cases = (
            ("higher Difficulty", HIGHER),
            ("higher Difficulty without cancel", without(HIGHER, "取消")),
            ("Battle Prep", PREP),
            ("Battle Prep ticked", PREP_TICKED),
            ("Battle Prep without cancel", without(PREP, "取消")),
        )
        for label, dialog in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(RESULT, count=1)
                self.task.clicks.clear()
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(dialog + FIGHT, AUTO_ON, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: a fight showed after the entry's result. The game is on a fight. "
                                   "Finish or leave the fight first, go back to the Lobby")
                self.assertNotIn("outside an entry", self.task.notifications[0])
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_dialogs_without_the_fights_marks_after_the_result_keep_their_stops_and_save_nothing(self):
        cases = (
            ("higher Difficulty", HIGHER,
             "Stopped: the higher Difficulty dialog showed after the entry's result. The game is on the higher Difficulty dialog. Go back to the Lobby"),
            ("Battle Prep", PREP_TICKED,
             "Stopped: Battle Prep showed after the entry's result. The game is on Battle Prep Confirmation. Go back to the Lobby"),
        )
        for label, dialog, expected in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(RESULT, count=1)
                self.task.clicks.clear()
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(dialog, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(expected)
                save.assert_not_called()

    def test_a_fight_or_dialog_missing_enter_after_the_result_stops_and_saves_once(self):
        cases = (
            ("plain white fight", FIGHT, AUTO_OFF),
            ("Battle Prep missing enter with fight marks", without(PREP_TICKED, "进入") + FIGHT, AUTO_OFF),
            ("higher Difficulty missing enter with fight marks", without(HIGHER, "进入") + FIGHT, AUTO_OFF),
            ("plain gold fight", FIGHT, AUTO_ON),
        )
        for label, texts, frame in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.frames(RESULT, count=1)
                self.task.clicks.clear()
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(texts, frame, count=12)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: a fight showed after the entry's result. The game is on a fight. "
                                   "Finish or leave the fight first, go back to the Lobby")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_the_first_post_result_fight_frame_stops_and_saves_immediately(self):
        cases = (
            ("plain white fight", FIGHT, AUTO_OFF),
            ("Battle Prep missing enter with fight marks", without(PREP_TICKED, "进入") + FIGHT, AUTO_OFF),
            ("higher Difficulty missing enter with fight marks", without(HIGHER, "进入") + FIGHT, AUTO_OFF),
            ("plain gold fight", FIGHT, AUTO_ON),
        )
        for label, texts, frame in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.frames(RESULT, count=1)
                self.task.clicks.clear()
                saved_when_stopped = []
                notification = self.task.notification
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    def announcing(message, **kwargs):
                        saved_when_stopped.append(save.call_count)
                        notification(message, **kwargs)
                    self.task.notification = announcing
                    self.frames(texts, frame, count=1)
                self.assertEqual([1], saved_when_stopped)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: a fight showed after the entry's result. The game is on a fight. "
                                   "Finish or leave the fight first, go back to the Lobby")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_a_post_result_fight_under_the_unlock_banners_caption_stops_and_saves_on_frame_one(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        cases = (
            ("fight with white Auto", FIGHT + caption, AUTO_OFF),
            ("fight with gold Auto", FIGHT + caption, AUTO_ON),
            ("Battle Prep with fight marks", PREP_TICKED + FIGHT + caption, AUTO_OFF),
        )
        for label, texts, frame in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_ON, count=1)
                self.frames(RESULT, count=1)
                self.task.clicks.clear()
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(texts, frame, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: a fight showed after the entry's result. The game is on a fight. "
                                   "Finish or leave the fight first, go back to the Lobby")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_an_early_stop_in_held_time_claims_the_frame_so_later_handlers_do_not_run(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.frames(RESULT, count=1)
        self.task.clicks.clear()
        later = mock.Mock(return_value=False)
        self.task.show(FIGHT + caption, AUTO_OFF)
        with (mock.patch.object(daily, "save_unknown_frame") as save,
              mock.patch.object(daily.unlock_banner, "read", wraps=daily.unlock_banner.read) as banner_read,
              mock.patch.object(daily.unlock_banner, "fading_in", wraps=daily.unlock_banner.fading_in) as banner_fading):
            claimed = any(handler(self.task) for handler in (daily.handle_daily_held_time, later, *OWN[1:]))
        self.assertTrue(claimed)
        later.assert_not_called()
        banner_read.assert_not_called()
        banner_fading.assert_not_called()
        save.assert_called_once_with(self.task)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Stopped: a fight showed after the entry's result. The game is on a fight. "
                           "Finish or leave the fight first, go back to the Lobby")

    def test_negative_control_a_post_result_caption_without_fight_marks_keeps_the_banners_behaviour(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.frames(RESULT, count=1)
        self.task.clicks.clear()
        before = self.clock.now - 10
        self.state()["unknown_since"] = before
        with (mock.patch.object(daily, "save_unknown_frame") as save,
              mock.patch.object(daily.unlock_banner, "fading_in", wraps=daily.unlock_banner.fading_in) as fading):
            self.frames(caption, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.assertEqual(before, self.state()["unknown_since"])
        fading.assert_called_once_with(self.task)
        save.assert_not_called()

    def test_the_higher_difficulty_dialog_needs_its_cancel(self):
        self.entered()
        self.frames(without(HIGHER, "取消"), count=6)
        self.assertNotIn(POINTS[daily.HIGHER_ENTER], [(round(x, 3), round(y, 3)) for x, y in self.task.clicks])

    def test_negative_control_the_dialog_outside_an_entry_stops(self):
        self.planned()
        self.frames(HIGHER, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("outside an entry")

    def test_battle_prep_is_ticked_then_entered(self):
        self.entered()
        with mock.patch.object(daily, "box_state", return_value=daily.UNTICKED):
            self.frames(PREP, count=1, seconds=4)
            self.frames(PREP_TICKED, count=1)
        self.assertPressed(daily.PREP_TICK, daily.PREP_ENTER)
        self.assertNever()

    def test_battle_prep_at_another_level_stops(self):
        self.entered()
        self.frames(edited(PREP, ("Recommended Lv. 20", "Recommended Lv. 30")), count=1)
        self.assertStopped("recommends Lv. 30, not the planned Difficulty 3. The game is on Battle Prep Confirmation. Go back to the Lobby")

    def test_battle_prep_at_another_level_after_a_fight_frame_stops_with_the_fight_words(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.frames(edited(PREP, ("Recommended Lv. 20", "Recommended Lv. 30")), count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("recommends Lv. 30, not the planned Difficulty 3. The game is on Battle Prep Confirmation. Finish or leave the fight first")

    def test_the_tick_is_pressed_once_even_where_it_never_reads_ticked(self):
        self.entered()
        with mock.patch.object(daily, "box_state", return_value=daily.UNTICKED):
            self.frames(PREP, count=2, seconds=4)
        self.assertPressed(daily.PREP_TICK, daily.PREP_ENTER)

    def test_battle_prep_whose_enter_did_not_move_on_stops_with_the_fight_words(self):
        self.entered()
        self.frames(PREP_TICKED, count=4, seconds=4)
        self.assertPressed(daily.PREP_ENTER, daily.PREP_ENTER)
        self.assertStopped("Stopped: Battle Prep's Enter was pressed 2 times and the screen did not move on. The game is on Battle Prep Confirmation. "
                           "Finish or leave the fight first")

    def test_one_white_frame_between_lit_ones_gets_no_press(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=6)
        self.frames(FIGHT, AUTO_OFF, count=1)
        self.frames(FIGHT, AUTO_ON, count=2)
        self.assertEqual([], self.task.clicks)

    def test_auto_that_stays_white_after_two_presses_stops_with_the_frame_saved(self):
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_OFF, count=30)
        self.assertPressed(daily.AUTO, daily.AUTO)
        self.assertStopped("game Auto did not turn on")
        save.assert_called_once_with(self.task)

    def test_a_fight_that_starts_white_and_stays_white_gets_one_press(self):
        self.entered()
        self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD)
        self.assertEqual([], self.task.clicks)
        self.frames(FIGHT, AUTO_OFF, count=1)
        self.assertPressed(daily.AUTO)
        self.frames(FIGHT, AUTO_ON, count=10)
        self.assertPressed(daily.AUTO)

    def test_white_over_a_blue_backdrop_gets_its_press(self):
        """The backdrop alone lifts this frame's share of saturated pixels to a lit reading."""
        self.entered()
        self.frames(FIGHT, AUTO_OFF_BLUE, count=daily.AUTO_HOLD + 1)
        self.assertPressed(daily.AUTO)

    def test_the_live_sequence_of_lit_two_dim_reads_and_lit_presses_nothing(self):
        """Lit over a dark backdrop, then the same lit ring over blue on two fast frames, as the press of the live fight saw it."""
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=6)
        self.frames(FIGHT, AUTO_ON_BLUE, count=2, seconds=0.2)
        self.frames(FIGHT, AUTO_ON, count=2)
        self.frames(FIGHT, AUTO_ON_SKY, count=1)
        self.frames(FIGHT, AUTO_ON, count=2)
        self.assertEqual([], self.task.clicks)

    def test_two_white_reads_inside_the_hold_press_nothing(self):
        """Two white reads within one dip, with no lit read before them, as at the start of a fight under a banner."""
        self.entered()
        self.frames(FIGHT, AUTO_BANNER, count=daily.AUTO_DELAY + 1)
        self.frames(FIGHT, AUTO_OFF, count=2, seconds=0.2)
        self.frames(FIGHT, AUTO_BANNER, count=3)
        self.frames(FIGHT, AUTO_OFF, count=2, seconds=0.2)
        self.assertEqual([], self.task.clicks)

    def test_a_read_that_is_not_white_starts_the_hold_again(self):
        """White reads further apart than the hold, broken by a banner, press nothing until white has held unbroken that long."""
        self.entered()
        self.frames(FIGHT, AUTO_BANNER, count=daily.AUTO_DELAY + 1)
        self.frames(FIGHT, AUTO_OFF, count=1)
        self.frames(FIGHT, AUTO_BANNER, count=2)
        self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD)
        self.assertEqual([], self.task.clicks)
        self.frames(FIGHT, AUTO_OFF, count=1)
        self.assertPressed(daily.AUTO)

    def test_white_reads_after_a_lit_one_never_press(self):
        """Read white as long as the hold and longer, once the icon has read lit: the fight runs on to the overtime stop."""
        self.entered()
        with mock.patch.object(daily, "auto_on", side_effect=[True] + [False] * 40):
            self.frames(FIGHT, count=40)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)

    def test_auto_lit_on_a_dialog_with_the_fights_marks_stops_later_white_frames_from_pressing(self):
        for label, dialog in (("Battle Prep", PREP_TICKED), ("Battle Prep unticked", PREP), ("higher Difficulty", HIGHER)):
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(dialog + FIGHT, AUTO_ON, count=2)
                self.frames(FIGHT, AUTO_OFF, count=8)
                self.assertEqual([], self.task.clicks)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_gold_pixels_on_a_plain_dialog_without_the_fights_marks_do_not_latch_auto_lit(self):
        for label, dialog in (("Battle Prep", PREP_TICKED), ("Battle Prep unticked", PREP), ("higher Difficulty", HIGHER)):
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.frames(dialog, AUTO_ON, count=2)
                self.assertFalse(self.sim()["entry"]["lit"])
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD + 2)
                self.assertPressed(daily.AUTO)
                self.assertEqual([(0.831, 0.054)], self.task.clicks)
                self.assertFalse(self.sim()["entry"]["lit"])
                self.assertNever()

    def test_auto_lit_under_the_unlock_banners_caption_stops_later_white_frames_from_pressing(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        for label, screen in (("Battle Prep", PREP_TICKED + FIGHT), ("higher Difficulty", HIGHER + FIGHT), ("fight", FIGHT)):
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(screen + caption, AUTO_ON, count=2)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=8)
                self.assertEqual([], self.task.clicks)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_one_gold_auto_frame_under_the_unlock_banners_caption_latches_lit(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        for label, screen in (("Battle Prep", PREP_TICKED + FIGHT), ("higher Difficulty", HIGHER + FIGHT), ("fight", FIGHT)):
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(screen + caption, AUTO_ON, count=1)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=8)
                self.assertEqual([], self.task.clicks)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_dialog_after_fight_with_white_auto_keeps_lit_latched(self):
        for label, dialog in (("Battle Prep", PREP_TICKED), ("higher Difficulty", HIGHER)):
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_ON, count=1)
                self.frames(dialog + FIGHT, AUTO_OFF, count=2)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=8)
                self.assertEqual([], self.task.clicks)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_a_dialog_missing_enter_with_the_fights_marks_gets_no_auto_press(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        prep = without(PREP_TICKED, "进入") + FIGHT
        higher = without(HIGHER, "进入") + FIGHT
        cases = (
            ("Battle Prep after fight under caption", FIGHT + caption, prep),
            ("Battle Prep after plain fight", FIGHT, prep),
            ("higher Difficulty after plain fight", FIGHT, higher),
            ("higher Difficulty after fight under caption", FIGHT + caption, higher),
            ("Battle Prep from entry start", None, prep),
            ("higher Difficulty from entry start", None, higher),
        )
        for label, first, dialog_fight in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                if first is not None:
                    self.frames(first, AUTO_OFF, count=1)
                self.frames(dialog_fight, AUTO_OFF, count=daily.AUTO_HOLD + 2)
                self.assertEqual([], self.task.clicks)
                self.assertIsNone(self.sim()["entry"]["white"])
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_a_dialog_missing_enter_with_gold_auto_still_latches_lit(self):
        for label, dialog in (("Battle Prep", without(PREP_TICKED, "进入")), ("higher Difficulty", without(HIGHER, "进入"))):
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(dialog + FIGHT, AUTO_ON, count=1)
                self.assertTrue(self.sim()["entry"]["lit"])
                self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD + 2)
                self.assertEqual([], self.task.clicks)
                self.assertNever()

    def test_negative_control_plain_white_fight_for_auto_hold_still_presses_once(self):
        self.entered()
        self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD + 1)
        self.assertPressed(daily.AUTO)
        self.assertEqual([(0.831, 0.054)], self.task.clicks)

    def test_a_fight_with_a_bare_simulation_title_still_gets_one_auto_press(self):
        self.entered()
        screen = FIGHT + (("Simulation", 0.501, 0.388),)
        self.frames(screen, AUTO_OFF, count=daily.AUTO_HOLD)
        self.assertEqual([], self.task.clicks)
        self.frames(screen, AUTO_OFF, count=1)
        self.assertPressed(daily.AUTO)
        self.assertEqual([(0.831, 0.054)], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.assertFalse(daily.sim_dialog_title(self.task))
        self.assertNever()

    def test_a_fight_with_a_higher_difficulty_title_and_cancel_or_enter_gets_no_press(self):
        cases = (
            ("title and cancel", (("Simulation", 0.501, 0.388), ("取消", 0.347, 0.745))),
            ("title and enter", (("Simulation", 0.501, 0.388), ("进入", 0.664, 0.745))),
        )
        for label, marks in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT + marks, AUTO_OFF, count=daily.AUTO_HOLD + 2)
                self.assertEqual([], self.task.clicks)
                self.assertIsNone(self.sim()["entry"]["white"])
                self.assertEqual(0, self.task.disabled)
                self.assertTrue(daily.sim_dialog_title(self.task))
                self.assertNever()

    def test_a_fight_with_content_locked_title_and_no_caption_resets_white_and_gets_no_press(self):
        title = (("Content locked", 0.502, 0.446),)
        for label, first in (("from entry start", None), ("after white fight frames", FIGHT)):
            with self.subTest(label):
                self.setUp()
                self.entered()
                if first is not None:
                    self.frames(first, AUTO_OFF, count=2)
                self.frames(FIGHT + title, AUTO_OFF, count=daily.AUTO_HOLD + 2)
                self.assertEqual([], self.task.clicks)
                self.assertIsNone(self.sim()["entry"]["white"])
                self.assertEqual(0, self.task.disabled)
                self.assertTrue(daily.sim_dialog_title(self.task))
                self.assertNever()

    def test_a_title_only_dialog_after_a_fight_stops_at_thirty_seconds_with_no_auto_press(self):
        cases = (
            ("Battle Prep without enter", without(PREP_TICKED, "进入"), "Battle Prep", "Battle Prep Confirmation"),
            ("higher Difficulty title and cancel", (("Simulation", 0.501, 0.388), ("取消", 0.347, 0.745)),
             "the higher Difficulty dialog", "the higher Difficulty dialog"),
        )
        for label, dialog, name, place in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=1)
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(dialog + FIGHT, AUTO_OFF, count=daily.SIM_IDLE_SECONDS)
                    self.assertEqual(0, self.task.disabled)
                    self.assertEqual([], self.task.clicks)
                    save.assert_not_called()
                    self.frames(dialog + FIGHT, AUTO_OFF, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Stopped: {name} showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                                   f"The game is on {place}. Finish or leave the fight first, go back to the Lobby")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_a_plain_fight_frame_resets_the_title_only_dialog_timer(self):
        prep_fight = without(PREP_TICKED, "进入") + FIGHT
        self.entered()
        self.frames(FIGHT, AUTO_OFF, count=1)
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(prep_fight, AUTO_OFF, count=20)
            self.frames(FIGHT, AUTO_OFF, count=1)
            self.frames(prep_fight, AUTO_OFF, count=daily.SIM_IDLE_SECONDS)
            self.assertEqual(0, self.task.disabled)
            self.assertEqual([], self.task.clicks)
            save.assert_not_called()
            self.frames(prep_fight, AUTO_OFF, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Stopped: Battle Prep showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                           "The game is on Battle Prep Confirmation. Finish or leave the fight first, go back to the Lobby")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_a_plain_fight_frame_with_the_setting_off_still_resets_the_title_only_dialog_timer(self):
        prep_fight = without(PREP_TICKED, "进入") + FIGHT
        for label, setting_off in (("setting off on the plain frame", True), ("setting on throughout", False)):
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=1)
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(prep_fight, AUTO_OFF, count=20)
                    if setting_off:
                        self.task.config[daily.SIM_SETTING] = False
                    self.frames(FIGHT, AUTO_OFF, count=1)
                    self.task.config[daily.SIM_SETTING] = True
                    self.frames(prep_fight, AUTO_OFF, count=daily.SIM_IDLE_SECONDS)
                    self.assertEqual(0, self.task.disabled)
                    self.assertEqual([], self.task.clicks)
                    save.assert_not_called()
                    self.frames(prep_fight, AUTO_OFF, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Stopped: Battle Prep showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed. "
                                   "The game is on Battle Prep Confirmation. Finish or leave the fight first, go back to the Lobby")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_negative_control_a_plain_fight_for_thirty_five_seconds_does_not_stop(self):
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=35)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        save.assert_not_called()
        self.assertNever()

    def test_negative_control_white_under_the_unlock_banners_caption_still_lets_later_white_frames_press_auto(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        self.frames(PREP_TICKED + FIGHT + caption, AUTO_OFF, count=2)
        self.assertFalse(self.sim()["entry"]["lit"])
        self.assertEqual([], self.task.clicks)
        self.frames(FIGHT, AUTO_OFF, count=8)
        self.assertPressed(daily.AUTO)
        self.assertEqual([(0.831, 0.054)], self.task.clicks)
        self.assertNever()

    def test_negative_control_auto_lit_on_plain_fight_frames_stops_later_white_frames_from_pressing(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=2)
        self.frames(FIGHT, AUTO_OFF, count=8)
        self.assertEqual([], self.task.clicks)
        self.assertTrue(self.sim()["entry"]["lit"])
        self.assertEqual(0, self.task.disabled)

    def test_a_dialog_resets_the_white_auto_hold_so_the_fight_must_hold_white_unbroken_after_it(self):
        """A dialog interrupts the fight view like a banner does, so resetting white requires a full unbroken hold after it leaves."""
        cases = (("Battle Prep", PREP_TICKED, None), ("Battle Prep with fight marks", PREP_TICKED + FIGHT, AUTO_OFF),
                 ("higher Difficulty", HIGHER, None), ("higher Difficulty with fight marks", HIGHER + FIGHT, AUTO_OFF))
        for label, dialog, dialog_frame in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=4)
                self.frames(dialog, dialog_frame, count=5)
                self.assertIsNone(self.sim()["entry"]["white"])
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD - 1)
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.assertPressed(daily.AUTO)
                self.assertNever()

    def test_an_in_entry_frame_outside_the_fight_handler_resets_the_white_auto_hold(self):
        cases = (
            ("Battle Prep title and enter only", (("Battle Prep Confirmation", 0.501, 0.169), ("进入", 0.666, 0.831)), None),
            ("Battle Prep missing cancel with one fight mark missed", without(PREP_TICKED, "取消") + without(FIGHT, "Q"), AUTO_OFF),
            ("fading unlock banner caption", (("Tap the screen.", 0.50, 0.937),), None),
            ("partial formation header", HEADER_ONLY, LIT),
        )
        for label, texts, frame in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.frames(texts, frame, count=4)
                self.assertIsNone(self.sim()["entry"]["white"])
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD - 1)
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.assertPressed(daily.AUTO)
                self.assertNever()

    def test_one_partly_read_in_entry_frame_resets_the_white_auto_hold(self):
        cases = (
            ("Battle Prep title and enter only", (("Battle Prep Confirmation", 0.501, 0.169), ("进入", 0.666, 0.831)), None),
            ("Battle Prep missing cancel with one fight mark missed", without(PREP_TICKED, "取消") + without(FIGHT, "Q"), AUTO_OFF),
        )
        for label, texts, frame in cases:
            with self.subTest(label):
                self.setUp()
                self.entered()
                self.frames(FIGHT, AUTO_OFF, count=4)
                self.frames(texts, frame, count=1)
                self.assertIsNone(self.sim()["entry"]["white"])
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD - 1)
                self.assertEqual([], self.task.clicks)
                self.frames(FIGHT, AUTO_OFF, count=1)
                self.assertPressed(daily.AUTO)
                self.assertNever()

    def test_the_icon_reads_gold_as_lit_white_as_off_and_a_banner_as_unknown(self):
        for name, frame, lit in (("lit", AUTO_ON, True), ("lit over blue", AUTO_ON_BLUE, True), ("lit over sky", AUTO_ON_SKY, True),
                                 ("white", AUTO_OFF, False), ("white over blue", AUTO_OFF_BLUE, False), ("white over dark", AUTO_OFF_DARK, False),
                                 ("banner", AUTO_BANNER, None), ("black", composed(), None), ("no frame", None, None)):
            with self.subTest(frame=name):
                self.assertIs(lit, daily.auto_on(self.task.show(FIGHT, frame)))

    def test_a_fight_over_five_minutes_stops_with_the_frame_saved(self):
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=2, seconds=daily.FIGHT_SECONDS)
        self.assertStopped("Finish or leave the fight first")
        save.assert_called_once_with(self.task)

    def test_a_fight_under_the_unlock_banners_caption_over_five_minutes_stops_and_saves_once(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 10)
            self.frames(FIGHT + caption, AUTO_ON, count=1, seconds=9)
            self.frames(FIGHT + caption, AUTO_ON, count=1, seconds=1)
            self.assertEqual(0, self.task.disabled)
            save.assert_not_called()
            self.frames(FIGHT + caption, AUTO_ON, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("a Simulation fight ran for 5 minutes. Check that game Auto is on. The game is on a fight. "
                           "Finish or leave the fight first")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_negative_control_a_fight_under_the_unlock_banners_caption_under_five_minutes_does_not_stop(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 10)
            self.frames(FIGHT + caption, AUTO_ON, count=1, seconds=9)
            self.frames(FIGHT + caption, AUTO_ON, count=1, seconds=1)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        save.assert_not_called()

    def test_a_fight_under_the_caption_with_the_setting_switched_off_mid_entry_still_stops_at_five_minutes(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 10)
        self.task.config[daily.SIM_SETTING] = False
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT + caption, AUTO_ON, count=1, seconds=9)
            self.frames(FIGHT + caption, AUTO_ON, count=1, seconds=1)
            self.assertEqual(0, self.task.disabled)
            save.assert_not_called()
            self.frames(FIGHT + caption, AUTO_ON, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("a Simulation fight ran for 5 minutes. Check that game Auto is on. The game is on a fight. "
                           "Finish or leave the fight first")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_a_result_with_the_fights_marks_at_five_minutes_records_the_win_and_does_not_stop(self):
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 1)
            self.frames(FIGHT, AUTO_ON, count=1, seconds=1)
            self.assertEqual(0, self.task.disabled)
            with mock.patch.object(daily, "record_outcome", wraps=daily.record_outcome) as recorded:
                self.frames(RESULT + FIGHT, AUTO_ON, count=1)
            recorded.assert_called_once()
            self.assertEqual("result", self.sim()["screen"][0])
            self.assertIsNotNone(self.sim()["entry"]["result"])
            self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
            self.assertIn("won", farm_plan.load_record()["results"][f"{STRIKER}|3"])
            self.assertPressed(daily.RESULT_CONFIRM)
            self.frames(RESULT, count=6)
            self.assertPressed(daily.RESULT_CONFIRM, daily.RESULT_CONFIRM)
            self.frames(TAKEN, LIT, count=6)
        self.assertEqual(0, self.task.disabled)
        self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
        self.assertIn("won", farm_plan.load_record()["results"][f"{STRIKER}|3"])
        self.assertIsNone(self.sim()["entry"])
        self.assertIsNone(self.sim()["check"])
        save.assert_not_called()
        self.assertNever()

    def test_negative_control_a_plain_result_at_five_minutes_records_the_win_and_does_not_stop(self):
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 1)
            self.frames(FIGHT, AUTO_ON, count=1, seconds=1)
            self.frames(RESULT, count=1)
        self.assertEqual(0, self.task.disabled)
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
        self.assertIn("won", farm_plan.load_record()["results"][f"{STRIKER}|3"])
        save.assert_not_called()
        self.assertNever()

    def test_negative_control_a_result_with_the_fights_marks_just_under_five_minutes_records_the_win(self):
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 0.5)
            self.frames(RESULT + FIGHT, AUTO_ON, count=1)
        self.assertEqual(0, self.task.disabled)
        self.assertPressed(daily.RESULT_CONFIRM)
        self.assertIs(True, self.sim()["today"]["entries"][-1]["won"])
        self.assertIn("won", farm_plan.load_record()["results"][f"{STRIKER}|3"])
        save.assert_not_called()
        self.assertNever()

    def test_negative_control_a_plain_fight_at_five_minutes_stops_saves_once_and_presses_nothing(self):
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 1)
            self.frames(FIGHT, AUTO_ON, count=1, seconds=1)
            self.assertEqual(0, self.task.disabled)
            save.assert_not_called()
            self.frames(FIGHT, AUTO_ON, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("a Simulation fight ran for 5 minutes. Check that game Auto is on. The game is on a fight. "
                           "Finish or leave the fight first")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_a_result_with_the_fights_marks_under_the_caption_stops_at_five_minutes(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 10)
            self.frames(RESULT + FIGHT + caption, AUTO_ON, count=10)
            self.assertEqual(0, self.task.disabled)
            save.assert_not_called()
            self.frames(RESULT + FIGHT + caption, AUTO_ON, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("a Simulation fight ran for 5 minutes. Check that game Auto is on. The game is on a fight. "
                           "Finish or leave the fight first")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_negative_control_a_result_with_the_fights_marks_under_the_caption_just_under_five_minutes_does_not_stop(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1, seconds=daily.FIGHT_SECONDS - 0.5)
            self.frames(RESULT + FIGHT + caption, AUTO_ON, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        save.assert_not_called()
        self.assertNever()

    def test_the_overtime_stop_writes_the_frame_to_the_unknown_folder(self):
        self.entered()
        self.frames(FIGHT, AUTO_ON, count=2, seconds=daily.FIGHT_SECONDS)
        self.assertStopped("ran for 5 minutes")
        self.assertEqual(1, len(list(self.unknown_folder.glob("*.png"))))

    def test_a_fight_outside_an_entry_stops_with_the_frame_saved(self):
        self.planned()
        self.frames(FORM, LIT)
        self.sim()["entry"]["entered"] = None
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(FIGHT, AUTO_ON, count=1)
        self.assertStopped("a fight showed outside an entry")
        save.assert_called_once_with(self.task)

    def test_a_fight_under_an_overlay_outside_an_entry_stops_and_saves_once(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        full_banner = (("Level Up!", 0.50, 0.523), ("Captain Level 25 reached", 0.50, 0.565), ("Tap the screen.", 0.50, 0.937))
        for label, overlay in (("fading caption", caption), ("full unlock banner", full_banner)):
            with self.subTest(label):
                self.setUp()
                self.planned()
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(FIGHT + overlay, AUTO_ON, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: a fight showed outside an entry Daily made. The game is on a fight. "
                                   "Finish or leave the fight first, go back to the Lobby")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_negative_control_a_fight_under_an_overlay_with_simulation_not_in_play_does_not_stop(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        for label in ("setting off", "earlier step pending"):
            with self.subTest(label):
                self.setUp()
                if label == "setting off":
                    self.task.config[daily.SIM_SETTING] = False
                else:
                    self.state()["steps"]["mail"] = daily.PENDING
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(FIGHT + caption, AUTO_ON, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertEqual(0, self.task.disabled)
                save.assert_not_called()

    def test_a_dialog_with_the_fights_marks_outside_an_entry_stops_like_a_fight_and_saves_once(self):
        cases = (
            ("higher Difficulty", HIGHER),
            ("higher Difficulty without cancel", without(HIGHER, "取消")),
            ("Battle Prep", PREP),
            ("Battle Prep ticked", PREP_TICKED),
            ("Battle Prep without cancel", without(PREP, "取消")),
        )
        for label, dialog in cases:
            with self.subTest(label):
                self.setUp()
                self.planned()
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(dialog + FIGHT, AUTO_ON, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: a fight showed outside an entry Daily made. The game is on a fight. "
                                   "Finish or leave the fight first, go back to the Lobby")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_negative_control_dialogs_without_the_fights_marks_outside_an_entry_save_nothing(self):
        for label, dialog, place in (("higher Difficulty", HIGHER, "the higher Difficulty dialog"),
                                     ("Battle Prep", PREP_TICKED, "Battle Prep Confirmation")):
            with self.subTest(label):
                self.setUp()
                self.planned()
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(dialog, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"outside an entry Daily made. The game is on {place}. Go back to the Lobby")
                save.assert_not_called()

    def test_the_other_simulation_stops_save_as_before(self):
        """Battle Prep's level stop saves nothing; the unknown frame during an entry is saved once, by its own handler."""
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(edited(PREP, ("Recommended Lv. 20", "Recommended Lv. 30")), count=1)
        self.assertStopped("recommends Lv. 30")
        save.assert_not_called()
        self.setUp()
        self.entered()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames((), count=31)
        self.assertStopped("during a Simulation entry")
        save.assert_called_once_with(self.task)

    def test_content_locked_by_a_chaos_run_skips_the_step(self):
        self.task.show(LOBBY)
        run_pass(self.task)
        self.frames(LOCKED_CHAOS, count=1)
        self.assertPressed(daily.SIM_ENTRY, daily.LOCKED_CLOSE)
        self.assertEqual("skipped, a Chaos run is open", self.sim()["ended"])
        self.frames(LOCKED_CHAOS, count=2)
        self.assertPressed(daily.SIM_ENTRY, daily.LOCKED_CLOSE)

    def test_content_locked_on_a_formation_locks_difficulty_3(self):
        self.planned()
        self.frames(LOCKED, count=1)
        self.assertIn(STRIKER, self.sim()["today"]["locked"])

    def test_an_unknown_frame_during_an_entry_presses_nothing_and_stops_at_30_seconds(self):
        self.entered()
        self.frames((), count=31)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("during a Simulation entry")


class TestList(Sim):
    """The list: the planned family's tab, then its row; Combatant Level Up Materials is pressable, `Level Up` is not."""

    def test_the_combatants_tab_then_the_striker_row(self):
        self.planned()
        self.frames(LIST_GROWTH, count=3)
        self.assertPressed(daily.SIM_TABS["Combatants"])
        self.frames(LIST_COMBATANTS, count=4)
        self.assertPressed(daily.SIM_TABS["Combatants"], daily.SIM_STAGE)

    def test_the_level_up_materials_row_is_pressed(self):
        """The whole-word refusal leaves the stage's name alone."""
        self.planned()
        self.sim()["plan"] = farm_plan.Plan(farm_plan.LEVEL_UP_STAGE, 3, 1, None, "fallback", False)
        self.frames(LIST_GROWTH, count=3)
        self.assertEqual([(0.779, 0.444)], [(round(x, 3), round(y, 3)) for x, y in self.task.clicks])

    def test_refusal_words_and_stems_refuse_every_sim_press(self):
        for word in ("Retry", "Next Difficulty", "Recharge", "Memory Fragments", "Challenges", "Use save data", "Preset",
                     "Content Introduction", "Level Up", "Level UpD", "Assign Partner"):
            with self.subTest(word=word):
                self.task = Task()
                self.task.show(((word,) + daily.TARGETS[daily.DIFF_RIGHT],))
                daily.press_sim(self.task, daily.DIFF_RIGHT)
                self.assertEqual([], self.task.clicks)
                self.assertEqual(1, self.task.disabled)

    def test_the_first_list_read_starts_the_plan_on_the_fallback_without_a_goal_file(self):
        self.task.show(HUB)
        run_pass(self.task)
        self.frames(LIST_GROWTH, count=3)
        self.assertEqual("no fresh goal file", self.sim()["plan"].why)
        self.assertEqual((145, 240), (self.sim()["start"], self.sim()["cap"]))

    def test_the_hub_gets_one_combat_training_press_while_it_still_shows(self):
        self.frames(HUB, count=3)
        self.assertPressed(daily.COMBAT_TRAINING)

    def test_counts_with_thousands_separators_read_on_the_list_and_the_formation(self):
        cases = {"list": (LIST_GROWTH, "145/240÷", daily.LIST_AETHER_REGION, daily.LIST_CELLS_REGION),
                 "formation": (FORM, "145/240+", daily.FORMATION_AETHER_REGION, daily.FORMATION_CELLS_REGION)}
        reads = (("1,539", "240/240+", (240, 240, 1539)), ("1539", "1,239/2,000+", (1239, 2000, 1539)),
                 ("12,345,678", "1,000/1,000÷", (1000, 1000, 12345678)), ("15,39", "240/240+", (240, 240, None)),
                 ("1,539", "1,23/240+", (None, None, 1539)), ("1,5390", "240/2,40+", (None, None, None)))
        for screen, (texts, aether, aether_region, cells_region) in cases.items():
            for cells, counter, expected in reads:
                with self.subTest(screen=screen, cells=cells, counter=counter):
                    self.task.show(edited(texts, ("99", cells), (aether, counter)))
                    self.assertEqual(expected, daily.counters(self.task, aether_region, cells_region))

    def test_the_list_with_a_comma_in_aether_cells_starts_the_step(self):
        self.task.show(HUB)
        run_pass(self.task)
        self.frames(edited(LIST_GROWTH, ("99", "1,539"), ("145/240÷", "240/240+")), count=3)
        self.assertEqual((240, 240), (self.sim()["start"], self.sim()["cap"]))
        self.assertIsNotNone(self.sim()["plan"])

    def cells_unread(self, count):
        """Show the Growth list for `count` passes with Aether Cells unread."""
        self.frames(without(LIST_GROWTH, "99"), count=count)

    def cells_changing(self, count):
        """Show the Growth list for `count` passes with Aether Cells reading another number on every pass."""
        for _ in range(count):
            self.flip = not getattr(self, "flip", False)
            self.frames(edited(LIST_GROWTH, ("99", "100" if self.flip else "101")), count=1)

    def assertUnsteadyEnds(self, never_steady, started):
        """Check that counts which never read steady end the step after `SIM_IDLE_SECONDS` with one log line and no
        press, and that the list's back arrow leaves on the pass after."""
        if started:
            self.planned()
            self.sim()["plan"] = None
        never_steady(daily.SIM_IDLE_SECONDS)
        self.assertIsNone(self.sim()["ended"])
        never_steady(1)
        self.assertEqual([], self.task.clicks)
        self.assertTrue(self.task.enabled)
        words = f"skipped, the Aether and Aether Cells counts did not read steady for {daily.SIM_IDLE_SECONDS}s"
        self.assertEqual(words, self.sim()["ended"])
        self.assertEqual(1, self.task.logged.count(f"Simulation: {words}"))
        self.assertEqual(None if not started else 145, self.sim()["start"])
        never_steady(1)
        self.assertPressed(daily.LIST_BACK)
        self.assertNever()

    def test_cells_unread_before_the_step_started_end_it_after_30_seconds(self):
        self.assertUnsteadyEnds(self.cells_unread, started=False)

    def test_cells_changing_before_the_step_started_end_it_after_30_seconds(self):
        self.assertUnsteadyEnds(self.cells_changing, started=False)

    def test_cells_unread_with_no_plan_end_the_started_step_after_30_seconds(self):
        self.assertUnsteadyEnds(self.cells_unread, started=True)

    def test_cells_changing_with_no_plan_end_the_started_step_after_30_seconds(self):
        self.assertUnsteadyEnds(self.cells_changing, started=True)

    def aether_unread(self, count):
        """Show the Growth list for `count` passes with its title and tabs read and the Aether counter not."""
        self.frames(without(LIST_GROWTH, "145/240÷"), count=count)

    def test_aether_unread_before_the_step_started_ends_only_the_step_after_30_seconds(self):
        self.assertUnsteadyEnds(self.aether_unread, started=False)

    def test_aether_unread_with_no_plan_ends_only_the_started_step_after_30_seconds(self):
        self.assertUnsteadyEnds(self.aether_unread, started=True)

    def test_aether_unread_beside_the_planned_row_presses_nothing_and_ends_only_the_step(self):
        self.planned()
        unread = without(LIST_COMBATANTS, "145/240÷")
        self.frames(unread, count=daily.SIM_IDLE_SECONDS + 1)
        self.assertEqual([], self.task.clicks)
        self.assertTrue(self.task.enabled)
        self.assertEqual(f"skipped, the Aether and Aether Cells counts did not read steady for {daily.SIM_IDLE_SECONDS}s", self.sim()["ended"])
        self.frames(unread, count=1)
        self.assertPressed(daily.LIST_BACK)
        self.assertNever()

    def test_a_hold_moves_the_unsteady_wait_on(self):
        self.cells_unread(2)
        self.tick(40)
        setattr(self.task, daily.HELD, True)
        self.cells_unread(1)
        vars(self.task).pop(daily.HELD, None)
        self.assertIsNone(self.sim()["ended"])
        self.cells_unread(daily.SIM_IDLE_SECONDS - 2)
        self.assertIsNone(self.sim()["ended"])
        self.cells_unread(1)
        self.assertIn("did not read steady", self.sim()["ended"])
        self.assertEqual([], self.task.clicks)
        self.assertTrue(self.task.enabled)

    def test_the_unsteady_wait_starts_afresh_on_each_visit_to_the_list(self):
        self.cells_unread(20)
        self.frames(HUB, count=1)
        self.cells_unread(20)
        self.assertTrue(self.task.enabled)
        self.assertIsNone(self.sim()["ended"])
        self.assertPressed(daily.COMBAT_TRAINING)

    def test_the_unsteady_wait_starts_afresh_after_a_steady_read(self):
        self.planned()
        self.sim()["plan"] = None
        self.cells_unread(20)
        self.frames(LIST_GROWTH, count=2)
        self.assertIsNotNone(self.sim()["plan"])
        self.sim()["plan"] = None
        self.cells_unread(20)
        self.assertTrue(self.task.enabled)
        self.assertIsNone(self.sim()["ended"])
        # The plan's row, Combatant Level Up Materials, pressed on the steady read; no back arrow.
        self.assertEqual([(0.779, 0.444)], [(round(x, 3), round(y, 3)) for x, y in self.task.clicks])

    def test_aether_under_one_run_skips_the_step(self):
        self.frames(edited(LIST_GROWTH, ("145/240÷", "5/240+")), count=3)
        self.assertPressed(daily.LIST_BACK)
        self.assertIn("under one run", self.sim()["ended"])

    def test_a_row_not_on_the_tab_gets_one_drag_then_counts_as_missing(self):
        controller = "Combatant Promotion Materials - Controller"
        self.planned()
        self.sim()["plan"] = farm_plan.Plan(controller, 3, 1, None, "test", False)
        self.frames(LIST_COMBATANTS, count=3)
        self.assertEqual(1, len(self.task.swipes))
        self.assertEqual([], self.task.clicks)
        self.frames(LIST_COMBATANTS, count=4)
        self.assertEqual(1, len(self.task.swipes))
        self.assertIn(controller, self.sim()["today"]["missing"])
        self.assertNotEqual(controller, getattr(self.sim()["plan"], "stage", None))

    def test_the_vanguard_partner_row_written_material_is_opened(self):
        self.planned()
        self.sim()["plan"] = farm_plan.Plan("Partner Promotion Materials - Vanguard", 3, 1, None, "test", False)
        self.frames(LIST_PARTNERS, count=4)
        self.assertEqual([(0.785, 0.444)], [(round(x, 3), round(y, 3)) for x, y in self.task.clicks])
        self.assertEqual([], self.task.swipes)

    def test_negative_control_a_partner_stage_not_on_the_tab_is_dragged_for(self):
        self.planned()
        self.sim()["plan"] = farm_plan.Plan("Partner Promotion Materials - Controller", 3, 1, None, "test", False)
        self.frames(LIST_PARTNERS, count=4)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(1, len(self.task.swipes))


class TestClocks(Sim):
    """The step has its own 900 s clock, moved past a hold like the others."""

    def test_the_step_is_timed_on_its_own(self):
        self.state()["started"] -= 2 * daily.RUN_SECONDS
        self.task.show(HUB)
        self.assertFalse(daily.handle_daily_overtime(self.task))
        self.tick(daily.SIM_SECONDS)
        self.assertTrue(daily.handle_daily_overtime(self.task))
        self.assertStopped("the Simulation step ran for 15 minutes")

    def test_a_hold_moves_the_step_clock_on(self):
        self.state()["sim"]["started"] = self.clock.now
        self.assertFalse(daily.handle_daily_held_time(self.task))
        self.tick(300)
        setattr(self.task, daily.HELD, True)
        self.assertFalse(daily.handle_daily_held_time(self.task))
        self.assertEqual(self.clock.now, self.state()["sim"]["started"])
        self.assertEqual([], self.task.clicks)

    def test_a_hold_resets_the_white_auto_timer_and_requires_a_full_hold_after_it(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FIGHT, AUTO_OFF, count=2)
        self.assertEqual([], self.task.clicks)
        self.tick(6)
        setattr(self.task, daily.HELD, True)
        self.frames(FIGHT, AUTO_OFF, count=1)
        vars(self.task).pop(daily.HELD, None)
        self.assertEqual([], self.task.clicks)
        self.frames(FIGHT, AUTO_OFF, count=daily.AUTO_HOLD - 1)
        self.assertEqual([], self.task.clicks)
        self.frames(FIGHT, AUTO_OFF, count=1)
        self.assertPressed(daily.AUTO)
        self.assertNever()

    def test_fight_overtime_after_a_hold_counts_only_unheld_time(self):
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FIGHT, AUTO_ON, count=1)
        self.tick(daily.FIGHT_SECONDS - 11)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.assertEqual(0, self.task.disabled)
        self.tick(60)
        setattr(self.task, daily.HELD, True)
        self.frames(FIGHT, AUTO_ON, count=1)
        vars(self.task).pop(daily.HELD, None)
        self.assertEqual(0, self.task.disabled)
        self.frames(FIGHT, AUTO_ON, count=9)
        self.assertEqual(0, self.task.disabled)
        self.frames(FIGHT, AUTO_ON, count=1)
        self.assertStopped("ran for 5 minutes")

    def test_unknown_screen_after_a_hold_counts_only_unheld_time(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        for label, screen in (("caption", caption), ("blank", ())):
            with self.subTest(label):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.task.clicks.clear()
                self.frames(FIGHT, AUTO_ON, count=1)
                with mock.patch.object(daily, "save_unknown_frame") as save:
                    self.frames(screen, count=10)
                    self.assertEqual(0, self.task.disabled)
                    self.tick(40)
                    setattr(self.task, daily.HELD, True)
                    self.frames(screen, count=1)
                    vars(self.task).pop(daily.HELD, None)
                    self.frames(screen, count=2)
                    self.assertEqual(0, self.task.disabled)
                    self.frames(screen, count=daily.UNKNOWN_SECONDS - 12)
                    self.assertEqual(0, self.task.disabled)
                    save.assert_not_called()
                    self.frames(screen, count=1)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Daily did not know the screen for {daily.UNKNOWN_SECONDS}s during a Simulation entry")
                save.assert_called_once_with(self.task)
                self.assertNever()

    def test_negative_control_a_caption_with_no_hold_still_stops_at_thirty_seconds(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FIGHT, AUTO_ON, count=1)
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(caption, count=daily.UNKNOWN_SECONDS)
            self.assertEqual(0, self.task.disabled)
            save.assert_not_called()
            self.frames(caption, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Daily did not know the screen for {daily.UNKNOWN_SECONDS}s during a Simulation entry")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_title_only_dialog_after_a_hold_counts_only_unheld_time(self):
        prep_fight = without(PREP_TICKED, "进入") + FIGHT
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(FIGHT, AUTO_ON, count=1)
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(prep_fight, AUTO_OFF, count=11)
            self.assertEqual(0, self.task.disabled)
            self.tick(40)
            setattr(self.task, daily.HELD, True)
            self.frames(prep_fight, AUTO_OFF, count=1)
            vars(self.task).pop(daily.HELD, None)
            self.assertEqual(0, self.task.disabled)
            self.frames(prep_fight, AUTO_OFF, count=daily.SIM_IDLE_SECONDS - 11)
            self.assertEqual(0, self.task.disabled)
            save.assert_not_called()
            self.frames(prep_fight, AUTO_OFF, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Battle Prep showed {daily.SIM_IDLE_SECONDS}s or more after the fight showed")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_an_entry_under_way_rules_out_a_skip(self):
        self.planned()
        self.frames(FORM, LIT)
        self.assertEqual("a Simulation entry awaits its outcome", daily.hard_stop_sign(self.task.show(())))

    def test_an_unknown_screen_in_the_step_stops_with_no_press_and_no_esc(self):
        self.task.show(LOBBY)
        run_pass(self.task)
        self.task.clicks.clear()
        self.frames(without(LIST_GROWTH, "Potential"), count=33)
        self.assertEqual(([], []), (self.task.clicks, self.task.keys))
        self.assertStopped("during the Simulation step and pressed nothing")

    def test_negative_control_another_chore_is_still_skipped_by_esc(self):
        self.state()["steps"]["dream_park"] = daily.PENDING
        self.state()["entered"] = "dream_park"
        self.frames(without(LIST_GROWTH, "Potential"), count=33)
        self.assertEqual(["esc"], self.task.keys)


class TestUnlockBanner(Sim):
    """A dialog's button anywhere on the frame rules out closing a banner, and in this step any refused word too."""

    BANNER = (("Level Up!", 0.50, 0.523), ("Captain Level 25 reached", 0.50, 0.565), ("Tap the screen.", 0.50, 0.937))

    def test_confirm_on_the_frame_stops_without_a_press(self):
        self.task.show(self.BANNER + (("Confirm", 0.666, 0.804),))
        run_pass(self.task)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Daily pressed nothing")

    def test_negative_control_the_banner_alone_gets_its_caption(self):
        self.task.show(self.BANNER)
        run_pass(self.task)
        self.assertPressed(daily.UNLOCK_CLOSE)

    def test_over_a_result_whose_confirm_does_not_read_retry_or_next_difficulty_stops(self):
        """The caption lies inside `Next Difficulty`; one case puts that box under the caption itself."""
        screens = {"result without its 确认": without(RESULT_NEXT, "确认"), "Next Difficulty alone": (("Next Difficulty", 0.484, 0.918),),
                   "Next Difficulty under the caption": (("Next Difficulty", 0.50, 0.930),), "Retry alone": (("Retry", 0.615, 0.919),)}
        for state in ("entered", "past the confirm"):
            for name, screen in screens.items():
                with self.subTest(state=state, screen=name):
                    self.setUp()
                    self.planned()
                    self.frames(FORM, LIT)
                    if state == "past the confirm":
                        self.frames(RESULT, count=1)
                    self.task.clicks.clear()
                    self.frames(screen + self.BANNER, count=2)
                    self.assertEqual([], self.task.clicks)
                    self.assertStopped("an unlock banner showed with")
                    self.assertNever()

    def test_negative_control_the_banner_over_a_formation_is_closed_by_its_caption(self):
        self.planned()
        self.frames(FORM + self.BANNER, LIT, count=1)
        self.assertPressed(daily.UNLOCK_CLOSE)

    def test_over_a_result_during_an_entry_with_the_setting_off_retry_or_next_difficulty_still_stops(self):
        screens = {
            "result without its 确认": without(RESULT_NEXT, "确认"),
            "Next Difficulty under the caption": (("Next Difficulty", 0.50, 0.930),),
            "Retry alone": (("Retry", 0.615, 0.919),),
        }
        for name, screen in screens.items():
            with self.subTest(screen=name):
                self.setUp()
                self.planned()
                self.frames(FORM, LIT)
                self.frames(FIGHT, AUTO_ON, count=1)
                self.task.clicks.clear()
                self.task.config[daily.SIM_SETTING] = False
                self.frames(screen + self.BANNER, count=2)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("an unlock banner showed with")
                self.assertNever()

    def test_negative_control_setting_off_with_no_entry_still_closes_the_banner_over_lobby_or_formation(self):
        for label, screen, frame in (("Lobby", LOBBY, None), ("formation", FORM, LIT)):
            with self.subTest(label):
                self.setUp()
                self.task.config[daily.SIM_SETTING] = False
                self.frames(screen + self.BANNER, frame, count=1)
                self.assertPressed(daily.UNLOCK_CLOSE)
                self.assertEqual(0, self.task.disabled)

    def test_over_a_result_whose_buttons_did_not_read_the_banner_stops_naming_stage(self):
        win_marks = without(RESULT_NEXT, "确认", "Retry", "Next Difficulty", "F2", "进入", "20")
        loss_marks = without(LOSS, "确认", "Retry", "F1", "进入", "20")
        for kind, screen in (("win", win_marks), ("loss", loss_marks)):
            for case in ("setting on", "setting off", "after confirm", "no entry", "setting off, no entry", "setting on, step done"):
                with self.subTest(kind=kind, case=case):
                    self.setUp()
                    if case in ("setting on", "setting off", "after confirm"):
                        self.planned()
                        self.frames(FORM, LIT)
                        self.frames(FIGHT, AUTO_ON, count=1)
                        if case == "after confirm":
                            self.frames(RESULT, count=1)
                        self.task.clicks.clear()
                    elif case == "setting on, step done":
                        self.task.config[daily.GOALS_SETTING] = ["Mei Lin"]
                        self.sim()["ended"] = "the Aether for today is spent"
                        self.frames(LOBBY, count=1)
                        self.assertEqual(daily.DONE, self.state()["steps"][daily.SIM])
                        self.assertEqual(0, self.task.disabled)
                        self.task.clicks.clear()
                    if case in ("setting off", "setting off, no entry"):
                        self.task.config[daily.SIM_SETTING] = False
                    self.frames(screen + self.BANNER, count=2)
                    self.assertEqual([], self.task.clicks)
                    self.assertStopped("Stopped: an unlock banner showed with 'Stage 3' on the screen, and Daily pressed nothing.")
                    self.assertNever()

    def test_over_a_loss_without_stage_or_buttons_the_banner_stops_naming_the_failure_line(self):
        loss_no_stage = without(LOSS, "确认", "Retry", "F1", "进入", "20", "Stage 3")
        for case in ("setting on", "setting off", "after confirm", "no entry"):
            with self.subTest(case=case):
                self.setUp()
                if case != "no entry":
                    self.planned()
                    self.frames(FORM, LIT)
                    self.frames(FIGHT, AUTO_ON, count=1)
                    if case == "after confirm":
                        self.frames(RESULT, count=1)
                    self.task.clicks.clear()
                if case == "setting off":
                    self.task.config[daily.SIM_SETTING] = False
                self.frames(loss_no_stage + self.BANNER, count=2)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: an unlock banner showed with 'Battle failed' on the screen, and Daily pressed nothing.")
                self.assertNever()

    def test_next_difficulty_under_a_banner_stops_even_with_no_entry_and_step_not_in_play(self):
        screens = (
            ("without Stage", without(RESULT_NEXT, "确认", "Retry", "F2", "进入", "20", "Stage 3")),
            ("without Stage or Reward", without(RESULT_NEXT, "确认", "Retry", "F2", "进入", "20", "Stage 3", "Reward", "1.800")),
            ("without Reward", without(RESULT_NEXT, "确认", "Retry", "F2", "进入", "20", "Reward", "1.800")),
        )
        for label, screen in screens:
            for case in ("setting off, no entry", "setting on, step done"):
                with self.subTest(screen=label, case=case):
                    self.setUp()
                    if case == "setting off, no entry":
                        self.task.config[daily.SIM_SETTING] = False
                    else:
                        self.task.config[daily.GOALS_SETTING] = ["Mei Lin"]
                        self.sim()["ended"] = "the Aether for today is spent"
                        self.frames(LOBBY, count=1)
                        self.assertEqual(daily.DONE, self.state()["steps"][daily.SIM])
                        self.assertEqual(0, self.task.disabled)
                        self.task.clicks.clear()
                    self.frames(screen + self.BANNER, count=2)
                    self.assertEqual([], self.task.clicks)
                    self.assertStopped("an unlock banner showed with")
                    self.assertNever()

    def test_retry_only_under_a_banner_stops_naming_retry_with_no_entry_and_with_step_done(self):
        retry_only = without(RESULT, "确认", "F1", "进入", "20", "Stage 3", "Reward", "1.800")
        for case in ("setting off, no entry", "setting on, step done"):
            with self.subTest(case=case):
                self.setUp()
                if case == "setting off, no entry":
                    self.task.config[daily.SIM_SETTING] = False
                else:
                    self.task.config[daily.GOALS_SETTING] = ["Mei Lin"]
                    self.sim()["ended"] = "the Aether for today is spent"
                    self.frames(LOBBY, count=1)
                    self.assertEqual(daily.DONE, self.state()["steps"][daily.SIM])
                    self.assertEqual(0, self.task.disabled)
                    self.task.clicks.clear()
                self.frames(retry_only + self.BANNER, count=2)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("Stopped: an unlock banner showed with 'Retry' on the screen, and Daily pressed nothing.")
                self.assertNever()

    def test_story_loss_reads_under_a_banner_require_both_loss_lines_when_stage_and_buttons_are_absent(self):
        """No public capture of a Simulation loss exists, so this uses the Story loss reads (`Battle failed`, `Sync failed`,
        `No loot acquired.`, `Retry`, `确认`) as a stand-in."""
        loss_lines = (
            ("Battle failed", 0.299, 0.717),
            ("Sync failed", 0.298, 0.761),
            ("No loot acquired.", 0.771, 0.816),
        )
        for label, screen, expected in (
            ("both loss lines with Stage", loss_lines + (("Stage 3", 0.914, 0.275),), "'Stage 3'"),
            ("both loss lines without Stage", loss_lines, "'Battle failed'"),
            ("Story loss with buttons", loss_lines + (("Retry", 0.719, 0.92), ("确认", 0.928, 0.918)), "'Retry'"),
        ):
            with self.subTest(stop_case=label):
                self.setUp()
                self.frames(screen + self.BANNER, count=2)
                self.assertEqual([], self.task.clicks)
                self.assertStopped(f"Stopped: an unlock banner showed with {expected} on the screen, and Daily pressed nothing.")
                self.assertNever()
        for missing in ("No loot acquired.", "Battle failed"):
            with self.subTest(one_line_missing=missing):
                self.setUp()
                one_line = tuple(box for box in loss_lines if box[0] != missing)
                self.frames(one_line + self.BANNER, count=1)
                self.assertPressed(daily.UNLOCK_CLOSE)
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_a_lobby_frame_reading_retry_still_closes_the_banner_with_no_result_button_tap(self):
        self.task.config[daily.SIM_SETTING] = False
        self.frames(LOBBY + (("Retry", 0.615, 0.919),) + self.BANNER, count=1)
        self.assertPressed(daily.UNLOCK_CLOSE)
        self.assertEqual(0, self.task.disabled)
        self.assertNever()

    def test_negative_control_setting_off_and_no_entry_still_closes_banners_over_non_result_screens(self):
        cases = (
            ("Lobby with ad", LOBBY + self.AD, None),
            ("formation", FORM, LIT),
            ("fight", FIGHT, AUTO_ON),
            ("hub", HUB, None),
            ("blank", (), None),
        )
        for label, screen, frame in cases:
            with self.subTest(label):
                self.setUp()
                self.task.config[daily.SIM_SETTING] = False
                self.frames(screen + self.BANNER, frame, count=1)
                self.assertPressed(daily.UNLOCK_CLOSE)
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    def test_negative_control_banners_over_non_result_screens_still_close(self):
        cases = (
            ("formation after confirm", TAKEN, LIT, True),
            ("banner alone", (), None, False),
            ("fight", FIGHT, AUTO_ON, False),
            ("hub", HUB, None, False),
        )
        for label, screen, frame, after_confirm in cases:
            with self.subTest(label):
                self.setUp()
                if after_confirm:
                    self.planned()
                    self.frames(FORM, LIT)
                    self.frames(FIGHT, AUTO_ON, count=1)
                    self.frames(RESULT, count=1)
                    self.task.clicks.clear()
                elif label == "fight":
                    self.planned()
                    self.frames(FORM, LIT)
                    self.task.clicks.clear()
                self.frames(screen + self.BANNER, frame, count=1)
                self.assertPressed(daily.UNLOCK_CLOSE)
                self.assertEqual(0, self.task.disabled)
                self.assertNever()

    AD = (("Crystal Bonuses", 0.132, 0.885),)

    def test_over_a_simulation_screen_or_during_an_entry_a_refused_word_anywhere_stops(self):
        for name in ("formation", "entry"):
            with self.subTest(name):
                self.setUp()
                self.planned()
                screen = FORM
                if name == "entry":
                    self.frames(FORM, LIT)
                    self.task.clicks.clear()
                    screen = ()
                self.task.show(screen + self.BANNER + self.AD, LIT)
                run_pass(self.task)
                self.assertEqual([], self.task.clicks)
                self.assertStopped("'Crystal Bonuses' on the screen")

    def test_negative_control_on_the_lobby_the_banner_is_closed_with_the_ad_showing(self):
        """With the step pending, just ended, or the setting off, the Lobby's banner is closed as before the step existed."""
        for case in ("pending", "ended", "setting off"):
            with self.subTest(case):
                self.setUp()
                if case == "ended":
                    self.sim()["ended"] = "the Aether for today is spent"
                self.task.config[daily.SIM_SETTING] = case != "setting off"
                self.task.show(LOBBY + self.BANNER + self.AD)
                run_pass(self.task)
                self.assertPressed(daily.UNLOCK_CLOSE)

    def test_a_caption_only_frame_during_an_entry_stops_after_thirty_seconds_and_saves_once(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(RESULT + caption, count=daily.UNKNOWN_SECONDS)
            self.assertEqual(0, self.task.disabled)
            self.assertEqual([], self.task.clicks)
            save.assert_not_called()
            self.frames(RESULT + caption, count=1)
        self.assertEqual([], self.task.clicks)
        self.assertStopped(f"Daily did not know the screen for {daily.UNKNOWN_SECONDS}s during a Simulation entry")
        save.assert_called_once_with(self.task)
        self.assertNever()

    def test_negative_control_a_short_caption_during_an_entry_then_the_full_banner_closes_and_goes_on(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        self.planned()
        self.frames(FORM, LIT)
        self.task.clicks.clear()
        self.frames(caption, count=3)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.frames(self.BANNER, count=1)
        self.assertPressed(daily.UNLOCK_CLOSE)
        self.assertEqual(0, self.task.disabled)
        self.assertIsNone(self.state()["unknown_since"])
        self.frames(FIGHT, AUTO_ON, count=2)
        self.assertEqual(0, self.task.disabled)
        self.assertNever()

    def test_negative_control_outside_an_entry_a_caption_held_for_sixty_seconds_keeps_waiting(self):
        caption = (("Tap the screen.", 0.50, 0.937),)
        with mock.patch.object(daily, "save_unknown_frame") as save:
            self.frames(caption, count=60)
        self.assertEqual([], self.task.clicks)
        self.assertEqual(0, self.task.disabled)
        self.assertIsNone(self.state()["unknown_since"])
        save.assert_not_called()


class TestNeverPressed(Sim):
    """Every fixture screen, under every frame, in every state of an entry: no click inside a forbidden button, no key, no drag but the list's."""

    BANNER = (("Level Up!", 0.50, 0.523), ("Captain Level 25 reached", 0.50, 0.565), ("Tap the screen.", 0.50, 0.937))
    SCREENS = {"Lobby": LOBBY, "hub": HUB, "Growth list": LIST_GROWTH, "Combatants list": LIST_COMBATANTS, "Partners list": LIST_PARTNERS,
               "formation": FORM, "formation E6": FORM_E6, "formation D1": FORM_D1, "formation D2": FORM_D2, "formation D4": FORM_D4,
               "another stage": FORM_OTHER, "formation header only": HEADER_ONLY, "Content locked": LOCKED, "Content locked by Chaos": LOCKED_CHAOS,
               "higher Difficulty": HIGHER, "Battle Prep": PREP, "Battle Prep ticked": PREP_TICKED, "fight": FIGHT,
               "fight with Recharging": FIGHT + (RECHARGING_CARD,), "result": RESULT, "result with Next Difficulty": RESULT_NEXT, "loss": LOSS,
               "result with a failure line": RESULT + (("Battle failed", 0.501, 0.420),), "Recharge Aether": RECHARGE,
               "Recharge Aether untitled": RECHARGE_UNTITLED, "formation E6 under Recharge Aether": FORM_E6 + RECHARGE,
               "formation E6 with the dialog's buttons only": FORM_E6 + (("取消", 0.351, 0.803), ("确认", 0.666, 0.804)),
               "formation E6 with Confirm under the minus": FORM_E6 + (("确认",) + daily.TARGETS[daily.EFF_MINUS],),
               "banner over a formation": FORM + BANNER, "banner over a result": RESULT + BANNER,
               "banner over a result without its 确认": without(RESULT_NEXT, "确认") + BANNER, "list with a tab unread": without(LIST_GROWTH, "Potential"),
               "unhinted fight": UNHINTED_FIGHT, "fight end unhinted": FIGHT_END_UNHINTED, "partial keycaps fight": FIGHT_PARTIAL,
               "unhinted fight with higher Difficulty": UNHINTED_FIGHT + HIGHER, "unhinted fight with Battle Prep": UNHINTED_FIGHT + PREP,
               "unhinted fight with Battle Prep ticked": UNHINTED_FIGHT + PREP_TICKED, "unhinted fight with banner": UNHINTED_FIGHT + BANNER,
               "banner over a buttonless loss without Stage": without(LOSS, "确认", "Retry", "F1", "进入", "20", "Stage 3") + BANNER,
               "blank": ()}
    FRAMES = {"none": None, "lit": LIT, "grey": GREY, "under the dialog": UNDER_DIALOG, "Auto off": AUTO_OFF, "Auto on": AUTO_ON}

    def reach(self, state):
        """Put the step in a state: before the list, entered from the Lobby, planned, planned at Efficiency 1 on 125, planned off the tab,
        entered, in a fight, past the result's confirm, ended."""
        if state == "before the list":
            return
        if state == "entered from the Lobby":
            self.frames(LOBBY, count=1)
            self.task.clicks.clear()
            return
        if state == "planned off the tab":
            self.planned()
            self.sim()["plan"] = farm_plan.Plan("Combatant Promotion Materials - Controller", 3, 1, None, "test", False)
            return
        if state == "planned at Efficiency 1":
            self.planned(efficiency=1, aether=125)
            return
        self.planned()
        if state == "ended":
            self.sim()["ended"] = "the Aether for today is spent"
        if state in ("planned", "ended"):
            return
        self.frames(FORM, LIT)
        if state == "in a fight":
            self.frames(FIGHT, AUTO_ON, count=2)
        if state == "past the confirm":
            self.frames(RESULT, count=1)
        self.task.clicks.clear()

    def test_no_screen_frame_or_state_presses_a_forbidden_button_sends_a_key_or_drags_off_the_list(self):
        for state in ("before the list", "entered from the Lobby", "planned", "planned at Efficiency 1", "planned off the tab", "entered", "in a fight", "past the confirm", "ended"):
            for screen, texts in self.SCREENS.items():
                for name, frame in self.FRAMES.items():
                    with self.subTest(state=state, screen=screen, frame=name):
                        self.setUp()
                        self.reach(state)
                        self.frames(texts, frame, count=12, seconds=3)
                        self.assertNever()


if __name__ == "__main__":
    unittest.main()
