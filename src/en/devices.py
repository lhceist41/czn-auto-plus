"""Drive only the game's own window and never contact an Android emulator or adb.

Upstream falls back to the first listed device when the saved one is missing, so a start made before the game is
open picks an installed Android emulator, saves it, and launches it. Only the game window is ever chosen, nothing is
chosen while it is closed, and an emulator is never launched. Emulators and phones are not listed either: upstream
lists them by asking each over adb for its id and a screenshot, and they are not this app's to touch.
"""

import functools

from ok import Logger
from ok.util.window import windows_graphics_available

from src.en.framework import import_ui

logger = Logger.get_logger(__name__)

# What a start waits on while the game is closed, instead of upstream's error about a missing device.
NO_GAME_WINDOW = "Chaos Zero Nightmare is not open: start the game and the bot finds its window"

_patched = False


def is_game_window(device):
    """Tell whether a device record is the game's window.

    Upstream builds the one Windows record from the configured game executables; while no such window is open the
    record stands in with window handle 0.

    Args:
        device: A record from `DeviceManager.device_dict`, or None.

    Returns:
        True for the Windows record holding a real window.
    """
    return bool(device) and device.get("device") == "windows" and bool(device.get("real_hwnd"))


def game_window(device_dict):
    """Find the game window among the listed devices.

    Args:
        device_dict: `DeviceManager.device_dict`.

    Returns:
        The game window's record, or None while the game is closed.
    """
    return next((device for device in device_dict.values() if is_game_window(device)), None)


def note_once(manager, message):
    """Log why no device or another device was chosen, once until the reason changes.

    Upstream asks for a device on every refresh, every two seconds while a start waits for the game.
    """
    if getattr(manager, "_device_note", None) != message:
        manager._device_note = message
        logger.info(message)


def preferring_only_the_game_window(original):
    """Wrap `DeviceManager.get_preferred_device` so it hands out the game window and nothing else.

    Every start, capture, input and adb shell reads its target here, so a saved emulator or a closed game leaves the
    bot with no target: upstream's start then waits for the window instead of driving another device.

    Args:
        original: The framework's `get_preferred_device`.

    Returns:
        The wrapped method.
    """
    @functools.wraps(original)
    def get_preferred_device(self):
        device = original(self)
        return device if is_game_window(device) else None

    return get_preferred_device


def choosing_only_the_game_window(original):
    """Wrap `DeviceManager.set_preferred_device` so only the game window is ever saved as the device to drive.

    Upstream takes the first listed device when the saved one is missing, even the game's stand-in with no window.
    Choosing anything else, by that fallback, a row in the device list or a saved emulator, takes the game window
    instead, or chooses nothing while the game is closed.

    Args:
        original: The framework's `set_preferred_device`.

    Returns:
        The wrapped method.
    """
    @functools.wraps(original)
    def set_preferred_device(self, imei=None, index=-1):
        if index != -1:
            imei = self.get_devices()[index]["imei"]
        elif imei is None:
            imei = self.config.get("preferred")
        if is_game_window(self.device_dict.get(imei)):
            self._device_note = None
        else:
            window = game_window(self.device_dict)
            if window is None:
                note_once(self, "no Chaos Zero Nightmare window is open, so no device is chosen "
                                f"(not {imei or 'the first listed one'})")
                return None
            note_once(self, f"chose the Chaos Zero Nightmare window {window['imei']} instead of {imei}")
            imei = window["imei"]
        return original(self, imei)

    return set_preferred_device


def refusing_to_start_an_emulator(original):
    """Wrap `DeviceManager.get_exe_path`, where a start finds what to launch, so it never returns an emulator.

    Args:
        original: The framework's `get_exe_path`.

    Returns:
        The wrapped method.
    """
    @functools.wraps(original)
    def get_exe_path(self, device):
        if device is not None and device.get("device") != "windows":
            logger.warning(f"refused to start {device.get('nick') or device.get('imei')} ({device.get('full_path')}): "
                           f"the bot never starts an emulator")
            return None
        return original(self, device)

    return get_exe_path


def listing_no_adb_device(self, current=False):
    """Stand in for `DeviceManager.refresh_emulators` and `refresh_phones`, listing nothing and contacting no adb device.

    Upstream's versions start the adb server, dial every installed emulator and ask each running one and every phone
    for its id and a screenshot, at app start, on Refresh and on every mode start.
    """
    return None


def waiting_for_the_game_window(original):
    """Wrap `StartController.check_device_error` so a start without the game window waits with a plain reason.

    Upstream reads the device's name before checking there is one, so it waited on a TypeError instead.

    Args:
        original: The framework's `check_device_error`.

    Returns:
        The wrapped method.
    """
    @functools.wraps(original)
    def check_device_error(self):
        from ok import og

        if og.device_manager.get_preferred_device() is None:
            return NO_GAME_WINDOW
        return original(self)

    return check_device_error


def naming_a_pc_method(original):
    """Wrap `DeviceManager.use_windows_capture` so the PC window's saved capture names a method this Windows can run.

    PC and emulator share the one saved value, which the run bar prints as it is. An emulator captured through its window is left alone.

    Args:
        original: The framework's `use_windows_capture`.

    Returns:
        The wrapped method.
    """
    def use_windows_capture(self):
        if (self.get_preferred_device() or {}).get("device") == "windows":
            usable = [name for name in self.windows_capture_config.get("capture_method", []) if name != "WGC" or windows_graphics_available()]
            if usable and self.config.get("capture") not in usable:
                self.config["capture"] = usable[0]
        return original(self)

    return use_windows_capture


def chipping_the_emulator_capture(original, capture_options):
    """Wrap `ConnectionPill.update_from` so an emulator gets the capture chip the framework only gives the PC window.

    Args:
        original: The framework's `update_from`.
        capture_options: The framework's reader of a device's capture methods.

    Returns:
        The wrapped method.
    """
    def update_from(self, device_manager):
        original(self, device_manager)
        device = device_manager.get_preferred_device() if device_manager else None
        if device is None or device.get("device") != "adb":
            return
        _, index, names = capture_options(device_manager, device)
        self.capture_chip.setText(names[index])
        self.capture_chip.setVisible(True)

    return update_from


def apply():
    """Drive only the game window, list no emulator or phone, and never contact adb."""
    global _patched
    if _patched:
        return
    from ok.core.start_controller import StartController
    from ok.device.DeviceManager import DeviceManager

    DeviceManager.get_preferred_device = preferring_only_the_game_window(DeviceManager.get_preferred_device)
    DeviceManager.set_preferred_device = choosing_only_the_game_window(DeviceManager.set_preferred_device)
    DeviceManager.get_exe_path = refusing_to_start_an_emulator(DeviceManager.get_exe_path)
    DeviceManager.refresh_emulators = listing_no_adb_device
    DeviceManager.refresh_phones = listing_no_adb_device
    StartController.check_device_error = waiting_for_the_game_window(StartController.check_device_error)
    DeviceManager.use_windows_capture = naming_a_pc_method(DeviceManager.use_windows_capture)
    connection_pill = import_ui("shell.run_bar", "ConnectionPill")
    capture_options = import_ui("shell.connection", "capture_options")
    if connection_pill is not None and capture_options is not None:
        connection_pill.update_from = chipping_the_emulator_capture(connection_pill.update_from, capture_options)
    _patched = True
    logger.info("only the game window is driven, and no emulator or phone is listed or contacted over adb")
