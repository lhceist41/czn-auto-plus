"""Check that the Faint Memory warning is cancelled and the screen under it backed out of, never confirmed.

The warning boxes are the OCR of the dialog from the 2026-09-04 Chaos run, where upstream clicked Confirm on it.
"""

import sys
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en.hide_notice import handle_hide_notice  # noqa: E402
from src.en.memory_limit import STATE, handle_divine_epiphany, handle_memory_limit  # noqa: E402
from src.en.storage_full import StorageFull, handle_storage_full  # noqa: E402
from src.en.summary import handle_run_summary, handle_save_data  # noqa: E402
from tests.fakes import HEIGHT, WIDTH, FakeBox  # noqa: E402

SKIP_BUTTON = FakeBox("跳过", 0.951, 0.930, units="fraction")
# The reward screen as it sits under the dialog: the cards, and Skip in the bottom right.
REWARD_SCREEN = [
    FakeBox("Domain of Voracity", 0.272, 0.250, width=300, units="fraction"),
    FakeBox("Epiphany: Vytor", 0.501, 0.887, width=350, units="fraction"),
    SKIP_BUTTON,
]
SHOP_CANCEL_BUTTON = FakeBox("取消", 0.717, 0.931, units="fraction")
# The Dellang shop's removal screen: no Skip, only Cancel beside Remove along the bottom.
SHOP_REMOVAL_SCREEN = [
    FakeBox("请选择1张要移除的卡牌", 0.214, 0.049, width=420, units="fraction"),
    FakeBox("NA: Defense Response", 0.370, 0.432, width=200, units="fraction"),
    SHOP_CANCEL_BUTTON,
    FakeBox("移除", 0.936, 0.931, units="fraction"),
]
CANCEL_BUTTON = FakeBox("取消", 0.347, 0.632, units="fraction")
WARNING_DIALOG = [
    FakeBox("Selecting the reward will cause Faint Memory to exceed its limit.", 0.500, 0.392, width=1000, units="fraction"),
    FakeBox("Upon exceeding the limit, part of the Save Data will be altered.", 0.500, 0.432, width=960, units="fraction"),
    FakeBox("Faint Memory", 0.411, 0.525, width=180, units="fraction"),
    FakeBox("100 / 90 points", 0.643, 0.525, width=180, units="fraction"),
    CANCEL_BUTTON,
    FakeBox("确认", 0.666, 0.632, units="fraction"),
]
# The run summary as OCR read it at 08:29:25 on 2026-10-27, its deck drawn before its Confirm button.
RUN_SUMMARY = [
    FakeBox("Completion Time", 0.300, 0.300, width=200, units="fraction"),
    FakeBox("Score", 0.300, 0.400, units="fraction"),
    FakeBox("Knife Toss", 0.239, 0.750, width=180, units="fraction"),
]
DECK_VIEW = [FakeBox("Cards Owned", 0.500, 0.054, width=260, units="fraction"), FakeBox("Knife Toss", 0.130, 0.165, width=180, units="fraction")]
# The Save Data screens as OCR read them at 16:16:55 to 16:17:02 on 2026-10-29, before Next drew and after a save card was tapped.
SAVING = [FakeBox("Saving battle data", 0.500, 0.060, width=300, units="fraction"), FakeBox("5208 TB", 0.642, 0.816, units="fraction")]
COLLECTED = [FakeBox("存储数据收集完成", 0.505, 0.111, width=500, units="fraction"), FakeBox("42060TB", 0.559, 0.785, units="fraction")]
SAVE_DETAILS = [FakeBox("Save Data", 0.230, 0.170, width=150, units="fraction"), FakeBox("42060 TB", 0.320, 0.405, units="fraction"),
                FakeBox("Can Apply Mutation", 0.243, 0.819, width=230, units="fraction")]
HIDE_TODAY = FakeBox("Do not show again for today.", 0.500, 0.600, width=330, units="fraction")
DIVINE_CONFIRM_BUTTON = FakeBox("确认", 0.666, 0.690, units="fraction")
# The Divine Epiphany notice, as OCR read it on the Global client. It shares the warning's Faint Memory row and buttons.
DIVINE_NOTICE = [
    FakeBox("When obtaining a Card with Divine Epiphany, Faint Memory increases by 20 points.", 0.500, 0.353, width=1000, units="fraction"),
    FakeBox("Would you like to select this card?", 0.500, 0.393, width=420, units="fraction"),
    FakeBox("Faint Memory", 0.411, 0.486, width=180, units="fraction"),
    HIDE_TODAY,
    FakeBox("取消", 0.347, 0.690, units="fraction"),
    DIVINE_CONFIRM_BUTTON,
]
def storage_full(body, rest):
    """Build the dialog a full collection raises over Team Formation's Enter, as the Global client draws it.

    Args:
        body: The body's first line, which names the collection that is full.
        rest: The tail the body wraps onto.

    Returns:
        The dialog's OCR boxes.
    """
    return [
        FakeBox("Insufficient storage", 0.501, 0.360, width=340, units="fraction"),
        FakeBox(body, 0.500, 0.470, width=1340, units="fraction"),
        FakeBox(rest, 0.501, 0.508, units="fraction"),
        FakeBox("Move", 0.347, 0.640, units="fraction"),
        FakeBox("确认", 0.666, 0.640, units="fraction"),
    ]


# Read off the Global client on 2026-12-04 and 2026-12-07.
STORAGE_FULL = {
    "Save Data": storage_full("You cannot enter as it exceeds the possession limit of Save Data. Please organize and try", "again."),
    "Memory Fragments": storage_full("You cannot enter as it exceeds the possession limit of Memory Fragments. Please organize", "and try again."),
}


class FakeTask:
    """A mode showing one frame and recording the boxes clicked on it."""

    def __init__(self, boxes):
        self.all_texts = boxes
        self.width, self.height = WIDTH, HEIGHT
        self.clicked = []
        self.keys = []

    def send_key(self, key, *args, **kwargs):
        self.keys.append(key)

    def click_box(self, box, *args, **kwargs):
        self.clicked.append(box)

    def click(self, x, y):
        self.clicked.append(f"at ({x}, {y})")

    def move_relative(self, x, y):
        pass

    def log_info(self, message):
        pass

    def sleep(self, seconds):
        pass

    def box_of_screen(self, *box):
        return box

    def find_one(self, feature_name, box):
        return f"{feature_name} in {box}"


class TestMemoryLimit(unittest.TestCase):

    def test_the_warning_is_cancelled_then_the_screen_under_it_backed_out_of(self):
        """Confirm would alter the save data, and leaving the screen up would pick a card again and loop."""
        cases = (("reward", REWARD_SCREEN, SKIP_BUTTON), ("shop removal", SHOP_REMOVAL_SCREEN, SHOP_CANCEL_BUTTON))
        for label, screen, back_out in cases:
            with self.subTest(label):
                task = FakeTask(screen + WARNING_DIALOG)
                self.assertTrue(handle_memory_limit(task))
                self.assertEqual([CANCEL_BUTTON], task.clicked)

                task.all_texts = screen
                self.assertTrue(handle_memory_limit(task))
                self.assertEqual([CANCEL_BUTTON, back_out], task.clicked)

                # The back-out is owed once, so the next such screen is left to upstream.
                self.assertFalse(handle_memory_limit(task))

    def test_a_skip_long_after_the_cancel_is_left_alone(self):
        task = FakeTask(REWARD_SCREEN)
        setattr(task, STATE, time.monotonic() - 60)
        self.assertFalse(handle_memory_limit(task))
        self.assertEqual([], task.clicked)

    def test_the_warning_is_held_even_when_cancel_was_not_read(self):
        """Declining the frame would hand it to `handle_center_confirm`, which clicks Confirm."""
        task = FakeTask(REWARD_SCREEN + [box for box in WARNING_DIALOG if box is not CANCEL_BUTTON])
        self.assertTrue(handle_memory_limit(task))
        self.assertEqual([], task.clicked)

    def test_the_divine_epiphany_notice_is_confirmed_and_not_mistaken_for_the_warning(self):
        """The warning's Cancel would leave the Epiphany page picking the same card forever."""
        task = FakeTask(DIVINE_NOTICE)
        self.assertFalse(handle_memory_limit(task))
        self.assertTrue(handle_divine_epiphany(task))
        self.assertEqual([DIVINE_CONFIRM_BUTTON], task.clicked)

    def test_the_notice_is_hidden_for_the_day_once(self):
        """A second tap would untick the box, so the next frame has to fall through to Confirm."""
        task = FakeTask(DIVINE_NOTICE)
        self.assertTrue(handle_hide_notice(task))
        self.assertFalse(handle_hide_notice(task))
        self.assertEqual([HIDE_TODAY], task.clicked)

    def test_the_end_of_turn_warning_is_not_hidden(self):
        """`battle.py` reads this warning to take back a turn ended too early, so it has to keep coming."""
        task = FakeTask([FakeBox("Cards in your hand can still be used.", 0.500, 0.400, width=600, units="fraction"),
                         FakeBox("Do not show until next login", 0.500, 0.500, width=330, units="fraction")])
        self.assertFalse(handle_hide_notice(task))
        self.assertEqual([], task.clicked)


class TestStorageFull(unittest.TestCase):

    def test_a_full_collection_stops_the_run_on_an_error_that_names_it(self):
        """Its Confirm only closes it and Enter reopens it, so `handle_center_confirm` would loop on it."""
        for collection, boxes in STORAGE_FULL.items():
            with self.subTest(collection):
                task = FakeTask(boxes)
                with self.assertRaisesRegex(StorageFull, collection):
                    handle_storage_full(task)
                self.assertEqual([], task.clicked)
                self.assertEqual([], task.keys)
        self.assertFalse(handle_storage_full(FakeTask(WARNING_DIALOG)))

    def test_a_dialog_split_after_of_still_stops_and_other_collections_do_not(self):
        """OCR can break the warning right after `of`, across two boxes on one line or wrapped onto the next."""
        prefix = "You cannot enter as it exceeds the possession limit of"
        for collection in ("Save Data", "Memory Fragments"):
            same_line = [
                FakeBox("Insufficient storage", 0.501, 0.360, width=340, units="fraction"),
                FakeBox(prefix, 0.380, 0.470, width=760, units="fraction"),
                FakeBox(f"{collection}. Please organize and try again.", 0.720, 0.470, width=540, units="fraction"),
                FakeBox("Move", 0.347, 0.640, units="fraction"),
                FakeBox("确认", 0.666, 0.640, units="fraction"),
            ]
            wrapped = storage_full(prefix, f"{collection}. Please organize and try again.")
            ocr_folded = storage_full(
                "You cannot enter as it exceeds the possession limitof",
                f"{collection[0].lower()}{collection[1:].replace(' ', '  ')}. Please organize and try again.",
            )
            for layout, boxes in (("same line", same_line), ("wrapped", wrapped), ("ocr folded", ocr_folded)):
                with self.subTest(collection=collection, layout=layout):
                    task = FakeTask(boxes)
                    with self.assertRaisesRegex(StorageFull, collection):
                        handle_storage_full(task)
                    self.assertEqual([], task.clicked)
                    self.assertEqual([], task.keys)
        for other in ("Aether", "Equipment"):
            for layout, boxes in (("single", storage_full(f"{prefix} {other}. Please organize and try", "again.")),
                                  ("split", storage_full(prefix, f"{other}. Please organize and try again."))):
                with self.subTest(other=other, layout=layout):
                    task = FakeTask(boxes)
                    self.assertFalse(handle_storage_full(task))
                    self.assertEqual([], task.clicked)
                    self.assertEqual([], task.keys)


class TestRunSummary(unittest.TestCase):
    """The summary's deck must not be tapped as an event option, and a deck view opened anyway is closed."""

    def test_each_screen(self):
        for name, screen, claimed, clicked in (("summary", RUN_SUMMARY, True, []), ("deck view", DECK_VIEW, True, ["close_page"]),
                                               ("anything else", REWARD_SCREEN, False, [])):
            with self.subTest(screen=name):
                task = FakeTask(screen)
                self.assertEqual(claimed, handle_run_summary(task))
                self.assertEqual(clicked, [box.split(" ")[0] for box in task.clicked])


class TestSaveData(unittest.TestCase):
    """The Save Data cards must not be tapped as event options, and a save's details opened anyway are closed."""

    def test_each_screen(self):
        for name, screen, claimed, clicked in (("saving", SAVING, True, []), ("collected", COLLECTED, True, []),
                                               ("details", SAVE_DETAILS, True, ["at (0.883, 0.156)"]), ("anything else", REWARD_SCREEN, False, [])):
            with self.subTest(screen=name):
                task = FakeTask(screen)
                self.assertEqual(claimed, handle_save_data(task))
                self.assertEqual(clicked, task.clicked)


if __name__ == "__main__":
    unittest.main()
