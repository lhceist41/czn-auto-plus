"""Check that the Policy Office picks the better document off the lines OCR really gives, and never stamps twice or pays.

The lines are the ones read off live captures, misreadings included, at the places they sat.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import daily_screens  # noqa: E402
from src.en import policy  # noqa: E402
from src.en.daily_screens import JobFailed  # noqa: E402
from src.en.policy import Document  # noqa: E402
from tests.fakes import FakeGame  # noqa: E402

CHOOSING = ("Drag the stamp onto the document to approve it", 0.735, 0.951)
# The C-grade pair: the left one raises Economic Activity by 3 and costs a Happiness, the right one raises it by 2.
C_GRADE = [("1 Day(s) Reduced", 0.595, 0.312), ("Increase Economic Activity", 0.607, 0.366), ("by3", 0.531, 0.401), ("Reduce Happiness by 1", 0.595, 0.451),
           ("x13", 0.572, 0.539), ("1 Day(s) Reduced", 0.839, 0.278), ("Increase Economic Activity", 0.858, 0.334), ("by2", 0.783, 0.363), ("x13", 0.820, 0.448)]
# The B-grade pair: Public Order by 4 for a Happiness, or by 3 for nothing.
B_GRADE = [("Increase Public Order", 0.589, 0.367), ("Index by 4", 0.552, 0.399), ("Reduce Happiness by 1", 0.595, 0.451),
           ("Increase Public Order", 0.840, 0.333), ("Index by 3", 0.803, 0.363)]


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
                self.assertEqual("right", policy.choose(*pair, stand))

    def test_a_tie_goes_to_the_lowest_index(self):
        stand = {"Happiness": 80, "Public Order": 64}
        self.assertEqual("right", policy.choose(Document({"Happiness": 2}, False), Document({"Public Order": 2}, False), stand))

    def test_a_document_that_charges_is_avoided(self):
        free = Document({"Happiness": 1}, False)
        for line in ("Consume 1,000 Units", "Set Tax Rate to 4% for 2 hours", "Clear Battle Mission"):
            with self.subTest(line=line):
                paid = policy.read_document(showing([("Increase Happiness by 9", 0.607, 0.366), (line, 0.595, 0.451)]), policy.LEFT)
                self.assertEqual("right", policy.choose(paid, free, {}))
                self.assertIsNone(policy.choose(paid, paid, {}))


class TestRun(unittest.TestCase):

    def approve(self, landed):
        """Run the job with 2 policies waiting.

        Args:
            landed: The screen a dragged stamp leads to.

        Returns:
            A `(game, outcome)` pair, the outcome being the summary or the `JobFailed` raised.
        """
        office = [("Propose policy", 0.655, 0.494), ("Current Grade", 0.119, 0.562), ("2 / 8", 0.936, 0.926)]
        screens = {
            "home": ([("Operational Command", 0.829, 0.268), ("Ark City", 0.883, 0.521)], [((0.883, 0.521), "ark city")]),
            "ark city": ([("Garden Cafe", 0.444, 0.922)], [(policy.OFFICE, "office")]),
            "office": (office, [(policy.FOLDER, "policy")]),
            "policy": ([CHOOSING, *C_GRADE, *indexes(99)], [(policy.DROPS["right"], landed)]),
            "result": ([("Items Obtained", 0.599, 0.420)], [(policy.BUBBLE, "policy")]),
        }
        game = FakeGame(screens, "home")
        with mock.patch.object(daily_screens, "time", game):
            try:
                return game, policy.run(game)
            except JobFailed as reason:
                return game, reason

    def test_every_waiting_policy_is_approved_and_no_more(self):
        # The office can refill while it is open, and the screen goes straight to the next pair, so only the count ends the job.
        game, outcome = self.approve("result")
        self.assertEqual(("2 approved", 2), (outcome, len(game.drags)))

    def test_a_stamp_that_does_not_land_is_not_dragged_again(self):
        # The first may have gone through behind a slow screen, and a second would approve a pair nobody read.
        game, outcome = self.approve("policy")
        self.assertIsInstance(outcome, JobFailed)
        self.assertEqual(1, len(game.drags))


if __name__ == "__main__":
    unittest.main()
