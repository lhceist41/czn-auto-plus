"""Check that the fork's patches stack on each other instead of fighting.

Several modules wrap the same upstream function - `select_card` is wrapped by both the pin filter and the
row preference - and every install runs once per task load, once per mode. Before `handlers.wrap` each module
carried its own marker attribute, so neither could see the other's, and the stack grew by one layer per module
per load. Nothing failed loudly; the wrappers just piled up for the life of the process.
"""

import sys
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import deck, desire, dialogue, epiphany, equipment, events, handlers, pins, shop  # noqa: E402
from src.en.handlers import WRAPS  # noqa: E402

MODES = 3


def named(name):
    """Build a stand-in handler carrying a given name.

    Args:
        name: The `__name__` the handler should report.

    Returns:
        A function that declines every frame.
    """
    def handler(*args, **kwargs):
        return False

    handler.__name__ = name
    return handler


def names(module):
    """Read a mode's handler names in order.

    Args:
        module: The stand-in mode holding a `PAGE_HANDLERS` list.

    Returns:
        A list of names.
    """
    return [handler.__name__ for handler in module.PAGE_HANDLERS]


def fake_utils():
    """Build a stand-in for `utils` carrying every function the four modules patch.

    Returns:
        A namespace.
    """
    return types.SimpleNamespace(
        handle_shop=named("handle_shop"),
        handle_equipment=named("handle_equipment"),
        handle_card_reward=named("handle_card_reward"),
        handle_view_original=named("handle_view_original"),
        handle_card_assign=named("handle_card_assign"),
        select_card=named("select_card"),
        recognize_cards=named("recognize_cards"),
        recognize_cards_in_deck=named("recognize_cards_in_deck"),
        _get_current_credit=lambda task: 0,
    )


class TestPatchComposition(unittest.TestCase):
    """Installing every module, as many times as the run would."""

    def setUp(self):
        self.utils = fake_utils()
        self.module = types.ModuleType("fake_mode_for_composition_test")
        self.module.PAGE_HANDLERS = [named(name) for name in
                                     ("handle_equipment", "handle_shop", "handle_card_reward",
                                      "handle_view_original")]
        sys.modules[self.module.__name__] = self.module

    def tearDown(self):
        sys.modules.pop(self.module.__name__, None)

    def install_all(self):
        """Run every module's install, the way one task load does."""
        for module in (epiphany, pins, deck, equipment, shop):
            module.install(self.utils)

    def test_select_card_carries_every_change(self):
        self.install_all()
        self.assertEqual({epiphany.TAG, pins.NARROW_TAG, pins.EARLY_TAG, deck.TAG, deck.COPY_TAG, deck.GRID_TAG, deck.ORDER_TAG, shop.BASIC_TAG},
                         set(getattr(self.utils.select_card, WRAPS)))

    def test_select_card_does_not_stack_over_repeated_loads(self):
        for _ in range(MODES):
            self.install_all()
        self.assertEqual(8, len(getattr(self.utils.select_card, WRAPS)))

    def test_equipment_carries_every_change_once(self):
        for _ in range(MODES):
            self.install_all()
        self.assertEqual([equipment.UPGRADE_TAG, equipment.PLACEMENT_TAG, equipment.RECOMMENDED_TAG, equipment.MYTHIC_TAG,
                          equipment.SLOT_TAG, equipment.PICK_TAG, equipment.SELECTED_TAG, equipment.DRAWN_TAG], list(getattr(self.utils.handle_equipment, WRAPS)))

    def test_the_card_reward_screen_carries_the_pin_filter_once(self):
        for _ in range(MODES):
            self.install_all()
        self.assertEqual([pins.NARROW_TAG, pins.REWARD_TAG], list(getattr(self.utils.handle_card_reward, WRAPS)))

    def test_every_patched_handler_reaches_the_mode_list(self):
        self.install_all()
        for handler in self.module.PAGE_HANDLERS:
            with self.subTest(handler=handler.__name__):
                self.assertIs(handler, getattr(self.utils, handler.__name__))

    def test_the_order_modules_install_in_does_not_matter(self):
        one = fake_utils()
        for module in (pins, deck, equipment, shop):
            module.install(one)
        other = fake_utils()
        for module in (shop, equipment, deck, pins):
            module.install(other)
        self.assertEqual(set(getattr(one.select_card, WRAPS)), set(getattr(other.select_card, WRAPS)))


class TestDesireRegistration(unittest.TestCase):
    """Where each screen a Desire card can arrive on is claimed from."""

    def setUp(self):
        self.utils = fake_utils()
        self.module = types.ModuleType("fake_mode_for_desire_test")
        self.module.PAGE_HANDLERS = [named(name) for name in
                                     ("handle_equipment", "handle_confirm", "handle_shop",
                                      "handle_card_reward", "handle_view_original",
                                      "handle_card_assign")]
        sys.modules[self.module.__name__] = self.module

    def tearDown(self):
        sys.modules.pop(self.module.__name__, None)

    def names(self):
        """Report the handler list as names.

        Returns:
            A list of `__name__`.
        """
        return [handler.__name__ for handler in self.module.PAGE_HANDLERS]

    def test_the_reward_screen_outranks_the_confirm_button(self):
        # The screen's Confirm is greyed until a card is chosen, so the confirm handler spinning on it is
        # exactly what stalled the run for ten seconds.
        desire.install(self.utils)
        listed = names(self.module)
        self.assertLess(listed.index("handle_desire_reward"), listed.index("handle_confirm"))

    def test_the_inherit_screen_outranks_the_ordinary_card_reward(self):
        # Both screens are titled "Card Reward"; whichever handler runs first claims it, and upstream's
        # presses Skip.
        desire.install(self.utils)
        listed = names(self.module)
        self.assertLess(listed.index("handle_desire_inherit"), listed.index("handle_card_reward"))

    def test_installing_again_does_not_duplicate(self):
        for _ in range(MODES):
            desire.install(self.utils)
        listed = names(self.module)
        for name in ("handle_desire_reward", "handle_desire_inherit"):
            with self.subTest(name=name):
                self.assertEqual(1, listed.count(name))

    def test_the_granted_card_screen_carries_the_change_once(self):
        # An event's Desire card lands on the card assign screen, not on either of the Desire screens.
        for _ in range(MODES):
            desire.install(self.utils)
        self.assertEqual([desire.ASSIGN_TAG], list(getattr(self.utils.handle_card_assign, WRAPS)))
        self.assertIn(self.utils.handle_card_assign, self.module.PAGE_HANDLERS)

    def test_a_mode_loaded_later_gets_them_too(self):
        desire.install(self.utils)
        later = types.ModuleType("fake_late_mode_for_desire_test")
        later.PAGE_HANDLERS = [named("handle_confirm"), named("handle_card_reward")]
        sys.modules[later.__name__] = later
        try:
            desire.install(self.utils)
            listed = [handler.__name__ for handler in later.PAGE_HANDLERS]
            self.assertIn("handle_desire_reward", listed)
            self.assertIn("handle_desire_inherit", listed)
        finally:
            sys.modules.pop(later.__name__, None)

    def test_tolerates_a_missing_module(self):
        desire.install(None)


class TestAnchorSurvivesWrapping(unittest.TestCase):
    """Keeping the name a later patch anchors itself to.

    `src/en/dialogue.py` appends its narration handler after `handle_event_task`, which `src/en/events.py`
    has already wrapped. For two days that wrapper reported a name of its own, so the anchor was gone by the
    time the append looked for it and the narration handler was never installed at all - silently, because a
    missing anchor is also how a handler is kept out of a mode it was never measured on.
    """

    def setUp(self):
        self.utils = types.SimpleNamespace(handle_event_task=named("handle_event_task"),
                                           recognize_event_options=named("recognize_event_options"))
        self.module = types.ModuleType("fake_mode_for_anchor_test")
        self.module.PAGE_HANDLERS = [named("handle_confirm"), named("handle_event_task")]
        sys.modules[self.module.__name__] = self.module

    def tearDown(self):
        sys.modules.pop(self.module.__name__, None)

    def test_the_ranking_wrapper_answers_to_the_name_it_stands_in_for(self):
        events.install(self.utils)
        self.assertEqual(["handle_confirm", "handle_event_task"], names(self.module))

    def test_the_narration_handler_still_finds_its_anchor(self):
        events.install(self.utils)
        # Judged on this test's own list: the append count also takes in any real mode an earlier test imported.
        handlers.append(dialogue.handle_dialogue, dialogue.MODE_ANCHOR)
        self.assertEqual(["handle_confirm", "handle_event_task", "handle_dialogue"], names(self.module))

    def test_the_change_is_carried_once_however_many_times_it_installs(self):
        for _ in range(MODES):
            events.install(self.utils)
        self.assertEqual([events.TAG], list(getattr(self.utils.handle_event_task, WRAPS)))
        self.assertEqual(["handle_confirm", "handle_event_task"], names(self.module))

    def test_tolerates_a_missing_module(self):
        events.install(None)


if __name__ == "__main__":
    unittest.main()
