"""What Story's own screen handlers and `StoryMode` do with a screen: which screen each one answers and where it taps.

Each test states a screen (the text OCR read and the templates drawn on it) and checks the effect: whether the handler
takes the frame and whether its one tap lands on the label or the icon that screen is answered by. Nothing here pins a
tap point, a wait or a match threshold, so any handler that answers the same screens the same way passes.

Templates are matched for real, by ok-script's own `FeatureSet` on the frame's pixels, with the game's own template
images drawn where the asset file records them. Text arrives as the handlers receive it: already through the catalog
(`ocr.po`) and simplified, so "CLEAR" reads 完成 and "Observe" reads 观测.

Observe is read off two captured chapter maps of the Global client, their pixels and the text the app's OCR read on
them. No capture of the Global client shows CLEAR or 入场 on a Story screen, so those two cues are set by hand.

The recharge, rescue, carnival and lobby screens come from captures of the Global client, as other tests already read
them; the purchase dialog is set by hand after them. None of Story's own handlers may act on them; a handler that did
would tap past the spend guard.
"""

import gettext
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import ok  # noqa: E402
from ok import TriggerTask  # noqa: E402
from ok.feature.Box import Box  # noqa: E402
from ok.feature.FeatureSet import FeatureSet  # noqa: E402

import StoryMode as story_mode  # noqa: E402
import utils_story  # noqa: E402

WIDTH, HEIGHT = 1920, 1080
IMAGES = REPO_ROOT / "tests" / "images"
COCO = REPO_ROOT / "ok_tasks" / "assets" / "coco_annotations.json"

# The handlers Story still runs from its own module. Skip Story and Auto Chat are replaced by the fork's own at run time.
OWN = ("handle_story_complete", "handle_close_dialog", "handle_view_event", "handle_enter_stage", "handle_enter_story_or_battle",
       "handle_observe")
REPLACED = ("handle_skip_story", "handle_auto_chat")
# Story's list from first offered to last; the first entry that takes a frame ends the pass.
PRIORITY = ("handle_center_confirm", "handle_story_complete", "handle_skip_story", "handle_view_event", "handle_confirm", "handle_enter",
            "handle_enter_stage", "handle_close_page", "handle_enter_story_or_battle", "handle_observe", "handle_next_step",
            "handle_battle_auto_check", "handle_event_task", "handle_auto_chat", "handle_close_dialog")

# Where the Global client prints the cropped captures, as `(left, top, right, bottom)` fractions of a 1080p frame.
MINUS_CROP = (0.680, 0.805, 0.712, 0.860)
SCENE_REGION = (0.0, 0.02, 0.23, 0.28)
CARNIVAL_CROP = (0.20, 0.85, 1.0, 0.93)

# Chapter 3's map with its cleared episodes on the left and stage #05's Observe on the right.
OBSERVE_MAP = (
    ("N", 0.519, 0.023), ("N", 0.972, 0.028), ("4", 0.261, 0.041), ("Chapter 3", 0.476, 0.040), ("D", 0.746, 0.043), ("故事", 0.106, 0.048),
    ("Wolf in Sheep's Clothing", 0.192, 0.282), ("#04-1", 0.233, 0.345), ("is' In", 0.013, 0.436), ("#05", 0.696, 0.505), ("观测", 0.783, 0.503),
    ("A Sword for One", 0.168, 0.590), ("#04-2", 0.231, 0.656),
)
# Chapter 1's map centred on stage #05's Observe, with the stage's tip open below it.
OBSERVE_TIP = (
    ("N", 0.504, 0.022), ("Chapter1", 0.459, 0.041), ("兴Return", 0.965, 0.436), ("#5", 0.466, 0.505), ("观测", 0.553, 0.503),
    ("Discover which Chaos the next story", 0.593, 0.659), ("unfolds in.", 0.501, 0.694),
)

# The Recharge Aether dialog, its slider preselected at 99 units; its Confirm spends Cells.
RECHARGE_AETHER = (
    ("5,259", 0.826, 0.048), ("5/240+", 0.953, 0.046), ("Recharge Aether", 0.502, 0.138), ("Select recharging method", 0.501, 0.220),
    ("In Possession", 0.255, 0.450), ("99", 0.359, 0.451), ("0", 0.454, 0.452), ("7", 0.549, 0.450), ("5259", 0.644, 0.449),
    ("Use 99 unit(s) to recharge 99 Aether.", 0.501, 0.579), ("《", 0.208, 0.690), ("99", 0.711, 0.692), ("×", 0.216, 0.804),
    ("取消", 0.351, 0.803), ("确认", 0.666, 0.804), ("Until full recharge", 0.263, 0.906), ("23:24:20", 0.445, 0.903),
    ("|Until next recharge", 0.580, 0.905), ("00:00:20", 0.767, 0.903),
)
# The Selective Rescue screen, and a paid Rescue's Crystal dialog over it.
RESCUE = (
    ("√", 0.041, 0.043), ("营救", 0.116, 0.048), ("235", 0.71, 0.048), ("Skip Tutorial", 0.88, 0.054), ("Special Signal Selective Rescue", 0.386, 0.255),
    ("Shop", 0.109, 0.922), ("Rescue Info", 0.253, 0.926), ("Selective Rescue 10 time(s)", 0.849, 0.912), ("免费", 0.95, 0.912),
)
PAID_RESCUE = (
    ("营救", 0.115, 0.047), ("235", 0.709, 0.048), ("10 Signal Amplification Anchor required.", 0.502, 0.423),
    ("Spend 1600 Crystals to make the purchase?", 0.500, 0.463), ("取消", 0.347, 0.631), ("确认", 0.667, 0.631), ("Rescue 10 time(s)", 0.848, 0.913),
)
# A shop's purchase dialog: its Buy title, a real-money price and the two buttons.
PURCHASE = (
    ("购买", 0.500, 0.300), ("Purchase this card?", 0.500, 0.420), ("US$4.99", 0.500, 0.520), ("取消", 0.350, 0.700), ("确认", 0.650, 0.700),
)

_features = None


def features():
    """Load ok-script's template matcher once, on the game's own asset file.

    Returns:
        The shared `FeatureSet`.
    """
    global _features
    if _features is None:
        _features = FeatureSet(False, str(COCO), 0.002, 0.002, 0.8)
    return _features


def template(name):
    """Give one template as the asset file records it.

    Args:
        name: The feature name in the asset file.

    Returns:
        The feature, with its image in `mat` and the spot the game draws it at in `x`, `y`.
    """
    matcher = features()
    matcher.check_size(blank())
    matcher.ensure_feature(name)
    return matcher.feature_dict[name]


def blank():
    """Give an empty dark frame.

    Returns:
        A `(1080, 1920, 3)` BGR array.
    """
    return np.full((HEIGHT, WIDTH, 3), 24, dtype=np.uint8)


def drawn(name, center=None, frame=None):
    """Draw one template onto a frame.

    Args:
        name: The feature name in the asset file.
        center: Where its centre goes, as screen fractions; where the asset file records it when None.
        frame: The frame to draw on; a blank one when None.

    Returns:
        The frame, and the drawn template's rectangle in pixels as `(left, top, right, bottom)`.
    """
    feature = template(name)
    frame = blank() if frame is None else frame.copy()
    height, width = feature.mat.shape[:2]
    if center is None:
        left, top = feature.x, feature.y
    else:
        left, top = round(center[0] * WIDTH - width / 2), round(center[1] * HEIGHT - height / 2)
    frame[top:top + height, left:left + width] = feature.mat[:, :, :3]
    return frame, (left, top, left + width, top + height)


def placed(name, region, frame=None):
    """Put a crop of a capture back where the client prints it.

    Args:
        name: The crop's base name in `tests/images/`.
        region: Where it was cut, as `(left, top, right, bottom)` fractions of a 1080p capture.
        frame: The frame to put it on; a black one when None.

    Returns:
        A `(1080, 1920, 3)` BGR array.
    """
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8) if frame is None else frame.copy()
    patch = cv2.imread(str(IMAGES / f"{name}.png"))
    left, top = int(region[0] * WIDTH), int(region[1] * HEIGHT)
    height = min(patch.shape[0], HEIGHT - top)
    width = min(patch.shape[1], WIDTH - left)
    frame[top:top + height, left:left + width] = patch[:height, :width]
    return frame


def label(text, center_x, center_y, width=120, height=34):
    """Give one OCR box, placed by its centre.

    Args:
        text: What OCR read, after the catalog.
        center_x: The box centre across the screen, as a fraction.
        center_y: The box centre down the screen, as a fraction.
        width: The box width in pixels.
        height: The box height in pixels.

    Returns:
        An ok-script `Box`, as OCR hands one over.
    """
    return Box(round(center_x * WIDTH - width / 2), round(center_y * HEIGHT - height / 2), width, height, confidence=0.99, name=text)


def labels(rows):
    """Turn `(text, x, y)` rows read off a capture into OCR boxes.

    Args:
        rows: Text with its centre as screen fractions.

    Returns:
        A list of `Box`.
    """
    return [label(text, x, y, width=max(40, 18 * len(text))) for text, x, y in rows]


def observe_screens():
    """Give the two captured chapter maps that offer a Chaos stage's Observe.

    Returns:
        `(name, rows, frame)` triples: the text OCR read on the capture, and its pixels.
    """
    return (
        ("chapter map", OBSERVE_MAP, cv2.imread(str(IMAGES / "story_map_observe.png"))),
        ("chapter map with the stage's tip", OBSERVE_TIP, cv2.imread(str(IMAGES / "story_map_observe_tip.png"))),
    )


class Screen:
    """One frame of the game as a Story handler reads it: OCR boxes, pixels, and the taps it answers with."""

    def __init__(self, texts=(), frame=None):
        """Show one screen.

        Args:
            texts: The OCR boxes on it.
            frame: Its pixels; an empty frame when None.
        """
        self.width, self.height = WIDTH, HEIGHT
        self.all_texts = list(texts)
        self.frame = blank() if frame is None else frame
        self.taps = []
        self.config = {}
        self.default_config = {}
        self.logged = []

    def box_of_screen(self, x, y, to_x=1.0, to_y=1.0, width=0.0, height=0.0, name=None, **kwargs):
        if width == 0:
            width = to_x - x
        if height == 0:
            height = to_y - y
        return Box(round(x * self.width), round(y * self.height), round(width * self.width), round(height * self.height), name=name)

    def find_feature(self, feature_name=None, threshold=0, box=None, frame=None, **kwargs):
        accepted = {key: value for key, value in kwargs.items() if key in (
            "horizontal_variance", "vertical_variance", "use_gray_scale", "x", "y", "to_x", "to_y", "width", "height", "limit")}
        mat = self.frame if frame is None else frame
        return features().find_feature(mat, feature_name, threshold=threshold, box=box, **accepted)

    def find_one(self, feature_name=None, threshold=0, box=None, **kwargs):
        boxes = self.find_feature(feature_name=feature_name, threshold=threshold, box=box, **kwargs)
        return max(boxes, key=lambda found: found.confidence) if boxes else None

    def _tap(self, x, y):
        self.taps.append((x, y))

    def click(self, x=-1, y=-1, *args, **kwargs):
        if isinstance(x, (list, tuple)) and x and isinstance(x[0], Box):
            x = x[0]
        if isinstance(x, Box):
            self._tap(x.x + x.width / 2, x.y + x.height / 2)
        elif 0 <= x <= 1 and 0 <= y <= 1:
            self._tap(x * self.width, y * self.height)
        else:
            self._tap(x, y)

    def click_box(self, box=None, relative_x=0.5, relative_y=0.5, *args, **kwargs):
        if isinstance(box, (list, tuple)):
            box = box[0]
        self._tap(box.x + box.width * relative_x, box.y + box.height * relative_y)

    def click_relative(self, x, y, *args, **kwargs):
        self._tap(x * self.width, y * self.height)

    def move_relative(self, *args, **kwargs):
        pass

    def sleep(self, *args, **kwargs):
        pass

    def log_info(self, message, *args, **kwargs):
        self.logged.append(message)

    log_debug = log_warning = log_error = log_info


def fresh_story_list():
    """Load Story's handler list as its module defines it, apart from the copy the fork's installs edit.

    Returns:
        The list, in its own order.
    """
    spec = importlib.util.spec_from_file_location("story_list_as_defined", REPO_ROOT / "ok_tasks" / "utils_story.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.PAGE_HANDLERS)


def names(handlers):
    """Name each entry of a handler list.

    Args:
        handlers: The list.

    Returns:
        A list of function names.
    """
    return [getattr(handler, "__name__", repr(handler)) for handler in handlers]


class TappingTest(unittest.TestCase):
    """Checks shared by the handler tests."""

    def assertTappedInside(self, screen, rect):
        """Assert the screen got exactly one tap, inside a rectangle.

        Args:
            screen: The `Screen` the handler ran on.
            rect: `(left, top, right, bottom)` in pixels.
        """
        self.assertEqual(1, len(screen.taps), screen.taps)
        x, y = screen.taps[0]
        left, top, right, bottom = rect
        self.assertTrue(left <= x <= right and top <= y <= bottom, f"tap {screen.taps[0]} outside {rect}")

    def assertTappedLabel(self, screen, box):
        """Assert the screen got exactly one tap, on an OCR box.

        Args:
            screen: The `Screen` the handler ran on.
            box: The box.
        """
        self.assertTappedInside(screen, (box.x, box.y, box.x + box.width, box.y + box.height))

    def assertIgnored(self, handler, screen):
        """Assert a handler leaves the screen alone.

        Args:
            handler: The handler.
            screen: The `Screen`.
        """
        self.assertFalse(handler(screen))
        self.assertEqual([], screen.taps)


class TestStoryComplete(TappingTest):
    """The story's CLEAR button, low on the right once a chapter ends, is tapped."""

    def test_taps_clear_low_on_the_right(self):
        button = label("完成", 0.88, 0.935)
        screen = Screen([label("Chapter 3", 0.20, 0.06), button])
        self.assertTrue(utils_story.handle_story_complete(screen))
        self.assertTappedLabel(screen, button)

    def test_reads_clear_with_stray_spaces(self):
        button = label(" 完成 ", 0.70, 0.94)
        screen = Screen([button])
        self.assertTrue(utils_story.handle_story_complete(screen))
        self.assertTappedLabel(screen, button)

    def test_clear_high_on_the_screen_is_not_the_button(self):
        self.assertIgnored(utils_story.handle_story_complete, Screen([label("完成", 0.50, 0.06)]))

    def test_clear_on_the_left_is_not_the_button(self):
        self.assertIgnored(utils_story.handle_story_complete, Screen([label("完成", 0.10, 0.935)]))

    def test_a_label_only_holding_the_word_is_not_the_button(self):
        self.assertIgnored(utils_story.handle_story_complete, Screen([label("已完成", 0.88, 0.935)]))

    def test_no_clear_no_tap(self):
        self.assertIgnored(utils_story.handle_story_complete, Screen([label("确认", 0.88, 0.935), label("Next Mission", 0.70, 0.935)]))


class TestCloseDialog(TappingTest):
    """A story dialog's close button, top right, is tapped."""

    def test_taps_the_close_button_where_the_game_draws_it(self):
        frame, rect = drawn("close_dialog")
        screen = Screen(frame=frame)
        self.assertTrue(utils_story.handle_close_dialog(screen))
        self.assertTappedInside(screen, rect)

    def test_taps_it_anywhere_in_the_upper_right(self):
        frame, rect = drawn("close_dialog", (0.70, 0.30))
        screen = Screen(frame=frame)
        self.assertTrue(utils_story.handle_close_dialog(screen))
        self.assertTappedInside(screen, rect)

    def test_the_same_icon_low_on_the_left_is_left_alone(self):
        frame, _ = drawn("close_dialog", (0.15, 0.80))
        self.assertIgnored(utils_story.handle_close_dialog, Screen(frame=frame))

    def test_no_icon_no_tap(self):
        self.assertIgnored(utils_story.handle_close_dialog, Screen())


class TestViewEvent(TappingTest):
    """An event's check mark, in either of its two styles, is tapped to view the event."""

    def test_taps_either_check_style(self):
        for name in ("check", "check2"):
            with self.subTest(template=name):
                frame, rect = drawn(name)
                screen = Screen(frame=frame)
                self.assertTrue(utils_story.handle_view_event(screen))
                self.assertTappedInside(screen, rect)

    def test_a_check_in_the_title_bar_is_left_alone(self):
        frame, _ = drawn("check", (0.50, 0.04))
        self.assertIgnored(utils_story.handle_view_event, Screen(frame=frame))

    def test_no_check_no_tap(self):
        self.assertIgnored(utils_story.handle_view_event, Screen())


class TestEnterStage(TappingTest):
    """A stage's 入场 button, bottom right, is tapped."""

    def test_taps_the_button(self):
        button = label("入场", 0.825, 0.931, width=160, height=50)
        screen = Screen([label("Stage 2-4", 0.20, 0.06), button])
        self.assertTrue(utils_story.handle_enter_stage(screen))
        self.assertTappedLabel(screen, button)

    def test_reads_the_word_inside_longer_text(self):
        button = label("入场 ›", 0.825, 0.931, width=160, height=50)
        screen = Screen([button])
        self.assertTrue(utils_story.handle_enter_stage(screen))
        self.assertTappedLabel(screen, button)

    def test_the_word_elsewhere_is_left_alone(self):
        self.assertIgnored(utils_story.handle_enter_stage, Screen([label("入场", 0.10, 0.10, width=160, height=50)]))

    def test_another_button_there_is_left_alone(self):
        self.assertIgnored(utils_story.handle_enter_stage, Screen([label("进入", 0.825, 0.931, width=160, height=50)]))


class TestEnterStoryOrBattle(TappingTest):
    """A chapter map's story and battle entrances: the leftmost of them is tapped."""

    def test_taps_a_lone_entrance_of_either_kind(self):
        for name in ("enterstory", "enterbattle"):
            with self.subTest(template=name):
                frame, rect = drawn(name)
                screen = Screen(frame=frame)
                self.assertTrue(utils_story.handle_enter_story_or_battle(screen))
                self.assertTappedInside(screen, rect)

    def test_taps_the_leftmost_entrance(self):
        for left, right in (("enterstory", "enterbattle"), ("enterbattle", "enterstory")):
            with self.subTest(left=left, right=right):
                frame, rect = drawn(left, (0.30, 0.50))
                frame, _ = drawn(right, (0.70, 0.40), frame)
                screen = Screen(frame=frame)
                self.assertTrue(utils_story.handle_enter_story_or_battle(screen))
                self.assertTappedInside(screen, rect)

    def test_taps_the_leftmost_of_two_story_entrances(self):
        frame, _ = drawn("enterstory", (0.60, 0.45))
        frame, rect = drawn("enterstory", (0.25, 0.60), frame)
        screen = Screen(frame=frame)
        self.assertTrue(utils_story.handle_enter_story_or_battle(screen))
        self.assertTappedInside(screen, rect)

    def test_an_entrance_in_the_title_bar_is_left_alone(self):
        frame, _ = drawn("enterstory", (0.50, 0.04))
        self.assertIgnored(utils_story.handle_enter_story_or_battle, Screen(frame=frame))

    def test_no_entrance_no_tap(self):
        self.assertIgnored(utils_story.handle_enter_story_or_battle, Screen())


class TestObserve(TappingTest):
    """A Chaos stage's Observe button on a chapter map is tapped."""

    def observed(self, rows, frame):
        screen = Screen(labels(rows), frame)
        self.assertTrue(utils_story.handle_observe(screen))
        self.assertTappedLabel(screen, next(box for box in screen.all_texts if box.name.strip() == "观测"))

    def test_taps_observe_on_a_chapter_map(self):
        for name, rows, frame in observe_screens():
            with self.subTest(screen=name):
                self.observed(rows, frame)

    def test_reads_observe_with_stray_spaces(self):
        for name, rows, frame in observe_screens():
            with self.subTest(screen=name):
                self.observed(tuple((" 观测 " if text == "观测" else text, x, y) for text, x, y in rows), frame)

    def test_observe_in_the_title_bar_is_left_alone(self):
        self.assertIgnored(utils_story.handle_observe, Screen([label("观测", 0.50, 0.05)]))

    def test_observe_in_the_bottom_bar_is_left_alone(self):
        self.assertIgnored(utils_story.handle_observe, Screen([label("观测", 0.50, 0.95)]))

    def test_a_label_only_holding_the_word_is_not_the_button(self):
        self.assertIgnored(utils_story.handle_observe, Screen([label("观测记录", 0.75, 0.70)]))

    def test_no_observe_no_tap(self):
        self.assertIgnored(utils_story.handle_observe, Screen([label("Stage Info", 0.50, 0.50)]))


def spend_screens():
    """Give the spend, purchase and rescue screens, as captures and OCR reads show them.

    Returns:
        `(name, Screen factory)` pairs; a factory, since a handler run marks its screen.
    """
    recharge = placed("sim_minus_recharge_confirm", MINUS_CROP)
    rescue = placed("daily_blank_rescue_flash", SCENE_REGION)
    _, icon = drawn("credit_icon")
    shop, _ = drawn("credit_icon", (0.55, 0.52))
    carnival = placed("daily_carnival_exchange_bottom", CARNIVAL_CROP)
    lobby = cv2.imread(str(IMAGES / "main.png"))
    return (
        ("recharge aether", lambda: Screen(labels(RECHARGE_AETHER), recharge)),
        ("selective rescue", lambda: Screen(labels(RESCUE), rescue)),
        ("paid rescue", lambda: Screen(labels(PAID_RESCUE), rescue)),
        ("purchase", lambda: Screen(labels(PURCHASE), shop)),
        ("carnival exchange", lambda: Screen([], carnival)),
        ("lobby", lambda: Screen([], lobby)),
    )


class TestSpendScreens(unittest.TestCase):
    """Story's own handlers never act on a spend, purchase or rescue screen; the guarded shared entries own those."""

    def test_no_own_handler_acts(self):
        for screen_name, screen_of in spend_screens():
            for handler_name in OWN:
                with self.subTest(screen=screen_name, handler=handler_name):
                    screen = screen_of()
                    self.assertFalse(getattr(utils_story, handler_name)(screen))
                    self.assertEqual([], screen.taps)

    def test_spend_words_where_story_buttons_sit_are_left_alone(self):
        # Where CLEAR, 入场 and Observe sit, the words a spend or rescue dialog prints there instead.
        spots = ((0.88, 0.935), (0.825, 0.931), (0.75, 0.70))
        for word in ("确认", "取消", "购买", "补充理性", "Buy", "Purchase", "Confirm Rescue", "US$4.99", "进入", "营救"):
            for handler_name in OWN:
                with self.subTest(word=word, handler=handler_name):
                    screen = Screen([label(word, x, y, width=160, height=50) for x, y in spots])
                    self.assertFalse(getattr(utils_story, handler_name)(screen))
                    self.assertEqual([], screen.taps)


def story_screens():
    """Give the screens each own handler answers, each showing only that handler's cue.

    Returns:
        `(expected handler name, Screen factory)` pairs.
    """
    close, _ = drawn("close_dialog")
    check, _ = drawn("check")
    entrance, _ = drawn("enterstory")
    observe = [("handle_observe", lambda rows=rows, frame=frame: Screen(labels(rows), frame)) for _, rows, frame in observe_screens()]
    return (
        ("handle_story_complete", lambda: Screen([label("完成", 0.88, 0.935)])),
        ("handle_close_dialog", lambda: Screen([], close)),
        ("handle_view_event", lambda: Screen([], check)),
        ("handle_enter_stage", lambda: Screen([label("入场", 0.825, 0.931, width=160, height=50)])),
        ("handle_enter_story_or_battle", lambda: Screen([], entrance)),
        *observe,
    )


def answering(handlers, screen):
    """Run a handler list on one frame the way `StoryMode.run` does.

    Args:
        handlers: The list, in priority order.
        screen: The frame.

    Returns:
        The name of the entry that took the frame, or None.
    """
    for handler in handlers:
        if handler(screen):
            return handler.__name__
    return None


class TestDispatch(unittest.TestCase):
    """Which entry of Story's list, as its module defines it, answers each screen."""

    @classmethod
    def setUpClass(cls):
        cls.handlers = fresh_story_list()

    def test_holds_its_entries_once_each_in_priority_order(self):
        # The fork's guards go in right ahead of an anchor and only shield what sits below it, so the order is the contract.
        self.assertEqual(list(PRIORITY), names(self.handlers))

    def test_a_screen_with_two_cues_goes_to_the_earlier_entry(self):
        close, _ = drawn("close_dialog")
        entrance, _ = drawn("enterstory")
        screens = (
            ("CLEAR over a dialog's close icon", "handle_story_complete", lambda: Screen([label("完成", 0.88, 0.935)], close)),
            ("CLEAR beside a story entrance", "handle_story_complete", lambda: Screen([label("完成", 0.88, 0.935)], entrance)),
            ("a centred Confirm beside Observe", "handle_center_confirm", lambda: Screen([label("确认", 0.50, 0.60), label("观测", 0.75, 0.70)])),
        )
        for screen_name, expected, screen_of in screens:
            with self.subTest(screen=screen_name):
                screen = screen_of()
                self.assertEqual(expected, answering(self.handlers, screen))
                self.assertEqual(1, len(screen.taps))

    def test_each_story_screen_goes_to_its_own_handler(self):
        for expected, screen_of in story_screens():
            with self.subTest(screen=expected):
                screen = screen_of()
                self.assertEqual(expected, answering(self.handlers, screen))
                self.assertEqual(1, len(screen.taps))

    def test_no_own_handler_takes_a_spend_screen(self):
        for screen_name, screen_of in spend_screens():
            with self.subTest(screen=screen_name):
                self.assertNotIn(answering(self.handlers, screen_of()), OWN + REPLACED)

    def test_a_centre_confirm_goes_to_the_guarded_shared_entry(self):
        # A purchase's Confirm sits mid-screen; the spend guard wraps the shared entry by name, so it has to be the one.
        for screen_name, rows in (("recharge aether", RECHARGE_AETHER), ("paid rescue", PAID_RESCUE), ("purchase", PURCHASE)):
            with self.subTest(screen=screen_name):
                self.assertEqual("handle_center_confirm", answering(self.handlers, Screen(labels(rows))))


class Mode:
    """Another mode as the executor holds it, on or off."""

    def __init__(self, enabled):
        self.enabled = enabled
        self.disabled = 0

    def disable(self):
        self.disabled += 1
        self.enabled = False


class Executor:
    """The app's executor, holding Sortie and Chaos, found by class or by class name."""

    scene = None

    def __init__(self, sortie=None, chaos=None):
        self.modes = {"SortieMode": sortie, "ChaosMode": chaos}

    def get_task_by_class(self, cls):
        return self.modes.get(cls.__name__)

    def get_task_by_class_name(self, name):
        return self.modes.get(name)


def built(executor=None):
    """Build Story the way the app's executor does.

    Args:
        executor: The executor it is built by; one holding no other mode when None.

    Returns:
        The `StoryMode`.
    """
    return story_mode.StoryMode(executor=executor or Executor(), app=None)


class TestStoryModeSetup(unittest.TestCase):
    """Story is a trigger task that starts switched off, under a name and description the catalog translates."""

    def test_starts_off_with_no_text_read(self):
        story = built()
        self.assertIsInstance(story, TriggerTask)
        self.assertIs(False, story.default_config["_enabled"])
        self.assertEqual([], story.all_texts)

    def test_keeps_the_name_the_catalog_translates(self):
        # The app shows "Story" by looking this name up in `ok.po`; any other name shows untranslated.
        self.assertEqual("半自动剧情模式", built().name)

    def test_keeps_a_description_the_catalog_translates(self):
        # The app shows the fork's English description by looking this text up in `ok.po`, as it does the name.
        description = built().description
        catalog = gettext.translation("ok", localedir=str(REPO_ROOT / "i18n"), languages=["en_US"])
        self.assertTrue(description)
        self.assertNotEqual(description, catalog.gettext(description))


class TestStoryModeEnable(unittest.TestCase):
    """Turning Story on turns Sortie and Chaos off first, so only one mode drives the game."""

    def enable(self, executor):
        story = built(executor)
        with mock.patch.object(ok.og, "executor", executor), mock.patch.object(TriggerTask, "enable", autospec=True) as base:
            story.enable()
        return story, base

    def test_turns_running_modes_off_and_story_on(self):
        sortie, chaos = Mode(True), Mode(True)
        story, base = self.enable(Executor(sortie, chaos))
        self.assertEqual((1, 1), (sortie.disabled, chaos.disabled))
        base.assert_called_once_with(story)

    def test_leaves_modes_that_are_off_alone(self):
        sortie, chaos = Mode(False), Mode(False)
        story, base = self.enable(Executor(sortie, chaos))
        self.assertEqual((0, 0), (sortie.disabled, chaos.disabled))
        base.assert_called_once_with(story)

    def test_turns_off_only_the_one_running(self):
        for running in ("SortieMode", "ChaosMode"):
            with self.subTest(running=running):
                sortie, chaos = Mode(running == "SortieMode"), Mode(running == "ChaosMode")
                story, base = self.enable(Executor(sortie, chaos))
                self.assertEqual((int(running == "SortieMode"), int(running == "ChaosMode")), (sortie.disabled, chaos.disabled))
                base.assert_called_once_with(story)

    def test_starts_when_the_other_modes_are_not_loaded(self):
        story, base = self.enable(Executor())
        base.assert_called_once_with(story)


class TestStoryModeRun(unittest.TestCase):
    """Each pass reads the screen once, simplifies its text and offers the frame down Story's list until one takes it."""

    def setUp(self):
        self.story = built()
        self.calls = []

    def handler(self, name, answer):
        def handle(task):
            self.calls.append((name, [box.name for box in task.all_texts]))
            return answer
        handle.__name__ = name
        return handle

    def run_on(self, texts, handlers):
        # Swapped in place, as the fork's installs edit the list, so `run` may hold the list object or look it up.
        self.story.ocr = lambda *args, **kwargs: list(texts)
        saved = utils_story.PAGE_HANDLERS[:]
        utils_story.PAGE_HANDLERS[:] = handlers
        try:
            self.story.run()
        finally:
            utils_story.PAGE_HANDLERS[:] = saved

    def test_handlers_read_the_screen_in_simplified_form(self):
        # Traditional and Japanese forms of 观测, as OCR can return them off the Global client's fonts.
        self.run_on([label("觀測", 0.5, 0.5), label("観測", 0.5, 0.6), label("完成", 0.8, 0.9)], [self.handler("first", False)])
        self.assertEqual([("first", ["观测", "观测", "完成"])], self.calls)
        self.assertEqual(["观测", "观测", "完成"], [box.name for box in self.story.all_texts])

    def test_stops_at_the_first_handler_that_takes_the_frame(self):
        self.run_on([label("完成", 0.8, 0.9)], [self.handler("a", False), self.handler("b", True), self.handler("c", True)])
        self.assertEqual(["a", "b"], [name for name, _ in self.calls])

    def test_offers_the_frame_to_every_handler_when_none_takes_it(self):
        self.run_on([], [self.handler("a", False), self.handler("b", False), self.handler("c", False)])
        self.assertEqual(["a", "b", "c"], [name for name, _ in self.calls])

    def test_reads_the_list_each_pass(self):
        # The fork's installs edit Story's list in place after the mode is built; a copy taken earlier would miss them.
        self.run_on([], [self.handler("before", False)])
        self.run_on([], [self.handler("after", True)])
        self.assertEqual(["before", "after"], [name for name, _ in self.calls])

    def test_reads_the_screen_afresh_each_pass(self):
        self.run_on([label("完成", 0.8, 0.9)], [self.handler("a", False)])
        self.run_on([label("观测", 0.5, 0.5)], [self.handler("a", False)])
        self.assertEqual([("a", ["完成"]), ("a", ["观测"])], self.calls)


if __name__ == "__main__":
    unittest.main()
