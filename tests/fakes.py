"""Stand-ins the tests share, so a fixture means the same thing wherever it is copied.

Eight files grew their own `FakeBox`, and they did not agree. Most placed a box by its share of the screen,
the way a handler's region constants are written, but one placed it in raw pixels under the same class name.
A fixture moved between those two files landed somewhere else entirely and the test still passed.

`units` is keyword-only and has no silent default at the call site for that reason: a box is either a
fraction of the screen or a pixel position, and the file has to say which.
"""

import atexit
from types import SimpleNamespace

import cv2
import numpy as np
import shiboken6
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QComboBox

WIDTH, HEIGHT = 1920, 1080
# The home screen as a `FakeGame` screen, whose Ark City entry opens the "ark city" screen.
HOME = ([("Operational Command", 0.829, 0.268), ("Ark City", 0.883, 0.521)], [((0.883, 0.521), "ark city")])


def delete_open_widgets():
    """Delete the widgets tests left open, since a kit widget alive at interpreter exit kills the process after the tests pass."""
    # A kit ComboBox filters its own popup's events, and that filter firing mid-delete corrupts the heap (0xC0000374).
    for combo in QApplication.allWidgets():
        if isinstance(combo, QComboBox) and shiboken6.isValid(combo) and combo.view() is not None:
            combo.view().window().removeEventFilter(combo)
    for widget in QApplication.topLevelWidgets():
        # Deleting a window takes its children with it, and a child can be in this list too.
        if shiboken6.isValid(widget):
            shiboken6.delete(widget)


# Handlers run last-registered-first and PySide registers its teardown on import, so the import above puts this ahead of it.
atexit.register(delete_open_widgets)


class FakeBox:
    """An OCR box, positioned by its centre and sized in pixels."""

    def __init__(self, name, center_x, center_y, *, width=90, height=30, units="fraction"):
        """Place a box the way `find_box_at_point` and the region helpers expect to read one.

        Args:
            name: The text OCR read off it.
            center_x: The box centre across the screen, as a fraction unless `units` is "pixels".
            center_y: The box centre down the screen, in the same units as `center_x`.
            width: The box width in pixels.
            height: The box height in pixels.
            units: "fraction" when the centre is a share of the screen, "pixels" when it already is one.

        Raises:
            ValueError: If `units` is neither "fraction" nor "pixels".
        """
        if units not in ("fraction", "pixels"):
            raise ValueError(f"units must be 'fraction' or 'pixels', not {units!r}")
        self.name = name
        self.width, self.height = width, height
        scale_x, scale_y = (WIDTH, HEIGHT) if units == "fraction" else (1, 1)
        self.x = center_x * scale_x - self.width / 2
        self.y = center_y * scale_y - self.height / 2

    def area(self):
        """Return the box area in pixels, which `find_box_at_point` ranks overlapping hits by.

        Returns:
            Width times height.
        """
        return self.width * self.height


def frame_with(image, corner):
    """Build a full frame that is black but for one saved crop.

    Args:
        image: The crop's file.
        corner: Where its top left corner goes, in 1080p pixels.

    Returns:
        The frame, at 1080p.
    """
    frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    crop = cv2.imread(str(image))
    left, top = corner
    frame[top:top + crop.shape[0], left:left + crop.shape[1]] = crop
    return frame


class FakeGame:
    """A task whose game is a table of screens, for code that taps from one to the next.

    It stands in for the clock too, so a wait that would time out live takes no time here. Patch the module's `time` with it.
    """

    def __init__(self, screens, start, config=None):
        """Set up the game on one screen.

        Args:
            screens: Screen name -> `(texts, taps)`. `texts` are `(text, x, y)` in screen fractions. `taps` are `((x, y), next screen)`.
            start: The name of the screen to start on.
            config: The task's settings.
        """
        self.screens = screens
        self.screen = start
        self.config = config or {}
        self.width, self.height = WIDTH, HEIGHT
        self.executor = SimpleNamespace(ocr_po_translation=None)
        self.frames = {}
        # What an enlarged read of part of a screen sees, as `{screen: texts}`, for text that a read of the whole screen gets wrong.
        self.close_ups = {}
        self.all_texts = []
        self.info = {}
        # Every tap, as `(screen it was made on, (x, y))`.
        self.taps = []
        # Every drag, as `(screen it was made on, (x, y) it ended at)`.
        self.drags = []
        self.now = 0.0

    @property
    def frame(self):
        """The current screen's picture, black unless `frames` has one for it."""
        return self.frames.get(self.screen, np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8))

    def ocr(self, *region, box=None, frame=None, frame_processor=None):
        """Read the current screen's texts, or its close-up when given a region."""
        texts = self.close_ups.get(self.screen, []) if region else self.screens[self.screen][0]
        return [FakeBox(text, x, y) for text, x, y in texts]

    def click(self, x, y, after_sleep=0):
        """Record a tap and follow it to the next screen, if it leads to one."""
        self.taps.append((self.screen, (x, y)))
        self.follow(x, y)

    def swipe_relative(self, from_x, from_y, to_x, to_y, duration=0.5, settle_time=0):
        """Record a drag and follow it to the next screen by where it ends."""
        self.drags.append((self.screen, (to_x, to_y)))
        self.follow(to_x, to_y)

    def follow(self, x, y):
        """Move to the next screen, when a point is within a button's reach of one of this screen's taps."""
        for (left, top), target in self.screens[self.screen][1]:
            if abs(x - left) < 0.03 and abs(y - top) < 0.03:
                self.screen = target
                return

    def monotonic(self):
        """Read the clock, which only a sleep moves."""
        return self.now

    def sleep(self, seconds):
        """Move the clock on."""
        self.now += seconds

    def info_set(self, key, value):
        """Write an Info row."""
        self.info[key] = value

    def next_frame(self):
        """Take the next frame, which is always up to date here."""

    def move_relative(self, x, y):
        """Hover a point."""

    def log_info(self, message):
        """Log a line."""


class EchoApp:
    """Stands in for the running app's translator, which leaves English game names alone."""

    def tr(self, key):
        """Return the key untouched.

        Args:
            key: The string being translated.

        Returns:
            The same string.
        """
        return key
