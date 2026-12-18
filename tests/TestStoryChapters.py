"""Check that Story pans an idle chapter map right to its next node, and stops as Done once the chapter has none left.

The screens are what OCR read off Chapter 2's map while it was dragged by hand or by Story, before and after each drag,
once the catalog has mapped them. What the pan must never do: act before the map has settled or ahead of a handler that plays the
node in view, throw a node at the right edge out of reach, call the chapter done after a drag too small to tell, drag
with an input that lets go mid-screen, or pan without end.
"""

import inspect
import json
import os
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from ok.device.interaction_methods.post_message import PostMessageInteraction  # noqa: E402
from ok.task.exceptions import TaskDisabledException  # noqa: E402

from src.en import dialogue, story_chapters  # noqa: E402
from src.en.runs import forgetting  # noqa: E402
from src.en.stuck import CLOCK  # noqa: E402
from tests.TestDialogue import bubble_screen  # noqa: E402
from tests.TestStoryRelay import BATTLE_MISSIONS, CHAOS_FORMATION, LOBBY  # noqa: E402
from tests.TestStoryScreens import Screen, answering, drawn, fresh_story_list, labels, spend_screens  # noqa: E402
from tests.TestWholeAppGuards import replay  # noqa: E402

# Chapter 2 just opened at its left end: every node in view cleared, `#02` at the right edge.
LEFT_END = (
    ("△", 0.041, 0.044), ("故事", 0.106, 0.047), ("Chapter 1", 0.403, 0.04), ("Chapter 2", 0.606, 0.04), ("N", 0.973, 0.028),
    ("02 Wolf's Requiem", 0.174, 0.426), ("Uninvited Guests", 0.477, 0.435), ("Progress: 71%", 0.125, 0.471), ("Contingency Plan", 0.877, 0.437),
    ("#01", 0.556, 0.504), ("#02", 0.953, 0.504), ("The SS Nightmare heads for the Holy", 0.202, 0.547),
    ("City Haven. Before passing through the", 0.209, 0.585), ("lawless zone, Renoa sends word to an", 0.205, 0.621), ("方舟城市", 0.715, 0.59),
    ("old acquaintance.", 0.137, 0.66), ("EP", 0.812, 0.658),
)
# The chapter as the game opened it, its Chaos stage's label at the right edge and that stage's node beyond it.
CHAPTER_OPEN = (
    ("√", 0.041, 0.046), ("故事", 0.106, 0.047), ("4", 0.261, 0.044), ("1", 0.307, 0.039), ("Chapter 2", 0.484, 0.04), ("△", 0.745, 0.04),
    ("N", 0.973, 0.031), ("Making Friends!", 0.201, 0.436), ("V兴Never to be Forgotten", 0.473, 0.436), ("04", 0.013, 0.504),
    ("#05", 0.27, 0.502), ("#06", 0.539, 0.504), ("Twin Star's Sha", 0.914, 0.631), ("Exploration Archive Lv.01", 0.914, 0.681),
    ("Medium", 0.866, 0.727),
)
# Two coarse drags on: `#07` well inside the screen and the Chaos stage's label in the middle.
TOWARD_07 = (
    ("√", 0.042, 0.045), ("故事", 0.106, 0.047), ("Chapter 2", 0.453, 0.04), ("D", 0.746, 0.043), ("企", 0.899, 0.049), ("N", 0.973, 0.029),
    ("Never to be Forgotten", 0.076, 0.436), ("#06", 0.123, 0.505), ("Wolf Platoon", 0.669, 0.492), ("#07", 0.776, 0.493),
    ("Twin Star's Shadow D", 0.541, 0.631), ("Exploration Archive Lv.01", 0.503, 0.683), ("Medium", 0.453, 0.729),
)
# The middle of the chapter after one coarse drag from the left end.
MIDDLE = (
    ("故事", 0.106, 0.047), ("hapter 1", 0.329, 0.04), ("Chapter 2", 0.53, 0.04), ("N", 0.973, 0.03), ("Bound Memories", 0.13, 0.28),
    ("EP", 0.203, 0.346), ("*…Wolf?", 0.233, 0.435), ("City of Outlaws", 0.523, 0.436), ("Making Friends!", 0.791, 0.437), ("V", 0.98, 0.436),
    ("#03", 0.328, 0.503), ("#04", 0.596, 0.504), ("#05", 0.86, 0.503), ("Truth of the Report", 0.135, 0.59),
    ("the Arkhianon Daily Life(", 0.426, 0.59), ("#02-1", 0.19, 0.657), ("#02-2(", 0.457, 0.658),
)
# Before #08 was played: one drag short of the right end, OCR joining `#07` to its title.
BEFORE_RIGHT_END = (
    ("故事", 0.106, 0.048), ("Chapter 2", 0.403, 0.04), ("△", 0.745, 0.04), ("企", 0.899, 0.049), ("N", 0.973, 0.028),
    ("We Are Wolf Platoon! ●", 0.488, 0.436), ("ving Wolf Plato#07", 0.073, 0.492), ("#08", 0.538, 0.502),
)
# The next drag at the right end, read 0.3, 1.5 and 3.5 s after it: the map overshot and sprang back, so `#07` wobbles.
OVERSHOOT = (
    (("故事", 0.106, 0.049), ("Chapter 2", 0.403, 0.04), ("△", 0.745, 0.04), ("企", 0.899, 0.049), ("N", 0.973, 0.03),
     ("We Are Wolf Platoon!", 0.484, 0.437), ("Op#07", 0.112, 0.493), ("#08", 0.537, 0.502)),
    (("故事", 0.106, 0.049), ("Chapter 2", 0.403, 0.04), ("△", 0.745, 0.04), ("企", 0.899, 0.049), ("N", 0.973, 0.031),
     ("We Are Wolf Platoon!", 0.482, 0.436), ("Operati", 0.078, 0.492), ("#07", 0.124, 0.493), ("#08", 0.537, 0.502)),
    (("故事", 0.106, 0.048), ("Chapter 2", 0.403, 0.04), ("△", 0.745, 0.04), ("企", 0.899, 0.049), ("N", 0.973, 0.03),
     ("We Are Wolf Platoon!", 0.482, 0.436), ("peration: Savin #07", 0.073, 0.491), ("#08", 0.537, 0.502)),
)
# One drag short of the right end, and three reads after the next drag, which moved nothing. `#08` was still to play here,
# but its entrance is no OCR text, so these stand in for a right end with nothing left to play.
BEFORE_LAST_DRAG = (
    ("故事", 0.106, 0.048), ("Chapter 2", 0.431, 0.04), ("N", 0.475, 0.023), ("△", 0.745, 0.04), ("N", 0.973, 0.03),
    ("You Reap What You Sow", 0.792, 0.281), ("#08-1", 0.829, 0.347), ("We Are Wolf Platoon!", 0.515, 0.436), ("Operation: Sav #07", 0.105, 0.492),
    ("N", 0.626, 0.46), ("#08", 0.57, 0.505), ("创伤中心", 0.892, 0.593), ("W", 0.011, 0.632),
)
RIGHT_END = tuple(
    (("√", 0.042, 0.045), ("故事", 0.106, 0.047), ("Chapter 2", 0.403, 0.04), ("N", 0.447, 0.022), ("企", 0.899, 0.049), ("N", 0.973, 0.03),
     ("You Reap What You Sow", 0.361, 0.281), ("#08-1", 0.399, 0.347), ("We Are Wolf Platoon!", 0.084, 0.434), ("N", 0.195, 0.46),
     ("#08", 0.138, 0.503), ("创伤中心", 0.46, 0.592), *extra)
    for extra in ((), (("EP", 0.543, 0.658),), (("EP", 0.543, 0.658),))
)
# Chapter 2 at its right end with `#07`'s Observe pushed to the left edge, where Story's own handler leaves it.
OBSERVE_AT_LEFT_EDGE = (
    ("故事", 0.106, 0.048), ("4", 0.261, 0.044), ("N", 0.275, 0.024), ("Chapter 2", 0.403, 0.04), ("N", 0.447, 0.022), ("△", 0.745, 0.04),
    ("企", 0.899, 0.049), ("N", 0.973, 0.031), ("We Are Wolf Platoon!", 0.481, 0.435), ("观测", 0.027, 0.505), ("#08", 0.537, 0.502),
)
# Chapter 2 walked from its left end by Story itself: the frame each of its first six pans was chosen on, fine, fine,
# coarse, fine, fine, coarse.
FROM_LEFT_END = (
    (("N", 0.649, 0.023), ("N", 0.76, 0.023), ("4", 0.261, 0.043), ("Chapter 1", 0.403, 0.04), ("Chapter2", 0.605, 0.038), ("D", 0.745, 0.043),
     ("故事", 0.106, 0.047), ("02 Wolf's Requiem", 0.174, 0.423), ("Uninvited Guests", 0.477, 0.435), ("Contingency Plan", 0.877, 0.435),
     ("Progress: 85%", 0.127, 0.471), ("#01", 0.554, 0.504), ("#02", 0.953, 0.503), ("The SS Nightmare heads for the Holy", 0.202, 0.547),
     ("City Haven. Before passing through the", 0.21, 0.585), ("兴Ark City", 0.714, 0.59), ("lawless zone, Renoa sends word to an", 0.206, 0.622),
     ("old acquaintance.", 0.138, 0.661), ("EP", 0.814, 0.658)),
    (("N", 0.644, 0.023), ("N", 0.76, 0.023), ("4", 0.261, 0.043), ("Chapter 1", 0.399, 0.04), ("Chapter 2", 0.601, 0.04), ("D", 0.745, 0.043),
     ("故事", 0.106, 0.047), ("02 Wolf's Requiem", 0.1, 0.425), ("Uninvited Guests", 0.403, 0.435), ("Contingency Plan", 0.803, 0.436),
     ("Progress: 85%", 0.053, 0.471), ("#01", 0.473, 0.504), ("#02", 0.876, 0.503), ("The SS Nightmare heads for the Holy", 0.128, 0.546),
     ("City Haven. Before passing through the", 0.135, 0.584), ("兴Ark City", 0.641, 0.591), ("lawless zone, Renoa sends word to an", 0.131, 0.623),
     ("old acquaintance.", 0.062, 0.66), ("EP", 0.743, 0.655)),
    (("N", 0.64, 0.023), ("N", 0.76, 0.023), ("4", 0.261, 0.043), ("Chapter1", 0.393, 0.04), ("Chapter2", 0.596, 0.04), ("D", 0.745, 0.043),
     ("故事", 0.106, 0.047), ("Bound N", 0.963, 0.28), ("Ilf's Requiem", 0.061, 0.433), ("Uninvited Guests", 0.327, 0.434),
     ("Contingency Plan", 0.727, 0.437), ("35%", 0.014, 0.471), ("#01", 0.405, 0.503), ("#02", 0.803, 0.503), ("ghtmare heads for the Holy", 0.089, 0.547),
     ("1. Before passing through the", 0.096, 0.584), ("兴Ark City", 0.564, 0.591), ("Truth of", 0.963, 0.592), ("ne, Renoa sends word to an", 0.092, 0.621),
     ("ntance.", 0.024, 0.662), ("EP", 0.663, 0.658)),
    (("N", 0.572, 0.023), ("N", 0.76, 0.023), ("4", 0.261, 0.043), ("hapter 1", 0.328, 0.04), ("Chapter2", 0.529, 0.04), ("C", 0.704, 0.04),
     ("D", 0.745, 0.043), ("故事", 0.106, 0.047), ("nories", 0.019, 0.281), ("EP", 0.044, 0.346), ("兴Wolf?", 0.075, 0.436),
     ("City of Outlaws", 0.365, 0.436), ("Making Friends!", 0.634, 0.436), ("Never to be Forgotten", 0.917, 0.438), ("#03", 0.171, 0.503),
     ("#04", 0.439, 0.505), ("#05", 0.704, 0.503), ("#06", 0.971, 0.504), ("e Report", 0.026, 0.593), ("khianon Daily Life on the", 0.266, 0.593),
     ("#02-1", 0.034, 0.657), ("#02-2", 0.299, 0.657)),
    (("N", 0.567, 0.023), ("N", 0.76, 0.023), ("4", 0.261, 0.043), ("hapter 1", 0.326, 0.042), ("Chapter 2", 0.523, 0.038), ("CI", 0.701, 0.041),
     ("D", 0.746, 0.043), ("故事", 0.106, 0.047), ("Wolf?", 0.018, 0.436), ("当City of Outlaws", 0.29, 0.437), ("Making Friends!", 0.557, 0.436),
     ("Never to be Forgotten", 0.841, 0.437), ("#03", 0.094, 0.503), ("#04", 0.362, 0.503), ("#05", 0.627, 0.503), ("#06", 0.894, 0.504),
     (" the Arkhianon Daily Life", 0.191, 0.591), ("#02-2", 0.223, 0.658)),
    (("N", 0.562, 0.023), ("N", 0.76, 0.023), ("4", 0.261, 0.043), ("lapter 1", 0.324, 0.039), ("Chapter2", 0.518, 0.038), ("Ch", 0.698, 0.041),
     ("D", 0.745, 0.043), ("故事", 0.106, 0.047), ("Making Friends!", 0.481, 0.435), ("当City of Outlaws", 0.214, 0.437),
     ("Never to be Forgotten", 0.764, 0.436), ("#03", 0.02, 0.503), ("#04", 0.286, 0.502), ("#05", 0.552, 0.502), ("#06", 0.819, 0.503),
     ("y Life on the Arkhianon", 0.106, 0.592), ("D", 0.201, 0.591), ("#02-2", 0.146, 0.658)),
)
# Where those six pans left the map, `#08` at the right edge and the Chaos stage's label left of the middle.
AFTER_SIX_PANS = (
    ("N", 0.496, 0.023), ("N", 0.698, 0.023), ("N", 0.759, 0.023), ("Chapter 2", 0.452, 0.04), ("Chapter 3", 0.656, 0.04), ("D", 0.745, 0.043),
    ("故事", 0.106, 0.048), ("We Are Wolf Platoon!", 0.821, 0.436), ("atoon", 0.332, 0.494), ("#07", 0.469, 0.494), ("#08", 0.877, 0.505),
    ("Twin Star's Shadow ", 0.231, 0.631), ("Exploration Archive Lv.01", 0.192, 0.684), ("Medium", 0.143, 0.728),
)
# The same view on a later start, and the frame after its fine pan, `#08` inside the edge.
STARTED_AT_08 = (
    ("N", 0.496, 0.024), ("N", 0.698, 0.022), ("N", 0.759, 0.023), ("4", 0.261, 0.043), ("Chapter2", 0.452, 0.04), ("Chapter 3", 0.656, 0.04),
    ("D", 0.745, 0.043), ("故事", 0.106, 0.048), ("We Are Wolf Platoon!", 0.821, 0.436), ("01#07", 0.457, 0.494), ("#08", 0.877, 0.504),
    ("Twin Star's Shadow D", 0.232, 0.631), ("Exploration Archive Lv.01", 0.193, 0.683), ("Medium", 0.145, 0.73),
)
AFTER_FINE_AT_08 = (
    ("N", 0.491, 0.023), ("N", 0.694, 0.023), ("N", 0.76, 0.023), ("4", 0.261, 0.044), ("Chapter2", 0.447, 0.038), ("Chapter 3", 0.651, 0.04),
    ("D", 0.745, 0.043), ("故事", 0.106, 0.049), ("兴YouRe", 0.968, 0.28), ("We Are Wolf Platoon!", 0.746, 0.435), (")n: Saving Wolf Plai #07", 0.319, 0.492),
    ("#08", 0.812, 0.504), ("Twin Star's Shadow D", 0.154, 0.63), ("Exploration Archive Lv.01", 0.117, 0.684), ("Medium", 0.068, 0.729),
)
# Chapter 2's right end with every node played: the link to Chapter 3 reads in the node band but carries no node number.
RIGHT_END_WITH_HAVEN = (
    ("故事", 0.106, 0.047), ("Chapter 2", 0.403, 0.04), ("N", 0.447, 0.022), ("Chapter 3", 0.606, 0.04), ("N", 0.65, 0.023), ("N", 0.76, 0.023),
    ("企", 0.899, 0.049), ("😜", 0.973, 0.031), ("You Reap What You Sow", 0.361, 0.282), ("N", 0.461, 0.306), ("#08-1", 0.395, 0.347),
    ("We Are Wolf Platoon!", 0.084, 0.436), ("#08", 0.14, 0.503), ("03", 0.903, 0.469), ("Holy City Haven", 0.838, 0.533), ("创伤中心", 0.46, 0.591),
    ("N", 0.593, 0.617), ("EP", 0.538, 0.657),
)

# How far the fine drag moved the map, and the drags as `(x1, y1, x2, y2)`.
FINE_STEP = 0.075
COARSE_DRAG = (0.70, 0.85, 0.40, 0.85)
FINE_DRAG = (0.55, 0.85, 0.47, 0.85)


def shifted(texts, by):
    """Move every box of a screen across, as a drag moves the map under the fixed top bar.

    Args:
        texts: `(name, x, y)` triples.
        by: The move, as a fraction of the screen width.

    Returns:
        The triples, the map's own boxes moved.
    """
    return tuple((name, x + by, y) if y > 0.2 else (name, x, y) for name, x, y in texts)


class Story(Screen):
    """Story mode on one screen, with a clock that its own waits move on, recording what it drags and how it stops."""

    name = "StoryMode"

    def __init__(self, clock, interaction=None, frame=None):
        super().__init__(frame=frame)
        self.clock = clock
        self.executor = types.SimpleNamespace(interaction=mock.Mock(spec=PostMessageInteraction) if interaction is None else interaction)
        self.journal = []
        self.stops = []
        self.enabled = True

    def show(self, texts):
        self.all_texts = labels(texts)
        return self

    def ocr(self, *args, **kwargs):
        return []

    def swipe_relative(self, x1, y1, x2, y2, duration=0.5, **kwargs):
        self.journal.append(("swipe", (x1, y1, x2, y2), duration))

    def sleep(self, seconds=0, *args, **kwargs):
        self.journal.append(("sleep", seconds))
        self.clock["now"] += seconds

    def _disable(self):
        self.enabled = False

    # As `apply` wraps `BaseTask.disable` in the app.
    disable = forgetting(story_chapters.MARKS, _disable)

    @property
    def swipes(self):
        return [entry[1] for entry in self.journal if entry[0] == "swipe"]


class Pan(unittest.TestCase):
    """Runs the handler on a clock the test moves, with the stop and the Skip Tutorial check recorded."""

    def setUp(self):
        self.clock = {"now": 1000.0}
        patches = (
            mock.patch.object(story_chapters, "time", types.SimpleNamespace(monotonic=lambda: self.clock["now"])),
            mock.patch.object(story_chapters, "stop", side_effect=self.stopped),
            mock.patch.object(story_chapters.skip_tutorial, "check", side_effect=self.checked),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.story = Story(self.clock)

    def stopped(self, task, message, failed=True):
        task.stops.append((message, failed))
        task.disable()
        return True

    def checked(self, task, points, what):
        task.journal.append(("check", points, what))

    def offer(self, texts, at):
        """Offer a screen to the handler at a time, in seconds since the test began.

        Returns:
            What the handler answered.
        """
        self.clock["now"] = 1000.0 + at
        return story_chapters.handle_chapter_map_idle(self.story.show(texts))

    def settle(self, texts, start=0.0):
        """Offer one screen once a second until the handler acts, as an idle run loop would.

        Returns:
            The time it acted at.
        """
        for step in range(10):
            if self.offer(texts, start + step):
                return start + step
        self.fail("the handler never acted")

    def after_pan(self):
        """The time the run loop reads the next screen, the pan's own wait included."""
        return self.clock["now"] - 1000.0


class TestSettle(Pan):

    def test_one_offer_pans_nothing(self):
        self.assertFalse(self.offer(TOWARD_07, 0))
        self.assertEqual([], self.story.journal)

    def test_the_same_nodes_for_three_seconds_pan_right(self):
        self.assertEqual([False, False, False], [self.offer(TOWARD_07, at) for at in (0, 1, 2.9)])
        self.assertTrue(self.offer(TOWARD_07, 3))
        self.assertEqual([COARSE_DRAG], self.story.swipes)
        self.assertEqual(["nothing to play on the chapter map in view, panning right"], self.story.logged)
        self.assertEqual([], self.story.stops)

    def test_the_left_end_settles_then_pans_with_its_edge_node_walking_in(self):
        # `#02` reads at x 0.953, so the first pan is the fine one, whatever the node behind it.
        self.assertEqual(3, self.settle(LEFT_END))
        self.assertEqual([FINE_DRAG], self.story.swipes)

    def test_a_gap_over_five_seconds_starts_the_stretch_over(self):
        self.offer(TOWARD_07, 0)
        self.assertFalse(self.offer(TOWARD_07, 5.1))
        self.assertEqual([False, False], [self.offer(TOWARD_07, at) for at in (6, 8)])
        self.assertTrue(self.offer(TOWARD_07, 8.1))

    def test_other_nodes_start_the_settle_again(self):
        for at in (0, 1, 2):
            self.offer(MIDDLE, at)
        self.assertEqual([False, False], [self.offer(TOWARD_07, at) for at in (3, 5.9)])
        self.assertTrue(self.offer(TOWARD_07, 6))

    def test_a_drag_waits_for_the_map_to_spring_back(self):
        self.settle(TOWARD_07)
        self.assertEqual([("check", [(1344, 918), (768, 918)], "drag"), ("swipe", COARSE_DRAG, 0.2), ("sleep", 1.5)], self.story.journal)


class TestStep(Pan):

    def test_a_chaos_stage_label_at_the_edge_takes_the_fine_drag(self):
        self.settle(CHAPTER_OPEN)
        self.assertEqual([FINE_DRAG], self.story.swipes)

    def test_nodes_and_labels_inside_the_screen_take_the_coarse_drag(self):
        for texts in (TOWARD_07, BEFORE_RIGHT_END, BEFORE_LAST_DRAG):
            with self.subTest(nodes=[name for name, _, _ in texts if "#" in name]):
                self.story = Story(self.clock)
                self.settle(texts)
                self.assertEqual([COARSE_DRAG], self.story.swipes)

    def test_a_node_joined_to_its_title_is_placed_where_its_number_sits(self):
        # The box's centre reads 0.80, but the number at its end sits past the edge.
        texts = (("Chapter 2", 0.453, 0.04), ("#06", 0.123, 0.505), ("Wolf Platoon #07", 0.80, 0.493))
        self.settle(texts)
        self.assertEqual([FINE_DRAG], self.story.swipes)
        self.assertGreaterEqual(story_chapters.nodes_in_view(self.story)["#07"], story_chapters.EDGE)


class TestEnd(Pan):

    def test_a_drag_at_the_right_end_that_shows_the_same_node_stops_done(self):
        self.settle(RIGHT_END[0])
        start = self.after_pan()
        self.assertFalse(self.offer(RIGHT_END[1], start + 1))
        self.assertTrue(self.offer(RIGHT_END[2], start + 3))
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)
        self.assertEqual(1, len(self.story.swipes))
        self.assertFalse(self.story.enabled)

    def test_the_overshoot_and_spring_back_at_the_right_end_count_as_unchanged(self):
        self.settle(BEFORE_RIGHT_END)
        start = self.after_pan()
        answers = [self.offer(texts, start + at) for at, texts in zip((0.3, 1.5, 3.5), OVERSHOOT)]
        self.assertEqual([False, False, True], answers)
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)

    def test_a_drag_that_brings_other_nodes_pans_on_and_stops_only_at_the_end(self):
        self.settle(BEFORE_LAST_DRAG)
        self.settle(RIGHT_END[2], self.after_pan())
        self.assertEqual([], self.story.stops)
        self.settle(RIGHT_END[2], self.after_pan())
        self.assertEqual([COARSE_DRAG, COARSE_DRAG], self.story.swipes)
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)

    def test_an_offer_within_five_seconds_of_the_pans_own_drag_keeps_the_stretch(self):
        # 6 s after the last offer before the drag, but 4.5 s after the drag ended: the same nodes still tell the right end.
        self.settle(RIGHT_END[0])
        self.assertTrue(self.offer(RIGHT_END[1], self.after_pan() + 4.5))
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)

    def test_the_end_wins_over_the_stretch_cap_on_the_same_settled_offer(self):
        at = 0.0
        for pan in range(7):
            self.settle((TOWARD_07, BEFORE_LAST_DRAG)[pan % 2], at)
            at = self.after_pan()
        # The eighth coarse pan is at the right end, which brings back the same node.
        self.settle(RIGHT_END[0], at)
        self.settle(RIGHT_END[2], self.after_pan())
        self.assertEqual([COARSE_DRAG] * 8, self.story.swipes)
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)

    def test_a_fine_drag_that_shows_the_same_nodes_is_no_end(self):
        # A fine drag moved the map 0.075 and left `#05, #06` in view, mid-chapter.
        self.settle(CHAPTER_OPEN)
        self.settle(shifted(CHAPTER_OPEN, -FINE_STEP), self.after_pan())
        self.assertEqual([], self.story.stops)
        self.assertEqual([FINE_DRAG, COARSE_DRAG], self.story.swipes)


class TestObserve(Pan):

    def test_an_observe_left_at_the_screen_edge_is_never_panned_nor_called_done(self):
        self.assertEqual([False] * 15, [self.offer(OBSERVE_AT_LEFT_EDGE, at) for at in range(15)])
        self.assertEqual([], self.story.journal)
        self.assertEqual([], self.story.stops)

    def test_an_observe_after_a_coarse_drag_at_the_right_end_is_no_end(self):
        self.settle(BEFORE_RIGHT_END)
        start = self.after_pan()
        self.assertEqual([False] * 10, [self.offer(OBSERVE_AT_LEFT_EDGE, start + at) for at in range(10)])
        self.assertEqual([COARSE_DRAG], self.story.swipes)
        self.assertEqual([], self.story.stops)


class TestCaps(Pan):

    def test_eight_coarse_pans_in_one_stretch_stop_failed(self):
        screens = (TOWARD_07, BEFORE_LAST_DRAG)
        at = 0.0
        for pan in range(8):
            self.settle(screens[pan % 2], at)
            at = self.after_pan()
        self.assertEqual([], self.story.stops)
        self.settle(screens[0], at)
        self.assertEqual([COARSE_DRAG] * 8, self.story.swipes)
        self.assertEqual([(story_chapters.PANNED.format(n=8), True)], self.story.stops)

    def test_twenty_coarse_pans_in_one_run_stop_failed_across_stretches_whatever_the_fine_ones(self):
        # `#05` at the edge of the middle takes a fine pan, the next two screens a coarse one each.
        screens = (MIDDLE, TOWARD_07, BEFORE_LAST_DRAG)
        at = 0.0
        for pan in range(30):
            if pan % 6 == 0:
                # Another handler played something: the next stretch starts after the gap.
                at += story_chapters.SETTLE_GAP + 1
            self.settle(screens[pan % 3], at)
            at = self.after_pan()
        self.assertEqual([], self.story.stops)
        self.settle(TOWARD_07, at + story_chapters.SETTLE_GAP + 1)
        self.assertEqual([FINE_DRAG, COARSE_DRAG, COARSE_DRAG] * 10, self.story.swipes)
        self.assertEqual([(story_chapters.PANNED.format(n=20), True)], self.story.stops)

    def test_fine_pans_stop_failed_at_their_own_cap_when_frames_miss_the_chapter_title(self):
        # A frame without the title ends the stretch after every pan, so the streak never forces a coarse pan.
        dead = FROM_LEFT_END[0]
        titleless = tuple(text for text in dead if not text[0].startswith("Chapter"))
        self.settle(TOWARD_07)
        at = self.after_pan() + story_chapters.SETTLE_GAP + 1
        for _ in range(story_chapters.FINE_CAP):
            self.settle(dead, at)
            self.assertFalse(self.offer(titleless, self.after_pan() + 1))
            at = self.after_pan() + 1
        self.assertEqual([], self.story.stops)
        self.settle(dead, at)
        self.assertEqual([COARSE_DRAG] + [FINE_DRAG] * 80, self.story.swipes)
        # The message counts every drag of the run, the coarse one too.
        self.assertEqual([(story_chapters.PANNED.format(n=81), True)], self.story.stops)


class TestWalk(Pan):
    """Whole walks over the map, each screen offered every 2 s and swapped for the next one after a pan."""

    def walk(self, screens):
        """Offer the screens in turn until Story stops, the last one staying on screen.

        Returns:
            The pans made, `F` for the fine drag, `C` for the coarse one and `?` for any other.
        """
        kinds = {FINE_DRAG: "F", COARSE_DRAG: "C"}
        screens = list(screens)
        at = 0.0
        for _ in range(100):
            before = len(self.story.swipes)
            self.offer(screens[0], at)
            if self.story.stops:
                return "".join(kinds.get(swipe, "?") for swipe in self.story.swipes)
            if len(self.story.swipes) > before:
                if len(screens) > 1:
                    screens.pop(0)
                at = self.after_pan()
            at += 2
        self.fail(f"Story never stopped after {len(self.story.swipes)} pans")

    def test_chapter_2_from_its_left_end_reaches_the_right_end_and_stops_done(self):
        # The fine step after six pans is modelled on the one measured there on a later start.
        screens = FROM_LEFT_END + (AFTER_SIX_PANS, shifted(AFTER_SIX_PANS, -0.075), RIGHT_END_WITH_HAVEN)
        self.assertEqual("FFCFFCFCC", self.walk(screens))
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)

    def test_a_start_with_08_at_the_edge_steps_it_in_then_finds_the_right_end(self):
        self.assertEqual("FCC", self.walk((STARTED_AT_08, AFTER_FINE_AT_08, RIGHT_END_WITH_HAVEN)))
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)

    def test_a_map_that_does_not_move_under_fine_pans_gets_a_coarse_one_then_stops_done(self):
        self.assertEqual("FFFC", self.walk(FROM_LEFT_END[:1]))
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)

    def test_a_new_stretch_starts_a_new_fine_streak(self):
        at = 0.0
        for _ in range(3):
            self.settle(FROM_LEFT_END[0], at)
            at = self.after_pan() + 1
        # Another handler held the screen past the gap: the fourth pan is fine again.
        self.settle(FROM_LEFT_END[0], at + story_chapters.SETTLE_GAP + 1)
        self.assertEqual([FINE_DRAG] * 4, self.story.swipes)

    def test_the_right_end_with_the_next_chapters_link_in_view_pans_once_then_stops_done(self):
        self.assertEqual("C", self.walk((RIGHT_END_WITH_HAVEN,)))
        self.assertEqual([(story_chapters.NOTHING_LEFT, False)], self.story.stops)


class TestMarks(Pan):

    def test_a_stop_for_any_reason_forgets_the_stretch_and_the_run_count(self):
        self.settle(TOWARD_07)
        self.assertEqual(1, getattr(self.story, story_chapters.PANS))
        self.story.disable()
        self.assertFalse(hasattr(self.story, story_chapters.IDLE))
        self.assertFalse(hasattr(self.story, story_chapters.PANS))

    def test_a_stop_forgets_the_fine_pans_of_the_run(self):
        self.settle(LEFT_END)
        self.assertEqual(1, getattr(self.story, story_chapters.FINES))
        self.assertFalse(hasattr(self.story, story_chapters.PANS))
        self.story.disable()
        self.assertFalse(hasattr(self.story, story_chapters.FINES))

    def test_another_screen_ends_the_stretch_and_keeps_the_run_count(self):
        self.settle(TOWARD_07)
        self.assertFalse(self.offer(LOBBY, self.after_pan()))
        self.assertFalse(hasattr(self.story, story_chapters.IDLE))
        self.assertEqual(1, getattr(self.story, story_chapters.PANS))

    def test_every_stop_drops_the_marks(self):
        """Wrapped on `BaseTask.disable`, the one call every way a run ends goes through."""
        from ok.task.task import BaseTask

        originals = BaseTask.enable, BaseTask.disable
        stopped = []
        try:
            BaseTask.disable = lambda task: stopped.append(task)
            with mock.patch.object(story_chapters, "_patched", False), mock.patch.object(story_chapters, "register") as register:
                story_chapters.apply()
            task = types.SimpleNamespace(**{name: True for name in story_chapters.MARKS})
            BaseTask.disable(task)
        finally:
            BaseTask.enable, BaseTask.disable = originals
        self.assertEqual([task], stopped)
        self.assertEqual({}, vars(task))
        register.assert_called_once_with(story_chapters.install)

    def test_a_start_drops_a_count_a_late_stop_left_behind(self):
        """A Stop between the pan's wait and its count lets the count be written after the marks were dropped."""
        from ok.task.task import BaseTask

        originals = BaseTask.enable, BaseTask.disable
        started = []
        try:
            BaseTask.enable = lambda task: started.append(task)
            with mock.patch.object(story_chapters, "_patched", False), mock.patch.object(story_chapters, "register"):
                story_chapters.apply()
            task = types.SimpleNamespace(**{story_chapters.PANS: 19, story_chapters.FINES: 79})
            BaseTask.enable(task)
        finally:
            BaseTask.enable, BaseTask.disable = originals
        self.assertEqual([task], started)
        self.assertEqual({}, vars(task))


class TestInput(Pan):

    def test_an_input_other_than_post_message_stops_story_without_a_drag(self):
        self.story = Story(self.clock, interaction=mock.Mock())
        self.settle(TOWARD_07)
        self.assertEqual([(story_chapters.NO_DRAG, True)], self.story.stops)
        self.assertEqual([], self.story.journal)

    def test_both_ends_of_the_drag_pass_the_skip_tutorial_check_first(self):
        self.settle(CHAPTER_OPEN)
        self.assertEqual(("check", [(1056, 918), (902, 918)], "drag"), self.story.journal[0])
        self.assertEqual("swipe", self.story.journal[1][0])

    def test_a_refused_drag_is_never_sent(self):
        story_chapters.skip_tutorial.check.side_effect = TaskDisabledException()
        for at in (0, 1, 2):
            self.offer(TOWARD_07, at)
        with self.assertRaises(TaskDisabledException):
            self.offer(TOWARD_07, 3)
        self.assertEqual([], self.story.swipes)


class TestNotAMap(Pan):

    def test_battle_missions_the_lobby_and_a_formation_are_never_panned(self):
        for name, texts in (("battle missions", BATTLE_MISSIONS), ("lobby", LOBBY), ("chaos formation", CHAOS_FORMATION)):
            with self.subTest(screen=name):
                self.story = Story(self.clock)
                self.assertEqual([False] * 8, [self.offer(texts, at) for at in range(8)])
                self.assertEqual([], self.story.journal)

    def test_a_node_number_outside_the_node_band_is_no_map(self):
        texts = (("Chapter 2", 0.403, 0.04), ("#08-1", 0.399, 0.347))
        self.assertEqual([False] * 8, [self.offer(texts, at) for at in range(8)])
        self.assertEqual([], self.story.journal)

    def test_spend_screens_are_left_alone(self):
        for name, screen_of in spend_screens():
            with self.subTest(screen=name):
                screen = screen_of()
                for at in range(8):
                    self.clock["now"] = 1000.0 + at
                    self.assertFalse(story_chapters.handle_chapter_map_idle(screen))
                self.assertEqual([], screen.taps)


class TestStoryList(Pan):
    """The pan behind Story's own handlers, on a map that has waited long enough to be panned."""

    def settled(self, frame=None, extra=(), texts=TOWARD_07):
        story = Story(self.clock, frame=frame)
        story.show(texts + extra)
        setattr(story, story_chapters.IDLE, {"nodes": frozenset(story_chapters.nodes_in_view(story)), "since": 990.0, "last": 999.0,
                                             "pans": 0, "fine": 0, "panned_from": None})
        return story

    def test_a_map_that_settled_is_panned_by_the_last_entry(self):
        handlers = fresh_story_list() + [story_chapters.handle_chapter_map_idle]
        story = self.settled()
        self.assertEqual("handle_chapter_map_idle", answering(handlers, story))
        self.assertEqual([COARSE_DRAG], story.swipes)

    def test_an_entrance_or_observe_in_view_goes_to_storys_own_handler(self):
        handlers = fresh_story_list() + [story_chapters.handle_chapter_map_idle]
        entrance, _ = drawn("enterstory")
        for expected, story in (("handle_enter_story_or_battle", self.settled(frame=entrance)),
                                ("handle_observe", self.settled(extra=(("观测", 0.75, 0.70),)))):
            with self.subTest(screen=expected):
                self.assertEqual(expected, answering(handlers, story))
                self.assertEqual(1, len(story.taps))
                self.assertEqual([], story.swipes)

    def test_a_frozen_map_passes_the_dialogue_tap_to_the_pan_and_a_frozen_bubble_does_not(self):
        # Story's list as installed ends with the dialogue tap, then the pan (`TestInstall`).
        handlers = fresh_story_list() + [dialogue.handle_dialogue, story_chapters.handle_chapter_map_idle]
        frozen = time.time() - dialogue.BUBBLE_AFTER_STUCK - 1
        story = self.settled(texts=OVERSHOOT[0])
        setattr(story, CLOCK, frozen)
        self.assertEqual("handle_chapter_map_idle", answering(handlers, story))
        self.assertEqual([], story.taps)
        self.assertEqual([COARSE_DRAG], story.swipes)
        bubble = Story(self.clock)
        bubble.all_texts = bubble_screen(dialogue.BUBBLE_AFTER_STUCK + 1).all_texts
        setattr(bubble, CLOCK, frozen)
        self.assertEqual("handle_dialogue", answering(handlers, bubble))
        self.assertEqual(1, len(bubble.taps))
        self.assertEqual([], bubble.swipes)


class TestInstall(unittest.TestCase):

    def test_the_pan_is_last_in_storys_list_behind_the_dialogue_tap_and_in_no_other_mode(self):
        spec = {"root": str(REPO_ROOT), "cases": {}}
        code = f"import json, sys\n{inspect.getsource(replay)}\nprint('REPLAY ' + json.dumps(replay(json.load(sys.stdin))))\n"
        done = subprocess.run([sys.executable, "-I", "-B", "-c", code], input=json.dumps(spec), capture_output=True, text=True, encoding="utf-8",
                              timeout=600, cwd=str(REPO_ROOT), env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
        lines = [line for line in done.stdout.splitlines() if line.startswith("REPLAY ")]
        self.assertTrue(lines, done.stderr[-2000:])
        shown = json.loads(lines[-1][len("REPLAY "):])
        self.assertEqual([], shown["failed"])
        story = shown["names"]["StoryMode"]
        self.assertEqual(["handle_dialogue", "handle_chapter_map_idle"], story[-2:])
        self.assertEqual(1, story.count("handle_chapter_map_idle"))
        for mode in ("ChaosMode", "SortieMode"):
            with self.subTest(mode=mode):
                self.assertNotIn("handle_chapter_map_idle", shown["names"][mode])


if __name__ == "__main__":
    unittest.main()
