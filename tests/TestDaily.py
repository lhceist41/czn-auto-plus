"""Check that Daily runs each switched-on job once, and that no job can take the rest of the day down with it.

The screen helpers and the Garden Cafe are here too, since every Daily job gets to its screen through them.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402
from ok import TaskDisabledException  # noqa: E402

from src.en import cafe  # noqa: E402
from src.en import daily  # noqa: E402
from src.en import daily_screens  # noqa: E402
from src.en.daily_screens import JobFailed  # noqa: E402
from src.en.overrides import CAFE_ORDER  # noqa: E402
from src.en.overrides import FOR_HERE  # noqa: E402
from src.en.overrides import TO_GO  # noqa: E402
from tests.fakes import FakeGame  # noqa: E402
from tests.fakes import frame_with  # noqa: E402
from tests.fakes import HOME  # noqa: E402
from tests.fakes import HEIGHT  # noqa: E402
from tests.fakes import WIDTH  # noqa: E402

# A strip of Ark City's bottom bar with and without something to claim at the cafe, and where its top left corner sits at 1080p.
BARS = {name: REPO_ROOT / "tests" / "images" / f"ark_city_bar_{name}.png" for name in ("todo", "done")}
BAR_CORNER = (440, 870)
# The page dots of a tutorial, and where their top left corner sits at 1080p.
TUTORIAL = REPO_ROOT / "tests" / "images" / "tutorial_dots.png"
TUTORIAL_CORNER = (840, 670)


def job(key, outcome, ran):
    """Build a stand-in job.

    Args:
        key: The job's setting name.
        outcome: The summary it returns, or an exception it raises.
        ran: The list its key is added to when it runs.

    Returns:
        A `Job`.
    """
    def run(task):
        ran.append(key)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return daily.Job(key, run)


class TestDailyMode(unittest.TestCase):

    def run_day(self, *outcomes, switched_off=()):
        """Run a day of stand-in jobs named "job 0", "job 1" and so on.

        Args:
            outcomes: What each job returns or raises, in order.
            switched_off: The keys of the jobs whose switch is off.

        Returns:
            A `(task, ran)` pair: the mode after its run, and the keys of the jobs that ran.
        """
        ran = []
        jobs = [job(f"job {number}", outcome, ran) for number, outcome in enumerate(outcomes)]
        task = daily.DailyMode(SimpleNamespace(scene=None), None)
        task.config = {entry.key: entry.key not in switched_off for entry in jobs}
        self.task, self.ran = task, ran
        with (mock.patch.object(daily, "JOBS", jobs), mock.patch.object(task, "disable") as self.disable,
              mock.patch.object(task, "log_error"), mock.patch.object(daily, "give_up") as self.give_up):
            task.run()
        return task, ran

    def test_one_failed_job_does_not_end_the_day(self):
        for error in (JobFailed("x"), ValueError("x")):
            with self.subTest(error=type(error).__name__):
                task, ran = self.run_day(error, "ok")
                self.assertEqual(["job 0", "job 1"], ran)
                self.assertEqual(("Failed: x", "ok"), (task.info["job 0"], task.info["job 1"]))
                self.disable.assert_called_once_with()
                self.give_up.assert_not_called()

    def test_stop_ends_the_day(self):
        with self.assertRaises(TaskDisabledException):
            self.run_day(TaskDisabledException(), "ok")
        self.assertEqual(["job 0"], self.ran)

    def test_a_job_switched_off_is_not_run(self):
        _, ran = self.run_day("ok", "ok", switched_off=("job 0",))
        self.assertEqual(["job 1"], ran)

    def test_a_day_where_nothing_worked_ends_as_failed(self):
        # Done would tell the user their claims are in. Both ways of doing nothing have to say so.
        for switched_off in ((), ("job 0",)):
            with self.subTest(switched_off=switched_off):
                self.run_day(JobFailed("x"), switched_off=switched_off)
                self.give_up.assert_called_once()


class TestScreens(unittest.TestCase):

    def test_a_counter_survives_a_misread_slash(self):
        cases = {"8/8": (8, 8), "7 / 8": (7, 8), "718": (7, 8), "0/4": (0, 4), "Policies in need of review 7/8": (7, 8), "Policy": None, "8": None}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(expected, daily_screens.count_of(text))

    def test_the_red_diamond_tells_a_claim_from_none(self):
        for name, region, expected in (("todo", daily_screens.CAFE_MARK, True), ("done", daily_screens.CAFE_MARK, False),
                                       ("todo", daily_screens.POLICY_MARK, True), ("done", daily_screens.POLICY_MARK, True)):
            with self.subTest(bar=name, region=region):
                self.assertEqual(expected, daily_screens.marked(frame_with(BARS[name], BAR_CORNER), region))

    def go_home_from(self, texts, *taps):
        """Go home from one screen and return the taps it took."""
        game = FakeGame({"home": HOME, "start": (texts, list(taps))}, "start")
        with mock.patch.object(daily_screens, "time", game):
            daily_screens.go_home(game)
        self.assertEqual("home", game.screen)
        return [point for _, point in game.taps]

    def test_a_dialog_on_the_way_home_is_answered_with_the_right_button(self):
        # Nothing else gets past the date change, so every job after the daily reset would fail. Any other dialog is cancelled, as this one
        # pays Crystals.
        dialogs = (
            ("date change", [("The date has changed. Moving to the lobby.", 0.5, 0.45), ("Confirm", 0.5, 0.80)], (0.5, 0.80)),
            ("crystals", [("Insufficient Communication Passes. Consume 100 Crystals to proceed?", 0.5, 0.45), ("Cancel", 0.347, 0.632),
                          ("Confirm", 0.666, 0.632)], (0.347, 0.632)))
        for name, texts, button in dialogs:
            with self.subTest(name):
                self.assertEqual(1, len(self.go_home_from(texts, (button, "home"))))

    def test_a_finished_operation_is_confirmed_on_the_way_home(self):
        # The last policy of the day can end one, and Back does nothing on its review.
        game = FakeGame({"review": ([("Achievement Reward", 0.651, 0.703), ("Confirm", 0.918, 0.918)], [((0.918, 0.918), "home")]), "home": HOME}, "review")
        daily_screens.go_home(game)
        self.assertEqual("home", game.screen)

    def test_a_hold_stops_the_job_without_using_up_its_wait(self):
        game = FakeGame({"map": ([("Garden Cafe", 0.444, 0.922)], [])}, "map")
        held = iter([True] * 30)

        def hold(task):
            task.sleep(1)
            return next(held, False)

        with mock.patch.object(daily_screens, "time", game), mock.patch.object(daily_screens, "handle_remote", hold):
            self.assertIsNone(daily_screens.seek_text(game, ("Nothing",), seconds=5))
        self.assertGreaterEqual(game.now, 35)

    def test_a_tutorial_is_paged_through_to_the_screen_behind_it(self):
        # A new device shows one over the cafe and the areas. Back does nothing there, so every later job would fail too.
        # Opened from the "?" instead, the last page has an X and no Confirm.
        for name, texts, button in (("tutorial", [("Confirm", 0.505, 0.911)], (0.505, 0.911)), ("help", [], daily_screens.CLOSE_HELP)):
            with self.subTest(name=name):
                game = FakeGame({
                    "first": ([("Excursion", 0.5, 0.067)], [(daily_screens.NEXT_PAGE, "last")]),
                    "last": ([("Excursion Collection", 0.5, 0.067), *texts], [(button, "area")]),
                    "area": ([("Garden Cafe", 0.444, 0.922)], []),
                }, "first")
                game.frames = dict.fromkeys(("first", "last"), frame_with(TUTORIAL, TUTORIAL_CORNER))
                daily_screens.look(game)
                self.assertEqual(("area", ["Garden Cafe"]), (game.screen, [box.name for box in game.all_texts]))

    def test_home_still_fading_in_is_not_backed_out_of(self):
        # Where Back goes on other screens, home has the button to the ID Card.
        game = FakeGame({"fading": ([("Upon the Snow", 0.85, 0.89)], []), "home": HOME}, "fading")

        def sleep(seconds):
            game.now += seconds
            game.screen = "home"

        game.sleep = sleep
        with mock.patch.object(daily_screens, "time", game):
            daily_screens.go_home(game)
        self.assertEqual([], game.taps)

    def test_the_reload_after_the_date_change_does_not_use_up_the_way_home(self):
        # The game reloads to the lobby and then shows its notices. A failed way home fails every job after it.
        game = FakeGame({
            "notice": ([("The date has changed. Moving to the lobby.", 0.5, 0.45), ("Confirm", 0.5, 0.80)], [((0.5, 0.80), "loading")]),
            "loading": ([], []),
            "login": ([("Tap to close", 0.5, 0.93)], [(daily_screens.CLOSE, "home")]),
            "home": HOME,
        }, "notice")

        def sleep(seconds):
            game.now += seconds
            if game.screen == "loading" and game.now >= 30:
                game.screen = "login"

        game.sleep = sleep
        with mock.patch.object(daily_screens, "time", game):
            daily_screens.go_home(game)
        self.assertEqual("home", game.screen)

    def test_the_screensaver_is_woken_and_not_backed_out_of(self):
        self.assertEqual([daily_screens.WAKE], self.go_home_from([], (daily_screens.WAKE, "home")))


class TestCafe(unittest.TestCase):

    def order(self, wanted, bar="todo", bottles="0/4"):
        """Run the job through a cafe that takes either order.

        Args:
            wanted: The Cafe Order setting.
            bar: Which Ark City bar is showing, "todo" or "done".
            bottles: The count of bottles held.

        Returns:
            A `(summary, screens tapped on, choices tapped)` triple.
        """
        menu = [("For Here", 0.627, 0.267), ("To Go", 0.846, 0.269), ("+80", 0.653, 0.562), ("Order", 0.736, 0.875)]
        screens = {
            "home": HOME,
            "ark city": ([("Garden Cafe", 0.444, 0.922)], [(cafe.CAFE, "cafe")]),
            "cafe": ([(bottles, 0.833, 0.048), ("Order", 0.783, 0.913)], [(cafe.ORDER, "menu")]),
            "menu": (menu, [(point, "ready") for point in cafe.CHOICES.values()]),
            "ready": (menu, [(cafe.MENU_ORDER, "items")]),
            "items": ([("Items Obtained", 0.502, 0.377), ("Tap to close the window.", 0.501, 0.935)], [(daily_screens.CLOSE, "claimed")]),
            "claimed": ([("Order", 0.783, 0.913)], []),
        }
        game = FakeGame(screens, "home", {CAFE_ORDER: wanted})
        game.frames["ark city"] = frame_with(BARS[bar], BAR_CORNER)
        # The menu's Order button turns orange, and the cafe's own carries a red diamond until the order is in.
        for screen, (left, top, right, bottom), colour in (("ready", cafe.MENU_ORDER_FILL, (30, 120, 240)), ("cafe", daily_screens.ORDER_MARK, (30, 20, 230))):
            frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
            frame[int(top * HEIGHT):int(bottom * HEIGHT), int(left * WIDTH):int(right * WIDTH)] = colour
            game.frames[screen] = frame
        with mock.patch.object(daily_screens, "time", game):
            summary = cafe.run(game)
        return summary, [screen for screen, _ in game.taps], [point for screen, point in game.taps if screen == "menu"]

    def test_the_order_set_is_the_order_made(self):
        for wanted, expected in ((FOR_HERE, "+80 Aether"), (TO_GO, "1 bottle")):
            with self.subTest(wanted=wanted):
                summary, _, chosen = self.order(wanted)
                self.assertEqual((expected, [cafe.CHOICES[wanted]]), (summary, chosen))

    def test_a_claimed_cafe_is_left_alone(self):
        summary, tapped, _ = self.order(FOR_HERE, bar="done")
        self.assertEqual((cafe.CLAIMED, ["home"]), (summary, tapped))

    def test_a_full_bottle_shelf_orders_for_here(self):
        # The game takes no fifth bottle, so the day's claim would be lost.
        _, _, chosen = self.order(TO_GO, bottles="4/4")
        self.assertEqual([cafe.CHOICES[FOR_HERE]], chosen)


if __name__ == "__main__":
    unittest.main()
