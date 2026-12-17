"""Check that the Policy Office picks the better document off the lines OCR really gives, and never stamps twice or pays.

The lines are the ones read off live captures, misreadings included, at the places they sat.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import daily_screens  # noqa: E402
from src.en import objectives  # noqa: E402
from src.en import policy  # noqa: E402
from src.en.daily_screens import JobFailed  # noqa: E402
from src.en.overrides import OBJECTIVE_REWARDS  # noqa: E402
from src.en.policy import Document  # noqa: E402
from tests.fakes import FakeGame  # noqa: E402
from tests.fakes import HEIGHT  # noqa: E402
from tests.fakes import WIDTH  # noqa: E402

# The four index bars off a live office, with Public Order short of its target, and the crop's top-left corner in the 1080p capture.
BARS = REPO_ROOT / "tests" / "images" / "policy_bars.png"
BARS_CORNER = (45, 700)
CHOOSING = ("Drag the stamp onto the document to approve it", 0.735, 0.951)
# The C-grade pair: the left one raises Economic Activity by 3 and costs a Happiness, the right one raises it by 2.
C_GRADE = [("1 Day(s) Reduced", 0.595, 0.312), ("Increase Economic Activity", 0.607, 0.366), ("by3", 0.531, 0.401), ("Reduce Happiness by 1", 0.595, 0.451),
           ("x13", 0.572, 0.539), ("1 Day(s) Reduced", 0.839, 0.278), ("Increase Economic Activity", 0.858, 0.334), ("by2", 0.783, 0.363), ("x13", 0.820, 0.448)]
# The B-grade pair: Public Order by 4 for a Happiness, or by 3 for nothing.
B_GRADE = [("Increase Public Order", 0.589, 0.367), ("Index by 4", 0.552, 0.399), ("Reduce Happiness by 1", 0.595, 0.451),
           ("Increase Public Order", 0.840, 0.333), ("Index by 3", 0.803, 0.363)]
# The three objectives on offer, which pay Combatant EXP, Partner EXP and Memory Materials.
OBJECTIVES = [("Select an operations objective for damage relief.", 0.219, 0.934), ("Achievement Reward", 0.122, 0.706),
              ("Radiation Shielding System", 0.161, 0.331), ("Enhancement", 0.107, 0.371), ("Energy Release and Control", 0.482, 0.331),
              ("System Development", 0.456, 0.371), ("Construct Magnetic Field Shield", 0.818, 0.354)]


def indexes(economy):
    """Build the index rows with Economic Activity at one value, merged with its label as OCR sometimes gives it."""
    return [("Happiness", 0.081, 0.633), ("95/100", 0.206, 0.633), ("Adminstrative Index", 0.097, 0.722), ("86/100", 0.205, 0.723),
            (f"= Economic Activity {economy}/100", 0.129, 0.815), ("Public Oorder Index", 0.095, 0.903), ("64/100", 0.206, 0.908)]


def showing(texts):
    """Build a task that has already read one screen of text."""
    game = FakeGame({"policy": (texts, [])}, "policy")
    game.all_texts = game.ocr()
    return game


class TestChoice(unittest.TestCase):

    def test_the_live_policies_are_chosen_by_what_they_are_worth(self):
        # Economic Activity had 1 left to gain, so its 3 was worth 1. The B-grade pair ties, and the right one costs nothing.
        for name, texts, economy, scores in (("C-grade", C_GRADE, 99, [0, 1]), ("B-grade", B_GRADE, 100, [3, 3])):
            with self.subTest(policy=name):
                task = showing([*texts, *indexes(economy)])
                stand = policy.read_indexes(task)
                self.assertEqual({"Happiness": 95, "Administrative": 86, "Economic Activity": economy, "Public Order": 64}, stand)
                pair = [policy.read_document(task, side) for side in (policy.LEFT, policy.RIGHT)]
                self.assertEqual(scores, [policy.score(document, stand) for document in pair])
                self.assertEqual("right", policy.choose(*pair, stand, {}))

    def test_a_tie_goes_to_the_lowest_index(self):
        stand = {"Happiness": 80, "Public Order": 64}
        self.assertEqual("right", policy.choose(Document({"Happiness": 2}, False), Document({"Public Order": 2}, False), stand, {}))

    def test_the_objectives_targets_are_read_off_the_bars(self):
        # The objective leaves Administrative out, and a met target is drawn in other colours than a missed one.
        bars = cv2.imread(str(BARS))
        frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
        left, top = BARS_CORNER
        frame[top:top + bars.shape[0], left:left + bars.shape[1]] = bars
        for height in (1080, 720):
            with self.subTest(height=height):
                task = SimpleNamespace(frame=cv2.resize(frame, (height * 16 // 9, height), interpolation=cv2.INTER_AREA))
                self.assertEqual({"Happiness": 60, "Economic Activity": 60, "Public Order": 65}, policy.read_targets(task))

    def test_a_missed_target_comes_before_the_total(self):
        targets = {"Happiness": 60, "Economic Activity": 60, "Public Order": 65}
        stand = {"Happiness": 84, "Administrative": 86, "Economic Activity": 73, "Public Order": 41}
        # A pair off a live run, where the 4 that went to an index nobody asked for won it.
        pair = Document({"Public Order": 14, "Happiness": -4}, False), Document({"Public Order": 10, "Administrative": 4}, False)
        for name, happiness, order, expected in (("short", 84, 41, "left"), ("met", 84, 80, "right"), ("would fall short", 61, 60, "right")):
            with self.subTest(name):
                self.assertEqual(expected, policy.choose(*pair, {**stand, "Happiness": happiness, "Public Order": order}, targets))

    def test_a_document_that_charges_is_avoided(self):
        free = Document({"Happiness": 1}, False)
        for line in ("Consume 1,000 Units", "Set Tax Rate to 4% for 2 hours", "Clear Battle Mission"):
            with self.subTest(line=line):
                paid = policy.read_document(showing([("Increase Happiness by 9", 0.607, 0.366), (line, 0.595, 0.451)]), policy.LEFT)
                self.assertEqual("right", policy.choose(paid, free, {}, {}))
                self.assertIsNone(policy.choose(paid, paid, {}, {}))

    def test_a_document_that_moves_no_index_beats_a_loss(self):
        # It paid only items, so it read as unreadable and the one that costs an index won by default.
        items = policy.read_document(showing([("Obtain Wing Step A-", 0.607, 0.366), ("Obtain Policy Point", 0.595, 0.451)]), policy.LEFT)
        self.assertEqual("left", policy.choose(items, Document({"Happiness": -1}, False), {}, {}))
        self.assertIsNone(policy.read_document(showing([]), policy.LEFT))


class TestRun(unittest.TestCase):

    def approve(self, landed, opens="office", offered=OBJECTIVES, wanted=()):
        """Run the job with 2 policies waiting.

        Args:
            landed: The screen a dragged stamp leads to.
            opens: The screen that tapping the Policy Office leads to.
            offered: The text on the screen that offers the next operation's objectives.
            wanted: The Objective Reward Priority setting.

        Returns:
            A `(game, outcome)` pair, the outcome being the summary or the `JobFailed` raised.
        """
        office = [("Propose policy", 0.655, 0.494), ("Current Grade", 0.119, 0.562), ("2 / 8", 0.936, 0.926)]
        screens = {
            "home": ([("Operational Command", 0.829, 0.268), ("Ark City", 0.883, 0.521)], [((0.883, 0.521), "ark city")]),
            "ark city": ([("Garden Cafe", 0.444, 0.922)], [(policy.OFFICE, opens)]),
            "office": (office, [(policy.FOLDER, "policy")]),
            "policy": ([CHOOSING, *C_GRADE, *indexes(99)], [(policy.DROPS["right"], landed)]),
            "result": ([("Items Obtained", 0.599, 0.420)], [(policy.BUBBLE, "policy")]),
            "last result": ([("Items Obtained", 0.599, 0.420)], [(policy.BUBBLE, "review")]),
            "final result": ([("Items Obtained", 0.599, 0.420)], [(policy.BUBBLE, "empty")]),
            "empty": ([("Add Policy", 0.778, 0.585), ("Current Grade", 0.119, 0.562), ("0 / 8", 0.936, 0.926)], []),
            "review": ([("Achievement Reward", 0.651, 0.703), ("Confirm", 0.918, 0.918)], [((0.918, 0.918), "ark city")]),
            "alert": ([("Plasma Explosion Occurrence", 0.339, 0.440), ("Tap to close the window.", 0.502, 0.939)], [(daily_screens.CLOSE, "objectives")]),
            "objectives": (offered, [(card, "picked") for card in objectives.CARDS]),
            "picked": (offered, [(objectives.COMPLETE, "aides")]),
            "aides": ([("Operations Aide", 0.226, 0.354)], [(objectives.AUTO_ASSIGN, "assigned")]),
            "assigned": ([("Operations Aide", 0.226, 0.354)], [(objectives.COMPLETE, "office")]),
        }
        game = FakeGame(screens, "home", {OBJECTIVE_REWARDS: list(wanted)})
        # The button that ends each step is blue only once something is picked.
        blue = np.full((HEIGHT, WIDTH, 3), (200, 105, 45), dtype=np.uint8)
        game.frames = {"picked": blue, "assigned": blue}
        with mock.patch.object(daily_screens, "time", game):
            try:
                return game, policy.run(game)
            except JobFailed as reason:
                return game, reason

    def test_every_waiting_policy_is_approved_and_no_more(self):
        # The office can refill while it is open, and the screen goes straight to the next pair, so only the count ends the job.
        game, outcome = self.approve("result")
        self.assertEqual(("2 approved", 2), (outcome, len(game.drags)))

    def test_an_empty_office_is_left_alone(self):
        # Its Add Policy card sits under both the folder and the bubble, and spends an item.
        for landed, opens, approved in (("final result", "office", 1), ("result", "empty", 0)):
            with self.subTest(opens=opens):
                game, outcome = self.approve(landed, opens)
                self.assertEqual(f"{approved} approved", outcome)
                self.assertNotIn("empty", [screen for screen, _ in game.taps])

    def test_a_stamp_that_does_not_land_is_not_dragged_again(self):
        # The first may have gone through behind a slow screen, and a second would approve a pair nobody read.
        game, outcome = self.approve("policy")
        self.assertIsInstance(outcome, JobFailed)
        self.assertEqual(1, len(game.drags))

    def test_a_finished_operation_is_confirmed_and_the_next_one_started(self):
        # The review only leaves by Confirm, and the operation after it can already be running.
        for opens in ("alert", "office"):
            with self.subTest(opens=opens):
                game, outcome = self.approve("last result", opens)
                self.assertEqual(("2 approved", 2), (outcome, len(game.drags)))

    def test_the_objective_follows_the_players_list(self):
        left, middle, right = objectives.CARDS
        for wanted, card in (((), left), (("Memory Materials", "Partner EXP"), right), (("Potential Disk", "Partner EXP"), middle)):
            with self.subTest(wanted=wanted):
                game, _ = self.approve("result", "alert", wanted=wanted)
                self.assertEqual([card], [point for screen, point in game.taps if screen == "objectives"])

    def test_objectives_nobody_knows_are_left_to_the_player(self):
        # A patch can add some, and a pick holds until the next review.
        game, outcome = self.approve("result", "alert", offered=OBJECTIVES[:2])
        self.assertIsInstance(outcome, JobFailed)
        self.assertEqual(("objectives", []), (game.screen, game.drags))


if __name__ == "__main__":
    unittest.main()
