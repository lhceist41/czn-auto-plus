"""Check that the people on an Ark City map are found and read off real pixels, and that visits go to the right ones.

The map is a crop of a live capture, read with the OCR engine the app ships.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np
from onnxocr.onnx_paddleocr import ONNXPaddleOcr

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import daily_screens  # noqa: E402
from src.en import excursion_map  # noqa: E402
from src.en import excursions  # noqa: E402
from src.en.daily_screens import Count  # noqa: E402
from src.en.excursion_map import Person  # noqa: E402
from src.en.excursion_map import TARGET  # noqa: E402
from tests.fakes import FakeGame  # noqa: E402

# Four pins from the Academy, one with a 17 and one with pink hair, and the crop's top-left corner in the 1080p capture.
PINS = REPO_ROOT / "tests" / "images" / "excursion_pins.png"
CORNER = (160, 330)
# Each pin's portrait as 1080p pixels, with the number in its heart.
PEOPLE = {(227, 477): 15, (301, 393): 18, (542, 485): 15, (843, 440): 17}
# A pin with a 21 at the top of the Administrative District, dimmed by the header's shade, and the crop's top-left corner likewise.
SHADED_PIN = REPO_ROOT / "tests" / "images" / "shaded_pin.png"
SHADED_CORNER = (1090, 50)
# A pin with a 16 that OCR reads as 1 at the first zoom, and the crop's top-left corner likewise.
MISREAD_PIN = REPO_ROOT / "tests" / "images" / "misread_pin.png"
MISREAD_CORNER = (1290, 150)
# The Excursion screen's "0/6", whose 0 is a dim red, and the crop's top-left corner in the 1080p capture.
NO_PASSES = REPO_ROOT / "tests" / "images" / "no_passes.png"
NO_PASSES_CORNER = (1708, 918)
# Ark City's bottom bar, which its areas draw too, and the Excursion screen's button and passes.
BAR = ("Garden Cafe", 0.444, 0.922)
SPEND = ("Spend Time Together", 0.797, 0.888)
CANCEL, CONFIRM = (0.348, 0.631), (0.666, 0.629)


class MapTask:
    """Just enough of a task to read a map with the real OCR engine."""

    engine = ONNXPaddleOcr(use_angle_cls=False, use_openvino=False)

    def __init__(self, height, image=PINS, corner=CORNER):
        """Draw a crop where it sat on an otherwise empty screen.

        Args:
            height: The capture's height in pixels.
            image: The crop's file.
            corner: The crop's top-left corner in the 1080p capture.
        """
        crop = cv2.imread(str(image))
        self.frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        left, top = corner
        self.frame[top:top + crop.shape[0], left:left + crop.shape[1]] = crop
        self.all_texts = []
        if height != 1080:
            self.frame = cv2.resize(self.frame, (height * 16 // 9, height), interpolation=cv2.INTER_AREA)

    def ocr(self, x, y, to_x, to_y, frame, frame_processor):
        """Read part of a frame the way `task.ocr` does."""
        height, width = frame.shape[:2]
        image = frame_processor(frame[round(y * height):round(to_y * height), round(x * width):round(to_x * width)])
        return [SimpleNamespace(name=text, x=corners[0][0]) for corners, (text, _) in self.engine.ocr(image, cls=False)[0] or []]


class TestMap(unittest.TestCase):

    def test_every_person_is_read_at_either_size(self):
        # Plain OCR drops the 17, and an emulator can run at 720p. A wrong number sends a pass to the wrong person.
        for height in (1080, 720):
            with self.subTest(height=height):
                found = excursion_map.people(MapTask(height))
                self.assertEqual(len(PEOPLE), len(found))
                for (x, y), level in PEOPLE.items():
                    near = [person.level for person in found if abs(person.tap[0] - x / 1920) < 0.02 and abs(person.tap[1] - y / 1080) < 0.03]
                    self.assertEqual([level], near)

    def test_a_hard_pin_is_read(self):
        for image, corner, level in ((SHADED_PIN, SHADED_CORNER, 21), (MISREAD_PIN, MISREAD_CORNER, 16)):
            for height in (1080, 720):
                with self.subTest(image=image.name, height=height):
                    self.assertEqual([level], [person.level for person in excursion_map.people(MapTask(height, image, corner))])

    def test_the_closest_under_twenty_goes_first(self):
        for levels, over, expected in (((15, 19, 21), False, 19), ((20, 21), False, None), ((20, 21), True, 20), ((18, 21), True, 18),
                                       ((None,), False, None), ((None,), True, None)):
            with self.subTest(levels=levels, over=over):
                chosen = excursion_map.choose([Person(level, (0.5, 0.5)) for level in levels], over)
                self.assertEqual(expected, chosen and chosen.level)

    def test_no_passes_left_is_read(self):
        # The whole screen reads as "/6", which ended a finished run as a failure.
        for height in (1080, 720):
            with self.subTest(height=height):
                self.assertEqual(Count(0, 6), excursions.read_passes(MapTask(height, NO_PASSES, NO_PASSES_CORNER)))


class TestLaps(unittest.TestCase):

    def lap(self, levels, passes):
        """Run the job over a city where each visit takes its person off the map, as the game does.

        Args:
            levels: Each area's Affinity levels, in the order of `excursions.AREAS`.
            passes: How many passes the account has.

        Returns:
            A `(summary, visits)` pair, the visits as `(area, level)`.
        """
        areas = excursions.AREAS
        screens = {area: ([(area, 0.101, 0.141), BAR], [(excursions.NEXT_AREA, after)]) for area, after in zip(areas, areas[1:] + areas[:1])}
        screens["home"] = ([("Operational Command", 0.829, 0.268), ("Ark City", 0.883, 0.521)], [((0.883, 0.521), "ark city")])
        screens["ark city"] = ([("Main Street", 0.308, 0.246), BAR], [((0.308, 0.246), "Main Street")])
        game = FakeGame(screens, "home")
        left = {area: [Person(level, (0.5, 0.5)) for level in here] for area, here in zip(areas, levels)}
        visits = []

        def visit(task, over):
            person = excursion_map.choose(left[task.screen], over)
            if person is None:
                return excursions.SKIPPED
            if len(visits) == passes:
                return excursions.NO_PASSES
            left[task.screen].remove(person)
            visits.append((task.screen, person.level))
            return excursions.VISITED

        with mock.patch.object(daily_screens, "time", game), mock.patch.object(excursions, "visit", visit):
            return excursions.run(game), visits

    def test_one_visit_per_area_then_on_to_the_right(self):
        summary, visits = self.lap([(15, 19)] * 4, 4)
        self.assertEqual(("4 visits", [(area, 19) for area in excursions.AREAS]), (summary, visits))

    def test_over_twenty_only_after_an_empty_lap(self):
        # The second lap still finds a 15, so the third is the one that comes up empty.
        _, visits = self.lap([(16, 15, 21), (25,), (), ()], 4)
        self.assertEqual([16, 15, 21, 25], [level for _, level in visits])

    def test_unread_hearts_do_not_loop_forever(self):
        self.assertEqual(("0 visits", []), self.lap([(None,)] * 4, 4))


class TestVisit(unittest.TestCase):

    def visit(self, dialog, level="19", misses=0, opens=True, last=False, reward=False, asks_skip=False):
        """Visit the one person on a map, through a scene that asks for a reply.

        Args:
            dialog: What the dialog behind Spend Time Together says.
            level: The Affinity level on the person's own screen.
            misses: How many taps on Confirm the game does not notice.
            opens: Whether tapping the person opens their screen.
            last: Whether the visit takes the last pass, whose 0 only a close-up shows.
            reward: Whether the visit reaches a level whose reward then waits behind the heart.
            asks_skip: Whether the scene asks before it is skipped.

        Returns:
            A `(game, outcome)` pair, the outcome being what `visit` returned.
        """
        person = (0.5, 0.3)
        excursion = [(level, 0.083, 0.892), SPEND]
        question = [*excursion, ("6/6", 0.934, 0.886), (dialog, 0.502, 0.481), ("Cancel", *CANCEL), ("Confirm", *CONFIRM)]
        screens = {
            "map": ([BAR], [(person, "excursion")] if opens else []),
            "excursion": ([*excursion, ("6/6", 0.934, 0.886)], [(SPEND[1:], "dialog 0"), (daily_screens.BACK, "map")]),
            "skip": ([("Do you want to skip this story?", 0.501, 0.411), ("Cancel", 0.348, 0.633), ("Confirm", 0.666, 0.633)],
                     [((0.666, 0.633), "reply")]),
            "reply": ([("Let's make it into a stew.", 0.501, 0.494), ("Let's grill it over a fire.", 0.500, 0.376), ("Rossweisse", 0.153, 0.754)],
                      [((0.500, 0.376), "report")]),
            "report": ([("Excursion Report", 0.549, 0.641)], [(excursions.MIDDLE, "level up")]),
            # Nobody has seen this one live, so it stands for any screen the job does not know.
            "level up": ([("Affinity Level 20", 0.200, 0.700)], [(daily_screens.CLOSE, "items")]),
            "items": ([("Items Obtained", 0.502, 0.378), ("Tap to close the window.", 0.501, 0.935)], [(daily_screens.CLOSE, "done")]),
            "done": ([*excursion, ("/6" if last else "5/6", 0.935, 0.887)], [(daily_screens.BACK, "map"), (excursions.HEART, "bonus")]),
            "bonus": ([("Affinity Bonus", 0.220, 0.097), ("Claim All", 0.791, 0.869)], [(excursions.CLAIM_ALL, "claimed")]),
            "claimed": ([("Items Obtained", 0.502, 0.378), ("Tap to close the window.", 0.501, 0.935)], [(daily_screens.CLOSE, "empty bonus")]),
            "empty bonus": ([("Affinity Bonus", 0.220, 0.097), ("Claim All", 0.791, 0.869)], [(excursions.BONUS_CLOSE, "finished")]),
            "finished": ([*excursion, ("5/6", 0.935, 0.887)], [(daily_screens.BACK, "map")]),
        }
        for taps in range(misses + 1):
            after = ("skip" if asks_skip else "reply") if taps == misses else f"dialog {taps + 1}"
            screens[f"dialog {taps}"] = question, [(CANCEL, "excursion"), (CONFIRM, after)]
        game = FakeGame(screens, "map")
        game.close_ups["done"] = [("0/6", 0.935, 0.887)]
        with (mock.patch.object(daily_screens, "time", game), mock.patch.object(excursions, "pressable", return_value=True),
              mock.patch.object(excursions, "mark_shows", lambda task, region: reward and task.screen == "done"),
              mock.patch.object(excursions, "people", side_effect=lambda task: [Person(19, person)])):
            return game, excursions.visit(game, False)

    def test_a_visit_goes_through_to_the_map(self):
        # The skip question sits where replies are drawn, and tapping it as one held a live run for 3 minutes.
        for asks_skip in (False, True):
            with self.subTest(asks_skip=asks_skip):
                game, outcome = self.visit("1 Communication Pass will be consumed.", asks_skip=asks_skip)
                self.assertEqual((excursions.VISITED, "map"), (outcome, game.screen))

    def test_an_affinity_reward_is_claimed_before_leaving(self):
        # Nothing on the map shows it waiting, so leaving without it means nobody claims it.
        game, outcome = self.visit("1 Communication Pass will be consumed.", reward=True)
        self.assertEqual((excursions.VISITED, "map"), (outcome, game.screen))
        self.assertIn(("bonus", excursions.CLAIM_ALL), game.taps)

    def test_the_last_pass_ends_the_visit_at_once(self):
        # Waiting for a number that never reads takes 3 minutes and then fails the job.
        game, outcome = self.visit("1 Communication Pass will be consumed.", last=True)
        self.assertEqual((excursions.VISITED, "map"), (outcome, game.screen))
        self.assertLess(game.now, 30)

    def test_confirm_is_only_for_one_pass(self):
        # Out of passes, the game offers to take Crystals in the same place.
        game, outcome = self.visit("Insufficient Communication Passes. Consume 100 Crystals to proceed?")
        self.assertEqual((excursions.NO_PASSES, "excursion"), (outcome, game.screen))
        # Any other question costs that person their visit, not everyone after them.
        game, outcome = self.visit("Would you like to recall this memory?")
        self.assertEqual((excursions.SKIPPED, "map"), (outcome, game.screen))

    def test_a_missed_confirm_is_pressed_again(self):
        # The button and the passes still read through the dialog, which looks like the Excursion screen for 3 minutes otherwise.
        game, outcome = self.visit("1 Communication Pass will be consumed.", misses=1)
        self.assertEqual(excursions.VISITED, outcome)
        self.assertLess(game.now, 30)

    def test_a_pin_that_does_not_open_is_passed_over(self):
        game, outcome = self.visit("", opens=False)
        self.assertEqual((excursions.SKIPPED, "map"), (outcome, game.screen))

    def test_a_misread_pin_is_caught_before_a_pass_is_spent(self):
        game, outcome = self.visit("1 Communication Pass will be consumed.", level=str(TARGET))
        self.assertEqual((excursions.SKIPPED, "map"), (outcome, game.screen))
        self.assertNotIn("dialog 0", [screen for screen, _ in game.taps])


if __name__ == "__main__":
    unittest.main()
