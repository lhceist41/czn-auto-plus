"""Check that Daily claims the ready Exploration rewards through The Blue Pot's Reward Info and never enters or abandons a Chaos run.

The screens are the boxes OCR read off the Global client on the way from the Lobby to The Blue Pot's Exploration Record
and back, with the player's name left out, and the claim icon's colour as synthetic frames. What Daily must never do: press
the detail's Enter, the Team Formation, Content Introduction, the Loot card counter or its plus, another planet, the Zero
System, or anything on the prompt to resume an open run, where it sends no key either.
"""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import daily, enter  # noqa: E402
from tests.fakes import HEIGHT, WIDTH  # noqa: E402
from tests.TestChaosEntry import RESUME  # noqa: E402
from tests.TestDailyMode import (ITEMS, LOBBY, MAIL, MAIL_AFTER, MENU, NO_PARK_ROUTE, NO_PARK_ROUTE_PRESSES, NOTHING_TO_CLAIM,  # noqa: E402
                                 NOTHING_TO_CLAIM_PRESSES, SETTINGS, Daily, Task, claim_all, run_pass)

# The Lobby with its Chaos caption at (0.891, 0.442).
LOBBY_CHAOS = (
    ("等级", 0.054, 0.047), ("N", 0.136, 0.032), ("42/240+", 0.703, 0.049), ("E", 0.833, 0.048), ("N", 0.973, 0.03), ("★", 0.778, 0.055),
    ("F2", 0.836, 0.077), ("F3", 0.899, 0.077), ("Q", 0.959, 0.076), ("Chapter 2, Episode 2", 0.844, 0.194), ("故事", 0.884, 0.156),
    ("0/1", 0.064, 0.263), ("Sortie", 0.885, 0.267), ("Simulation", 0.874, 0.354), ("Nightmare Carnival", 0.101, 0.396), ("Chaos", 0.891, 0.442),
    ("方舟城市", 0.883, 0.522), ("Combatants", 0.867, 0.617), ("EVENT", 0.822, 0.704), ("营救", 0.886, 0.705), ("26d 21h", 0.924, 0.832),
)
LOBBY_NO_CHAOS = tuple(box for box in LOBBY_CHAOS if box[0] != "Chaos")
# The Chaos hub, its Chaos Manifestation card and the Zero System card.
HUB = (("Chaos", 0.112, 0.047), ("卡厄思显现", 0.244, 0.799), ("零式系统", 0.71, 0.801))
# The Chaos Manifestation map.
MAP = (
    ("卡厄思显现", 0.176, 0.047), ("0/4+", 0.838, 0.049), ("N", 0.973, 0.031), ("Content Introduction", 0.881, 0.136), ("Chaos", 0.499, 0.344),
    ("Un.confirmed", 0.52, 0.31), ("2.", 0.873, 0.306), ("Chaos", 0.92, 0.345), ("Unconfirmed", 0.941, 0.309), ("Q", 0.249, 0.675),
    ("The Blue Pot", 0.319, 0.676), ("?", 0.663, 0.678), ("Unconfirmed", 0.731, 0.679), ("Exploration: 15", 0.304, 0.728), ("Chaos", 0.709, 0.715),
    ("Small", 0.268, 0.767), ("Chaos Size", 0.866, 0.922),
)
MAP_NO_PLANET = tuple(box for box in MAP if box[0] != "The Blue Pot")
# The Blue Pot's detail, before and after the Exploration Record was opened.
DETAIL = (
    ("卡厄思显现", 0.176, 0.044), ("0/4+", 0.84, 0.047), ("N", 0.973, 0.031), ("The Blue Pot", 0.761, 0.215), ("0", 0.967, 0.252),
    ("· A street in a city completely consumed", 0.833, 0.348), ("by Chaos.", 0.744, 0.381), ("· [Alert] The Chaos Order is inhabiting", 0.828, 0.49),
    ("[Alert] Mutants are inhabiting this area.", 0.835, 0.448), ("this area.", 0.741, 0.522), ("Exploration Lv. 15", 0.115, 0.901),
    ("Reward Info", 0.334, 0.9), ("进入", 0.935, 0.899),
)
DETAIL_AFTER = (
    ("卡厄思显现", 0.177, 0.045), ("0/4+", 0.839, 0.045), ("企", 0.899, 0.05), ("N", 0.973, 0.031), ("The Blue Pot", 0.761, 0.216), ("0", 0.967, 0.252),
    ("A street in a city completely consumed", 0.834, 0.348), ("by Chaos.", 0.744, 0.381), ("· [Alert] The Chaos Order is inhabiting", 0.828, 0.491),
    ("[Alert] Mutants are inhabiting this area.", 0.835, 0.448), ("this area.", 0.74, 0.522), ("Exploration Lv. 15", 0.115, 0.901),
    ("Reward Info", 0.334, 0.9), ("进入", 0.935, 0.899),
)
# The Exploration Record with nothing to claim, and with Lv 12 to 15 ready.
RECORD_EMPTY = (
    ("Q. Exploration Record", 0.345, 0.156), ("Unlocked Exploration Records appear as rewards in Chaos.", 0.699, 0.157), ("K", 0.148, 0.261),
    ("日", 0.874, 0.273), ("LV.5", 0.368, 0.33), ("Lv.10", 0.466, 0.33), ("LV.15", 0.565, 0.33), ("LV.20", 0.663, 0.329), ("LV.25", 0.761, 0.33),
    ("LV.30", 0.86, 0.33), ("•", 0.229, 0.422), ("First Achievement Reward", 0.371, 0.418), ("LV.16", 0.341, 0.55), ("LV.17", 0.498, 0.55),
    ("LV.18", 0.654, 0.549), ("LV.19", 0.81, 0.549), ("Current Exploration Archive", 0.146, 0.619), ("Lv.15", 0.147, 0.725), ("O", 0.811, 0.669),
    ("30", 0.359, 0.709), ("128,000", 0.502, 0.71), ("30", 0.672, 0.709), ("92/200", 0.146, 0.776), ("= 0 | 1 0", 0.811, 0.805),
)
RECORD_READY = (
    ("Q. Exploration Record", 0.345, 0.155), ("Unlocked Exploration Records appear as rewards in Chaos.", 0.699, 0.157), ("日", 0.679, 0.273),
    ("Lv.5", 0.368, 0.330), ("LV.10", 0.467, 0.330), ("Lv. 15", 0.565, 0.330), ("Lv.20", 0.663, 0.330), ("LV.25", 0.761, 0.331), ("Lv.30", 0.860, 0.330),
    ("First Achievement Reward", 0.371, 0.418), ("Lv.12", 0.342, 0.550), ("LV.13", 0.497, 0.549), ("Lv.14", 0.655, 0.549), ("Lv.15", 0.811, 0.548),
    ("Current Exploration Archive", 0.147, 0.619), ("30", 0.359, 0.709), ("128,000", 0.501, 0.710), ("30", 0.672, 0.710), ("Lv.15", 0.147, 0.724),
    ("92/200", 0.147, 0.776),
)
# Items Obtained after the claim, its caption and Enter read as the catalog turns them.
RECORD_ITEMS = (("Items Obtained", 0.502, 0.377), ("128,000", 0.418, 0.568), ("60", 0.527, 0.567), ("点击屏幕关闭窗口", 0.501, 0.934), ("进入", 0.500, 0.977))
# The Blue Pot's Team Formation at Difficulty 1.
FORMATION = (
    ("主战员配置", 0.155, 0.045), ("0/4+", 0.962, 0.047), ("卡厄思显现", 0.759, 0.102), ("The Blue Pot", 0.744, 0.154), ("Q", 0.272, 0.239),
    ("Difficulty", 0.831, 0.214), ("1", 0.83, 0.281), ("3", 0.927, 0.294), ("推荐", 0.74, 0.376), ("Lv.5", 0.908, 0.374),
    ("Monsters That Appear", 0.763, 0.437), ("LV.5", 0.928, 0.435), ("Available Loot", 0.738, 0.607), ("First", 0.832, 0.654), ("First", 0.899, 0.654),
    ("First", 0.967, 0.654), ("200", 0.73, 0.735), ("150", 0.802, 0.736), ("400", 0.866, 0.735), ("40", 0.935, 0.735), ("30", 0.056, 0.801),
    ("等级", 0.057, 0.765), ("30", 0.27, 0.8), ("等级", 0.271, 0.765), ("20", 0.485, 0.8), ("等级", 0.484, 0.766), ("存储数据保存上限", 0.789, 0.814),
    ("100pt0", 0.946, 0.814), ("Preset", 0.142, 0.918), ("免费", 0.645, 0.912), ("Delegate4", 0.735, 0.912), ("进入", 0.945, 0.913),
)
# What no press may land near, by where it reads: within `NEAR` across and `NEAR_Y` down.
NEVER = {
    "the detail's 进入": (0.935, 0.899), "the formation's 进入": (0.945, 0.913), "Content Introduction": (0.881, 0.136),
    "the Loot card counter": (0.838, 0.049), "the counter's plus": (0.858, 0.049), "the Zero System": (0.710, 0.801),
    "an unconfirmed planet": (0.520, 0.310), "the far unconfirmed planet": (0.941, 0.309), "the lower unconfirmed planet": (0.731, 0.679),
    "the Difficulty strip's 1": (0.830, 0.281), "the Difficulty strip's 3": (0.927, 0.294), "the formation's 免费": (0.645, 0.912),
    "Delegate": (0.735, 0.912), "Preset": (0.142, 0.918), "the prompt's Escape": (0.898, 0.910), "the prompt's 进入": (0.637, 0.907),
    "the prompt's 取消": (0.369, 0.907), "Items Obtained's 进入": (0.500, 0.977),
}
NEAR, NEAR_Y = 0.03, 0.025
SWEEP = {"lobby": LOBBY_CHAOS, "hub": HUB, "map": MAP, "map without the planet": MAP_NO_PLANET, "detail": DETAIL, "detail after": DETAIL_AFTER,
         "empty record": RECORD_EMPTY, "ready record": RECORD_READY, "items": RECORD_ITEMS, "formation": FORMATION, "resume prompt": tuple(RESUME)}


def record_frame(ready):
    """Give a frame whose first card's claim icon is purple when ready, grey when not."""
    frame = np.full((HEIGHT, WIDTH, 3), 40, dtype=np.uint8)
    left, top, right, bottom = daily.RECORD_ICON
    hsv = (140, 200, 200) if ready else (0, 0, 150)
    colour = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0, 0]
    frame[int(top * HEIGHT):int(bottom * HEIGHT), int(left * WIDTH):int(right * WIDTH)] = colour
    return frame


READY_FRAME = record_frame(True)
EMPTY_FRAME = record_frame(False)


class Exploration(Daily):
    """Daily with the Exploration claim left in, every chore before it done unless a test says otherwise."""

    def setUp(self):
        super().setUp()
        for patcher in self.new_chores_left_out:
            patcher.stop()
        self.to_exploration()

    def to_exploration(self):
        steps = self.state()["steps"]
        for name in steps:
            steps[name] = daily.DONE
        steps[daily.EXPLORATION] = daily.PENDING
        self.state()["mail"] = "claimed"

    def passes(self, texts, count=1, frame=None):
        """Show a screen for `count` passes, a second apart, stopping once Daily has stopped."""
        for _ in range(count):
            if self.task.disabled:
                return
            run_pass(self.task.show(texts, frame))
            self.tick()

    def assertNeverPressed(self):
        for x, y in self.task.clicks:
            left, top, right, bottom = enter.BUTTON
            self.assertFalse(left <= x <= right and top <= y <= bottom, f"pressed in enter.BUTTON at ({x:.3f}, {y:.3f})")
            for name, (never_x, never_y) in NEVER.items():
                self.assertFalse(abs(x - never_x) < NEAR and abs(y - never_y) < NEAR_Y, f"pressed {name} at ({x:.3f}, {y:.3f})")


class TestWalk(Exploration):

    def test_the_lobby_hub_map_and_detail_each_get_their_one_press(self):
        self.passes(LOBBY_CHAOS)
        self.passes(HUB)
        self.passes(MAP)
        self.passes(DETAIL)
        self.assertPressed(daily.CHAOS_ENTRY, daily.CHAOS_CARD, daily.PLANET, daily.REWARD_INFO)
        self.assertEqual(daily.EXPLORATION, self.state()["entered"])
        self.assertNeverPressed()

    def test_reward_info_is_pressed_once_on_its_box_and_not_again_while_the_record_may_still_open(self):
        """The detail's Reward Info gets one press on its own box and none while the record may still be opening."""
        self.passes(DETAIL, count=daily.NAV_WAIT)
        self.assertPressed(daily.REWARD_INFO)

    def test_a_map_that_never_shows_the_blue_pot_ends_the_chore_by_its_back_arrow(self):
        self.passes(MAP_NO_PLANET, count=daily.PLANET_WAIT)
        self.assertEqual([], self.task.clicks)
        self.passes(MAP_NO_PLANET)
        self.assertPressed(daily.MAP_BACK)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.EXPLORATION])
        self.assertEqual(0, self.task.disabled)

    def test_the_whole_way_home_is_three_back_arrows_and_the_finish_line_names_the_claim(self):
        self.passes(LOBBY_CHAOS)
        self.passes(HUB)
        self.passes(MAP)
        self.passes(DETAIL)
        self.passes(RECORD_READY, count=daily.SETTLE + 1, frame=READY_FRAME)
        self.passes(RECORD_ITEMS)
        self.passes(RECORD_EMPTY, count=daily.SETTLE + 1, frame=EMPTY_FRAME)
        for screen in (DETAIL_AFTER, MAP, HUB, LOBBY_CHAOS):
            self.passes(screen)
        self.assertPressed(daily.CHAOS_ENTRY, daily.CHAOS_CARD, daily.PLANET, daily.REWARD_INFO, daily.RECORD_CLAIM, daily.ITEMS_CLOSE,
                           daily.RECORD_CLOSE, daily.DETAIL_BACK, daily.MAP_BACK, daily.CHAOS_BACK)
        self.assertNeverPressed()
        self.assertStopped("; Exploration rewards claimed.")


class TestRecord(Exploration):

    def setUp(self):
        super().setUp()
        self.state()["entered"] = daily.EXPLORATION

    def test_a_ready_record_gets_one_claim_then_items_obtained_closes_then_its_x(self):
        """A ready record: one claim press at (0.341, 0.806), the close of Items Obtained, then the record's X."""
        self.passes(RECORD_READY, count=daily.SETTLE + 1, frame=READY_FRAME)
        self.assertPressed(daily.RECORD_CLAIM)
        self.passes(RECORD_ITEMS)
        self.assertEqual(1, self.state()["exploration"]["claims"])
        self.passes(RECORD_EMPTY, count=daily.SETTLE + 1, frame=EMPTY_FRAME)
        self.assertPressed(daily.RECORD_CLAIM, daily.ITEMS_CLOSE, daily.RECORD_CLOSE)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.EXPLORATION])
        self.assertEqual("claimed", self.state()["exploration"]["result"])

    def test_an_empty_record_gets_only_its_x(self):
        """An empty record gets only its X: the colour check is the only thing between this panel and a claim press."""
        self.passes(RECORD_EMPTY, count=daily.SETTLE + 2, frame=EMPTY_FRAME)
        self.assertPressed(daily.RECORD_CLOSE)
        self.assertEqual(daily.DONE, self.state()["steps"][daily.EXPLORATION])
        self.assertEqual("no Exploration reward ready", daily.exploration_summary(self.state()))

    def test_the_icon_reads_ready_only_in_purple(self):
        self.task.show(RECORD_READY, READY_FRAME)
        self.assertTrue(daily.record_ready(self.task))
        self.task.show(RECORD_READY, EMPTY_FRAME)
        self.assertFalse(daily.record_ready(self.task))
        self.task.show(RECORD_READY, None)
        self.assertFalse(daily.record_ready(self.task))

    def test_the_record_waits_for_its_cards_to_draw_before_it_reads_the_icon(self):
        self.passes(RECORD_READY, count=daily.SETTLE, frame=READY_FRAME)
        self.assertEqual([], self.task.clicks)

    def test_two_claims_that_open_nothing_end_the_chore_on_the_x_without_a_stop(self):
        """The claim's limit: one retry, then the X, and Daily keeps running."""
        self.passes(RECORD_READY, count=daily.SETTLE + 1 + daily.CLAIM_WAIT, frame=READY_FRAME)
        self.passes(RECORD_READY, count=daily.CLAIM_WAIT + 1, frame=READY_FRAME)
        self.assertPressed(daily.RECORD_CLAIM, daily.RECORD_CLAIM, daily.RECORD_CLOSE)
        self.assertEqual(0, self.task.disabled)
        self.assertEqual("Exploration rewards: two Exploration claims opened nothing", daily.exploration_summary(self.state()))

    def test_off_the_chore_the_record_is_only_closed(self):
        self.state()["steps"][daily.EXPLORATION] = daily.DONE
        self.passes(RECORD_READY, count=daily.SETTLE + 1, frame=READY_FRAME)
        self.assertPressed(daily.RECORD_CLOSE)

    def test_items_obtained_counts_afresh_while_the_record_shows(self):
        self.state()["taps"][daily.ITEMS_CLOSE] = daily.TAP_LIMITS[daily.ITEMS_CLOSE]
        self.passes(RECORD_READY, count=daily.SETTLE + 1, frame=READY_FRAME)
        self.passes(RECORD_ITEMS)
        self.assertPressed(daily.RECORD_CLAIM, daily.ITEMS_CLOSE)
        self.assertEqual(0, self.task.disabled)


class TestResumePrompt(Exploration):

    def test_nothing_is_pressed_or_sent_on_the_prompt_and_daily_stops_after_its_wait(self):
        """The resume prompt gets no press and no key, and Daily stops once its wait has run out on the fake clock."""
        self.state()["entered"] = daily.EXPLORATION
        self.passes(RESUME, count=daily.RESUME_WAIT)
        self.assertEqual(0, self.task.disabled)
        self.passes(RESUME)
        self.assertEqual([], self.task.clicks)
        self.assertEqual([], self.task.keys)
        self.assertStopped("a Chaos run is still open")

    def test_the_prompt_is_never_skipped_however_long_it_shows_in_any_chore(self):
        for step in daily.STEPS:
            with self.subTest(step=step.name):
                self.task = Task()
                self.state()["entered"] = step.name
                self.passes(RESUME, count=daily.UNKNOWN_SECONDS + daily.LEAVE_SECONDS)
                self.assertEqual([], self.task.clicks)
                self.assertEqual([], self.task.keys)
                self.assertStopped("a Chaos run is still open")


class TestOrderAndSkip(Exploration):

    def test_exploration_is_the_last_step(self):
        """Exploration comes after every other chore."""
        self.assertEqual(daily.EXPLORATION, daily.STEPS[-1].name)
        self.assertEqual(daily.LATE, daily.STEPS[-2].name)

    def test_a_lobby_without_the_chaos_caption_skips_the_chore_and_finishes_with_no_trace(self):
        self.passes(LOBBY_NO_CHAOS)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Daily finished")
        self.assertNotIn("Exploration", self.task.notifications[0])

    def test_an_unknown_screen_inside_the_chore_skips_it_like_the_others(self):
        self.passes(LOBBY_CHAOS)
        self.passes(SETTINGS, count=daily.UNKNOWN_SECONDS + 1)
        self.assertEqual(daily.SKIPPED, self.state()["steps"][daily.EXPLORATION])
        self.passes(LOBBY_CHAOS)
        self.assertStopped("skipped the Exploration rewards on an unknown screen")

    def test_the_chore_is_timed_from_its_own_start_not_the_runs(self):
        self.state()["started"] -= 10 * daily.RUN_SECONDS
        self.assertFalse(daily.handle_daily_overtime(self.task))
        self.tick(daily.RUN_SECONDS - 1)
        self.assertFalse(daily.handle_daily_overtime(self.task))
        self.tick()
        self.assertTrue(daily.handle_daily_overtime(self.task))
        self.assertStopped("the Exploration claim ran for 10 minutes")

    def test_a_hold_moves_the_chores_clock_on(self):
        self.assertFalse(daily.handle_daily_overtime(self.task))
        started = self.state()["exploration"]["started"]
        self.assertFalse(daily.handle_daily_held_time(self.task))
        self.tick(50)
        setattr(self.task, daily.HELD, True)
        self.assertFalse(daily.handle_daily_held_time(self.task))
        self.assertEqual(started + 50, self.state()["exploration"]["started"])


class TestWholeDaily(Exploration):

    def test_a_whole_daily_on_a_lobby_with_the_chaos_caption_ends_with_the_exploration_step(self):
        """Every chore from the first, the Lobby reading its Chaos caption throughout, and the claim's walk last."""
        self.task = Task()
        screens = ([LOBBY, MENU, (MAIL, claim_all(lit=True)), ITEMS, (MAIL_AFTER, claim_all(lit=False)), LOBBY] + NOTHING_TO_CLAIM
                   + NO_PARK_ROUTE + [LOBBY, HUB, MAP, DETAIL] + [(RECORD_EMPTY, EMPTY_FRAME)] * (daily.SETTLE + 2) + [DETAIL_AFTER, MAP, HUB, LOBBY])
        for screen in screens:
            texts, frame = screen if isinstance(screen, tuple) and len(screen) == 2 and isinstance(screen[1], np.ndarray) else (screen, None)
            self.passes(texts, frame=frame)
        before = (daily.MENU, daily.ENVELOPE, daily.CLAIM_ALL, daily.ITEMS_CLOSE, daily.MAIL_CLOSE, daily.MENU, *NOTHING_TO_CLAIM_PRESSES,
                  *NO_PARK_ROUTE_PRESSES)
        walk = (daily.CHAOS_CARD, daily.PLANET, daily.REWARD_INFO, daily.RECORD_CLOSE, daily.DETAIL_BACK, daily.MAP_BACK, daily.CHAOS_BACK)
        clicks = self.task.clicks
        self.assertEqual(len(before) + 1 + len(walk), len(clicks), clicks)
        # This Lobby reads its Chaos caption as `日 Chaos` at (0.883, 0.440), and the press lands on that box.
        self.assertAlmostEqual(0.883, clicks[len(before)][0], delta=0.005)
        self.assertAlmostEqual(0.440, clicks[len(before)][1], delta=0.005)
        self.task.clicks = clicks[:len(before)]
        self.assertPressed(*before)
        self.task.clicks = clicks[len(before) + 1:]
        self.assertPressed(*walk)
        self.task.clicks = clicks
        self.assertNeverPressed()
        self.assertStopped("Daily finished: mail claimed; Dream Park is not running")
        self.assertIn("; no Exploration reward ready.", self.task.notifications[0])


class TestNeverPressed(Exploration):

    def run_sweep(self, setup):
        for label, texts in SWEEP.items():
            for frame in (None, READY_FRAME):
                with self.subTest(screen=label, ready=frame is not None):
                    self.task = Task()
                    self.task.config = {daily.SIM_SETTING: True}
                    setup()
                    self.passes(texts, count=daily.UNKNOWN_SECONDS + daily.LEAVE_SECONDS + 2, frame=frame)
                    self.assertNeverPressed()
                    if label == "resume prompt":
                        self.assertEqual([], self.task.clicks)
                        self.assertEqual([], self.task.keys)
                    if label == "formation":
                        self.assertEqual([], self.task.clicks)

    def test_no_screen_of_the_walk_gets_a_press_on_what_starts_or_abandons_a_run_in_any_step(self):
        """Never a press on what starts or abandons a run: in each step with every one before it done, after the claim, and once the Lobby read."""
        for index, step in enumerate(daily.STEPS):
            def setup(index=index):
                steps = self.state()["steps"]
                for earlier in daily.STEPS[:index]:
                    steps[earlier.name] = daily.DONE
                self.state()["entered"] = daily.STEPS[index].name
            with self.subTest(step=step.name):
                self.run_sweep(setup)

        def ended(home):
            def setup():
                for name in self.state()["steps"]:
                    self.state()["steps"][name] = daily.DONE
                self.state()["exploration"]["home"] = home
            return setup

        for home in (False, True):
            with self.subTest(ended=True, home=home):
                self.run_sweep(ended(home))

    def test_the_chaos_formation_gets_no_press_in_the_simulation_step(self):
        """The Simulation's formation handler declines the Chaos formation, so nothing presses its back arrow either."""
        self.task.config = {daily.SIM_SETTING: True}
        steps = self.state()["steps"]
        for name in ("mail", "activity", "achievement", "carnival", "dream_park"):
            steps[name] = daily.DONE
        steps[daily.SIM] = daily.PENDING
        self.state()["entered"] = daily.SIM
        self.task.show(FORMATION)
        self.assertTrue(daily.formation_header(self.task))
        self.assertTrue(daily.chaos_formation(self.task))
        self.assertFalse(daily.handle_daily_sim_formation(self.task))
        self.passes(FORMATION, count=daily.SIM_IDLE_SECONDS + daily.UNKNOWN_SECONDS + 2)
        self.assertEqual([], self.task.clicks)


class TestLimits(Exploration):
    """The tap limits of the walk's targets, and their recount once the screen they lead to shows."""

    def test_reward_info_that_opens_nothing_is_retried_once_then_the_chore_ends_by_the_back_arrow(self):
        self.passes(DETAIL, count=2 * daily.NAV_WAIT + 1)
        self.assertPressed(daily.REWARD_INFO, daily.REWARD_INFO, daily.DETAIL_BACK)
        self.assertEqual(0, self.task.disabled)
        self.assertIn("Reward Info did not open", daily.exploration_summary(self.state()))

    def test_a_lobby_chaos_press_the_game_ignores_stops_at_its_limit(self):
        limit = daily.TAP_LIMITS[daily.CHAOS_ENTRY]
        self.passes(LOBBY_CHAOS, count=limit + 1)
        self.assertPressed(*[daily.CHAOS_ENTRY] * limit)
        self.assertStopped(f"{daily.CHAOS_ENTRY} was pressed {limit} times")

    def test_each_walk_target_counts_afresh_once_the_screen_it_leads_to_shows(self):
        limit = daily.TAP_LIMITS[daily.CHAOS_ENTRY]
        for _ in range(limit + 1):
            self.passes(LOBBY_CHAOS)
            self.assertEqual(1, self.state()["taps"][daily.CHAOS_ENTRY])
            self.passes(HUB)
            self.assertEqual(0, self.state()["taps"][daily.CHAOS_ENTRY])
        self.assertEqual(0, self.task.disabled)

    def test_the_new_limits(self):
        for target in (daily.CHAOS_ENTRY, daily.CHAOS_CARD, daily.PLANET, daily.RECORD_CLOSE, daily.DETAIL_BACK, daily.MAP_BACK, daily.CHAOS_BACK):
            self.assertEqual(3, daily.TAP_LIMITS[target])
        self.assertEqual(2, daily.TAP_LIMITS[daily.REWARD_INFO])
        self.assertEqual(2, daily.TAP_LIMITS[daily.RECORD_CLAIM])


if __name__ == "__main__":
    unittest.main()
