"""Make ok-script's Android input do what the modes ask of it on an emulator.

Upstream drives the PC client. Over ADB, ok-script sends digit keys as raw keycodes (3 is Home), has no letters or F-keys, ignores the pause a
scroll asks for at its end, has no mouse wheel or held touch, and screenshots MuMu Global at ~0.4s a frame. A mode also only reads a
1920x1080 screen at 240 DPI correctly.
"""

import os
import re
import time
from string import ascii_lowercase

import cv2
from ok import Logger

logger = Logger.get_logger(__name__)

# The key names the modes send that ok-script's table leaves out, as Android keycodes.
KEYCODES = {
    **{str(digit): f"KEYCODE_{digit}" for digit in range(10)},
    **{letter: f"KEYCODE_{letter.upper()}" for letter in ascii_lowercase},
    **{f"f{number}": f"KEYCODE_F{number}" for number in range(1, 13)},
}
# The landscape screen size and density the handlers' coordinates and templates were measured at.
SCREEN = (1920, 1080)
DENSITY = 240
# How far a finger travels for one wheel notch, in pixels. Three notches, the Combatant list's scroll, move about one row of it.
NOTCH = 120
# Seconds a scroll's finger rests before lifting, so the list stops where it is and does not fling.
REST = 0.4
# Moves a drag is split into, so Android reads a drag and not two unrelated touches.
STEPS = 5

_patched = False


def touch(interaction, action, x, y):
    """Send one raw touch event to the device.

    Args:
        interaction: The running `ADBInteraction`.
        action: `DOWN`, `MOVE` or `UP`.
        x: Horizontal position in device pixels.
        y: Vertical position in device pixels.
    """
    interaction.device_manager.shell(f"input motionevent {action} {round(x)} {round(y)}")


def drag(interaction, from_x, from_y, to_x, to_y, rest, seconds=0):
    """Drag a finger between two points and hold it at the end before lifting.

    Args:
        interaction: The running `ADBInteraction`.
        from_x: Start x in device pixels.
        from_y: Start y in device pixels.
        to_x: End x in device pixels.
        to_y: End y in device pixels.
        rest: Seconds to hold at the end point.
        seconds: How long the moves take at least. The time it takes to send them counts towards it.
    """
    touch(interaction, "DOWN", from_x, from_y)
    start = time.monotonic()
    try:
        for step in range(1, STEPS + 1):
            time.sleep(max(0, start + seconds * step / STEPS - time.monotonic()))
            touch(interaction, "MOVE", from_x + (to_x - from_x) * step / STEPS, from_y + (to_y - from_y) * step / STEPS)
        time.sleep(rest)
    finally:
        touch(interaction, "UP", to_x, to_y)


def settling(original):
    """Wrap `ADBInteraction.swipe` so a swipe that asks to settle holds still before lifting, which `input swipe` cannot.

    Args:
        original: ok-script's `swipe`, which already honours it over MuMu IPC and uiautomator2.

    Returns:
        The wrapped method.
    """
    def swipe(self, from_x, from_y, to_x, to_y, duration, settle_time=0):
        from ok.device.capture_methods.nemu_ipc import NemuIpcCaptureMethod

        if settle_time <= 0 or self.use_u2 or isinstance(self.capture, NemuIpcCaptureMethod):
            return original(self, from_x, from_y, to_x, to_y, duration, settle_time=settle_time)
        drag(self, from_x, from_y, to_x, to_y, settle_time, duration / 1000)

    return swipe


def scroll(self, x, y, scroll_amount):
    """Scroll by dragging, the way the mouse wheel would.

    Args:
        self: The running `ADBInteraction`.
        x: Horizontal position in device pixels.
        y: Vertical position in device pixels.
        scroll_amount: Wheel notches. Positive scrolls up, which drags the finger down.
    """
    drag(self, x, y, x, y + scroll_amount * NOTCH, REST)


def mouse_down(self, x=-1, y=-1, name=None, key="left"):
    """Put a finger down and leave it there until `mouse_up`.

    Args:
        self: The running `ADBInteraction`.
        x: Horizontal position in device pixels.
        y: Vertical position in device pixels.
        name: Unused, part of ok-script's signature.
        key: Unused, a finger has no buttons.
    """
    self.held_at = (x, y)
    touch(self, "DOWN", x, y)


def mouse_up(self, name=None, key="left"):
    """Lift the finger `mouse_down` put down, if there is one.

    Args:
        self: The running `ADBInteraction`.
        name: Unused, part of ok-script's signature.
        key: Unused, a finger has no buttons.
    """
    held_at = getattr(self, "held_at", None)
    if held_at is not None:
        self.held_at = None
        touch(self, "UP", *held_at)


def connect_mumu(emulator):
    """Open MuMu's own capture library for an emulator instance.

    Args:
        emulator: ok-script's record of the selected MuMu instance, with its install path, name and number.

    Returns:
        The connected `NemuIpcImpl`.
    """
    from ok.capture.adb.nemu_ipc import NemuIpcImpl

    # The same install folder and version rule as ok-script's `NemuIpcCaptureMethod`, which needs an instance to call.
    # MuMu's instance names end in the runtime version and the instance number, such as `MuMuPlayerGlobal-12.0-1`.
    version = re.search(r"-(\d+(?:\.\d+)+)-\d+$", emulator.name)
    impl = NemuIpcImpl(os.path.dirname(os.path.dirname(emulator.path)), emulator.player_id, runtime_version=version.group(1) if version else "12.0")
    impl.connect()
    return impl


def native_frames(original):
    """Wrap `ADBCaptureMethod.do_get_frame` so MuMu Global is read through MuMu's library, ~5ms a frame against ~400ms.

    ok-script turns that library down for MuMu Global by name, though it works there. Only frames are taken from it, and input stays on ADB.

    Args:
        original: ok-script's `do_get_frame`, which screenshots over ADB. It stays the path for other devices and after a failure.

    Returns:
        The wrapped method.
    """
    def do_get_frame(self):
        emulator = (self.device_manager.get_preferred_device() or {}).get("emulator")
        if emulator is None or "MuMuPlayerGlobal" not in str(emulator.path) or self.exit_event.is_set():
            return original(self)
        # The instance name and its connection, None once it has failed.
        name, impl = getattr(self, "mumu", (None, None))
        try:
            if name != emulator.name:
                self.mumu = (emulator.name, None)
                impl = connect_mumu(emulator)
                self.mumu = (emulator.name, impl)
                logger.info(f"capturing {emulator.name} through MuMu's library")
            if impl is None:
                return original(self)
            # The library hands over RGBA with the bottom row first.
            frame = cv2.cvtColor(impl.screenshot(), cv2.COLOR_RGBA2BGR)
            cv2.flip(frame, 0, dst=frame)
        except Exception as error:
            self.mumu = (emulator.name, None)
            logger.warning(f"MuMu's capture library failed on {emulator.name}, capturing over ADB instead: {error!r}")
            return original(self)
        self._connected = True
        return frame

    return do_get_frame


def wrong_display(sizes, densities):
    """Say what is wrong with an emulator's screen, from what `wm` reports about it.

    Args:
        sizes: Output of `wm size`. Its last size is the one in effect, an override winning over the physical one.
        densities: Output of `wm density`, read the same way.

    Returns:
        The message for the player, or None when the screen is as the modes need it.
    """
    width, height = sorted(map(int, re.findall(r"(\d+)x(\d+)", sizes)[-1]), reverse=True)
    density = int(re.findall(r"\d+", densities)[-1])
    if (width, height) == SCREEN and density == DENSITY:
        return None
    return f"Set the emulator to {SCREEN[0]}x{SCREEN[1]} at {DENSITY} DPI. It is at {width}x{height}, {density} DPI."


def check_display(task):
    """Stop a mode that is starting on an emulator screen it cannot read.

    Args:
        task: The mode, which talks to whichever device is selected.

    Returns:
        True when the mode may run.
    """
    if not task.is_adb():
        return True
    message = wrong_display(task.adb_shell("wm size"), task.adb_shell("wm density"))
    if message is None:
        return True
    task.log_error(message, notify=True)
    task.disable()
    return False


def apply():
    """Give ok-script's Android input the keys, scroll, held touch and settling swipe the modes use, and MuMu Global a fast capture."""
    global _patched
    if _patched:
        return
    from ok.device.capture_methods.adb import ADBCaptureMethod
    from ok.device.interaction_methods.adb import ADBInteraction
    from ok.device.interaction_methods.keys import ADB_KEY_MAP

    ADB_KEY_MAP.update(KEYCODES)
    ADBInteraction.swipe = settling(ADBInteraction.swipe)
    ADBInteraction.scroll = scroll
    ADBInteraction.mouse_down = mouse_down
    ADBInteraction.mouse_up = mouse_up
    ADBCaptureMethod.do_get_frame = native_frames(ADBCaptureMethod.do_get_frame)
    _patched = True
    logger.info("Android input takes the modes' keys, scrolls and held touches")
