"""Check that upstream still has every name the fork patches.

A rename in `ok_tasks/` does not fail loudly. `handlers.wrap` returns at `if current is None`, `replace` changes
nothing and logs nothing above INFO, and the patch simply stops existing. The run then behaves like stock
upstream, which on the Global client means the fork's whole reason for existing is gone.
"""

import ast
import inspect
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402
import utils_chaos  # noqa: E402
import utils_sortie  # noqa: E402
import utils_story  # noqa: E402

from src.en import shell  # noqa: E402
from src.en.battle import BATTLE_SCREENS  # noqa: E402
from src.en.framework import import_ui  # noqa: E402

# Every name the fork reaches for, and the module that has to carry it. Handlers it wraps or replaces, helpers
# it swaps with `standing_in`, and the few it calls outright.
UPSTREAM_NAMES = {
    "utils": (
        "_current_equipment_for_slot", "_equipment_info", "_equipment_priority", "_equipment_quality_at", "_equipment_state", "_rgb_is_close",
        "_find_member_level_tags", "_find_target_member_index",
        "_get_card_list", "_get_config_value", "_get_current_credit", "_get_current_hp_percent", "_get_game_language", "_get_game_text", "_get_region_text", "_member_deck_state",
        "_member_equipment_qualities", "_move_and_click", "_scroll_card_page", "_should_install_equipment", "_simplify_texts", "find_box_at_point",
        "handle_auto_stop", "handle_card_assign", "handle_card_reward", "handle_center_confirm", "handle_close_page", "handle_confirm", "handle_continue",
        "handle_destiny_choice", "handle_enter", "handle_equipment", "handle_escape", "handle_event_task", "handle_expedition_result", "handle_flash", "handle_leave",
        "handle_negotiation", "handle_next_step", "handle_non_battle_page", "handle_remove", "handle_rest", "handle_route_selection", "handle_select", "handle_shop",
        "handle_skip", "handle_stuck_log", "handle_unknown_page",
        "handle_view_original", "is_button_active", "is_frame_stuck", "is_subsequence", "log_node_status", "random",
        "recognize_cards", "recognize_cards_in_deck", "recognize_event_options", "reset_mission_status", "select_card",
    ),
    "utils_chaos": (
        "_get_config_value", "_get_game_text", "_move_and_click", "find_box_at_point", "handle_archive_target_member", "handle_battle_auto_check",
        "find_text", "handle_data_collected", "handle_mask_card", "handle_save_target_member", "handle_season_chaos_initial_page", "handle_trauma_center",
        "handle_memory_elimination", "handle_treat_approve",
    ),
    "utils_sortie": (
        "_battle_member_boxes", "_confirm_battle_member_selection", "_get_config_value", "_hand_card_names", "_hand_cards", "_is_card_name", "_move_and_click",
        "_read_hand_count", "_read_member_slots", "_select_battle_member", "_try_all_card_keys", "handle_battle_hand_select", "handle_battle_page", "handle_get_card", "handle_rest_sortie", "handle_return_to_draw_pile",
        "handle_sortie_reward_claim", "handle_sortie_reward_settlement", "random",
    ),
}

# Handlers the fork positions itself against by name, and the modes whose lists have to hold them. Being
# defined is not enough - `insert_before` and `append` find their place by walking `PAGE_HANDLERS`, so an
# anchor upstream stops registering leaves the fork's own handler installed nowhere.
ANCHORS_IN_LISTS = {
    "handle_archive_target_member": ("utils_chaos", "utils_sortie"),
    "handle_auto_chat": ("utils_story",),
    "handle_auto_stop": ("utils_chaos", "utils_sortie"),
    "handle_battle_auto_check": ("utils_chaos", "utils_story"),
    "handle_battle_hand_select": ("utils_sortie",),
    "handle_battle_page": ("utils_sortie",),
    "handle_card_assign": ("utils_chaos", "utils_sortie"),
    "handle_card_reward": ("utils_chaos", "utils_sortie"),
    "handle_center_confirm": ("utils_chaos", "utils_sortie", "utils_story"),
    "handle_chaos_craft": ("utils_chaos",),
    "handle_confirm": ("utils_chaos", "utils_sortie", "utils_story"),
    "handle_destiny_choice": ("utils_chaos", "utils_sortie"),
    "handle_discovery_select": ("utils_chaos",),
    "handle_battle_member_config": ("utils_sortie",),
    "handle_enter": ("utils_sortie", "utils_story"),
    "handle_equipment": ("utils_chaos", "utils_sortie"),
    "handle_event_task": ("utils_chaos", "utils_sortie"),
    "handle_expedition_result": ("utils_chaos", "utils_sortie"),
    "handle_get_card": ("utils_sortie",),
    "handle_mask_card": ("utils_chaos",),
    "handle_member_selection": ("utils_sortie",),
    "handle_negotiation": ("utils_chaos", "utils_sortie"),
    "handle_rest_sortie": ("utils_sortie",),
    "handle_return_to_draw_pile": ("utils_sortie",),
    "handle_route_selection": ("utils_chaos", "utils_sortie"),
    "handle_save_target_member": ("utils_chaos",),
    "handle_season_chaos_initial_page": ("utils_chaos",),
    "handle_shop": ("utils_chaos", "utils_sortie"),
    "handle_skip_story": ("utils_story",),
    "handle_story_complete": ("utils_story",),
    "handle_stuck_log": ("utils_chaos", "utils_sortie"),
    "handle_view_original": ("utils_chaos", "utils_sortie"),
    "handle_zero_system_initial_page": ("utils_chaos",),
    "log_node_status": ("utils_chaos", "utils_sortie"),
    # Story mode borrows Sortie's battle screens by name from Sortie's list.
    **{screen: ("utils_sortie",) for screen in BATTLE_SCREENS},
}

MODULES = {"utils": utils, "utils_chaos": utils_chaos, "utils_sortie": utils_sortie, "utils_story": utils_story}

# Each mode class the start check in `guard_health` finds by name, the file defining it, and the list module its run
# loop walks. Any other class name starts unchecked, so a renamed or added mode has to fail here.
MODE_CLASSES = {
    "ChaosMode": ("ok_tasks/ChaosMode.py", "utils_chaos"),
    "SortieMode": ("ok_tasks/SortieMode.py", "utils_sortie"),
    "StoryMode": ("ok_tasks/StoryMode.py", "utils_story"),
    "DailyMode": ("src/en/daily.py", "src.en.daily"),
}


def walked_lists(path):
    """Map each class a file defines to the modules whose `PAGE_HANDLERS` its body reads.

    Args:
        path: The Python file.

    Returns:
        A dict of class name to a set of module names, a bare `PAGE_HANDLERS` naming the file's own module.
    """
    parts = path.relative_to(REPO_ROOT).with_suffix("").parts
    own = ".".join(parts[1:] if parts[0] == "ok_tasks" else parts)
    walked = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.ClassDef):
            continue
        for inner in ast.walk(node):
            if isinstance(inner, ast.Attribute) and inner.attr == "PAGE_HANDLERS" and isinstance(inner.value, ast.Name):
                walked.setdefault(node.name, set()).add(inner.value.id)
            elif isinstance(inner, ast.Name) and inner.id == "PAGE_HANDLERS":
                walked.setdefault(node.name, set()).add(own)
    return walked


class TestUpstreamManifest(unittest.TestCase):
    """Check the fork's anchors against the real `ok_tasks/` modules rather than a stand-in.

    Its own file rather than part of `TestPatchComposition` because `handlers.each_list` finds handler lists by
    scanning `sys.modules`. Importing the real modes here would put them in front of that file's seam tests,
    which count the lists they change. Every other test builds a `types.SimpleNamespace` stand-in carrying
    whatever name the fork asked for, so it can never catch a rename.
    """


    def test_every_patched_name_is_still_there(self):
        for module_name, names in UPSTREAM_NAMES.items():
            for name in names:
                with self.subTest(module=module_name, name=name):
                    self.assertTrue(hasattr(MODULES[module_name], name), f"{module_name}.{name} is gone")

    def test_every_anchor_is_still_registered(self):
        for anchor, module_names in ANCHORS_IN_LISTS.items():
            for module_name in module_names:
                with self.subTest(anchor=anchor, mode=module_name):
                    registered = [handler.__name__ for handler in MODULES[module_name].PAGE_HANDLERS]
                    self.assertIn(anchor, registered, f"{module_name} no longer registers {anchor}")

    def test_the_start_check_knows_each_mode_class_and_the_list_its_run_loop_walks(self):
        from src.en import guard_health

        self.assertEqual({name: module for name, (_, module) in MODE_CLASSES.items()}, guard_health.MODES)
        found = {}
        for path in sorted([*(REPO_ROOT / "ok_tasks").glob("*.py"), *(REPO_ROOT / "src" / "en").glob("*.py")]):
            for name, modules in walked_lists(path).items():
                found[name] = (path.relative_to(REPO_ROOT).as_posix(), modules)
        self.assertEqual({name: (path, {module}) for name, (path, module) in MODE_CLASSES.items()}, found)

    def test_confirm_still_runs_ahead_of_the_event_handler(self):
        # summary.py holds the run summary ahead of `handle_event_task` until Confirm draws, and leaves the press to `handle_confirm`.
        for module_name in ANCHORS_IN_LISTS["handle_event_task"]:
            with self.subTest(mode=module_name):
                registered = [handler.__name__ for handler in MODULES[module_name].PAGE_HANDLERS]
                self.assertLess(registered.index("handle_confirm"), registered.index("handle_event_task"))

    def test_chaos_still_takes_its_own_team_trip_ahead_of_the_forks(self):
        # navigation.py puts the per-layer trip just ahead of `handle_route_selection`, so upstream's first trip of a task comes first.
        registered = [handler.__name__ for handler in MODULES["utils_chaos"].PAGE_HANDLERS]
        self.assertLess(registered.index("handle_save_target_member"), registered.index("handle_route_selection"))

    def test_the_framework_still_offers_the_hooks_every_install_rides(self):
        # `handlers.register` applies every list edit from `after_init`, and `load_config` carries the run-start
        # resets in stuck.py and notify.py. Lose either and the fork degrades to stock upstream in silence.
        from ok.task.task import BaseTask

        self.assertTrue(hasattr(BaseTask, "after_init"))
        self.assertTrue(hasattr(BaseTask, "load_config"))
        # dashboard.py stamps the Time Elapsed row on `disable`, the one call every way a run ends goes through.
        self.assertTrue(hasattr(BaseTask, "disable"))

    def test_every_ui_class_the_patches_look_up_still_exists(self):
        # `import_ui` skips a patch when a class is gone and only logs it, so the feature vanishes with no error to see.
        lookups = set()
        for path in (REPO_ROOT / "src" / "en").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "import_ui":
                    lookups.add(tuple(argument.value for argument in node.args))
        self.assertTrue(lookups)
        for module, name in sorted(lookups):
            with self.subTest(module=module, name=name):
                self.assertIsNotNone(import_ui(module, name))

    def test_the_framework_still_offers_the_ui_seams(self):
        # The patches replace these by name. A rename puts back the stock dialogs, flat settings and unlocked Starts in silence.
        seams = (
            ("tasks.tasks_page", "TaskRow", "refresh"),
            ("tasks.tasks_page", "TaskDetail", "refresh"),
            ("tasks.tasks_page", "TaskDetail", "show_task"),
            ("tasks.tasks_page", "TasksPage", "_on_task_event"),
            ("tasks.config_form", "ConfigForm", "add_buttons"),
            ("tasks.config_form", "ConfigForm", "_adjust_config_content_size"),
            ("tasks.config_form", "ConfigContentMixin", "_ConfigContentMixin__apply_sub_config_visibility"),
            ("tasks.config_editors", "ListEditor", "open_dialog"),
            ("tasks.config_editors", "ListEditor", "update_value"),
            ("kit.window", "TitleBar", "set_title"),
            ("tasks.ModifyListDialog", "ModifyListDialog", "_create_available_options_widget"),
            ("tasks.ModifyListDialog", "ModifyListDialog", "update_option_buttons"),
            ("tasks.ModifyListDialog", "ModifyListDialog", "filter_available_options"),
            ("about.AboutTab", "AboutTab", "open_link"),
            ("MainWindow", "MainWindow", "set_window_size"),
            ("MainWindow", "MainWindow", "show_notification"),
        )
        for module, owner, name in seams:
            with self.subTest(owner=owner, name=name):
                self.assertTrue(hasattr(import_ui(module, owner), name), f"{owner}.{name} is gone")

    def test_the_about_tab_still_lists_upstream_by_its_url(self):
        # shell.py swaps the Chaos Zero Nightmare card by this exact URL. A changed URL puts the dead link back in silence.
        self.assertIn(f'"url": "{shell.FRAMEWORK_CARD_URL}"', inspect.getsource(import_ui("about.AboutTab", "AboutTab")))
