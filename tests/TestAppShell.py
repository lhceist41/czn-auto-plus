"""Check that the game modes run from a Start button, that the scaffold tabs are gone, and that the list draws."""

import json
import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from ok.task.exceptions import TaskDisabledException  # noqa: E402
from ok.util.config import Config  # noqa: E402

from src import config as src_config  # noqa: E402
from src.config import config  # noqa: E402
from src.en import android, devices, game_language, kept_forms, monitors, shell, shutdown, task_list, update_check, update_notes  # noqa: E402
from src.en.framework import import_ui  # noqa: E402
from tests.fakes import EchoApp  # noqa: E402

# How many passes the fake executor allows before it stops the loop, standing in for a press of Stop.
PASSES = 3


class FakeSignal:
    """One of the framework's event signals, recording what was emitted and delivering it straight away."""

    def __init__(self):
        self.emitted = []
        self.subscribers = []

    def connect(self, callback):
        self.subscribers.append(callback)

    def emit(self, value):
        self.emitted.append(value)
        for callback in self.subscribers:
            callback(value)


class FakeCommunicate:
    """The framework's signal hub, reduced to the signals the card and the shell use."""

    def __init__(self):
        self.task = FakeSignal()
        self.executor_paused = FakeSignal()


class FakeExecutor:
    """The task executor, counting the calls the loop depends on and stopping it on cue."""

    def __init__(self):
        self.trigger_tasks = []
        self.onetime_tasks = []
        self.resets = 0
        self.sleeps = []
        self.paused = False

    def get_all_tasks(self):
        return self.onetime_tasks + self.trigger_tasks

    def waiting_for_task(self, task):
        return None

    def reset_scene(self):
        self.resets += 1
        if self.resets >= PASSES:
            raise TaskDisabledException()

    def pause(self):
        self.paused = True


class FakeTask:
    """A mode, holding only what the move touches."""

    def __init__(self, executor, trigger_interval=1):
        self.executor = executor
        self.trigger_interval = trigger_interval
        self.passes = 0
        self.enables = 0
        self.is_custom = True
        self._enabled = True
        self._paused = False
        # Set to stop the mode from inside its own run, the way a round limit or a finished story does.
        self.stop_after = None
        # Set to change the pace from inside a pass, the way the battle recorder does on a battle screen.
        self.hurry_to = None

    @property
    def enabled(self):
        return self._enabled

    def is_adb(self):
        return False

    def enable(self):
        self.enables += 1
        self._enabled = True

    def run(self):
        self.passes += 1
        if self.hurry_to is not None:
            self.trigger_interval = self.hurry_to
        if self.passes == self.stop_after:
            self._enabled = False

    def sleep(self, seconds):
        self.executor.sleeps.append(seconds)


class ChaosMode(FakeTask):
    pass


class SortieMode(FakeTask):
    pass


class StoryMode(FakeTask):
    pass


class FakeTaskManager:
    """The task manager, holding only the flag that decides whether the Script tab is built."""

    def __init__(self):
        self.has_custom = True


def moved(*task_classes, interval=1):
    """Run the restructure over a set of tasks and hand back what it worked on.

    Args:
        task_classes: The classes to place in the trigger list, in order.
        interval: The trigger interval each of them asks for.

    Returns:
        An `(executor, task_manager, tasks)` triple.
    """
    executor = FakeExecutor()
    tasks = [task_class(executor, trigger_interval=interval) for task_class in task_classes]
    executor.trigger_tasks.extend(tasks)
    task_manager = FakeTaskManager()
    shell.restructure(executor, task_manager, FakeCommunicate())
    return executor, task_manager, tasks


class TestAppShell(unittest.TestCase):

    def test_the_modes_move_to_the_list_that_has_start_buttons(self):
        """`TaskRow` draws a switch for anything left in the trigger list, and buttons for this one."""
        executor, _, tasks = moved(ChaosMode, SortieMode, StoryMode)
        self.assertEqual([], executor.trigger_tasks)
        self.assertEqual(tasks, executor.onetime_tasks)

    def test_a_mode_upstream_renames_is_still_promoted(self):
        """Selecting by list membership rather than by name is what keeps a rename from stranding a mode."""
        class SomeNewMode(FakeTask):
            pass

        executor, _, tasks = moved(SomeNewMode)
        self.assertEqual(tasks, executor.onetime_tasks)

    def test_the_script_and_template_pages_are_turned_off(self):
        _, task_manager, _ = moved(ChaosMode)
        self.assertFalse(task_manager.has_custom)

    def test_the_edit_button_is_dropped_with_the_page_it_opens(self):
        """`TaskDetail` shows it from `is_custom`, and it opens a Script page that no longer exists."""
        _, _, tasks = moved(ChaosMode)
        self.assertFalse(tasks[0].is_custom)

    def test_a_mode_left_enabled_by_a_crash_does_not_start_itself(self):
        """The executor runs any enabled one-time task without being asked, so this has to be cleared."""
        _, _, tasks = moved(ChaosMode)
        self.assertFalse(tasks[0]._enabled)

    def test_the_single_pass_run_repeats_until_the_task_is_stopped(self):
        """Upstream's run handles one frame, and the executor no longer calls it again."""
        executor, _, tasks = moved(ChaosMode)
        task = tasks[0]
        with self.assertRaises(TaskDisabledException):
            task.run()
        self.assertEqual(PASSES, task.passes)
        # Every pass drops the cached frame, since the executor hands back the last screenshot until cleared.
        self.assertEqual(PASSES, executor.resets)

    def test_starting_runs_the_mode_own_enable_once(self):
        """The Start button sets `_enabled` directly, so the override that resets a run would never fire."""
        _, _, tasks = moved(ChaosMode)
        with self.assertRaises(TaskDisabledException):
            tasks[0].run()
        self.assertEqual(1, tasks[0].enables)

    def test_a_mode_that_stops_itself_ends_the_run_cleanly(self):
        """A round limit disables the task from inside run, which must not read as an abandoned task."""
        executor, _, tasks = moved(ChaosMode)
        task = tasks[0]
        task.stop_after = 2
        task.run()
        self.assertEqual(2, task.passes)
        self.assertEqual(1, executor.resets)

    def test_the_pace_is_measured_from_the_start_of_each_pass(self):
        """Sleeping the whole interval after the work would stretch every cycle by the length of the pass."""
        executor, _, tasks = moved(ChaosMode)
        with self.assertRaises(TaskDisabledException):
            tasks[0].run()
        # One sleep per pass, less the last: the stop lands before the loop gets that far.
        self.assertEqual(PASSES - 1, len(executor.sleeps))
        for slept in executor.sleeps:
            self.assertGreater(slept, 0)
            self.assertLessEqual(slept, 1)

    def test_the_pace_can_be_changed_while_the_mode_runs(self):
        """Capturing the interval once meant nothing could ever repace the loop.

        `src/en/observe.py` looks more often while a battle is on screen, because the game's own Auto AI
        plays several cards a second and a one second pace cannot see them one at a time.
        """
        executor, _, tasks = moved(ChaosMode)
        tasks[0].hurry_to = 0.25
        with self.assertRaises(TaskDisabledException):
            tasks[0].run()
        self.assertTrue(executor.sleeps)
        for slept in executor.sleeps:
            self.assertLessEqual(slept, 0.25)

    def test_a_mode_with_no_interval_does_not_sleep(self):
        executor, _, tasks = moved(ChaosMode, interval=0)
        with self.assertRaises(TaskDisabledException):
            tasks[0].run()
        self.assertEqual([], executor.sleeps)

    def test_a_paused_executor_shows_the_mode_as_paused(self):
        """Upstream's boss pause and the top bar's Pause stop the executor only, and the Tasks page reads `task.paused`."""
        executor, _, tasks = moved(ChaosMode)
        self.assertFalse(tasks[0].paused)
        executor.pause()
        self.assertTrue(tasks[0].paused)

    def test_an_executor_pause_redraws_the_page(self):
        communicate = FakeCommunicate()
        shell.restructure(FakeExecutor(), FakeTaskManager(), communicate)
        communicate.executor_paused.emit(True)
        self.assertEqual([None], communicate.task.emitted)

    def test_the_scaffold_tasks_are_no_longer_registered(self):
        """Configuration Demo Task and Diagnosis Performance Test are gone from the Tasks page, and Daily is the config's only task."""
        self.assertEqual([["src.en.daily", "DailyMode"]], config["trigger_tasks"])
        self.assertEqual([], config["onetime_tasks"])

    def test_the_dropped_upstream_tasks_stay_out_of_the_task_folder(self):
        # The framework loads every ok_tasks/*.py, so either one coming back in a merge would show up as a task that clicks.
        folder = REPO_ROOT / "ok_tasks"
        for name in ("GetMengbian", "TestTrigger"):
            with self.subTest(name=name):
                self.assertFalse((folder / f"{name}.py").exists())
                for path in folder.glob("*.py"):
                    self.assertNotIn(f"class {name}(", path.read_text(encoding="utf-8"))

    def test_the_demo_hotkey_setting_is_gone_from_the_settings_page(self):
        names = [option.name for option in config["global_configs"]]
        self.assertNotIn("Game Hotkey Config", names)

    def test_a_fresh_install_sends_keys_by_post_message(self):
        # The first method is the default, and Genshin sends every key as A, so no card or Ego hotkey ever lands.
        self.assertEqual("PostMessage", config["windows"]["interaction"][0])

    def test_auto_ocr_never_picks_openvino(self):
        # OpenVINO crashed the app at startup on an Intel machine, so it must stay opt-in.
        with mock.patch.object(src_config, "_read_ocr_backend", return_value=src_config.OCR_BACKEND_AUTO), \
                mock.patch.object(src_config, "_openvino_is_available", return_value=True), \
                mock.patch.dict(os.environ, {"PROCESSOR_IDENTIFIER": "GenuineIntel"}):
            self.assertFalse(src_config.resolve_use_openvino())


class TestTasksPage(unittest.TestCase):
    """The patches on the real Tasks page, whose rows and pane a stand-in could not catch being renamed."""

    @classmethod
    def setUpClass(cls):
        # Offscreen has to be chosen before `QApplication` exists.
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.qt_app = QApplication.instance() or QApplication([])
        task_list.apply()
        kept_forms.apply()
        cls.tasks_page = import_ui("tasks", "tasks_page")
        cls.task_row = import_ui("tasks.tasks_page", "TaskRow")
        cls.task_detail = import_ui("tasks.tasks_page", "TaskDetail")
        cls.folder = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def mode(self, executor, name, enabled, default_config=None):
        """Build a mode carrying what the page draws.

        Args:
            executor: The executor whose one-time list holds it.
            name: The mode's name.
            enabled: Whether it is running.
            default_config: The settings its form draws, one row each. Defaults to a single row.

        Returns:
            The mode.
        """
        task = FakeTask(executor)
        task.name, task._enabled = name, enabled
        task.description, task.instructions, task.first_run_alert = "", "", None
        task.icon, task.group_name, task.is_custom = None, None, False
        task.running, task.paused, task.start_time = enabled, False, 0
        task.show_create_shortcut = False
        task.info = {}
        task.default_config = default_config or {"count": 1}
        task.config = Config(name, task.default_config, folder=self.folder.name)
        task.config_description, task.config_type = {}, {}
        return task

    def test_the_other_starts_lock_until_the_run_stops(self):
        # Locking alone is half of it. A Start that stays disabled after the run would strand every other mode.
        from ok import og

        executor = FakeExecutor()
        running, other = self.mode(executor, "Auto Sortie Mode", True), self.mode(executor, "Auto Chaos Mode", False)
        executor.onetime_tasks = [running, other]
        with mock.patch.object(og, "executor", executor, create=True), mock.patch.object(og, "app", EchoApp(), create=True), \
                mock.patch.object(self.task_row, "refresh", shell.locking_row(self.task_row.refresh)), \
                mock.patch.object(self.task_detail, "refresh", shell.locking_detail(self.task_detail.refresh)):
            row = self.task_row(other, False)
            detail = self.task_detail()
            detail.show_task(other, False)
            for name, button in (("row", row.action_button), ("pane", detail.run_button)):
                with self.subTest(name):
                    self.assertEqual((False, "Stop Auto Sortie Mode first"), (button.isEnabled(), button.toolTip()))
            running._enabled = False
            row.refresh()
            detail.refresh()
            for name, button in (("row", row.action_button), ("pane", detail.run_button)):
                with self.subTest(name):
                    self.assertTrue(button.isEnabled())
                    self.assertNotIn("first", button.toolTip())

    def test_every_mode_draws_its_icon_in_the_themes_ink(self):
        # Through the page's own tile: a renamed mode class or an icon the framework stops accepting falls back to a monogram in silence.
        from ok.ui.qt.kit.theme import Theme, theme

        self.addCleanup(theme.set_theme, theme.mode)
        # Upstream's modes live in `ok_tasks/` and the fork's own in `src/en/`.
        sources = [path.read_text(encoding="utf-8") for folder in ("ok_tasks", "src/en") for path in (REPO_ROOT / folder).glob("*.py")]
        for name in task_list.ICON_FILES:
            self.assertTrue(any(f"class {name}(" in source for source in sources), name)
            task = type(name, (), {"name": name})()
            task_list.set_mode_icon(task)
            tile = self.tasks_page.TaskIconTile(task)
            for mode in (Theme.DARK, Theme.LIGHT):
                with self.subTest(name=name, mode=mode):
                    theme.set_theme(mode)
                    image = tile.pixmap().toImage()
                    pixels = [image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height())]
                    # Thin lines stay anti-aliased at this size, so the strongest pixel only comes close to the ink.
                    strongest, ink = max(pixels, key=lambda pixel: pixel.alpha()), theme.color("text")
                    self.assertGreater(strongest.alpha(), 100)
                    self.assertLess(max(abs(strongest.red() - ink.red()), abs(strongest.green() - ink.green()), abs(strongest.blue() - ink.blue())), 24)

    def test_switching_modes_keeps_each_form_current_and_opens_at_the_top(self):
        # A rebuilt form is what makes a switch lag. A kept one must still not show values from before it was hidden, or the old scroll position.
        from PySide6.QtCore import QEvent

        from ok import og

        executor = FakeExecutor()
        rows = {f"row {index}": False for index in range(40)}
        chaos, sortie = self.mode(executor, "Kept Chaos", False, rows), self.mode(executor, "Kept Sortie", False, rows)
        executor.onetime_tasks = [chaos, sortie]
        with mock.patch.object(og, "executor", executor, create=True), mock.patch.object(og, "app", EchoApp(), create=True):
            detail = self.task_detail()
            detail.resize(700, 400)
            detail.show()
            detail.show_task(chaos, False)
            self.qt_app.processEvents()
            chaos_form, scroll_bar = detail.form, detail.form_scroll.verticalScrollBar()
            scroll_bar.setValue(scroll_bar.maximum())
            self.assertGreater(scroll_bar.value(), 0)

            detail.show_task(sortie, False)
            self.qt_app.processEvents()
            # `processEvents` leaves these queued, and stock's `deleteLater` is the one that would take the kept form away.
            self.qt_app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.assertIsNot(chaos_form, detail.form)
            self.assertTrue(chaos_form.isHidden())
            self.assertEqual(0, scroll_bar.value())

            chaos.config["row 0"] = True
            detail.show_task(chaos, False)
            self.assertIs(chaos_form, detail.form)
            self.assertFalse(chaos_form.isHidden())
            self.assertTrue(next(row for row in chaos_form.config_widgets if row.key == "row 0").switch_button.isChecked())

            # A return trip, where neither form is new and nothing else moves the scroll bar.
            self.qt_app.processEvents()
            scroll_bar.setValue(scroll_bar.maximum())
            self.assertGreater(scroll_bar.value(), 0)
            detail.show_task(sortie, False)
            self.qt_app.processEvents()
            self.assertEqual(0, scroll_bar.value())
            detail.close()

    def test_the_list_is_a_narrow_column_of_names_under_modes(self):
        # Each of these is a name the page reads at build time, so a framework rename puts the stock wide list back without an error.
        from ok import og

        executor = FakeExecutor()
        task = self.mode(executor, "Chaos", False)
        task.description = "Plays whole runs."
        executor.onetime_tasks = [task]
        with mock.patch.object(og, "executor", executor, create=True), mock.patch.object(og, "app", EchoApp(), create=True), \
                mock.patch.object(Config, "config_folder", self.folder.name):
            page = self.tasks_page.TasksPage()
            row = self.task_row(task, False)
        row.resize(300, 58)
        self.assertEqual("Modes", page.onetime_section.title_label.text())
        self.assertEqual(task_list.LIST_WIDTH, page.onetime_section.parentWidget().width())
        self.assertEqual((True, ""), (row.description_label.isHidden(), row.description_label.text()))


class TestSettingsPage(unittest.TestCase):
    """Game Language sits under App Config on the real Settings page, which a rename there would silently undo."""

    def test_game_language_sits_right_under_the_app_language(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ok import og

        app = QApplication.instance() or QApplication([])
        game_language.apply()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        saved = Config(game_language.CONFIG_NAME, game_language.language_option.default_config, folder=folder.name)
        fake_global = types.SimpleNamespace(get_config=lambda option: saved)
        with mock.patch.object(og, "app", EchoApp()), mock.patch.object(og, "executor", None), mock.patch.object(og, "global_config", fake_global, create=True):
            page = import_ui("settings.settings_page", "SettingsPage")()
            rows = page.appearance_section.findChildren(import_ui("kit.cards", "SettingRow"))
            titles = [row.title_label.text() for row in rows]
        self.assertIsNotNone(app)
        self.assertEqual([game_language.APP_LABEL, game_language.LABEL], titles[-2:])
        self.assertEqual(game_language.ENGLISH, rows[-1].combo_box.currentText())


class TestUpdateNotes(unittest.TestCase):
    """The real update card on the About page, which listed the installed version's notes as part of every update."""

    def test_the_card_lists_each_note_once(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import pyappify
        from PySide6.QtWidgets import QApplication

        # Held on the class, since Qt needs the application to outlive the card.
        type(self).qt_app = QApplication.instance() or QApplication([])
        update_notes.apply()
        versions = [{"version": f"v{number}.0.0", "update_note": [f"note {number}"]} for number in (3, 2, 1)]
        # Why, the version updated from, the installed one, the picked one, what "Update success" lists, and what the card should show.
        cases = (("an update lists only what it adds", "v2.0.0", "v2.0.0", "v3.0.0", [], "\u2022 note 3"),
                 ("a downgrade lists only what it takes away", "v3.0.0", "v3.0.0", "v2.0.0", [], "\u2022 note 3"),
                 ("the page already lists the installed notes", "v2.0.0", "v3.0.0", "v3.0.0", ["note 3"], ""),
                 ("a fresh install has them nowhere else", "v3.0.0", "v3.0.0", "v3.0.0", [], "\u2022 note 3"))
        for why, started, installed, picked, listed, expected in cases:
            with self.subTest(why), mock.patch.multiple(pyappify, app_starting_version=started, app_version=installed, update_note=json.dumps(listed)):
                card = import_ui("about.UpdateCard", "UpdateCard")(installed, pyappify)
                card._apply_versions((True, versions))
                card.version_combo.setCurrentIndex([entry["version"] for entry in versions].index(picked))
                self.assertEqual(expected, card.notes_edit.toPlainText())


class TestStartupUpdateCheck(unittest.TestCase):
    """The update check the app runs at start, which pyappify answers in a git checkout by fetching from `origin` into it."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import pyappify
        from PySide6.QtWidgets import QApplication

        self.pyappify = pyappify
        # Held on the class, since Qt needs the application to outlive the card.
        type(self).qt_app = QApplication.instance() or QApplication([])
        update_check.apply()
        # The real listing, so a check that gets through goes on to pyappify's own choice of updater.
        self.listed = mock.Mock(wraps=pyappify.get_version_list)
        self.refused = []
        self.fetches = {name: mock.Mock() for name in ("fetch_tags", "fetch_default_branch", "_fetch_tags_logged", "_fetch_default_branch_logged",
                                                         "_fetch_branches_logged", "get_version_list")}
        for patcher in (mock.patch.object(pyappify, "get_version_list", self.listed),
                        mock.patch.object(pyappify.updates, "_is_python_test", return_value=False),
                        mock.patch.object(pyappify.package_update, "is_package_install", return_value=False),
                        mock.patch.object(pyappify.standalone, "is_plain_checkout", return_value=True),
                        mock.patch.multiple(pyappify.standalone, **self.fetches)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def check(self, launcher, automatic):
        """Run the card's check the way the app or a press does, with the background work done at once.

        Args:
            launcher: Whether the app was started by the PyAppify launcher.
            automatic: True for the check at start, False for a press on the About page.
        """
        with mock.patch.object(self.pyappify.updates, "uses_launcher", return_value=launcher):
            card = import_ui("about.UpdateCard", "UpdateCard")("v1.0.0", self.pyappify)
            card._run_in_background = lambda work, signal, label: self.work_now(work)
            card.check_for_updates(automatic=automatic)

    def work_now(self, work):
        """Do the card's background work at once, keeping the refusal of a launcher that is not there to ask."""
        try:
            work()
        except RuntimeError as refusal:
            self.refused.append(str(refusal))

    def test_the_check_at_start_in_a_git_checkout_lists_and_fetches_nothing(self):
        self.check(launcher=False, automatic=True)
        self.listed.assert_not_called()
        for name, fetch in self.fetches.items():
            with self.subTest(name):
                fetch.assert_not_called()

    def test_the_launcher_still_checks_at_start(self):
        self.check(launcher=True, automatic=True)
        self.listed.assert_called_once()
        self.assertIn("pyappify_version", self.refused[0])
        self.fetches["get_version_list"].assert_not_called()

    def test_a_press_in_a_git_checkout_still_checks(self):
        self.check(launcher=False, automatic=False)
        self.listed.assert_called_once()
        self.fetches["get_version_list"].assert_called_once()

    def test_a_failing_checkout_ask_does_not_break_the_check_at_start(self):
        # The check runs in the window's startup slot: an error there would skip the steps after it.
        with mock.patch.object(self.pyappify, "is_local_checkout", side_effect=OSError("no repository")):
            self.check(launcher=False, automatic=True)
        self.listed.assert_called_once()

    def test_the_app_applies_the_check_patch(self):
        source = (REPO_ROOT / "src" / "globals.py").read_text(encoding="utf-8")
        self.assertIn("update_check", re.findall(r"^\s*(\w+)\.apply\(\)", source, re.M))


class TestAndroidInput(unittest.TestCase):
    """What the modes ask of an emulator that ok-script gets wrong on its own."""

    def test_the_modes_keys_are_sent_by_name(self):
        """A digit sent raw is another Android key: 3 is Home and 4 is Back."""
        from ok.device.interaction_methods.keys import ADB_KEY_MAP

        android.apply()
        for key, code in (("3", "KEYCODE_3"), ("4", "KEYCODE_4"), ("e", "KEYCODE_E"), ("f1", "KEYCODE_F1")):
            with self.subTest(key):
                self.assertEqual(code, ADB_KEY_MAP[key])

    def test_a_scroll_drags_the_way_the_wheel_turns_and_lifts_at_the_end(self):
        sent = []
        interaction = types.SimpleNamespace(device_manager=types.SimpleNamespace(shell=sent.append))
        with mock.patch.object(android.time, "sleep"):
            android.scroll(interaction, 500, 500, -3)
        self.assertEqual("input motionevent DOWN 500 500", sent[0])
        self.assertEqual(f"input motionevent UP 500 {500 - 3 * android.NOTCH}", sent[-1])

    def test_a_drag_takes_as_long_as_asked(self):
        # The policy stamp is dropped early when the moves all arrive at once.
        clock = types.SimpleNamespace(now=0)
        interaction = types.SimpleNamespace(device_manager=types.SimpleNamespace(shell=lambda command: None), use_u2=False, capture=None)
        with (mock.patch.object(android.time, "sleep", side_effect=lambda seconds: setattr(clock, "now", clock.now + seconds)),
              mock.patch.object(android.time, "monotonic", side_effect=lambda: clock.now)):
            android.settling(None)(interaction, 100, 800, 600, 400, 1000, settle_time=0.3)
        self.assertAlmostEqual(1.3, clock.now)

    def test_only_the_measured_screen_is_accepted(self):
        cases = (
            ("the measured screen", "Physical size: 1920x1080", "Physical density: 240", True),
            ("reported in portrait", "Physical size: 1080x1920", "Physical density: 240", True),
            ("an override wins over the panel", "Physical size: 2560x1440\nOverride size: 1920x1080", "Physical density: 240", True),
            ("another size", "Physical size: 1280x720", "Physical density: 240", False),
            ("another density", "Physical size: 1920x1080", "Physical density: 280", False),
        )
        for why, sizes, densities, runs in cases:
            with self.subTest(why):
                self.assertEqual(runs, android.wrong_display(sizes, densities) is None)


class TestAboutPage(unittest.TestCase):
    """The About page links only to this project, and the installer carries no donation codes."""

    def test_the_about_page_builds_with_no_sponsor_link(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        self.qt_app = QApplication.instance() or QApplication([])
        for links in config["links"].values():
            self.assertNotIn("sponsor", links)
        about_tab = import_ui("about.AboutTab", "AboutTab")(config, pyappify_module=types.SimpleNamespace())
        self.assertEqual(["github", "faq", "share"], list(about_tab.link_buttons))

    def test_the_chaos_zero_nightmare_card_opens_this_fork(self):
        """The framework hardcodes that card with a repository that no longer exists, and every other card stays as it is."""
        built = []
        init = shell.to_the_fork(lambda card, name, url, website, parent: built.append((name, url, website)))
        with mock.patch.object(shell, "og", types.SimpleNamespace(config=config)):
            init(None, "Chaos Zero Nightmare", shell.FRAMEWORK_CARD_URL, "https://ok-script.com/ok-kes/")
            init(None, "ok-script", "https://github.com/ok-oldking/ok-script", "https://ok-script.com/")
        self.assertEqual(
            [
                ("Chaos Zero Nightmare", "https://github.com/lhceist41/czn-auto-plus", None),
                ("ok-script", "https://github.com/ok-oldking/ok-script", "https://ok-script.com/"),
            ],
            built,
        )

    def test_the_app_installs_no_sponsor_hook(self):
        source = (REPO_ROOT / "src" / "globals.py").read_text(encoding="utf-8")
        self.assertNotIn("sponsor", source.lower())

    def test_the_installer_does_not_pack_the_reward_codes(self):
        packed = (REPO_ROOT / "deploy.txt").read_text(encoding="utf-8").split()
        self.assertEqual([], [path for path in packed if "reward_code" in path])

    def test_the_pc_window_never_keeps_a_capture_it_cannot_run(self):
        """The run bar prints the saved value as it is, so an emulator's "adb" showed beside the PC window."""
        cases = (("left over from an emulator", "windows", "adb", False, "BitBlt_RenderFull"),
                 ("left over, where WGC works", "windows", "adb", True, "WGC"),
                 ("WGC on a Windows too old for it", "windows", "WGC", False, "BitBlt_RenderFull"),
                 ("a working pick is kept", "windows", "BitBlt_RenderFull", True, "BitBlt_RenderFull"),
                 ("an emulator captured by its window is left alone", "adb", "windows", False, "windows"))
        for why, kind, saved, has_wgc, expected in cases:
            with self.subTest(why), mock.patch.object(devices, "windows_graphics_available", return_value=has_wgc):
                manager = types.SimpleNamespace(config={"capture": saved}, windows_capture_config={"capture_method": ["WGC", "BitBlt_RenderFull"]},
                                          get_preferred_device=lambda: {"device": kind})
                used = []
                devices.naming_a_pc_method(lambda m: used.append(m.config["capture"]))(manager)
                self.assertEqual([expected], used)


class TestMonitorLeftOfTheMain(unittest.TestCase):
    """The framework skips geometry at a negative position unless the game is in front, taking it for a minimized window."""

    # What `get_window_bounds` returned for the game on the monitor left of the main one.
    LEFT_MONITOR = (-1938, 135, 1936, 1119, 1920, 1080, 1.0)

    def window(self, **fields):
        """Build the framework's window record as it stood after its own update.

        Args:
            fields: Fields to set over a record the framework never filled in.

        Returns:
            The record.
        """
        record = dict(x=0, y=0, window_width=0, window_height=0, client_width=0, client_height=0, width=0, height=0,
                      scaling=1.0, visible=False, frame_aspect_ratio=0)
        record.update(fields)
        return types.SimpleNamespace(**record)

    def test_a_window_left_of_the_main_monitor_gets_its_geometry(self):
        window = self.window()
        self.assertTrue(monitors.take_geometry(window, self.LEFT_MONITOR, minimized=False))
        self.assertEqual((-1938, 135, 1936, 1119, 1920, 1080),
                         (window.x, window.y, window.window_width, window.window_height, window.width, window.height))

    def test_a_minimized_window_is_still_skipped(self):
        window = self.window()
        self.assertFalse(monitors.take_geometry(window, (-32000, -32000, 160, 28, 0, 0, 1.0), minimized=True))
        self.assertEqual(0, window.window_width)

    def test_the_frame_is_cropped_to_the_game_ratio_as_the_framework_does(self):
        window = self.window(frame_aspect_ratio=16 / 9)
        monitors.take_geometry(window, (-1938, 135, 1936, 1239, 1920, 1200, 1.0), minimized=False)
        self.assertEqual((1920, 1080, 1200), (window.width, window.height, window.client_height))


class TestWindowCanBeReached(unittest.TestCase):
    """The framework keeps the main window on a screen, which is why this fork carries no patch for it."""

    @classmethod
    def setUpClass(cls):
        # Offscreen has to be chosen before `QApplication` exists.
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.qt_app = QApplication.instance() or QApplication([])

    def test_the_window_opens_on_a_screen(self):
        # A framework bump that drops this strands a window saved on an unplugged monitor, with no way to drag it back.
        from PySide6.QtWidgets import QWidget

        cases = (
            ("saved on an unplugged monitor", (3000, 300, 700, 500), (700, 500)),
            ("nothing saved and a default taller than the screen", (-1, -1, -1, -1), (1000, 1000)),
        )
        for name, saved, default in cases:
            with self.subTest(name):
                class Window(QWidget):
                    ok_config = dict(zip(("window_x", "window_y", "window_width", "window_height"), saved), window_maximized=False)
                    set_window_size = import_ui("MainWindow", "MainWindow").set_window_size

                    def apply_navigation_state(self):
                        pass

                window = Window()
                window.set_window_size(*default, 100, 100)
                self.assertTrue(window.screen().availableGeometry().contains(window.geometry()))


class TestExitStopsAdb(unittest.TestCase):
    """The adb server upstream leaves running, which made the Launcher think the app never closed."""

    class Proc:
        """A running process reduced to what the exit hook reads and kills."""

        def __init__(self, name, exe):
            self.pid = id(self)
            self.info = {"name": name, "exe": exe}
            self.killed = False

        def kill(self):
            self.killed = True

    def test_only_the_bundled_adb_is_stopped(self):
        # Real adbutils, so a rename of the bundled binary's folder helper fails here rather than silently at exit.
        from adbutils._utils import _get_bin_dir

        ours = self.Proc("adb.exe", os.path.join(_get_bin_dir(), "adb.exe"))
        theirs = self.Proc("adb.exe", r"C:\Android\platform-tools\adb.exe")
        with mock.patch("psutil.process_iter", return_value=[ours, theirs]):
            shutdown.stop_bundled_adb()
        self.assertTrue(ours.killed)
        self.assertFalse(theirs.killed)


class TestOnlyTheGameWindow(unittest.TestCase):
    """The bot drives the game's own window and never chooses, launches or contacts an Android emulator.

    Upstream's real device manager and start controller run here; adb, window lookups and the launch are fakes that record.
    """

    SHIELD = "C:/ProgramData/Smilegate/Games/ChaosZeroNightmare/bin/ssr-stove-shield.exe"
    MUMU = "C:/Program Files/Netease/MuMuPlayerGlobal-12.0/nx_main/MuMuNxMain.exe"
    # Upstream's records: two installed MuMu instances, the game's stand-in while no game window is open, and the
    # game window.
    GAME_CLOSED = {"address": "", "imei": "pc", "device": "windows", "nick": "ssr-xcent.exe", "connected": False,
                   "real_hwnd": 0, "full_path": SHIELD, "exe": list(config["windows"]["exe"])}
    GAME = {"address": "", "imei": "pc_16909694", "device": "windows", "nick": "Chaos Zero Nightmare", "connected": True,
            "real_hwnd": 16909694, "full_path": SHIELD, "exe": list(config["windows"]["exe"]), "width": 1920, "height": 1080}

    class FakeAdb:
        """The adb client, holding no device."""

        def iter_device(self):
            return iter(())

        def list(self):
            return []

    class FakeHandler:
        """The device manager's worker thread, holding what was posted instead of running it."""

        def __init__(self):
            self.posted = []

        def post(self, task, **kwargs):
            self.posted.append(task)

    class WindowsInput:
        """The window input upstream builds for a Windows device."""

        def __init__(self, capture, hwnd_window):
            self.capture = capture

    @classmethod
    def setUpClass(cls):
        devices.apply()

    def emulator(self, index, connected=False):
        from ok.alas.emulator_windows import EmulatorInstance

        name = f"MuMuPlayerGlobal-12.0-{index}"
        return {"address": f"127.0.0.1:{16384 + 32 * index}", "device": "adb", "full_path": self.MUMU,
                "connected": connected, "imei": name, "player_id": index, "nick": name,
                "emulator": EmulatorInstance(serial=f"127.0.0.1:{16384 + 32 * index}", name=name, path=self.MUMU)}

    def manager(self, preferred, *records):
        """Build upstream's device manager without its saved file, listing these records, with every contact faked."""
        from ok.device.DeviceManager import DeviceManager

        contacts = []

        class Manager(DeviceManager):
            @property
            def adb(self):
                # Recorded at the read, so any adb call upstream makes counts, whatever it asks the client.
                contacts.append(("adb", "read"))
                return TestOnlyTheGameWindow.FakeAdb()

        manager = Manager.__new__(Manager)
        manager.contacts = contacts
        manager.config = {"preferred": preferred, "pc_full_path": self.SHIELD, "capture": "windows", "selected_exe": "",
                          "selected_hwnd": 657288, "interaction": ""}
        manager.device_dict = {record["imei"]: dict(record) for record in records}
        manager.windows_capture_config = {"exe": list(config["windows"]["exe"])}
        manager.adb_capture_config = {}
        manager.browser_config = None
        manager.child_session_config = None
        manager.exit_event = mock.Mock(is_set=lambda: False)
        manager.handler = self.FakeHandler()
        manager.capture_method = None
        manager.interaction = None
        manager.hwnd_window = types.SimpleNamespace(title="")
        manager._device = None
        manager.resolution_dict = {}
        manager.win_interaction_class = self.WindowsInput
        manager.adb_connect = lambda addr, try_connect=True: contacts.append(("adb_connect", addr))
        manager.ensure_hwnd = lambda title, exe, *args, **kwargs: contacts.append(("window", exe))
        manager.use_windows_capture = lambda: setattr(manager, "capture_method", mock.Mock(connected=lambda: True))
        manager.select_hwnd = lambda exe, hwnd: contacts.append(("select", hwnd))
        # Window lookups stay off the real desktop: each case lists what is open.
        manager.update_pc_device = lambda: None
        return manager

    def controller(self):
        """Build upstream's start controller without its worker thread, waiting no time for the game."""
        from ok.core.start_controller import StartController

        controller = StartController.__new__(StartController)
        controller.config = {"windows": {}}
        controller.exit_event = mock.Mock(is_set=lambda: False)
        controller.start_timeout = 0
        controller.start_exe = True
        controller.start_method = "start"
        controller.window_stable_seconds = 0
        controller.starting = False
        controller.waited = []
        controller._wait_until_device_ready = lambda refresh_first=True: controller.waited.append(refresh_first) or False
        return controller

    def start(self, manager):
        """Run a mode start as upstream does, after its refresh: launch what it picks, or wait for it.

        Returns:
            What was launched.
        """
        from ok import og

        launched = []
        with mock.patch.object(og, "device_manager", manager), \
                mock.patch.object(og, "global_config", mock.Mock(get_config=lambda name: {})), \
                mock.patch("ok.core.start_controller.communicate"), \
                mock.patch("ok.core.start_controller.is_admin", return_value=True), \
                mock.patch("ok.core.start_controller.execute",
                           side_effect=lambda path, **kwargs: launched.append(path) or True):
            self.controller().start_device(initial_refresh_done=True)
        return launched

    def refresh(self, manager, installed=(), current=True):
        """Run upstream's refresh, the installed emulators listed by a fake.

        A mode start passes `current=True`; app start and the device list's Refresh pass False.
        """
        fake_manager = mock.Mock(all_emulator_instances=[record["emulator"] for record in installed])
        with mock.patch("ok.device.DeviceManager.communicate"), \
                mock.patch("ok.alas.emulator_windows.EmulatorManager", return_value=fake_manager), \
                mock.patch("ok.device.DeviceManager.find_hwnd", return_value=(None, 0, None, 0, 0, 0, 0, [])):
            manager.do_refresh(current)

    def test_a_saved_emulator_is_passed_over_for_the_open_game_window(self):
        manager = self.manager("MuMuPlayerGlobal-12.0-0", self.emulator(0), self.emulator(1), self.GAME)
        self.assertIsNone(manager.get_preferred_device())
        self.refresh(manager, [self.emulator(0), self.emulator(1)])
        self.assertEqual("pc_16909694", manager.config["preferred"])
        manager.do_start(notify=False)
        self.assertIsInstance(manager.interaction, self.WindowsInput)
        self.assertEqual([("select", 16909694), ("window", self.GAME["exe"])], manager.contacts)
        self.assertEqual([], self.start(manager))

    def test_a_saved_emulator_with_the_game_closed_chooses_and_launches_nothing(self):
        manager = self.manager("MuMuPlayerGlobal-12.0-0", self.emulator(0), self.emulator(1), self.GAME_CLOSED)
        self.refresh(manager, [self.emulator(0), self.emulator(1)])
        self.assertIsNone(manager.get_preferred_device())
        self.assertEqual("MuMuPlayerGlobal-12.0-0", manager.config["preferred"])
        self.assertEqual([], self.start(manager))
        self.assertEqual([], manager.contacts)
        self.assertEqual([], manager.handler.posted)

    def test_a_start_before_the_game_opens_chooses_nothing_instead_of_the_first_device(self):
        # Emulators listed first, the saved window gone and no game window yet.
        manager = self.manager("pc_657288", self.emulator(0), self.emulator(1), self.GAME_CLOSED)
        with mock.patch.object(devices.logger, "info") as info:
            self.refresh(manager, [self.emulator(0), self.emulator(1)])
            self.refresh(manager, [self.emulator(0), self.emulator(1)])
        self.assertEqual("pc_657288", manager.config["preferred"])
        self.assertIsNone(manager.get_preferred_device())
        self.assertEqual([], manager.handler.posted)
        self.assertEqual([], self.start(manager))
        self.assertEqual([], manager.contacts)
        # One plain line while it waits, not one per refresh.
        self.assertEqual(1, info.call_count)
        self.assertIn("no Chaos Zero Nightmare window is open", info.call_args.args[0])

    def test_a_start_waits_for_the_game_window_with_a_plain_reason(self):
        from ok import og

        controller = self.controller()
        manager = self.manager("MuMuPlayerGlobal-12.0-0", self.emulator(0, connected=True), self.GAME_CLOSED)
        with mock.patch.object(og, "device_manager", manager):
            self.assertEqual(devices.NO_GAME_WINDOW, controller.check_device_error())
        self.assertEqual([], manager.contacts)

    def test_an_emulator_is_never_launched_even_when_handed_to_the_start(self):
        manager = self.manager("MuMuPlayerGlobal-12.0-0", self.emulator(0), self.GAME_CLOSED)
        # Stands in for a hole in the device choice: the launch path refuses on its own.
        manager.get_preferred_device = lambda: manager.device_dict["MuMuPlayerGlobal-12.0-0"]
        with mock.patch.object(devices.logger, "warning") as warning:
            self.assertEqual([], self.start(manager))
        self.assertIn("refused to start MuMuPlayerGlobal-12.0-0", warning.call_args.args[0])
        self.assertIsNone(manager.get_exe_path(self.emulator(1)))

    def test_a_mode_start_hands_no_adb_device_to_capture_or_input(self):
        # MuMu running and listening, saved as the device, and no game window: upstream's adb branch would take it.
        running = self.emulator(0, connected=True)
        manager = self.manager("MuMuPlayerGlobal-12.0-0", running, self.GAME_CLOSED)
        self.refresh(manager, [running])
        manager.do_start(notify=False)
        self.assertIsNone(manager.interaction)
        self.assertIsNone(manager.capture_method)
        self.assertEqual([], manager.contacts)

    def test_app_start_refresh_and_mode_start_contact_no_adb_device_and_list_only_the_game_window(self):
        # MuMu installed, running and listening on its port: upstream would dial it and ask it for its id and a screenshot.
        for why, game, current in (("app start or Refresh, game open", self.GAME, False),
                                   ("app start or Refresh, game closed", self.GAME_CLOSED, False),
                                   ("mode start, game open", self.GAME, True),
                                   ("mode start, game closed", self.GAME_CLOSED, True)):
            with self.subTest(why):
                manager = self.manager(game["imei"], game)
                self.refresh(manager, [self.emulator(0, connected=True)], current=current)
                self.assertEqual([game["imei"]], list(manager.device_dict))
                self.assertEqual([], [contact for contact in manager.contacts if contact[0].startswith("adb")])

    def test_an_emulator_left_in_the_list_is_never_chosen(self):
        # Nothing lists an emulator any more; one left there by any other route still never becomes the device.
        for why, game, chosen in (("game open", self.GAME, "pc_16909694"), ("game closed", self.GAME_CLOSED, "pc_16909694")):
            with self.subTest(why):
                manager = self.manager("pc_16909694", self.emulator(0), game)
                rows = [device["imei"] for device in manager.get_devices()]
                manager.set_preferred_device(index=rows.index("MuMuPlayerGlobal-12.0-0"))
                self.assertEqual(chosen, manager.config["preferred"])
                self.assertEqual([], manager.contacts)

    def test_the_open_game_is_driven_as_before(self):
        # The order of a normal start: the saved window handle is stale, the game is already open under a new one.
        manager = self.manager("pc_657288", self.emulator(0), self.emulator(1), self.GAME)
        self.refresh(manager, [self.emulator(0), self.emulator(1)])
        self.assertEqual("pc_16909694", manager.config["preferred"])
        self.assertEqual([manager.do_start], manager.handler.posted)
        manager.do_start(notify=False)
        self.assertIs(manager.device_dict["pc_16909694"], manager.get_preferred_device())
        self.assertIsInstance(manager.interaction, self.WindowsInput)
        self.assertEqual([("select", 16909694), ("window", self.GAME["exe"])], manager.contacts)
        self.assertEqual([], self.start(manager))

    def test_the_app_applies_the_guard(self):
        # `src/globals.py` is the only place it is wired in: without the line every start lists, dials and launches emulators.
        source = (REPO_ROOT / "src" / "globals.py").read_text(encoding="utf-8")
        self.assertIn("devices", re.findall(r"^\s*(\w+)\.apply\(\)", source, re.M))

    def test_the_adb_block_stays_empty(self):
        # Any key there makes every mode start check the resolution over adb, dialling `adb_connect('')` for the window.
        self.assertFalse(config.get("adb"))


if __name__ == "__main__":
    unittest.main()
