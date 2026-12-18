"""Check that the Daily mode loaded is this fork's own, and upstream's screen helpers and Garden Cafe that come with it.

Upstream's Daily jobs stay in the tree unused, so these test them on their own.
"""

import ast
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402

from src.config import config  # noqa: E402
from src.en import cafe  # noqa: E402
from src.en import daily  # noqa: E402
from src.en import daily_screens  # noqa: E402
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


# Upstream's Daily jobs, whose taps go straight to the game rather than through this fork's `press` and its refusals.
UPSTREAM_JOBS = {"cafe", "daily_screens", "excursion_map", "excursions", "objectives", "policy"}


class TestDailyMode(unittest.TestCase):
    """Both forks register `src.en.daily`'s `DailyMode`, so a merge decides which Daily a player gets."""

    def test_the_daily_mode_is_this_forks_own(self):
        self.assertIn(["src.en.daily", "DailyMode"], config["trigger_tasks"])
        self.assertFalse(hasattr(daily, "JOBS"), "upstream's job list")
        self.assertTrue({"mail", "dream_park", "policies"} <= {step.name for step in daily.STEPS})

    def test_none_of_upstreams_daily_jobs_is_imported_by_it(self):
        tree = ast.parse(Path(daily.__file__).read_text(encoding="utf-8"))
        imported = {alias.name.rsplit(".", 1)[-1] for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                    for alias in node.names}
        imported |= {node.module.rsplit(".", 1)[-1] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
        self.assertEqual(set(), UPSTREAM_JOBS & imported)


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
