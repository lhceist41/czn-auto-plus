"""Check that Daily skips a chore it meets a screen it does not know in, presses once toward the Lobby and goes on, and stops wherever a press could do harm.

The arrow pictures are the top-left corners of saved Global client captures, x 0-172 and y 0-102 of 1080p, so they hold
the back arrow and nothing of the account. The screens are the OCR fixtures the other Daily tests use. What a skip must
never do: press anything with no chore entered, on a screen reading a word no press may touch or a dialog's button, or
while a spend awaits its outcome; press twice in one skip; send Esc on the Lobby; skip a third chore.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import daily, invest, story  # noqa: E402
from tests.TestDailyMode import (CATEGORIES_NOTHING, OPERATION_TAB, OPERATION_TAB_UNTITLED, EVENT_LIST, GUIDE_NOTHING, LOBBY, LOBBY_CARNIVAL, MAIL, MENU, SETTINGS, Daily,  # noqa: E402
                                 placed, run_pass)
from tests.TestDreamPark import FACILITIES, GREY_AFTER, LIVE_RANK6, PAGE, PARK_VIEW, RANK_AFTER, RANK_READY  # noqa: E402
from tests.TestInvest import (LIST, MAP, NO_PARTNER, NODE_01_DONE, NODE_02, PARTNERS, PROMOTED, PROMOTION_READY, STATS,  # noqa: E402
                              InvestTask)

CORNER = (0.0, 0.0, 0.09, 0.095)
UNKNOWN_STOP = "Stopped: Daily does not know this screen and pressed nothing for 30s. Go back to the Lobby, then press Start again."
# A popup Daily has never seen, with nothing on it that rules out a press.
NEW_POPUP = (("Welcome back, Captain", 0.500, 0.300), ("A new season of events has begun", 0.500, 0.450))
# 1019, the Partner List over Details, its dark arrow lit, reading `Dismantle`.
PARTNER_LIST = (
    ("Partner List ?", 0.145, 0.042), ("Level", 0.785, 0.043), ("Yvonne", 0.781, 0.115), ("Lv.1/10", 0.761, 0.218), ("Check Stats", 0.781, 0.296),
    ("等级", 0.314, 0.389), ("Lv.1", 0.752, 0.452), ("Bless Lv. 1", 0.807, 0.505), ("Partner Passives", 0.822, 0.541),
    ("Controller Additional Effect", 0.830, 0.588), ("Increase the assigned Combatant's", 0.846, 0.648), ("Defense by8%.", 0.783, 0.676),
    ("© Add Rei's partner", 0.155, 0.939), ("31/1000", 0.436, 0.934), ("Dismantle", 0.603, 0.937), ("强化", 0.785, 0.938), ("Assign", 0.939, 0.939),
)
# Dream Park's Recruit Manager as OCR read it on the frame a skip was saved from, its X not read. Esc does not close it.
RECRUIT_MANAGER = (
    ("<", 0.040, 0.045), ("16", 0.100, 0.045), ("The Superstar of the Amusement Park World", 0.323, 0.047), ("9.79M", 0.959, 0.046),
    ("Recruit Manager", 0.499, 0.137), ("Management Profit: 76 /s", 0.212, 0.262), ("Manager Info", 0.293, 0.364),
    ("Management Bonus", 0.707, 0.365), ("Mika", 0.687, 0.481), ("o Management Profit", 0.740, 0.551), ("130/5s", 0.924, 0.553),
    ("Deployment Effects", 0.628, 0.664), ("● When [Merry-Go-Round] is deployed, Management Profit +70", 0.757, 0.703),
    ("O When managing with [Renoa], +180 Management Profit", 0.740, 0.747), ("O When Amusement Park [Comfort] is 300 or higher, +200", 0.742, 0.793),
    ("Management Profit", 0.644, 0.822), ("A", 0.432, 0.863), ("Recruit", 0.500, 0.936),
)
# The X pictures are the region `POPUP_CLOSE_REGION`, x 1804-1919 and y 102-204 of 1080p, cut from that frame and from
# the Lobby, the park view and the Event's Dream Park page of the same run; the last two draw the back arrow lit.
X_CORNERS = ("daily_popup_x_recruit", "daily_popup_x_lobby", "daily_popup_x_park_view", "daily_popup_x_event_page")


def corner(name):
    """Give a frame holding one saved capture's top-left corner, black elsewhere."""
    return placed(name, CORNER)


def recruit_manager(x="daily_popup_x_recruit", arrow="daily_back_covered_recruit"):
    """Give the skip's frame of Recruit Manager as Daily matches it: its dimmed back arrow and its X, black elsewhere."""
    frame = corner(arrow)
    if x is not None:
        frame = np.maximum(frame, placed(x, daily.POPUP_CLOSE_REGION))
    return frame


class Skip(Daily):

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(daily, "logger")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = self.unknown_folder.parent.parent
        self.kept = None

    def state(self):
        """Give the run's state, and once Daily has stopped and dropped it, the state it stopped with."""
        if vars(self.task).get(daily.RUN) is None and self.task.disabled:
            self.assertIsNotNone(self.kept, "the test read no state before the stop")
            return self.kept
        self.kept = daily.run_state(self.task)
        return self.kept

    def run_screens(self, screens):
        for screen in screens:
            texts, frame = screen if isinstance(screen, tuple) and len(screen) == 2 and isinstance(screen[1], np.ndarray) else (screen, None)
            if not self.task.enabled:
                break
            run_pass(self.task.show(texts, frame))
            self.tick()

    def unknown_for(self, texts, frame=None, seconds=daily.UNKNOWN_SECONDS):
        """Show a screen for `seconds`, one pass a second, then once more, as the clock runs out."""
        self.run_screens([(texts, frame)] * seconds + [(texts, frame)] if frame is not None else [texts] * (seconds + 1))

    def entered(self, name):
        """Stand inside a chore whose entry was pressed, every chore before it done."""
        steps = self.state()["steps"]
        for step in daily.STEPS:
            if step.name == name:
                break
            steps[step.name] = daily.DONE
        self.state()["mail"] = "claimed"
        self.state()["claims"]["captain"] = "not listed"
        self.state()["entered"] = name

    def fresh_run(self):
        """Start again on a new task, with a frame folder of its own inside the test's throwaway folder."""
        self.task = type(self.task)()
        self.unknown_folder = Path(tempfile.mkdtemp(dir=self.root))
        self.kept = None

    def saved(self):
        return sorted(self.unknown_folder.iterdir()) if self.unknown_folder.exists() else []

    def assertNoPress(self):
        self.assertEqual([], self.task.clicks)
        self.assertEqual([], self.task.keys)


class TestArrow(unittest.TestCase):
    """The two arrow styles, lit, matched on the near-white pixels."""

    class Frame:
        width, height = 1920, 1080

        def __init__(self, frame):
            self.frame = frame

    def lit(self, name):
        return daily.back_arrow_lit(self.Frame(corner(name)))

    def test_both_styles_match_lit(self):
        self.assertTrue(self.lit("daily_back_light"))
        self.assertTrue(self.lit("daily_back_dark"))

    def test_an_arrow_covered_by_a_popup_does_not_match(self):
        for name in ("daily_back_covered_profit", "daily_back_covered_rank", "daily_back_covered_replenish", "daily_back_covered_rules"):
            with self.subTest(frame=name):
                self.assertFalse(self.lit(name))

    def test_matched_by_brightness_the_covered_arrows_would_match(self):
        """Negative control for the mask: on grey, the light arrow under the Profit Report, the Rank screen and the Rules dialog scores as lit."""
        for name in ("daily_back_covered_profit", "daily_back_covered_rank", "daily_back_covered_rules"):
            with self.subTest(frame=name):
                self.assertIsNotNone(story.find_icon(corner(name), daily.BACK_ARROWS[0], daily.BACK_ARROW_MATCH, daily.BACK_ARROW_REGION, story.grey))

    def test_the_lobby_does_not_match_and_account_info_does(self):
        self.assertFalse(self.lit("daily_back_lobby"))
        self.assertTrue(self.lit("daily_back_account_info"))

    def test_no_frame_matches_nothing(self):
        self.assertFalse(daily.back_arrow_lit(self.Frame(None)))


class TestPopupX(unittest.TestCase):
    """The X of a popup Esc does not close, matched on the near-white pixels in the top-right region only."""

    def find(self, frame, region=daily.POPUP_CLOSE_REGION):
        return daily.find_icon(frame, daily.POPUP_CLOSE_IMAGE, daily.POPUP_CLOSE_MATCH, region)

    def test_the_x_matches_on_recruit_manager_at_its_x(self):
        point = self.find(recruit_manager())
        self.assertIsNotNone(point)
        self.assertAlmostEqual(0.976, point[0], delta=0.003)
        self.assertAlmostEqual(0.137, point[1], delta=0.003)

    def test_the_lobby_the_park_view_and_a_page_with_a_lit_arrow_do_not_match(self):
        for name in X_CORNERS[1:]:
            with self.subTest(corner=name):
                self.assertIsNone(self.find(placed(name, daily.POPUP_CLOSE_REGION)))

    def test_the_x_outside_the_region_does_not_match(self):
        """Toward where the Notice board's, the Mail popup's and the attendance popup's X sit, and up toward the Menu."""
        for where, region in (("left", (0.90, 0.095, 0.96, 0.19)), ("up", (0.94, 0.03, 1.0, 0.125))):
            with self.subTest(where=where):
                frame = placed("daily_popup_x_recruit", region)
                self.assertIsNotNone(self.find(frame, (0.0, 0.0, 1.0, 1.0)))
                self.assertIsNone(self.find(frame))

    def test_matched_by_brightness_the_park_view_would_score_higher(self):
        """Negative control for the mask: on grey, the park view scores above what the white mask gives it."""
        def score(frame, mask):
            patch = story.patch_of(frame, daily.POPUP_CLOSE_REGION)
            template = story.icon_template(daily.POPUP_CLOSE_IMAGE, frame.shape[0], mask)
            return cv2.minMaxLoc(cv2.matchTemplate(mask(patch), template, cv2.TM_CCOEFF_NORMED))[1]
        frame = placed("daily_popup_x_park_view", daily.POPUP_CLOSE_REGION)
        self.assertLess(score(frame, story.white_mask), daily.POPUP_CLOSE_MATCH / 2)
        self.assertGreater(score(frame, story.grey), score(frame, story.white_mask))


class TestSkip(Skip):

    def test_a_skip_on_the_activity_window_presses_its_x_not_esc_and_the_run_goes_on(self):
        """Esc does nothing on the Activity window; with its title unread but its pane read, the skip closes it by its X."""
        self.entered("activity")
        self.state()["entered"] = None
        self.run_screens([MENU])
        self.state()["entered"] = "activity"
        self.unknown_for(OPERATION_TAB_UNTITLED)
        self.assertEqual([], self.task.keys)
        self.assertPressed(daily.ACTIVITY, daily.ACTIVITY_CLOSE)
        self.assertEqual(daily.SKIPPED, self.state()["steps"]["activity"])
        self.run_screens([LOBBY])
        self.assertIsNone(self.state()["leaving"])
        self.assertEqual(0, self.task.disabled)

    def test_the_skips_x_is_pressed_once_while_the_titled_window_shows_within_the_settle_time(self):
        self.entered("activity")
        self.state()["entered"] = None
        self.run_screens([MENU])
        self.state()["entered"] = "activity"
        self.unknown_for(OPERATION_TAB_UNTITLED)
        before = len(self.task.clicks)
        self.run_screens([OPERATION_TAB])
        self.assertEqual(before, len(self.task.clicks))
        self.assertEqual(1, sum(1 for click in self.task.clicks if abs(click[0] - 0.94) < 0.005 and abs(click[1] - 0.115) < 0.005))

    def test_negative_control_an_unknown_screen_that_is_not_the_activity_window_still_gets_esc(self):
        self.entered("activity")
        self.unknown_for(NEW_POPUP)
        self.assertEqual(["esc"], self.task.keys)

    def test_an_unknown_popup_in_activity_skips_it_with_one_esc_and_the_window_is_closed_on_the_way_home(self):
        """For Activity: entered from the menu, the popup gets Esc, the Activity window its X, the Lobby the next chore's Menu."""
        self.entered("activity")
        self.state()["entered"] = None
        self.run_screens([MENU])
        self.unknown_for(NEW_POPUP)
        self.assertEqual(["esc"], self.task.keys)
        self.assertEqual(daily.SKIPPED, self.state()["steps"]["activity"])
        self.run_screens([GUIDE_NOTHING, LOBBY])
        self.assertPressed(daily.ACTIVITY, daily.ACTIVITY_CLOSE, daily.MENU)
        self.assertIsNone(self.state()["leaving"])
        self.assertEqual("achievement", daily.pending_step(self.task).name)
        self.assertEqual(0, self.task.disabled)
        self.assertNothingForbidden()

    def test_a_skip_in_facilities_goes_home_by_the_parks_own_back_arrows_then_runs_the_next_chore(self):
        """For the park: Facilities, park view, event page and Event list each left by their own back arrow."""
        self.to_park()
        self.run_screens([MENU])
        self.assertEqual(daily.PARK, self.state()["entered"])
        self.unknown_for(NEW_POPUP)
        self.run_screens([FACILITIES, PARK_VIEW, PAGE, EVENT_LIST, LOBBY])
        self.assertPressed(daily.EVENT, daily.PANEL_CLOSE, daily.PARK_LEAVE, daily.PAGE_LEAVE, daily.EVENT_LEAVE)
        self.assertEqual(["esc"], self.task.keys)
        self.assertStopped("Daily finished: mail claimed; Dream Park skipped; ")
        self.assertIn("skipped the Dream Park visit on an unknown screen (its frame was not saved)", self.task.notifications[0])

    def test_a_skipped_mail_reads_as_skipped_and_its_popup_is_closed(self):
        self.run_screens([LOBBY, MENU])
        self.assertEqual("mail", self.state()["entered"])
        self.unknown_for(NEW_POPUP)
        self.run_screens([MAIL])
        self.assertPressed(daily.MENU, daily.ENVELOPE, daily.MAIL_CLOSE)
        self.finish_chores()
        self.state()["steps"]["mail"], self.state()["mail"] = daily.SKIPPED, None
        self.run_screens([LOBBY])
        self.assertStopped("Daily finished: mail skipped;")
        self.assertNotIn("no mail to claim", self.task.notifications[0])

    def test_a_skipped_park_visit_reads_as_skipped_on_the_finish_line(self):
        self.finish_chores()
        self.state()["steps"][daily.PARK] = daily.SKIPPED
        self.state()["skips"].append((daily.PARK, None))
        self.run_screens([LOBBY])
        self.assertStopped("Daily finished: mail claimed; Dream Park skipped; Activity: ")
        self.assertNotIn("Dream Park:", self.task.notifications[0])
        self.assertIn("skipped the Dream Park visit on an unknown screen (its frame was not saved)", self.task.notifications[0])

    def test_a_park_visit_that_ran_keeps_its_counts_on_the_finish_line(self):
        self.finish_chores()
        self.state()["park"]["upgrades"] = 2
        self.run_screens([LOBBY])
        self.assertStopped("Daily finished: mail claimed; Dream Park: 2 upgrades, 0 achievement claims; Activity: ")
        self.assertNotIn("Dream Park skipped", self.task.notifications[0])

    def test_the_skip_saves_its_frame_named_by_the_chore_and_the_finish_line_names_it(self):
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        frame[500:600, 800:1000] = (0, 0, 200)
        self.entered("achievement")
        self.unknown_for(NEW_POPUP, frame)
        saved = self.saved()
        self.assertEqual(1, len(saved), saved)
        self.assertRegex(saved[0].name, r"^\d{4}-\d{2}-\d{2}_\d{6}_achievement\.png$")
        self.assertEqual([("achievement", saved[0])], self.state()["skips"])
        self.state()["steps"]["carnival"] = self.state()["steps"][daily.PARK] = self.state()["steps"][daily.INVEST] = daily.DONE
        self.run_screens([LOBBY])
        message = self.task.notifications[0]
        self.assertIn("Achievements: skipped", message)
        self.assertIn(f"skipped the achievements on an unknown screen (frame {saved[0]})", message)

    def test_a_failed_frame_save_still_skips_and_says_so(self):
        self.entered("activity")
        with mock.patch.object(Path, "write_bytes", side_effect=OSError("disk full")):
            self.unknown_for(NEW_POPUP, np.zeros((1080, 1920, 3), dtype=np.uint8))
        self.assertEqual(daily.SKIPPED, self.state()["steps"]["activity"])
        self.assertEqual([("activity", None)], self.state()["skips"])
        self.assertEqual(["esc"], self.task.keys)
        self.assertIn("its frame was not saved", daily.skipped_words(self.task))

    def test_a_lit_arrow_gets_the_one_press_at_the_back_point_and_no_esc(self):
        """One press, through `press`, at `BACK`."""
        self.entered("achievement")
        self.unknown_for(NEW_POPUP, corner("daily_back_light"))
        self.assertPressed(daily.ESCAPE_BACK)
        self.assertIn(f"pressing {daily.ESCAPE_BACK}", self.task.logged)
        self.assertEqual([], self.task.keys)
        self.assertEqual(0, self.task.disabled)

    def test_a_second_skip_in_the_same_run_gets_its_own_arrow_press(self):
        """The skip's presses count afresh for each skip; the Lobby between them closes the first."""
        self.entered("achievement")
        self.unknown_for(NEW_POPUP, corner("daily_back_light"))
        self.run_screens([LOBBY_CARNIVAL])
        self.assertEqual("carnival", self.state()["entered"])
        self.unknown_for(NEW_POPUP, corner("daily_back_light"))
        self.assertPressed(daily.ESCAPE_BACK, daily.CARNIVAL_BANNER, daily.ESCAPE_BACK)
        self.assertEqual(0, self.task.disabled)
        self.assertEqual([("achievement", self.saved()[0]), ("carnival", self.saved()[1])], self.state()["skips"])

    def test_the_partner_list_reading_dismantle_gets_only_the_back_arrow(self):
        """Daily's invest step entered, the Partner List slid over Details."""
        self.task = InvestTask(("Mei Lin",))
        self.entered(daily.INVEST)
        self.state()["entered"] = None
        with mock.patch.object(invest, "GOALS_FILE", os.path.join(tempfile.mkdtemp(dir=self.root), "goals.json")):
            self.run_screens([LOBBY])
            self.unknown_for(PARTNER_LIST, corner("daily_back_partner_list"))
        self.assertPressed(daily.INVEST_ENTRY, daily.ESCAPE_BACK)
        self.assertEqual([], self.task.keys)
        self.assertEqual(daily.SKIPPED, self.state()["steps"][daily.INVEST])

    def test_one_unknown_frame_long_after_the_skip_does_not_stop_the_run(self):
        """The way home counts unknown frames in a row, as before the skip."""
        self.entered("activity")
        self.unknown_for(NEW_POPUP)
        self.run_screens([GUIDE_NOTHING])
        self.tick(daily.LEAVE_SECONDS + 1)
        self.run_screens([NEW_POPUP])
        self.assertEqual(0, self.task.disabled)

    def test_an_unknown_screen_that_stays_on_the_way_home_stops_naming_the_skip(self):
        """No second press and no second skip inside one way home."""
        frame = np.full((1080, 1920, 3), 40, dtype=np.uint8)
        self.entered("activity")
        self.unknown_for(NEW_POPUP, frame)
        self.tick()
        self.unknown_for(NEW_POPUP, frame, seconds=daily.LEAVE_SECONDS)
        self.assertEqual(["esc"], self.task.keys)
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Stopped: Daily skipped the Activity rewards on a screen it does not know and could not get back to the Lobby.")
        self.assertIn("Before this, Daily skipped the Activity rewards on an unknown screen", self.task.notifications[0])
        self.assertEqual(2, len(self.saved()))

    def test_a_chore_entered_from_the_menu_on_the_way_home_gets_no_second_press(self):
        """Only the Lobby closes the way home: a chore the menu enters on it does not."""
        self.entered("activity")
        self.state()["entered"] = None
        self.run_screens([MENU])
        self.unknown_for(NEW_POPUP)
        self.run_screens([MENU])
        self.assertEqual("achievement", self.state()["entered"])
        self.unknown_for(NEW_POPUP, seconds=daily.LEAVE_SECONDS)
        self.assertEqual(["esc"], self.task.keys)
        self.assertStopped("Stopped: Daily skipped the Activity rewards on a screen it does not know and could not get back to the Lobby.")

    def test_the_screen_gets_the_whole_leave_time_after_the_skip(self):
        self.entered("activity")
        self.unknown_for(NEW_POPUP)
        self.unknown_for(NEW_POPUP, seconds=daily.LEAVE_SECONDS - 3)
        self.assertEqual(0, self.task.disabled)

    def test_a_third_skip_stops_instead(self):
        self.entered("carnival")
        self.state()["skips"] = [("activity", None), ("achievement", None)]
        self.state()["steps"]["activity"] = self.state()["steps"]["achievement"] = daily.SKIPPED
        self.unknown_for(NEW_POPUP)
        self.assertNoPress()
        self.assertStopped(UNKNOWN_STOP)
        self.assertIn("Before this, Daily skipped the Activity rewards", self.task.notifications[0])
        self.assertEqual(daily.PENDING, self.state()["steps"]["carnival"])

    def test_a_skip_clears_the_claim_awaiting_its_outcome(self):
        """The next chore's first claim screen must not count the stale press as one that opened nothing."""
        self.entered("activity")
        self.state()["claims"]["pending"] = ("guide", self.clock.now, None)
        self.state()["claims"]["recount"] = ("milestone", 2)
        self.clock.now += daily.CLAIM_WAIT
        self.unknown_for(NEW_POPUP)
        self.assertIsNone(self.state()["claims"]["pending"])
        self.assertIsNone(self.state()["claims"]["recount"])
        self.run_screens([LOBBY, MENU] + [CATEGORIES_NOTHING[0]] * 3)
        self.assertEqual(0, self.state()["claims"]["misses"])

    def test_graphic_settings_after_the_skips_esc_is_closed_on_its_x(self):
        """Esc on the Lobby opens Graphic Settings; its X closes it with nothing changed. A slow close is waited on."""
        self.entered("activity")
        self.unknown_for(NEW_POPUP)
        self.run_screens([SETTINGS, SETTINGS, LOBBY])
        self.assertPressed(daily.GRAPHICS_CLOSE, daily.MENU)
        self.assertEqual(["esc"], self.task.keys)
        self.assertEqual(0, self.task.disabled)

    def test_graphic_settings_without_the_skips_esc_stays_unknown(self):
        self.entered("activity")
        self.unknown_for(NEW_POPUP, corner("daily_back_light"))
        self.run_screens([SETTINGS] * 3)
        self.assertPressed(daily.ESCAPE_BACK)


class TestSkipOnRecruitManager(Skip):
    """A skip on a park popup that ignores Esc closes it by its X and walks home by the park's own back arrows."""

    def to_recruit_manager(self):
        self.to_park()
        self.run_screens([MENU])
        self.assertEqual(daily.PARK, self.state()["entered"])

    def test_the_skip_presses_the_x_once_and_goes_home(self):
        self.to_recruit_manager()
        self.unknown_for(RECRUIT_MANAGER, recruit_manager())
        self.assertPressed(daily.EVENT, daily.POPUP_CLOSE)
        self.assertIn(f"pressing {daily.POPUP_CLOSE}", self.task.logged)
        self.assertEqual([], self.task.keys)
        self.assertFalse(self.state()["leaving"]["esc"])
        self.run_screens([PARK_VIEW, PAGE, EVENT_LIST, LOBBY])
        self.assertPressed(daily.EVENT, daily.POPUP_CLOSE, daily.PARK_LEAVE, daily.PAGE_LEAVE, daily.EVENT_LEAVE)
        self.assertStopped("Daily finished: mail claimed; Dream Park skipped; ")
        self.assertNothingForbidden()

    def test_without_the_x_the_skip_sends_esc_as_before(self):
        self.to_recruit_manager()
        self.unknown_for(RECRUIT_MANAGER, recruit_manager(x=None))
        self.assertPressed(daily.EVENT)
        self.assertEqual(["esc"], self.task.keys)
        self.assertTrue(self.state()["leaving"]["esc"])

    def test_a_lit_arrow_is_pressed_instead_of_the_x(self):
        self.to_recruit_manager()
        self.unknown_for(RECRUIT_MANAGER, recruit_manager(arrow="daily_back_light"))
        self.assertPressed(daily.EVENT, daily.ESCAPE_BACK)
        self.assertEqual([], self.task.keys)

    def test_a_frame_reading_as_the_lobby_gets_no_x(self):
        self.entered("activity")
        self.state()["unknown_since"] = self.clock.now - daily.UNKNOWN_SECONDS
        self.assertTrue(daily.handle_daily_unknown_screen(self.task.show(LOBBY, recruit_manager())))
        self.assertNoPress()
        self.assertEqual(daily.SKIPPED, self.state()["steps"]["activity"])

    def test_a_dialogs_button_stops_with_the_x_unpressed(self):
        self.to_recruit_manager()
        self.unknown_for(RECRUIT_MANAGER + (("Confirm", 0.65, 0.72),), recruit_manager())
        self.assertPressed(daily.EVENT)
        self.assertEqual([], self.task.keys)
        self.assertStopped(UNKNOWN_STOP)

    def test_a_popup_still_open_after_the_x_gets_no_second_press_and_stops(self):
        self.to_recruit_manager()
        self.unknown_for(RECRUIT_MANAGER, recruit_manager())
        self.tick()
        self.unknown_for(RECRUIT_MANAGER, recruit_manager(), seconds=daily.LEAVE_SECONDS)
        self.assertPressed(daily.EVENT, daily.POPUP_CLOSE)
        self.assertEqual([], self.task.keys)
        self.assertStopped("Stopped: Daily skipped the Dream Park visit on a screen it does not know and could not get back to the Lobby.")

    def test_a_second_skip_gets_its_own_x(self):
        """The X counts afresh for each skip, as the other skip presses do."""
        self.to_recruit_manager()
        self.unknown_for(RECRUIT_MANAGER, recruit_manager())
        self.run_screens([PARK_VIEW, PAGE, EVENT_LIST])
        # As the Lobby ends the way home, ahead of a chore that leaves Daily on another such popup.
        self.state()["leaving"] = None
        self.state()["steps"]["activity"] = daily.PENDING
        self.state()["entered"] = "activity"
        self.unknown_for(NEW_POPUP, recruit_manager())
        self.assertEqual(2, sum(1 for x, y in self.task.clicks if abs(x - 0.976) < 0.005 and abs(y - 0.137) < 0.005))
        self.assertEqual(0, self.task.disabled)


class TestNoEscOnTheLobby(Skip):

    def test_a_frame_reading_as_the_lobby_gets_no_esc(self):
        """Reached by the menu's own unknown case: the menu and the Lobby read on one frame.

        The Lobby's own Rescue rules out no skip, so with it read or not, the chore is skipped and the Lobby gets no Esc.
        """
        for name, texts, stopped in (("with Rescue", LOBBY, 0), ("Rescue not read", tuple(box for box in LOBBY if box[0] != "营救"), 0)):
            with self.subTest(lobby=name):
                self.fresh_run()
                self.entered("activity")
                self.state()["unknown_since"] = self.clock.now - daily.UNKNOWN_SECONDS
                with mock.patch.object(daily, "UNKNOWN_FOLDER", self.unknown_folder):
                    self.assertTrue(daily.handle_daily_unknown_screen(self.task.show(texts)))
                self.assertNoPress()
                self.assertEqual(stopped, self.task.disabled)
                if not stopped:
                    self.assertEqual(daily.SKIPPED, self.state()["steps"]["activity"])

    def test_a_frame_that_reads_nothing_gets_no_esc(self):
        """It may be the faded Lobby, whose scene did not match."""
        self.entered("activity")
        self.unknown_for(())
        self.assertNoPress()
        self.assertEqual(daily.SKIPPED, self.state()["steps"]["activity"])

    def test_negative_control_the_same_skip_on_a_popup_sends_esc(self):
        self.entered("activity")
        self.state()["unknown_since"] = self.clock.now - daily.UNKNOWN_SECONDS
        self.assertTrue(daily.handle_daily_unknown_screen(self.task.show(NEW_POPUP)))
        self.assertEqual(["esc"], self.task.keys)


class TestHardStops(Skip):
    """Every sign stops as before the skip existed: nothing pressed, nothing skipped, the frame saved."""

    FRAME = np.full((1080, 1920, 3), 40, dtype=np.uint8)

    def assertHardStop(self, step="activity"):
        self.assertNoPress()
        self.assertStopped(UNKNOWN_STOP)
        self.assertEqual(daily.PENDING, self.state()["steps"][step])
        self.assertEqual([], self.state()["skips"])
        self.assertEqual(1, len(self.saved()))

    def test_a_word_no_press_may_touch_anywhere_stops(self):
        for word in ("Shop", "Delete read mail", "Spend 1600 Crystals", "US$4.99", "营救", "Purchase"):
            with self.subTest(word=word):
                self.fresh_run()
                with mock.patch.object(daily, "UNKNOWN_FOLDER", self.unknown_folder):
                    self.entered("activity")
                    self.unknown_for(NEW_POPUP + ((word, 0.3, 0.9),), corner("daily_back_light"))
                self.assertHardStop()

    def test_a_dialogs_button_or_replenish_stops(self):
        for word in ("确认", "取消", "Confirm", "Cancel", "进入", "Enter", "Replenish Materials"):
            with self.subTest(word=word):
                self.fresh_run()
                with mock.patch.object(daily, "UNKNOWN_FOLDER", self.unknown_folder):
                    self.entered("activity")
                    self.unknown_for(NEW_POPUP + ((word, 0.65, 0.72),), self.FRAME)
                self.assertHardStop()

    def test_enter_amusement_park_behind_a_popup_is_no_dialog(self):
        """The event page's own button reads `Enter` inside a longer caption."""
        self.to_park()
        self.state()["entered"] = daily.PARK
        self.unknown_for(NEW_POPUP + (("Enter Amusement Park", 0.775, 0.901),))
        self.assertEqual(["esc"], self.task.keys)
        self.assertEqual(daily.SKIPPED, self.state()["steps"][daily.PARK])

    def test_a_spend_awaiting_its_outcome_stops(self):
        markers = {"invest spend": lambda s: s["invest"].update(spend={"action": "promotion", "signature": (), "at": 0}),
                   "ride upgrade": lambda s: s["park"].update(pending=("Tagada", 3)), "Rank Up": lambda s: s["park"].update(rank_pressed=1.0),
                   "park skill": lambda s: s["park"].update(skill_pending=("AI Automation", 1))}
        for name, mark in markers.items():
            with self.subTest(marker=name):
                self.fresh_run()
                with mock.patch.object(daily, "UNKNOWN_FOLDER", self.unknown_folder):
                    self.to_park()
                    self.state()["entered"] = daily.PARK
                    mark(self.state())
                    self.unknown_for(NEW_POPUP, self.FRAME)
                self.assertHardStop(daily.PARK)

    def test_a_rank_up_whose_screen_was_closed_no_longer_holds_a_skip_back(self):
        """Rank Up, its result never shown, the grey pill and the X past its wait, then a popup in the park: the park is skipped.
        Negative control: the stamp put back as it was before the X, the same popup stops."""
        for kept in (False, True):
            with self.subTest(kept=kept):
                self.fresh_run()
                with mock.patch.object(daily, "UNKNOWN_FOLDER", self.unknown_folder):
                    self.to_park()
                    self.state()["entered"] = daily.PARK
                    self.run_screens([(RANK_READY, LIVE_RANK6)] + [(RANK_AFTER, GREY_AFTER)] * daily.RANK_WAIT)
                    self.assertEqual(2, len(self.task.clicks))
                    self.assertIsNone(self.state()["park"]["rank_pressed"])
                    if kept:
                        self.state()["park"]["rank_pressed"] = 1.0
                    self.task.clicks.clear()
                    self.unknown_for(NEW_POPUP, self.FRAME)
                if kept:
                    self.assertHardStop(daily.PARK)
                else:
                    self.assertEqual(daily.SKIPPED, self.state()["steps"][daily.PARK])

    def test_no_chore_entered_stops_with_nothing_pressed(self):
        """A start on a screen none of Daily's, its arrow lit."""
        self.state()
        self.unknown_for(NEW_POPUP, corner("daily_back_light"))
        self.assertHardStop("mail")

    def test_between_two_chores_nothing_is_skipped(self):
        """The Activity window closed on its X, a new popup before the menu's next entry: Achievement is still to run."""
        self.entered("activity")
        daily.finish_step(self.task, "activity")
        self.assertIsNone(self.state()["entered"])
        self.unknown_for(NEW_POPUP, self.FRAME)
        self.assertHardStop("achievement")

    def test_an_entered_chore_already_done_is_not_skipped(self):
        """A chore counted done some other way than `finish_step` still keeps its result."""
        self.entered("activity")
        self.state()["steps"]["activity"] = daily.DONE
        self.unknown_for(NEW_POPUP, self.FRAME)
        self.assertHardStop("achievement")
        self.assertEqual(daily.DONE, self.state()["steps"]["activity"])

    def test_an_invest_step_whose_goal_units_are_all_visited_is_no_longer_skipped(self):
        """`end_invest` is on the Combatant List; the step turns done only on the Lobby."""
        self.task = InvestTask(("Mei Lin",))
        self.entered(daily.INVEST)
        daily.invest_goals(self.task)
        with mock.patch.object(invest, "write_goals"):
            daily.end_invest(self.task)
        self.unknown_for(NEW_POPUP, self.FRAME)
        self.assertHardStop(daily.INVEST)


class TestSkippedInvest(Skip):
    """With the invest step skipped, each of its screens is left by its own way out, and nothing else is pressed."""

    def setUp(self):
        super().setUp()
        self.task = InvestTask(("Mei Lin",))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.goals_file = os.path.join(folder.name, "goals.json")
        patcher = mock.patch.object(invest, "GOALS_FILE", self.goals_file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def skipped(self):
        self.entered(daily.INVEST)
        daily.invest_goals(self.task)
        self.state()["steps"][daily.INVEST] = daily.SKIPPED
        self.state()["entered"] = None

    def test_each_screen_gets_its_own_way_out(self):
        screens = {"list": (LIST, daily.LIST_LEAVE), "stats": (STATS, daily.DETAILS_LEAVE), "partners": (PARTNERS, daily.DETAILS_LEAVE),
                   "no partner": (NO_PARTNER, daily.DETAILS_LEAVE), "map": (MAP, daily.DETAILS_LEAVE),
                   "promotion": (PROMOTION_READY, daily.PANEL_LEAVE), "node": (NODE_02, daily.NODE_LEAVE),
                   "done node": (NODE_01_DONE, daily.NODE_LEAVE), "card": (PROMOTED, daily.RESULT_CLOSE)}
        for visit in ("no visit", "a checked visit at node 02"):
            for name, (screen, target) in screens.items():
                with self.subTest(screen=name, visit=visit):
                    self.task = InvestTask(("Mei Lin",))
                    self.skipped()
                    if visit != "no visit":
                        # Stronger than a real skip leaves it, since every unknown frame drops the check: the leave
                        # must not rest on that.
                        under_way = daily.invest_state(self.task)["visit"] = daily.new_visit("Mei Lin", 0)
                        under_way.update(checked=True, arrived=True, phase=daily.TO_POTENTIAL, node="02", below_cap=False)
                    self.assertTrue(run_pass(self.task.show(screen)))
                    self.assertPressed(target)
                    self.assertEqual(0, self.task.disabled)

    def test_while_another_chore_is_pending_the_same_screens_get_nothing(self):
        for screen in (LIST, STATS, PARTNERS, NO_PARTNER, MAP, PROMOTION_READY, NODE_02, NODE_01_DONE, PROMOTED):
            with self.subTest(screen=screen[0][0]):
                self.task = InvestTask(("Mei Lin",))
                self.entered("activity")
                self.state()["unknown_since"] = self.clock.now
                run_pass(self.task.show(screen))
                self.assertNoPress()

    def test_an_invest_skip_writes_the_goal_file_with_the_visit_under_way_read_in_part(self):
        self.entered(daily.INVEST)
        inv = daily.invest_state(self.task)
        daily.invest_goals(self.task)
        inv["visit"] = daily.new_visit("Mei Lin", 0)
        inv["visit"]["arrived"] = True
        self.unknown_for(NEW_POPUP)
        with open(self.goals_file, encoding="utf-8") as file:
            units = {row["unit"]: row["read"] for row in json.load(file)["units"]}
        self.assertEqual({"Mei Lin": invest.PARTIAL}, units)
        self.assertIn(f"{invest.GOALS_FILE} holds what was read before the skip", daily.skipped_words(self.task))


class TestTutorialFirst(Skip):

    def test_the_pill_on_graphic_settings_stops_before_its_x(self):
        self.entered("activity")
        self.unknown_for(NEW_POPUP)
        self.run_screens([SETTINGS + (("Skip Tutorial", 0.879, 0.055),)])
        self.assertEqual([], self.task.clicks)
        self.assertStopped("Skip Tutorial shows")


if __name__ == "__main__":
    unittest.main()
