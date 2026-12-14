"""Serve a debug run's frame, OCR and settings on localhost, and take clicks between its frames.

`main_debug.py` answers a few JSON commands for `scripts/czn_mcp.py`, so a screen can be read and a button pressed with
nobody at the desk. While a mode runs, commands queue for a handler at the top of its list. Otherwise they run as an
executor job, connecting the device first. Either way they land on the bot's own thread. Release runs never start it.
"""

import base64
import concurrent.futures
import http.server
import json
import queue
import re
import threading
import time

import cv2
from PySide6.QtCore import QTimer

from ok import Logger

from src.en import frame_log
from src.en.framework import import_ui
from src.en.handlers import each_list, register
from src.en.screen import centre_of
from src.en.screen import in_region

logger = Logger.get_logger(__name__)

# Loopback only, so nothing off this machine can reach it. `scripts/czn_mcp.py` carries the same address.
HOST = "127.0.0.1"
PORT = 47821
# Seconds an action waits for the bot's thread. A battle keeps a mode's page loop for its whole length.
ACTION_TIMEOUT = 15
# Seconds the bot waits after a remote click or key before reading the next frame.
AFTER_INPUT = 1
# JPEG quality for frames sent out. A 1080p frame comes to ~0.3 MB.
QUALITY = 90
# The task a settings command reads when none is named.
DEFAULT_TASK = "ChaosMode"
# The functions below a request may name, so a path can never reach anything else in the module.
COMMANDS = ("ping", "status", "connect", "screenshot", "texts", "click", "long_press", "swipe", "scroll", "press_key", "hold", "settings",
            "set_setting", "set_running")
# Seconds since the last request before the title bar stops saying the MCP bridge is connected.
STALE = 15
# How often, in milliseconds, the title bar is brought up to date.
TITLE_CHECK = 2000
# Most bytes a request's body may have, so a huge Content-Length cannot hold the handler.
BODY_LIMIT = 1 << 20
# Caps on one long press and one scroll, so a single command always ends inside `ACTION_TIMEOUT`.
MAX_PRESS = 5
MAX_NOTCHES = 20

# Actions waiting for the bot's thread, as `(action, future)` pairs.
_actions = queue.Queue()
# Set while the bot is held, so every frame goes to the remote handler and nothing else acts on it.
_held = threading.Event()
# `time.monotonic()` of the last request, from the MCP bridge's pings or a tool call.
_last_contact = None
_patched = False


class Remote(http.server.BaseHTTPRequestHandler):
    """Answer `POST /<command>` with a JSON body of keyword arguments, replying `{"ok", "result" | "error"}`."""

    def do_POST(self):
        """Run one command and reply with its result, or with the error it raised. A request a web page could have sent is refused before anything runs."""
        global _last_contact
        refusal = self.length_refusal()
        if refusal is None:
            # Read before any reply, since body bytes that reach the socket after it closes make Windows reset the
            # connection, and the reset wipes the reply the caller has not read yet.
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            refusal = self.refusal()
        if refusal is not None:
            status, message = refusal
            self.reply(status, message.encode("utf-8"), "text/plain; charset=utf-8")
            return
        _last_contact = time.monotonic()
        name = self.path.strip("/")
        try:
            if not switched_on():
                raise PermissionError("the Enable MCP Server switch is off")
            if name not in COMMANDS:
                raise KeyError(f"unknown command {name!r}, expected one of {', '.join(COMMANDS)}")
            reply = {"ok": True, "result": globals()[name](**json.loads(body or b"{}"))}
        except Exception as error:
            reply = {"ok": False, "error": f"{type(error).__name__}: {error}"}
        self.reply(200, json.dumps(reply, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def refusal(self):
        """Refuse a request that did not come from a tool on this machine.

        Loopback alone still lets any web page open here POST to the port. A browser sends an `Origin` with every
        cross-site POST, can send JSON only after a CORS preflight this server never answers, and keeps the page's own
        name in `Host` when DNS rebinding points that name at 127.0.0.1.

        Returns:
            `(status, message)` to reply with, or None to serve the request.
        """
        port = self.server.server_port
        host = (self.headers.get("Host") or "").lower()
        if host not in (f"{HOST}:{port}", f"localhost:{port}"):
            return 403, f"refused: Host {host!r} is not {HOST}:{port} or localhost:{port}"
        if "Origin" in self.headers:
            return 403, "refused: the request came from a web page"
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return 415, "refused: send the body as Content-Type application/json"
        return None

    def length_refusal(self):
        """Refuse a body that cannot be read by its Content-Length.

        A chunked body read as an empty one would run the command with its defaults instead of the caller's arguments,
        a count of -1 reads until the caller closes, and Python refuses to convert more than 4300 digits.

        Returns:
            `(status, message)` to reply with, or None to read the body.
        """
        if "Transfer-Encoding" in self.headers:
            return 411, "refused: send the body with a Content-Length, not chunked"
        length = (self.headers.get("Content-Length") or "0").strip()
        if not length.isdecimal():
            return 400, f"refused: Content-Length {length[:32]!r} is not a number of bytes"
        if len(length) > len(str(BODY_LIMIT)) or int(length) > BODY_LIMIT:
            return 413, f"refused: the body is over {BODY_LIMIT} bytes"
        return None

    def reply(self, status, data, content_type):
        """Send one complete response.

        Args:
            status: The HTTP status code.
            data: The body, already encoded.
            content_type: The body's Content-Type header.
        """
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        """Keep each request out of the console."""


def handle_remote(task):
    """Run the actions queued for the bot's thread, and take the frame while the bot is held.

    Args:
        task: The running mode task.

    Returns:
        True when an action ran or the bot is held, so no other handler acts on this frame.
    """
    ran = False
    while True:
        try:
            action, future = _actions.get_nowait()
        except queue.Empty:
            return ran or _held.is_set()
        # False once the caller gave up waiting, so a late click never lands on a screen nobody is looking at.
        if not future.set_running_or_notify_cancel():
            continue
        try:
            future.set_result(action(task))
        except Exception as error:
            future.set_exception(error)
        ran = True


def install():
    """Put `handle_remote` first in every mode's list, ahead even of `handle_auto_stop`, so a held bot does nothing at all."""
    for _, handlers in each_list():
        # Matched by name: `claims.py` wraps it, and the install runs once per task load.
        if not any(getattr(handler, "__name__", None) == handle_remote.__name__ for handler in handlers):
            handlers.insert(0, handle_remote)


def on_bot_thread(action):
    """Run an action on the bot's thread and wait for it.

    A running task owns that thread, so the action queues for `handle_remote`. With none running it goes in as an executor
    job, after connecting the device.

    Args:
        action: Takes a task to act through. Its return value is passed back.

    Returns:
        What `action` returned.

    Raises:
        TimeoutError: The action did not run in `ACTION_TIMEOUT` seconds. It is dropped, not left queued.
    """
    from ok import og

    executor = og.executor
    if executor is None or executor.current_task is not None:
        future = concurrent.futures.Future()
        _actions.put((action, future))
        cancel = future.cancel
    else:
        task = _hands()

        def run():
            _ensure_device()
            return action(task)

        job = executor.submit(run, name="remote")
        future, cancel = job.future, lambda: executor.cancel_job(job)
    try:
        return future.result(ACTION_TIMEOUT)
    except concurrent.futures.TimeoutError:
        cancel()
        raise TimeoutError(f"the bot's thread did not run it in {ACTION_TIMEOUT}s - a battle likely has the page loop")


def _hands():
    """Pick a task to call `click`, `ocr` and friends through, since every task shares one executor and device.

    Raises:
        RuntimeError: No task is registered.
    """
    tasks = _executor().get_all_tasks()
    if not tasks:
        raise RuntimeError("no task is registered to act through")
    return tasks[0]


def _ensure_device():
    """Connect the selected device if capture is not running yet, the way the Start button would.

    Raises:
        RuntimeError: No device is selected, its game or emulator is not running, or it could not be connected.
    """
    from ok import og

    if _executor().connected():
        return
    og.device_manager.do_refresh(True)
    device = og.device_manager.get_preferred_device()
    if device is None:
        raise RuntimeError("no device selected - pick the game window or emulator in the app")
    # `start_device` launches a device that is not running. The Start button skips it when `start_exe` is off, so this refuses instead.
    if not device["connected"] and not og.app.start_controller.start_exe:
        raise RuntimeError("the game or its emulator is not running - start it, then connect again")
    if not og.app.start_controller.start_device(initial_refresh_done=True):
        raise RuntimeError("the selected device could not be connected - see the app log")


def _executor():
    """Return ok-script's task executor.

    Raises:
        RuntimeError: The executor has not been built yet.
    """
    from ok import og

    if og.executor is None:
        raise RuntimeError("the task executor has not started")
    return og.executor


def _task(name):
    """Find a task by its class name, such as `ChaosMode`.

    Args:
        name: The class name a request gave.

    Raises:
        KeyError: No task has that name.
    """
    for task in _executor().get_all_tasks():
        if type(task).__name__ == name:
            return task
    raise KeyError(f"no task named {name!r}")


def ping():
    """Do nothing. Serving the request is what marks the MCP helper as alive, and `status` would also try to reconnect a closed emulator."""


def status():
    """Report which task is running, whether the bot is held or paused, and which tasks are switched on. The modes count as tasks here."""
    executor = _executor()
    current = executor.current_task
    return {
        "running": type(current).__name__ if current is not None else None,
        "connected": executor.connected(),
        "held": _held.is_set(),
        # The app's own Pause, which stops the bot without touching the hold.
        "paused": bool(executor.paused or getattr(current, "paused", False)),
        "pending": _actions.qsize(),
        "enabled": {type(task).__name__: task.enabled for task in executor.get_all_tasks()},
    }


def connect():
    """Connect the selected device on the bot's thread, then report status.

    Connecting captures a check frame, and BitBlt capture then works only on the thread that took it, hence the job.
    """
    if not _executor().connected():
        on_bot_thread(lambda task: None)
    return status()


def _mode_has_the_screen():
    """Whether a mode is running and not held, so reads should take what it last saw rather than interrupt it."""
    from ok import og

    executor = og.executor
    return executor is None or (executor.current_task is not None and not _held.is_set())


def screenshot():
    """Return a fresh frame as base64 JPEG, or the frame a running mode last read.

    Raises:
        RuntimeError: Nothing has been captured yet.
    """
    frame = None
    if not _mode_has_the_screen():
        try:
            frame = on_bot_thread(lambda task: task.next_frame())
        except TimeoutError:
            logger.debug("no fresh frame in time, sending the last one")
    if frame is None:
        frame = frame_log.latest()
    if frame is None:
        raise RuntimeError("no frame captured yet")
    _, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, QUALITY])
    return {"jpeg": base64.b64encode(jpeg.tobytes()).decode("ascii"), "width": frame.shape[1], "height": frame.shape[0]}


def texts(x=0.0, y=0.0, to_x=1.0, to_y=1.0, match=None):
    """Return the text in a region, with centres as fractions of the frame.

    A running mode that is not held answers with what it read on its last page-loop frame. Otherwise a fresh frame is read.

    Args:
        x: Left edge of the region, as a fraction of the frame width.
        y: Top edge of the region, as a fraction of the frame height.
        to_x: Right edge of the region, as a fraction of the frame width.
        to_y: Bottom edge of the region, as a fraction of the frame height.
        match: Optional regex from the tool call. Only texts matching it are returned.

    Returns:
        One `{text, x, y, confidence}` per box.

    Raises:
        RuntimeError: The running mode keeps no OCR pass.
    """
    def read(task):
        task.next_frame()
        return task.ocr(x, y, to_x, to_y), task.width, task.height

    if _mode_has_the_screen():
        task = _executor().current_task
        boxes = getattr(task, "all_texts", None)
        if boxes is None:
            raise RuntimeError("the running task keeps no OCR pass")
        width, height = task.width, task.height
    else:
        boxes, width, height = on_bot_thread(read)
    pattern = re.compile(match, re.IGNORECASE) if match else None
    found = []
    for box in boxes:
        centre_x, centre_y = centre_of(box, width, height)
        if in_region(box, (x, y, to_x, to_y), width, height) and (pattern is None or pattern.search(box.name)):
            found.append({"text": box.name, "x": round(centre_x, 3), "y": round(centre_y, 3), "confidence": round(box.confidence, 3)})
    return found


def _send(label, act):
    """Log one input and run it on the bot's thread.

    Args:
        label: What the log line calls the input.
        act: Takes a task to act through and sends the input.
    """
    def sending(task):
        logger.info(f"remote {label}")
        act(task)
        task.sleep(AFTER_INPUT)

    on_bot_thread(sending)
    return label


def _check_point(*coordinates):
    """Refuse a coordinate given in pixels rather than as a fraction.

    Args:
        coordinates: Positions from a tool call.

    Raises:
        ValueError: One is outside 0 to 1.
    """
    if not all(0 <= at <= 1 for at in coordinates):
        raise ValueError("positions are fractions of the frame, from 0 to 1")


def click(x, y):
    """Click a point on the bot's thread, between two frames.

    Args:
        x: Horizontal position as a fraction of the frame, 0 to 1.
        y: Vertical position as a fraction of the frame, 0 to 1.
    """
    _check_point(x, y)
    return _send(f"click at ({x:.3f}, {y:.3f})", lambda task: task.click_relative(x, y))


def long_press(x, y, seconds=2.0):
    """Hold the left button or a finger on one point.

    Args:
        x: Horizontal position as a fraction of the frame, 0 to 1.
        y: Vertical position as a fraction of the frame, 0 to 1.
        seconds: How long to hold, at most `MAX_PRESS`.
    """
    _check_point(x, y)
    if not 0 < seconds <= MAX_PRESS:
        raise ValueError(f"seconds is more than 0 and at most {MAX_PRESS}")

    def act(task):
        task.mouse_down(int(x * task.width), int(y * task.height))
        try:
            task.sleep(seconds)
        finally:
            task.mouse_up()

    return _send(f"long press at ({x:.3f}, {y:.3f}) for {seconds}s", act)


def swipe(from_x, from_y, to_x, to_y, duration=0.5):
    """Swipe between two points given as fractions of the frame.

    Args:
        from_x: Start horizontal position, 0 to 1.
        from_y: Start vertical position, 0 to 1.
        to_x: End horizontal position, 0 to 1.
        to_y: End vertical position, 0 to 1.
        duration: Seconds the swipe takes.
    """
    _check_point(from_x, from_y, to_x, to_y)

    label = f"swipe ({from_x:.3f}, {from_y:.3f}) -> ({to_x:.3f}, {to_y:.3f})"
    return _send(label, lambda task: task.swipe_relative(from_x, from_y, to_x, to_y, duration=duration))


def scroll(count, x=0.5, y=0.5):
    """Scroll at a point, as the mouse wheel would.

    Args:
        count: Wheel notches, at most `MAX_NOTCHES` either way. Positive scrolls up, negative scrolls down.
        x: Horizontal position as a fraction of the frame, 0 to 1.
        y: Vertical position as a fraction of the frame, 0 to 1.
    """
    _check_point(x, y)
    if not 0 < abs(count) <= MAX_NOTCHES:
        raise ValueError(f"count is a number of notches, at most {MAX_NOTCHES} either way")

    def act(task):
        task.move_relative(x, y)
        task.scroll_relative(x, y, count)

    return _send(f"scroll {count} at ({x:.3f}, {y:.3f})", act)


def press_key(key):
    """Press a key on the bot's thread, between two frames.

    Args:
        key: The key name ok-script sends, such as `esc`.
    """
    return _send(f"key {key}", lambda task: task.send_key(key))


def hold(on=True):
    """Stop the bot acting on frames, or let it carry on.

    Args:
        on: True to hold the bot, False to release it.
    """
    if on:
        _held.set()
    else:
        _held.clear()
    logger.info(f"remote {'hold' if on else 'release'}")
    return status()


def settings(task=DEFAULT_TASK):
    """Return every setting a task carries, by its config key.

    Args:
        task: The task's class name.
    """
    return dict(_task(task).config)


def set_setting(key, value, task=DEFAULT_TASK):
    """Change one setting on a task, saved to its config file as the settings card would.

    Args:
        key: The config key, which for upstream's settings is the Chinese one.
        value: The new value, of the type the setting already holds.
        task: The task's class name.

    Raises:
        KeyError: The task has no such setting.
        ValueError: ok-script's validation refused the value.
    """
    config = _task(task).config
    if key not in config:
        raise KeyError(f"{task} has no setting {key!r}")
    config[key] = value
    if config[key] != value:
        raise ValueError(f"{task} refused {value!r} for {key!r}")
    logger.info(f"remote set {task} {key} = {value!r}")
    return config[key]


def set_running(task, running):
    """Start or stop a mode, as its Start and Stop buttons would.

    Args:
        task: The mode's class name, such as `ChaosMode`.
        running: True to start it, False to stop it.
    """
    from ok import og

    target = _task(task)
    if running:
        # Posted to the controller's own thread, which finds the game window first as the button does.
        og.app.start_controller.start(target)
    else:
        target.disable()
        target.unpause()
    logger.info(f"remote {'start' if running else 'stop'} {task}")
    return status()


def switched_on() -> bool:
    """Whether the `Enable MCP Server` switch is on, which is to say ok-script's own server is running.

    Returns:
        True also when there is no app to ask, as in a test.
    """
    from ok import og

    app = getattr(og, "ok", None)
    return app is None or getattr(app, "_mcp_server", None) is not None


def show_connection():
    """Add "MCP connected" to the main window's title bar while the MCP bridge is pinging."""
    main_window = import_ui("MainWindow", "MainWindow")
    if main_window is None:
        return
    original_init = main_window.__init__

    def patched_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        title = self.title_bar.title_label.text()

        def update():
            connected = switched_on() and _last_contact is not None and time.monotonic() - _last_contact < STALE
            # Not `setWindowTitle`, which writes the version into the bar as well, right beside the badge that already shows it.
            self.title_bar.set_title(f"{title}  MCP connected" if connected else title)

        # Parented to the window, so it stops when the window goes.
        timer = QTimer(self)
        timer.timeout.connect(update)
        timer.start(TITLE_CHECK)

    main_window.__init__ = patched_init


def apply():
    """Serve the remote control, on a debug run only."""
    global _patched
    if _patched:
        return
    _patched = True
    from ok import og

    if not (og.config or {}).get("debug"):
        return
    register(install)
    show_connection()
    try:
        server = http.server.ThreadingHTTPServer((HOST, PORT), Remote)
    except OSError as error:
        logger.warning(f"remote control could not listen on {HOST}:{PORT}: {error}")
        return
    threading.Thread(target=server.serve_forever, name="remote", daemon=True).start()
    logger.info(f"debug run, remote control listening on http://{HOST}:{PORT}")
