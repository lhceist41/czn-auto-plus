"""Cut the pauses upstream takes after tapping a button, in the shop and on a rest page too.

Upstream waits out `click_box`'s one-second `after_sleep` and then, on most button pages, another second of its own.
About 200 taps a run makes that several minutes of idle screen. A tap the game drops just leaves the button on the
next frame to be tapped again.
"""

from src.en.handlers import loaded, register, wrap
from src.en.obtain import quick
from src.en.rest import GATED_ON_FLAG

# Names this change in the shared record of what a function already carries, so it is applied once.
TAG = "shorter pauses"
# The longest each wait may run, in seconds. A page with both waits still gets a second to change before it is read again.
SETTLE = 0.5
# Handlers that only find a button, tap it and wait.
BUTTON_HANDLERS = (
    "handle_center_confirm",
    "handle_close_page",
    "handle_confirm",
    "handle_continue",
    "handle_enter",
    "handle_flash",
    "handle_leave",
    "handle_next_step",
    "handle_remove",
    "handle_select",
    "handle_skip",
)

_patched = False


def shorten(module, name):
    """Cap the waits of one upstream handler at `SETTLE`.

    Args:
        module: The name of the upstream module holding the handler.
        name: The handler's name on that module.
    """
    wrap(loaded(module), name, lambda handler: quick(handler, SETTLE), TAG)


def install():
    """Wrap each of `BUTTON_HANDLERS` and the rest pages. The wait for a rest's Confirm is timed and is not cut."""
    for module, name in (*(("utils", name) for name in BUTTON_HANDLERS), *GATED_ON_FLAG.items()):
        shorten(module, name)


def apply():
    """Cut the wait after every plain button and rest tap."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
