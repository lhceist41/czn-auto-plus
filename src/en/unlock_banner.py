"""Tell the banner the game draws when the account's level or the story unlocks something, in either of its two layouts.

The tap layout centres an orange title and a line over `Tap the screen.` near the bottom, and a tap closes it. The button
layout draws them higher over one orange button, `Proceed with Tutorial` or `Go Now`, and the game ignores taps anywhere
else on it. That button starts a tutorial or moves to a story node, which the bot leaves to the player, so nothing here
ever names a point to press on it. A banner counts only when its control, its title and its line all read in their places
on the same pass. The line's wording changes with what unlocked, and one title arrives folded by the catalog, so neither
is matched, only where they sit.

`Tap the screen.` has no catalog entry on purpose: as a `点击屏幕` string, upstream's close-page tap would press it blind in
every mode, a banner still fading in included.
"""

from collections import namedtuple

from src.en.screen import in_region
from src.en.spend_guard import cleaned

TAP, BUTTON = "tap", "button"

# The tap layout, as box centres read on every capture of it: title at (0.50, 0.521-0.525), line at (0.50, 0.564-0.566),
# caption at (0.500-0.501, 0.936-0.938). Items Obtained, the Rank result and the Profit Report draw their own caption at the
# same spot, but it reads `Tap to close the window.`, which the catalog folds to `点击屏幕关闭窗口`.
TAP_CAPTION = "tapthescreen"
TAP_CAPTION_REGION = (0.46, 0.91, 0.54, 0.96)
TAP_TITLE_REGION = (0.44, 0.50, 0.56, 0.545)
TAP_LINE_REGION = (0.44, 0.545, 0.56, 0.59)
# The button layout: title at (0.50, 0.465-0.467), line at (0.50, 0.508-0.510), button at (0.504-0.505, 0.635-0.636). The
# Skip Tutorial dialog's Cancel and Confirm share the button's height, left and right of it.
BUTTONS = ("proceedwithtutorial", "gonow")
BUTTON_REGION = (0.45, 0.61, 0.56, 0.66)
BUTTON_TITLE_REGION = (0.44, 0.44, 0.56, 0.49)
BUTTON_LINE_REGION = (0.44, 0.49, 0.56, 0.53)

Banner = namedtuple("Banner", "layout title line control")


def box_in(task, matches, region):
    """Find the first box in a region whose cleaned text passes a test, or None."""
    return next((box for box in getattr(task, "all_texts", None) or []
                 if matches(cleaned(box.name)) and in_region(box, region, task.width, task.height)), None)


def any_text(text):
    """Pass any box that reads something."""
    return bool(text)


def read(task):
    """Read an unlock banner off the current OCR pass.

    Args:
        task: The running task, whose `all_texts` holds the pass.

    Returns:
        A `Banner` whose layout is `TAP` or `BUTTON` and whose title, line and control are the boxes read, or None
        unless all three read in their places.
    """
    for layout, control_test, control_region, title_region, line_region in (
            (TAP, lambda text: text == TAP_CAPTION, TAP_CAPTION_REGION, TAP_TITLE_REGION, TAP_LINE_REGION),
            (BUTTON, lambda text: text in BUTTONS, BUTTON_REGION, BUTTON_TITLE_REGION, BUTTON_LINE_REGION)):
        control = box_in(task, control_test, control_region)
        if control is None:
            continue
        title, line = box_in(task, any_text, title_region), box_in(task, any_text, line_region)
        if title is not None and line is not None:
            return Banner(layout, title, line, control)
    return None


def fading_in(task):
    """Say whether the tap layout's caption reads in its place, as it does alone while the banner fades in, before its title and line."""
    return box_in(task, lambda text: text == TAP_CAPTION, TAP_CAPTION_REGION) is not None


def name_of(banner):
    """Name a banner for a message: by its title, or by its line where the catalog folded the title into Chinese."""
    title = banner.title.name.strip()
    return title if title.isascii() else banner.line.name.strip()


def closing(banner):
    """Give the log line for a press on the tap layout's caption."""
    return f"closing the unlock banner '{name_of(banner)}': {banner.line.name.strip()}"


def button_stop(banner):
    """Give the stop line for the button layout, which nothing presses."""
    return (f"Stopped: the game shows the unlock banner '{name_of(banner)}' with '{banner.control.name.strip()}', which starts a tutorial "
            "or a story move the bot leaves to you. Press it and finish what it opens, then press Start again.")


def stuck_stop(banner, taps):
    """Give the stop line for a tap layout still showing the same line after its last allowed tap."""
    return f"Stopped: the unlock banner '{name_of(banner)}' did not close after {taps} taps. Close it, then press Start again."
