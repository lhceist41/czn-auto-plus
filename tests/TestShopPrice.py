"""Check that a run shop's purchase pages press Buy only once the price has read, over upstream's own handlers."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

# Held here rather than looked up by name, since other modules in the same run stand stubs in for it.
import utils  # noqa: E402

from src.en import shop_price  # noqa: E402
from src.en.handlers import WRAPS, standing_in  # noqa: E402
from tests.fakes import FakeBox  # noqa: E402

CREDITS = 239
# Cancel, Buy and the price where a capture of the Purchase Card page drew them across the bottom band.
CANCEL = ("取消", 0.374, 0.931)
BUY = ("购买", 0.550, 0.930)
PRICE_AT = (0.719, 0.931)
# The struck-through price before the discounted one, read with its strike marks, which upstream cannot parse.
UNREADABLE = "-101-71"
LEVEL_ROW = FakeBox("LEVEL", 0.449, 0.335)
CARD_PAGE = [("请选择要接受卡牌的主战员", 0.863, 0.133, 500), ("购买卡牌", 0.500, 0.130, 250)]
GEAR_PAGE = [("装备", 0.499, 0.126, 80), ("请选择主战员", 0.921, 0.135, 250)]


class Clock:
    """Monotonic time the test moves by hand."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


class ShopTask:
    """A run on a purchase page, recording every press."""

    width, height = 1920, 1080

    def __init__(self, page):
        self.name = "test"
        self.page = page
        self.all_texts = []
        self.config, self.default_config = {}, {}
        self.node_status, self.member_status = {}, {}
        self.pressed = []

    def show(self, price):
        """Draw the page with the price beside Buy reading as given, or no price at all.

        Args:
            price: The price's text, or None for no price box.

        Returns:
            The task.
        """
        texts = [*self.page, (*CANCEL, 200), (*BUY, 200)] + ([(price, *PRICE_AT, 100)] if price is not None else [])
        self.all_texts = [FakeBox(name, x, y, width=width) for name, x, y, width in texts]
        return self

    def click_box(self, box, *args, **kwargs):
        self.pressed.append(box.name)

    def sleep(self, *args, **kwargs):
        pass

    def log_info(self, message, *args, **kwargs):
        pass


def upstream(name):
    """Find upstream's own handler under whatever wrappers other tests in this process left on the module.

    Args:
        name: The handler's name on `utils`.

    Returns:
        The vendored function itself.
    """
    function = getattr(utils, name)
    while getattr(function, WRAPS, None):
        cells = dict(zip(function.__code__.co_freevars, function.__closure__ or ()))
        function = cells["handler"].cell_contents
    return function


def card_stand_ins(task):
    """Stand in upstream's reads behind the Purchase Card page: one listed card, one combatant row, the run's Credits.

    Args:
        task: The task whose presses the row tap records.

    Returns:
        A context manager.
    """
    return standing_in(
        utils,
        _get_game_text=lambda task_, text: text,
        _get_current_credit=lambda task_: CREDITS,
        recognize_cards=lambda task_, **kwargs: [{"name": "Pulverize", "description": "150% Damage"}],
        _get_card_list=lambda task_, key: ["Pulverize"],
        _get_card_reward_priority=lambda task_: ["Pulverize"],
        _find_member_level_tags=lambda task_, region, page=None: [LEVEL_ROW],
        _find_target_member_index=lambda task_, rows, region, **kwargs: 0,
        _move_and_click=lambda task_, x, y: task.pressed.append("row"),
        _record_neutral_card=lambda task_: None,
    )


def gear_stand_ins(task):
    """Stand in upstream's reads behind the equipment purchase page: a piece that upgrades the first combatant, and the Credits.

    Args:
        task: The task whose presses the row tap records.

    Returns:
        A context manager.
    """
    return standing_in(
        utils,
        _get_game_text=lambda task_, text: text,
        _get_current_credit=lambda task_: CREDITS,
        _equipment_state=lambda task_: {"names": [""] * 3, "descriptions": [""] * 3, "qualities": [""] * 3},
        _equipment_info=lambda task_, *regions: {"name": "Sword", "description": "Attack +10", "slot": 0, "quality": ""},
        _find_member_level_tags=lambda task_, region, page=None: [LEVEL_ROW],
        _find_target_member_index=lambda task_, rows, region, **kwargs: None,
        _member_equipment_qualities=lambda task_, row: [None, None, None],
        _current_equipment_for_slot=lambda task_, equipment, slot: ("", ""),
        _should_install_equipment=lambda task_, *args: (True, "the slot is bare"),
        _move_and_click=lambda task_, x, y: task.pressed.append("row"),
    )


PAGES = {
    "Purchase Card": (CARD_PAGE, "handle_card_assign", shop_price.card_purchase, shop_price.CARD_UNREAD, card_stand_ins),
    "Purchase Equipment": (GEAR_PAGE, "handle_equipment", shop_price.gear_purchase, shop_price.GEAR_UNREAD, gear_stand_ins),
}


class TestShopPrice(unittest.TestCase):
    """Both purchase pages, each over upstream's own handler."""

    def setUp(self):
        self.clock = Clock()
        patcher = mock.patch.object(shop_price, "time", self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_page(self, label, prices, seconds=0.5, guarded=True):
        """Show a purchase page once per price, a fixed time apart, through the guard over upstream's handler.

        Args:
            label: The page, a key of `PAGES`.
            prices: Each pass's price text, None for no price box.
            seconds: The time between passes.
            guarded: False runs upstream's handler bare, which is what the guard's removal leaves.

        Returns:
            `(task, claims)`: the task with its presses, and what the handler returned on each pass.
        """
        page, name, read, attribute, stand_ins = PAGES[label]
        task = ShopTask(page)
        handler = upstream(name)
        if guarded:
            handler = shop_price.reading_the_price(handler, utils, read, attribute, label)
        claims = []
        with stand_ins(task):
            for price in prices:
                claims.append(handler(task.show(price)))
                self.clock.now += seconds
        return task, claims

    def test_upstream_is_the_handler_under_test(self):
        for _, name, *_ in PAGES.values():
            with self.subTest(name=name):
                function = upstream(name)
                self.assertEqual((utils.__name__, name), (function.__module__, function.__qualname__))

    def test_an_unread_price_is_held_then_cancelled_without_buying(self):
        for label in PAGES:
            for unread in (None, UNREADABLE, "0", "000"):
                with self.subTest(page=label, price=unread):
                    # Passes at 0, 0.5, 1.0 and 1.5 seconds are held; the pass at 2.0 seconds cancels.
                    task, claims = self.run_page(label, [unread] * 5)
                    self.assertEqual([True] * 5, claims)
                    self.assertEqual(["取消"], task.pressed)

    def test_nothing_is_pressed_while_the_price_is_read_again(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, claims = self.run_page(label, [None] * 4)
                self.assertEqual([True] * 4, claims)
                self.assertEqual([], task.pressed)

    def test_a_price_that_reads_on_a_later_pass_buys_once(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, _ = self.run_page(label, [None, UNREADABLE, "71"])
                self.assertEqual(["row", "购买"], task.pressed)

    def test_a_glued_discount_still_reads_and_buys(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, _ = self.run_page(label, ["10171"])
                self.assertEqual(["row", "购买"], task.pressed)

    def test_a_readable_price_within_the_credits_buys(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, _ = self.run_page(label, ["71"])
                self.assertEqual(["row", "购买"], task.pressed)

    def test_a_readable_price_above_the_credits_cancels(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, _ = self.run_page(label, [str(CREDITS + 1)])
                self.assertEqual(["取消"], task.pressed[-1:])
                self.assertNotIn("购买", task.pressed)

    def test_a_readable_price_behaves_as_upstream_alone(self):
        for label in PAGES:
            for price in ("71", str(CREDITS), str(CREDITS + 1)):
                with self.subTest(page=label, price=price):
                    guarded, _ = self.run_page(label, [price])
                    bare, _ = self.run_page(label, [price], guarded=False)
                    self.assertEqual(bare.pressed, guarded.pressed)

    def test_a_zero_price_is_held_like_an_unread_one(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, claims = self.run_page(label, ["0"] * 4 + ["71"])
                self.assertEqual([True] * 5, claims)
                self.assertEqual(["row", "购买"], task.pressed)
                # Upstream alone takes 0 for a price that fits and buys on the first pass.
                bare, _ = self.run_page(label, ["0"], guarded=False)
                self.assertIn("购买", bare.pressed)

    def test_upstream_alone_buys_on_an_unread_price(self):
        """The guard's removal: the reason it exists, and the negative control for the tests above."""
        for label in PAGES:
            with self.subTest(page=label):
                task, _ = self.run_page(label, [None], guarded=False)
                self.assertIn("购买", task.pressed)

    def test_the_wait_starts_afresh_after_a_cancel_and_after_a_read(self):
        for label in PAGES:
            with self.subTest(page=label):
                # Cancelled at 2.0 s, then the next visit's first unread pass is held again.
                task, claims = self.run_page(label, [None] * 5 + [None])
                self.assertEqual(["取消"], task.pressed)
                # A pass that reads (bought) clears the wait, so the next unread pass is held rather than cancelled.
                task, _ = self.run_page(label, [None] * 4 + ["71"] + [None], seconds=0.5)
                self.assertEqual(["row", "购买"], task.pressed)

    def test_another_screen_clears_the_wait(self):
        for label, (page, name, read, attribute, stand_ins) in PAGES.items():
            with self.subTest(page=label):
                task = ShopTask(page)
                handler = shop_price.reading_the_price(lambda task_: False, utils, read, attribute, label)
                with stand_ins(task):
                    handler(task.show(None))
                    self.assertIsNotNone(getattr(task, attribute))
                    task.all_texts = [FakeBox("离开", 0.9, 0.9)]
                    self.assertFalse(handler(task))
                self.assertIsNone(getattr(task, attribute))

    def test_passes_a_long_way_apart_start_the_wait_afresh(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, claims = self.run_page(label, [None] * 3, seconds=shop_price.UNREAD_GAP_SECONDS)
                self.assertEqual([True] * 3, claims)
                self.assertEqual([], task.pressed)

    def test_a_slow_loop_still_reads_twice_before_it_cancels(self):
        for label in PAGES:
            with self.subTest(page=label):
                task, _ = self.run_page(label, [None, None], seconds=shop_price.UNREAD_SECONDS + 5)
                self.assertEqual(["取消"], task.pressed)
                task, _ = self.run_page(label, [None], seconds=shop_price.UNREAD_SECONDS + 5)
                self.assertEqual([], task.pressed)

    def test_a_page_missing_a_button_is_left_to_upstream(self):
        for label, (page, name, read, attribute, stand_ins) in PAGES.items():
            with self.subTest(page=label):
                calls = []
                handler = shop_price.reading_the_price(lambda task_: calls.append(task_) or False, utils, read, attribute, label)
                task = ShopTask(page)
                with stand_ins(task):
                    task.show(None)
                    task.all_texts = [box for box in task.all_texts if box.name != "购买"]
                    self.assertFalse(handler(task))
                self.assertEqual(1, len(calls))
                self.assertEqual([], task.pressed)

    def test_other_screens_reach_the_handler_untouched(self):
        for label, (page, name, read, attribute, stand_ins) in PAGES.items():
            with self.subTest(page=label):
                handler = shop_price.reading_the_price(lambda task_: "upstream", utils, read, attribute, label)
                task = ShopTask(page[:1])
                with stand_ins(task):
                    self.assertEqual("upstream", handler(task.show(None)))

    def test_the_constants_are_upstreams_own_reads(self):
        source = Path(utils.__file__).read_text(encoding="utf-8")
        for literal in ("(0.326, 0.057, 0.671, 0.210)", "0.016 <= ", "<= 0.995", "0.878 <= ", "<= 0.996", "0.863, 0.133",
                        "0.499, 0.126", "0.921, 0.135", "0.013 <= ", "<= 0.992", "0.881 <= ", "<= 0.994",
                        "未识别到价格，按价格低于当前信用点继续购买"):
            with self.subTest(literal=literal):
                self.assertIn(literal, source)

    def cancel_unread(self, task, label):
        """Cancel one purchase on a page whose price never reads, as the guard does after its wait.

        Args:
            task: The run, which carries the visit's cancels.
            label: The page, a key of `PAGES`.
        """
        page, name, read, attribute, stand_ins = PAGES[label]
        handler = shop_price.reading_the_price(upstream(name), utils, read, attribute, label)
        task.page = page
        with stand_ins(task):
            for _ in range(5):
                handler(task.show(None))
                self.clock.now += 0.5

    def shop_pass(self, task):
        """Run one shop pass through the leave check, over a handler that records it was reached.

        Args:
            task: The run.

        Returns:
            What the wrapped handler returned: "shop" when the shop was reached, False when it declined the shelf.
        """
        return shop_price.leaving_after_unread_prices(lambda task_: "shop")(task)

    def test_the_second_unread_cancel_in_a_visit_leaves_the_shop(self):
        for first, second in (("Purchase Card", "Purchase Card"), ("Purchase Card", "Purchase Equipment")):
            with self.subTest(first=first, second=second):
                task = ShopTask(CARD_PAGE)
                task.node_status = {"shop": True}
                self.assertEqual("shop", self.shop_pass(task))
                task.node_status["shop"] = False
                self.cancel_unread(task, first)
                self.assertEqual(["取消"], task.pressed)
                self.assertEqual("shop", self.shop_pass(task))
                self.cancel_unread(task, second)
                self.assertEqual(["取消", "取消"], task.pressed)
                for _ in range(3):
                    self.assertIs(False, self.shop_pass(task))

    def test_a_new_shop_visit_starts_with_no_cancels(self):
        task = ShopTask(CARD_PAGE)
        task.node_status = {"shop": False}
        self.cancel_unread(task, "Purchase Card")
        self.cancel_unread(task, "Purchase Card")
        self.assertIs(False, self.shop_pass(task))
        task.node_status["shop"] = True
        self.assertEqual("shop", self.shop_pass(task))
        self.assertIsNone(getattr(task, shop_price.CANCELS))

    def test_a_bought_or_cancelled_purchase_with_a_readable_price_does_not_count(self):
        for price in ("71", str(CREDITS + 1)):
            with self.subTest(price=price):
                task, _ = self.run_page("Purchase Card", [price])
                self.assertIsNone(getattr(task, shop_price.CANCELS, None))

    def test_a_fresh_start_forgets_the_wait(self):
        from ok.task.task import BaseTask
        started = []
        with mock.patch.object(shop_price, "_patched", False), mock.patch.object(shop_price, "register"), \
                mock.patch.object(BaseTask, "enable", lambda self: started.append(dict(vars(self)))):
            shop_price.apply()
            task = SimpleNamespace(**{shop_price.CARD_UNREAD: (1.0, 1.5), shop_price.GEAR_UNREAD: (1.0, 1.5), shop_price.CANCELS: 2, "kept": 1})
            BaseTask.enable(task)
        self.assertEqual([{"kept": 1}], started)

    def test_install_wraps_both_handlers_once(self):
        module = SimpleNamespace(handle_card_assign=lambda task: "card", handle_equipment=lambda task: "gear", handle_shop=lambda task: "shop",
                                 __name__="utils")
        for name in ("handle_card_assign", "handle_equipment", "handle_shop"):
            getattr(module, name).__name__ = name
        with mock.patch("src.en.handlers.replace", return_value=0):
            shop_price.install(module)
            shop_price.install(module)
        self.assertEqual((shop_price.CARD_TAG,), getattr(module.handle_card_assign, WRAPS))
        self.assertEqual((shop_price.GEAR_TAG,), getattr(module.handle_equipment, WRAPS))
        self.assertEqual((shop_price.LEAVE_TAG,), getattr(module.handle_shop, WRAPS))
        self.assertEqual(("handle_card_assign", "handle_equipment", "handle_shop"),
                         (module.handle_card_assign.__name__, module.handle_equipment.__name__, module.handle_shop.__name__))


if __name__ == "__main__":
    unittest.main()
