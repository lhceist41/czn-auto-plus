"""Steve's farm reroll, Deep Trauma visit and shop switch, run against every patch in the order `src/globals.py` applies them.

Each piece is safe only through a guard another module installs: the farm reroll's Escape sits inside the spend guard, the
Delete Memories tap inside the stop in `heal.py`, the shop's card list inside the shop switch. A module tested alone cannot
show which wrapper ends up outside, so these replay the app's own order in a fresh interpreter.
"""

import inspect
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

from src.en import heal  # noqa: E402
from src.en.delegate import DELEGATE_REGION  # noqa: E402
from src.en.farm_start import ESCAPE_POINT, GAP_KEY, INITIAL_CARD_KEY  # noqa: E402
from src.en.overrides import SETTINGS_VERSION, VERSION_KEY  # noqa: E402
from src.en.shop import BUY_CARDS, OLD_BUY_CARDS  # noqa: E402
from tests import TestEventRanking  # noqa: E402
from tests.TestChaosEntry import FORMATION  # noqa: E402
from tests.TestChaosScreens import ENTRY_GUIDE  # noqa: E402
from tests.TestDialogTicks import LOOT, RESCUE  # noqa: E402
from tests.TestShopRefresh import CREDIT_X, CREDIT_Y, SHELF_ICON_XS, SHELF_ICON_Y, BADGE_Y, SOLD_OUT_X, SOLD_OUT_Y, CardAndGearShelfTask  # noqa: E402
from src.en.spend_guard import LEAVE_SETTINGS  # noqa: E402
from tests.TestSpendGuard import MENU_BUTTON_COLOUR, MENU_ESCAPE, MENUS, RUN_MENU_BUTTON  # noqa: E402
from tests.TestStoryRelay import BUTTON_BAND_CORNER, EXPLORATION_POPUP, EXPLORATION_POPUP_DIMMED  # noqa: E402

# The run menu button upstream's farm reroll taps "to restart".
RESTART_TAP = (0.959, 0.053)
# Steve's capture of the Delete Memories confirm on the Global client: the two-line label, its price and Cancel.
DELETE_CONFIRM = [["Delete", 0.579, 0.682, 110, 36], ["Memories", 0.593, 0.723, 150, 36], ["24,000", 0.764, 0.702], ["取消", 0.347, 0.700]]
# The same confirm as upstream reads it: one label at the point `handle_memory_elimination` checks.
UPSTREAM_CONFIRM = [[heal.MEMORY_ELIMINATION, *heal.MEMORY_ELIMINATION_POINT, 220, 40], ["取消", 0.347, 0.700]]
# Steve's capture of the Nightmare Mode screen while a combatant is in Deep Trauma.
DEEP_TRAUMA = [["Nightmare Mode", 0.123, 0.059],
               ["Nightmare Mode has been activated as there is a Combatant who is in 'Deep Trauma'", 0.648, 0.061, 1000, 30],
               [heal.CENTER, 0.112, 0.916, 200, 30], ["确认", 0.922, 0.918]]
# The same confirm with the Trauma Center's title still read under it, where `handle_trauma_center` looks for it.
CONFIRM_OVER_CENTER = DELETE_CONFIRM + [[heal.TITLE, *heal.TITLE_POINT]]
# First Floor Only and Farm a Specific Epiphany on Floor 1, the settings that ask a run to leave through the menu's Escape.
FIRST_FLOOR, FLOOR_1_EPIPHANY = LEAVE_SETTINGS
# A box at upstream's Escape point read the English way, and the way upstream itself reads it.
ENGLISH_ESCAPE, UPSTREAM_ESCAPE = ["Escape", *ESCAPE_POINT, 125, 49], ["逃脱", *ESCAPE_POINT, 125, 49]
# The shop's card removal, where `handle_shop` reads it and its price.
REMOVAL, REMOVAL_COST = ["移除卡牌", 0.729, 0.261], ["50", 0.724, 0.319]
CARD, GEAR = CardAndGearShelfTask.CARD, CardAndGearShelfTask.GEAR
# The Purchase Card and equipment purchase pages where upstream reads them, their Cancel and Buy, and the run's Credits.
PURCHASE_PAGES = {"card": [["请选择要接受卡牌的主战员", 0.863, 0.133, 500], ["购买卡牌", 0.500, 0.130, 250]],
                  "equipment": [["装备", 0.499, 0.126, 80], ["请选择主战员", 0.921, 0.135, 250]]}
PURCHASE_CANCEL = ["取消", 0.374, 0.931, 200]
PURCHASE_TEXTS = [PURCHASE_CANCEL, ["购买", 0.550, 0.930, 200], ["239", 0.734, 0.053]]
# Seconds between frames on a purchase page, so the fifth frame is the first past the wait for an unread price.
PURCHASE_FRAME_SECONDS = 0.5
# The shop's Leave, where `handle_leave` reads it.
SHOP_LEAVE = ["离开", 0.945, 0.918]
# Chapter 2's map with every node in view cleared and the next one off to the right, as Story idles on it.
STORY_MAP = [["故事", 0.106, 0.047], ["Chapter 2", 0.453, 0.04], ["Never to be Forgotten", 0.076, 0.436], ["#06", 0.123, 0.505],
             ["Wolf Platoon", 0.669, 0.492], ["#07", 0.776, 0.493], ["Twin Star's Shadow D", 0.541, 0.631],
             ["Exploration Archive Lv.01", 0.503, 0.683], ["Medium", 0.453, 0.729]]
# Every saved key a renamed switch's migration must leave as it found it.
SAVED = {VERSION_KEY: SETTINGS_VERSION, OLD_BUY_CARDS: False, "卡牌奖励优先级": [CARD], heal.TREAT: True, "几轮后停止(0为不停止)": 5}


def replay(spec):
    """Apply every patch as `src/globals.py` does, then run each case against the handler lists that leaves.

    Runs in a fresh interpreter: the installs patch the real handler lists for good, which the shared test process cannot take.

    Args:
        spec: The cases, as `whole_app` builds them.

    Returns:
        Per case, who took each frame, every input, notification and log line, and whether the task was disabled.
    """
    import importlib
    import json
    import logging
    import re
    import sys
    import tempfile
    from pathlib import Path

    import cv2
    import numpy as np

    root = Path(spec["root"])
    sys.path[:0] = [str(root), str(root / "ok_tasks")]
    logging.disable(logging.CRITICAL)
    from src.en import handlers

    needs_app = {"frame_log", "remote", "sections", "forms", "task_list", "kept_forms", "picker", "shell", "game_language"}
    failed = []
    source = (root / "src" / "globals.py").read_text(encoding="utf-8")
    for name, function in re.findall(r"^\s*(\w+)\.(apply\w*)\(\)", source, re.M):
        if name in needs_app:
            continue
        try:
            getattr(importlib.import_module(f"src.en.{name}"), function)()
        except Exception as error:
            failed.append(f"{name}.{function}: {error!r}")
    import utils
    import utils_chaos
    import utils_sortie
    import utils_story
    from src.en import farm_start, overrides
    importlib.import_module("src.en.daily")
    # Upstream reads event options off templates the fake frame cannot hold. Put in before the installs, so every wrapper is still over it.
    utils.recognize_event_options = lambda task, *args, **kwargs: [dict(option) for option in getattr(task, "event_options", [])]
    for _ in range(3):
        for install in handlers._pending:
            try:
                install()
            except Exception as error:
                failed.append(f"install: {error!r}")
    farming = []
    real_farming_start = farm_start.farming_start

    def recording_farming_start(task, utils_):
        answer = real_farming_start(task, utils_)
        farming.append(answer)
        return answer

    farm_start.farming_start = recording_farming_start
    # The purchase pages' wait for a price and the chapter map's settle read this clock, which each frame of a case moves on by
    # its `frame_seconds`.
    from src.en import shop_price, story_chapters
    clock = {"now": 1000.0}
    shop_price.time = story_chapters.time = type("Clock", (), {"monotonic": staticmethod(lambda: clock["now"])})

    width, height = 1920, 1080

    class Box:
        def __init__(self, name, cx, cy, box_width=None, box_height=30):
            self.name = name
            self.width = int(round(box_width if box_width is not None else max(40, 17 * len(name))))
            self.height = int(round(box_height))
            self.x = int(round(cx * width - self.width / 2))
            self.y = int(round(cy * height - self.height / 2))
            self.confidence = 0.99

        def area(self):
            return self.width * self.height

    class Task:
        def __init__(self, case):
            self.name = "自动卡厄思模式"
            self.width, self.height = width, height
            self.all_texts = [Box(*text) for text in case.get("texts", [])]
            self.frame = np.zeros((height, width, 3), np.uint8)
            if case.get("zone"):
                x1, y1, x2, y2 = case["zone"]
                self.frame[int(y1 * height):int(y2 * height), int(x1 * width):int(x2 * width)] = case["colour"]
            if case.get("band"):
                band, left, top = case["band"]
                patch = cv2.imread(str(root / "tests" / "images" / f"{band}.png"))
                self.frame[top:top + patch.shape[0], left:left + patch.shape[1]] = patch
            self.config = {"游戏语言": "English", **case.get("config", {})}
            self.default_config = {}
            self.node_status = {**utils._initial_node_status(), **case.get("status", {})}
            self.member_status = utils._initial_member_status()
            self.features = {name: [Box("", *place) for place in places] for name, places in case.get("features", {}).items()}
            self.event_options = case.get("options", [])
            self.inputs, self.notifications, self.logged = [], [], []
            self.disabled = False
            self.info = {}
            self.executor = None
            if case.get("post_message"):
                from types import SimpleNamespace
                from unittest import mock

                from ok.device.interaction_methods.post_message import PostMessageInteraction
                self.executor = SimpleNamespace(interaction=mock.Mock(spec=PostMessageInteraction))
            self.trigger_interval = 0.1

        def click_box(self, box, *args, **kwargs):
            box = box[0] if isinstance(box, list) else box
            self.inputs.append([round((box.x + box.width / 2) / width, 3), round((box.y + box.height / 2) / height, 3), box.name])

        def click(self, x=-1, y=-1, *args, **kwargs):
            if hasattr(x, "width"):
                return self.click_box(x)
            self.inputs.append([round(x, 3), round(y, 3), "tap"])

        def click_relative(self, x, y, *args, **kwargs):
            self.inputs.append([round(x, 3), round(y, 3), "tap"])

        def send_key(self, key, *args, **kwargs):
            self.inputs.append([None, None, f"key {key}"])

        def swipe_relative(self, *args, **kwargs):
            self.inputs.append([None, None, "swipe"])

        def scroll_relative(self, x, y, amount, *args, **kwargs):
            self.inputs.append([round(x, 3), round(y, 3), f"scroll {amount}"])

        def is_adb(self):
            return False

        def move_relative(self, *args, **kwargs):
            pass

        def ocr(self, *args, **kwargs):
            return [] if args or kwargs else list(self.all_texts)

        def wait_ocr(self, *args, **kwargs):
            return []

        def find_one(self, *args, **kwargs):
            return None

        def find_feature(self, feature_name=None, *args, **kwargs):
            names = feature_name if isinstance(feature_name, list) else [feature_name]
            return [box for name in names for box in self.features.get(name, [])]

        def get_feature_by_name(self, *args, **kwargs):
            return None

        def box_of_screen(self, x1, y1, x2, y2, *args, **kwargs):
            return Box("", (x1 + x2) / 2, (y1 + y2) / 2, box_width=(x2 - x1) * width, box_height=(y2 - y1) * height)

        def next_frame(self):
            return self.frame

        def sleep(self, *args, **kwargs):
            pass

        def log_info(self, message, *args, **kwargs):
            self.logged.append(str(message))

        log_debug = log_warning = log_error = log_info

        def info_set(self, key, value):
            self.info[key] = value

        def info_get(self, key, default=None):
            return self.info.get(key, default)

        def notification(self, message, *args, **kwargs):
            self.notifications.append(message)

        def disable(self):
            self.disabled = True

        def enable(self):
            self.disabled = False

    modes = {"ChaosMode": utils_chaos, "SortieMode": utils_sortie, "StoryMode": utils_story}
    errors = []

    from src.en import guard_health

    def entry(mode, name):
        # Through every wrapper, as the start check finds it: `rewards` renames the shop's entry.
        entries = modes[mode].PAGE_HANDLERS
        return entries[guard_health.find(entries, guard_health.Need(name, name))]

    def outcome(task, **extra):
        return {"inputs": task.inputs, "notifications": task.notifications, "disabled": task.disabled, "logged": task.logged, **extra}

    results = {}
    for name, case in spec["cases"].items():
        task = type(case.get("mode", "ChaosMode"), (Task,), {})(case)
        farming.clear()
        if case["kind"] == "list":
            claims, raised = [], []
            expect_raise = case.get("expect_raise")
            # A case moving through several screens lists each screen's texts and its number of frames.
            screens = case.get("screens") or [[None, case.get("frames", 1)]]
            for texts in (texts for texts, count in screens for _ in range(count)):
                if texts is not None:
                    task.all_texts = [Box(*text) for text in texts]
                claimed, error_name = None, None
                for handler in modes[case["mode"]].PAGE_HANDLERS:
                    try:
                        if handler(task):
                            claimed = handler.__name__
                            break
                    except Exception as error:
                        if expect_raise and type(error).__name__ == expect_raise:
                            claimed = handler.__name__
                            error_name = type(error).__name__
                            break
                        errors.append(f"{name} {handler.__name__}: {error!r}"[:200])
                claims.append(claimed)
                raised.append(error_name)
                clock["now"] += case.get("frame_seconds", 0)
            results[name] = outcome(task, claims=claims, raised=raised, config=dict(task.config))
        elif case["kind"] == "entry":
            # Recorded rather than raised: ok-script owns stderr here, so an uncaught error would leave nothing to read.
            try:
                handler = entry(case["mode"], case["handler"]) if case.get("mode") else getattr(utils, case["handler"])
                returned = bool(handler(task))
            except Exception as error:
                errors.append(f"{name}: {error!r}"[:200])
                returned = None
            results[name] = outcome(task, returned=returned, farming=list(farming), escaped=bool(task.node_status.get("is_escaped", False)))
        elif case["kind"] == "migrate":
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "ChaosMode.json"
                path.write_text(json.dumps(case["saved"]), encoding="utf-8")
                overrides.get_relative_path = lambda *args: str(path)
                overrides.migrate_saved_config(task)
                results[name] = {"saved": json.loads(path.read_text(encoding="utf-8"))}
    stop = utils_chaos.handle_memory_elimination
    from src.en import pauses
    capped = [f"{module.__name__}.{name}" for module in (utils, *modes.values()) for name, value in vars(module).items()
              if pauses.TAG in getattr(value, handlers.WRAPS, ())]
    return {"failed": failed, "errors": errors, "results": results, "pause_capped": capped,
            "delete_wraps": list(getattr(stop, handlers.WRAPS, ())),
            "names": {mode: [handler.__name__ for handler in module.PAGE_HANDLERS] for mode, module in modes.items()}}


def frame_of_chaos_info(menu="Chaos Info"):
    """Build a run menu as the captures read it, its Escape where upstream's farm reroll looks for it, and its lit button.

    Args:
        menu: Chaos Info, or Sortie's Stage Info.

    Returns:
        The case fields for that frame.
    """
    x, y, box_width, box_height = MENU_ESCAPE[menu]
    texts = [[*text] for text in MENUS[menu] if text[0] != "Escape"] + [["Escape", x, y, box_width, box_height]]
    return {"texts": texts, "zone": list(RUN_MENU_BUTTON), "colour": list(MENU_BUTTON_COLOUR[menu])}


def event_options(descriptions):
    """Lay out starting-event options as `TestEventRanking.TestFarmStart` does, scored as upstream's template match scores them.

    Args:
        descriptions: Each option's text, left to right.

    Returns:
        The options.
    """
    return [{"description": text, "x": 0.25 * slot + 0.25, "y": 0.95, "description_region": [0.25 * slot + 0.13, 0.66, 0.25 * slot + 0.37, 0.82],
             "feature_name": "event1", "confidence": 0.99} for slot, text in enumerate(descriptions)]


def starting_event():
    """Build the starting event `TestEventRanking.TestFarmStart` captured, without Remove 2 Cards and with the Legendary option last.

    Returns:
        The options.
    """
    farm = TestEventRanking.TestFarmStart
    return event_options([*farm.OTHERS, farm.LEGENDARY])

def shelf(buys_cards):
    """Build the shop shelf with the removal sold out, a listed card in the first slot and listed equipment in the second.

    Args:
        buys_cards: The Buy Shop Cards switch.

    Returns:
        The case fields for that frame.
    """
    texts = [["售罄", SOLD_OUT_X, SOLD_OUT_Y], ["500", CREDIT_X, CREDIT_Y]]
    for x, name in zip(SHELF_ICON_XS, (CARD, GEAR)):
        texts += [[name, x + 0.050, 0.650, 170, 30], ["50", x + 0.099, SHELF_ICON_Y - 0.001]]
    return {"texts": texts, "status": {"shop": False},
            "features": {"credit_icon": [[x, SHELF_ICON_Y, 30, 30] for x in SHELF_ICON_XS], "attack_in_shop": [[SHELF_ICON_XS[0], BADGE_Y, 30, 30]]},
            "config": {"卡牌奖励优先级": [CARD], "装备1号位优先级": [GEAR], BUY_CARDS: buys_cards}}


def unread_purchase_loop():
    """Build a shop visit whose listed card never shows a readable price: shelf, purchase page, shelf, and so on.

    Returns:
        The case fields: the shelf holds the listed card in its first slot and Leave, and opens as a new visit.
    """
    visit = shelf(True)
    shelf_texts = [*visit["texts"], SHOP_LEAVE]
    page = [*PURCHASE_PAGES["card"], *PURCHASE_TEXTS]
    return {**visit, "frame_seconds": PURCHASE_FRAME_SECONDS,
            "screens": [[shelf_texts, 1], [page, 5], [shelf_texts, 1], [page, 5], [shelf_texts, 2]]}


def upstream_cancel_loop():
    """Build a shop visit whose listed card upstream itself cancels on a page that reads: shelf, purchase page, shelf, and so on.

    Returns:
        The case fields, as `unread_purchase_loop` gives them, with the price 71 on the page.
    """
    visit = shelf(True)
    shelf_texts = [*visit["texts"], SHOP_LEAVE]
    page = [*PURCHASE_PAGES["card"], *PURCHASE_TEXTS, ["71", 0.719, 0.931]]
    return {**visit, "frame_seconds": PURCHASE_FRAME_SECONDS,
            "screens": [[shelf_texts, 1], [page, 1], [shelf_texts, 1], [page, 1], [shelf_texts, 2]]}


def whole_app(*cases_only):
    """Run `replay` on every case in a fresh interpreter.

    Args:
        cases_only: Case names to run, or none for all.

    Returns:
        What `replay` returns.
    """
    starting = starting_event()
    cases = {
        "chaos info, farming the start card": {"kind": "list", "mode": "ChaosMode", "frames": 3, "config": {INITIAL_CARD_KEY: "Gear Bag"},
                                                **frame_of_chaos_info()},
        "escape, farming gaps": {"kind": "entry", "handler": "handle_escape", "config": {GAP_KEY: True},
                                 "texts": [["Escape", *ESCAPE_POINT, 125, 49]]},
        "chaos list escape, farming gaps": {"kind": "entry", "mode": "ChaosMode", "handler": "handle_escape", "config": {GAP_KEY: True},
                                            "texts": [["Escape", *ESCAPE_POINT, 125, 49]]},
        "farm escape, farming gaps": {"kind": "entry", "mode": "ChaosMode", "handler": "handle_farm_escape", "config": {GAP_KEY: True},
                                      "texts": [["Escape", *ESCAPE_POINT, 125, 49]]},
        "starting event, farming gaps without its option": {"kind": "entry", "mode": "ChaosMode", "handler": "handle_event_task",
                                                            "config": {GAP_KEY: True}, "options": starting},
        "starting event, farming the start card": {"kind": "entry", "mode": "ChaosMode", "handler": "handle_event_task",
                                                   "config": {INITIAL_CARD_KEY: "Gear Bag"}, "options": starting},
        **{f"delete memories, treat breakdown {'on' if treat else 'off'}{', upstream read' if upstream else ''}": {
            "kind": "list", "mode": "ChaosMode", "config": {heal.TREAT: treat}, "texts": UPSTREAM_CONFIRM if upstream else DELETE_CONFIRM}
           for treat in (True, False) for upstream in (False, True)},
        **{f"delete memories in {mode}": {"kind": "list", "mode": mode, "frames": 2, "config": {heal.TREAT: True}, "texts": DELETE_CONFIRM}
           for mode in ("SortieMode", "StoryMode")},
        **{f"deep trauma, treat breakdown {'on' if treat else 'off'}": {"kind": "entry", "mode": "ChaosMode", "handler": "handle_deep_trauma",
                                                                        "config": {heal.TREAT: treat}, "texts": DEEP_TRAUMA}
           for treat in (True, False)},
        "deep trauma list, treat breakdown off": {"kind": "list", "mode": "ChaosMode", "config": {heal.TREAT: False}, "texts": DEEP_TRAUMA},
        **{f"shop removal, buy shop cards {'on' if buys else 'off'}": {
            "kind": "entry", "mode": "ChaosMode", "handler": "handle_shop", "config": {BUY_CARDS: buys}, "status": {"shop": True},
            "texts": [REMOVAL, REMOVAL_COST, ["500", CREDIT_X, CREDIT_Y]]} for buys in (True, False)},
        **{f"shop shelf, buy shop cards {'on' if buys else 'off'}": {"kind": "entry", "mode": "ChaosMode", "handler": "handle_shop", **shelf(buys)}
           for buys in (True, False)},
        "migrated settings": {"kind": "migrate", "saved": SAVED},
        **{f"chaos info, {label}": {"kind": "list", "mode": "ChaosMode", "frames": 3, "config": {key: True}, **frame_of_chaos_info()}
           for label, key in (("first floor only", FIRST_FLOOR), ("floor 1 epiphany", FLOOR_1_EPIPHANY))},
        "stage info, first floor only": {"kind": "list", "mode": "SortieMode", "frames": 3, "config": {FIRST_FLOOR: True},
                                         **frame_of_chaos_info("Stage Info")},
        "bare escape list, first floor only": {"kind": "list", "mode": "ChaosMode", "frames": 3, "config": {FIRST_FLOOR: True},
                                               "texts": [ENGLISH_ESCAPE]},
        "escape, first floor only": {"kind": "entry", "handler": "handle_escape", "config": {FIRST_FLOOR: True}, "texts": [ENGLISH_ESCAPE]},
        "upstream escape, first floor only": {"kind": "entry", "handler": "handle_escape", "config": {FIRST_FLOOR: True}, "texts": [UPSTREAM_ESCAPE]},
        "farm escape, farming gaps and first floor only": {"kind": "entry", "mode": "ChaosMode", "handler": "handle_farm_escape",
                                                           "config": {GAP_KEY: True, FIRST_FLOOR: True}, "texts": [ENGLISH_ESCAPE]},
        "escape list, farming gaps and first floor only": {"kind": "list", "mode": "ChaosMode", "frames": 3,
                                                           "config": {GAP_KEY: True, FIRST_FLOOR: True}, "texts": [ENGLISH_ESCAPE]},
        "confirm over the trauma center": {"kind": "list", "mode": "ChaosMode", "config": {heal.TREAT: True}, "texts": CONFIRM_OVER_CENTER},
        **{f"trauma center, treat breakdown {'on' if treat else 'off'}": {"kind": "list", "mode": "ChaosMode", "config": {heal.TREAT: treat},
                                                                          "texts": [[heal.TITLE, *heal.TITLE_POINT]]}
           for treat in (True, False)},
        **{f"{page} purchase in {mode}, price {price or 'unread'}": {
            "kind": "list", "mode": mode, "frames": 5 if price is None else 1, "frame_seconds": PURCHASE_FRAME_SECONDS,
            "texts": [*texts, *PURCHASE_TEXTS, *([[price, 0.719, 0.931]] if price else [])]}
           for page, texts in PURCHASE_PAGES.items() for mode in ("ChaosMode", "SortieMode") for price in (None, "71", "101 71")},
        **{f"unread purchase loop in {mode}": {"kind": "list", "mode": mode, **unread_purchase_loop()} for mode in ("ChaosMode", "SortieMode")},
        **{f"upstream cancel loop in {mode}": {"kind": "list", "mode": mode, **upstream_cancel_loop()} for mode in ("ChaosMode", "SortieMode")},
        "settled story chapter map": {"kind": "list", "mode": "StoryMode", "frames": 4, "frame_seconds": 1, "post_message": True,
                                      "texts": STORY_MAP},
        "empty trauma center, treat breakdown on": {"kind": "list", "mode": "ChaosMode", "config": {heal.TREAT: True},
                                                    "texts": [[heal.TITLE, *heal.TITLE_POINT], [heal.NOBODY_RECOVERING, 0.5, 0.5]]},
        "free delegation on the formation": {"kind": "list", "mode": "ChaosMode", "frames": 2, "texts": FORMATION},
        "chaos entry guide": {"kind": "list", "mode": "ChaosMode", "frames": 2, "texts": ENTRY_GUIDE},
        **{f"{label} in {mode}": {"kind": "list", "mode": mode, "frames": 2, "texts": texts}
           for label, texts in (("rescue", RESCUE), ("loot", LOOT)) for mode in ("ChaosMode", "SortieMode", "StoryMode")},
        **{f"{label} in {mode}": {"kind": "list", "mode": mode, "frames": 2, "texts": [list(text) for text in texts],
                                  "band": [band, *BUTTON_BAND_CORNER]}
           for label, texts, band in (("chaos exploration popup", EXPLORATION_POPUP, "chaos_exploration_buttons"),
                                      ("dimmed chaos exploration popup", EXPLORATION_POPUP_DIMMED, "chaos_exploration_buttons_dimmed"))
           for mode in ("StoryMode", "ChaosMode")},
        "save storage full in ChaosMode": {
            "kind": "list", "mode": "ChaosMode", "expect_raise": "StorageFull",
            "texts": [
                ["Insufficient storage", 0.501, 0.360, 340],
                ["You cannot enter as it exceeds the possession limit of Save Data. Please organize and try", 0.500, 0.470, 1300],
                ["again.", 0.501, 0.508],
                ["Move", 0.347, 0.640],
                ["确认", 0.666, 0.640],
            ],
        },
    }
    if cases_only:
        cases = {name: case for name, case in cases.items() if name in cases_only}
    spec = {"root": str(REPO_ROOT), "cases": cases}
    code = f"import json, sys\n{inspect.getsource(replay)}\nprint('REPLAY ' + json.dumps(replay(json.load(sys.stdin))))\n"
    # -I ignores PYTHONDONTWRITEBYTECODE, so -B keeps the replay from writing bytecode next to the sources.
    done = subprocess.run([sys.executable, "-I", "-B", "-c", code], input=json.dumps(spec), capture_output=True, text=True, encoding="utf-8",
                          timeout=600, cwd=str(REPO_ROOT), env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    lines = [line for line in done.stdout.splitlines() if line.startswith("REPLAY ")]
    if done.returncode != 0 or not lines:
        raise AssertionError(f"replay failed ({done.returncode}): {done.stderr[-2000:]}")
    return json.loads(lines[-1][len("REPLAY "):])


def inside(press, region):
    """Say whether an input landed inside a region.

    Args:
        press: `[x, y, what]` as the replay records it, x and y None for a key.
        region: `(left, top, right, bottom)` in screen fractions.

    Returns:
        True when it landed there.
    """
    x, y, _ = press
    return x is not None and region[0] <= x <= region[2] and region[1] <= y <= region[3]


class TestWholeAppGuards(unittest.TestCase):
    """Every case against the handler lists the app's own apply order leaves."""

    @classmethod
    def setUpClass(cls):
        cls.shown = whole_app()
        cls.results = cls.shown["results"]

    def test_every_patch_applies_and_no_handler_fails(self):
        self.assertEqual([], self.shown["failed"])
        self.assertEqual([], self.shown["errors"])

    def test_chaos_info_is_held_with_nothing_pressed_while_farming_the_start(self):
        result = self.results["chaos info, farming the start card"]
        self.assertEqual(["handle_run_menu"] * 3, result["claims"])
        self.assertEqual([], result["inputs"])
        self.assertEqual(1, sum("on a run menu" in line for line in result["logged"]))

    def test_the_english_escape_is_never_pressed_while_farming(self):
        # Steve's English Escape read sits inside the spend guard's, which declines because no setting asked to leave.
        for name in ("escape, farming gaps", "chaos list escape, farming gaps", "farm escape, farming gaps"):
            with self.subTest(name):
                result = self.results[name]
                self.assertIs(False, result["returned"])
                self.assertEqual([], result["inputs"])
                self.assertIs(False, result["escaped"])

    def test_the_starting_event_is_ranked_and_never_restarts(self):
        # The farm restart reads both farms as off, so the reroll's ranking bypass never fires and the run menu is never tapped.
        # Ranking withholds the Legendary option for its max Health cost, which the bypass would have handed upstream to take.
        regions = [option["description_region"] for option in starting_event()]
        others = [[round((left + right) / 2, 3), round((top + bottom) / 2, 3)] for left, top, right, bottom in regions[:-1]]
        for name in ("starting event, farming gaps without its option", "starting event, farming the start card"):
            with self.subTest(name):
                result = self.results[name]
                self.assertIs(True, result["returned"])
                self.assertTrue(result["farming"])
                self.assertFalse(any(result["farming"]))
                self.assertTrue(result["inputs"])
                self.assertNotIn(list(RESTART_TAP), [press[:2] for press in result["inputs"]])
                self.assertEqual(1, len({tuple(press[:2]) for press in result["inputs"]}))
                self.assertIn(result["inputs"][0][:2], others)

    def test_delete_memories_stops_the_run_with_nothing_pressed_whatever_treat_breakdown_says(self):
        for treat in ("on", "off"):
            for read in ("", ", upstream read"):
                with self.subTest(treat=treat, read=read or "english"):
                    result = self.results[f"delete memories, treat breakdown {treat}{read}"]
                    self.assertEqual("handle_delete_memories", result["claims"][0])
                    self.assertEqual([], result["inputs"])
                    self.assertIs(True, result["disabled"])
                    self.assertEqual([heal.STOP_MESSAGE], result["notifications"])

    def test_the_stop_is_the_outer_layer_over_the_english_tap(self):
        wraps = self.shown["delete_wraps"]
        self.assertIn(heal.DELETE_TAG, wraps)
        self.assertIn(heal.STOP_TAG, wraps)
        self.assertLess(wraps.index(heal.DELETE_TAG), wraps.index(heal.STOP_TAG))

    def test_the_early_check_stops_the_confirm_ahead_of_the_trauma_center(self):
        # The Trauma Center's title read through the confirm would otherwise let `handle_trauma_center` take every frame first.
        result = self.results["confirm over the trauma center"]
        self.assertEqual(["handle_delete_memories"], result["claims"])
        self.assertEqual([], result["inputs"])
        self.assertIs(True, result["disabled"])
        self.assertEqual([heal.STOP_MESSAGE], result["notifications"])
        names = self.shown["names"]["ChaosMode"]
        self.assertLess(names.index("handle_delete_memories"), names.index("handle_center_confirm"))
        self.assertLess(names.index("handle_delete_memories"), names.index("handle_trauma_center"))

    def test_the_trauma_center_stops_before_any_treatment_tap(self):
        for treat, message in (("on", heal.TREATMENT_MESSAGE), ("off", heal.HEALING_OFF_MESSAGE)):
            with self.subTest(treat=treat):
                result = self.results[f"trauma center, treat breakdown {treat}"]
                self.assertEqual(["handle_trauma_center"], result["claims"])
                self.assertEqual([], result["inputs"])
                self.assertIs(True, result["disabled"])
                self.assertEqual([message], result["notifications"])
        empty = self.results["empty trauma center, treat breakdown on"]
        self.assertEqual([[0.044, 0.046, "tap"]], empty["inputs"])
        self.assertIs(False, empty["disabled"])

    def test_a_leave_setting_never_presses_the_english_escape(self):
        # Only upstream's own read of the button goes through, and on the Global client the run menu's button reads "Escape".
        for name in ("chaos info, first floor only", "chaos info, floor 1 epiphany", "stage info, first floor only",
                     "bare escape list, first floor only", "escape list, farming gaps and first floor only"):
            with self.subTest(name):
                self.assertEqual([], self.results[name]["inputs"])
        for name in ("escape, first floor only", "farm escape, farming gaps and first floor only"):
            with self.subTest(name):
                result = self.results[name]
                self.assertIs(False, result["returned"])
                self.assertEqual([], result["inputs"])
                self.assertIs(False, result["escaped"])
        upstream = self.results["upstream escape, first floor only"]
        self.assertIs(True, upstream["returned"])
        self.assertEqual([[round(ESCAPE_POINT[0], 3), round(ESCAPE_POINT[1], 3), "逃脱"]], upstream["inputs"])

    def test_sortie_and_story_hold_no_delete_memories_handler_and_never_press_it(self):
        delete_button = heal.DELETE_REGION
        for mode in ("SortieMode", "StoryMode"):
            with self.subTest(mode):
                self.assertNotIn("handle_memory_elimination", self.shown["names"][mode])
                result = self.results[f"delete memories in {mode}"]
                self.assertEqual([], [press for press in result["inputs"] if inside(press, delete_button)])
        self.assertIn("handle_memory_elimination", self.shown["names"]["ChaosMode"])

    def test_deep_trauma_opens_the_epione_center_only_with_treat_breakdown_on(self):
        on, off = self.results["deep trauma, treat breakdown on"], self.results["deep trauma, treat breakdown off"]
        self.assertIs(True, on["returned"])
        self.assertEqual([heal.CENTER], [press[2] for press in on["inputs"]])
        self.assertIs(False, off["returned"])
        self.assertEqual([], off["inputs"])
        whole = self.results["deep trauma list, treat breakdown off"]
        self.assertNotIn(heal.CENTER, [press[2] for press in whole["inputs"]])

    def test_with_buy_shop_cards_off_the_shop_buys_no_card_but_still_removals_and_equipment(self):
        for buys in ("on", "off"):
            with self.subTest(removal=buys):
                self.assertEqual([REMOVAL[0]], [press[2] for press in self.results[f"shop removal, buy shop cards {buys}"]["inputs"]])
        card_icon, gear_icon = ([round(x, 3), round(SHELF_ICON_Y, 3)] for x in SHELF_ICON_XS)
        self.assertEqual([card_icon], [press[:2] for press in self.results["shop shelf, buy shop cards on"]["inputs"]])
        self.assertEqual([gear_icon], [press[:2] for press in self.results["shop shelf, buy shop cards off"]["inputs"]])

    def test_an_unread_purchase_price_is_held_then_cancelled_outside_every_other_wrapper(self):
        for page in PURCHASE_PAGES:
            for mode in ("ChaosMode", "SortieMode"):
                with self.subTest(page=page, mode=mode):
                    result = self.results[f"{page} purchase in {mode}, price unread"]
                    self.assertEqual(1, len(set(result["claims"])), result["claims"])
                    self.assertIsNotNone(result["claims"][0])
                    self.assertEqual([[*PURCHASE_CANCEL[1:3], PURCHASE_CANCEL[0]]], result["inputs"])

    def test_a_purchase_price_that_reads_is_left_to_the_handlers_behind_the_wait(self):
        for page in PURCHASE_PAGES:
            for mode in ("ChaosMode", "SortieMode"):
                with self.subTest(page=page, mode=mode):
                    result = self.results[f"{page} purchase in {mode}, price 71"]
                    self.assertNotEqual([], result["inputs"])

    def test_a_discounted_purchase_price_reads_as_the_price_to_pay_for_upstream_too(self):
        for page in PURCHASE_PAGES:
            for mode in ("ChaosMode", "SortieMode"):
                with self.subTest(page=page, mode=mode):
                    discounted = self.results[f"{page} purchase in {mode}, price 101 71"]
                    plain = self.results[f"{page} purchase in {mode}, price 71"]
                    self.assertEqual(plain["inputs"], discounted["inputs"])
                    self.assertEqual(plain["claims"], discounted["claims"])
                    self.assertTrue(any("OCR价格=「71」，实际价格=71" in line for line in discounted["logged"]), discounted["logged"])

    def test_a_card_upstream_cancels_twice_leaves_the_shop(self):
        card_icon = [round(SHELF_ICON_XS[0], 3), round(SHELF_ICON_Y, 3)]
        cancel = [*PURCHASE_CANCEL[1:3], PURCHASE_CANCEL[0]]
        for mode in ("ChaosMode", "SortieMode"):
            with self.subTest(mode=mode):
                result = self.results[f"upstream cancel loop in {mode}"]
                self.assertEqual([card_icon, cancel, card_icon, cancel, [*SHOP_LEAVE[1:], SHOP_LEAVE[0]]],
                                 [press[:2] if press[2] == "" else press for press in result["inputs"]][:5])
                self.assertEqual("handle_leave", result["claims"][-1])
                self.assertNotIn("购买", [press[2] for press in result["inputs"]])
                self.assertFalse(result["disabled"])

    def test_a_card_whose_price_never_reads_is_cancelled_twice_then_the_shop_is_left(self):
        card_icon = [round(SHELF_ICON_XS[0], 3), round(SHELF_ICON_Y, 3)]
        cancel = [*PURCHASE_CANCEL[1:3], PURCHASE_CANCEL[0]]
        for mode in ("ChaosMode", "SortieMode"):
            with self.subTest(mode=mode):
                result = self.results[f"unread purchase loop in {mode}"]
                self.assertEqual([card_icon, cancel, card_icon, cancel, [*SHOP_LEAVE[1:], SHOP_LEAVE[0]]],
                                 [press[:2] if press[2] == "" else press for press in result["inputs"]][:5])
                self.assertEqual("handle_leave", result["claims"][-1])
                self.assertNotIn("购买", [press[2] for press in result["inputs"]])
                self.assertFalse(result["disabled"])

    def test_a_saved_buy_monster_cards_loads_as_buy_shop_cards_with_every_other_key_kept(self):
        saved = self.results["migrated settings"]["saved"]
        expected = {key: value for key, value in SAVED.items() if key != OLD_BUY_CARDS}
        self.assertEqual({**expected, BUY_CARDS: False}, saved)

    def test_storage_full_stops_ahead_of_confirm_and_story_guard_behind_rescue(self):
        for mode in ("ChaosMode", "SortieMode", "StoryMode"):
            with self.subTest(mode=mode):
                names = self.shown["names"][mode]
                self.assertIn("handle_storage_full", names)
                self.assertLess(names.index("handle_rescue_screen"), names.index("handle_storage_full"))
                self.assertLess(names.index("handle_storage_full"), names.index("handle_center_confirm"))
        story_names = self.shown["names"]["StoryMode"]
        self.assertLess(story_names.index("handle_storage_full"), story_names.index("handle_chaos_screen"))
        result = self.results["save storage full in ChaosMode"]
        self.assertEqual(["handle_storage_full"], result["claims"])
        self.assertEqual(["StorageFull"], result["raised"])
        self.assertEqual([], result["inputs"])

    def test_story_pans_a_settled_chapter_map_once_every_handler_ahead_declined_it(self):
        result = self.results["settled story chapter map"]
        self.assertEqual([None, None, None, "handle_chapter_map_idle"], result["claims"])
        self.assertEqual([[None, None, "swipe"]], result["inputs"])
        self.assertIs(False, result["disabled"])

    def test_story_presses_the_exploration_popups_confirm_once_and_never_head_to_chaos_or_the_dialogue_tap(self):
        confirm, head_to_chaos = (0.241, 0.886, 0.493, 0.961), (0.505, 0.886, 0.761, 0.961)
        settled, dimmed = self.results["chaos exploration popup in StoryMode"], self.results["dimmed chaos exploration popup in StoryMode"]
        self.assertEqual(["handle_exploration_popup"] * 2, settled["claims"])
        self.assertEqual(1, len(settled["inputs"]))
        self.assertTrue(inside(settled["inputs"][0], confirm))
        self.assertEqual(["handle_exploration_popup"] * 2, dimmed["claims"])
        self.assertEqual([], dimmed["inputs"])
        for result in (settled, dimmed):
            self.assertFalse(any(inside(press, head_to_chaos) for press in result["inputs"]))
            self.assertFalse(any(line.startswith("dialogue") for line in result["logged"]))
            self.assertIs(False, result["disabled"])

    def test_chaos_keeps_its_own_confirm_on_the_exploration_popup(self):
        self.assertEqual(["handle_confirm"] * 2, self.results["chaos exploration popup in ChaosMode"]["claims"])
        self.assertNotIn("handle_exploration_popup", self.results["dimmed chaos exploration popup in ChaosMode"]["claims"])
        self.assertNotIn("handle_exploration_popup", self.shown["names"]["ChaosMode"])
        self.assertNotIn("handle_exploration_popup", self.shown["names"]["SortieMode"])

    def test_upstreams_delegate_notice_ticks_and_shorter_pauses_install_nothing(self):
        """Each comes in as a file only: its install would skip a run's fights, drop a warning or cut every wait after a tap."""
        held_out = {"handle_delegate", "handle_delegate_confirm", "handle_hide_notice"}
        for mode, names in self.shown["names"].items():
            with self.subTest(mode=mode):
                self.assertEqual(set(), held_out & set(names))
        self.assertEqual([], self.shown["pause_capped"])

    def test_a_free_delegation_on_the_formation_is_never_tapped(self):
        result = self.results["free delegation on the formation"]
        self.assertEqual([], [press for press in result["inputs"] if inside(press, DELEGATE_REGION)])

    def test_no_dialog_gets_its_do_not_show_box_ticked(self):
        for name, texts in (("chaos entry guide", ENTRY_GUIDE),
                            *((f"{label} in {mode}", screen) for label, screen in (("rescue", RESCUE), ("loot", LOOT))
                              for mode in ("ChaosMode", "SortieMode", "StoryMode"))):
            with self.subTest(name):
                _, x, y = next(text for text in texts if text[0].startswith("Do not show"))
                box_row = (0.35, y - 0.03, x + 0.2, y + 0.03)
                self.assertEqual([], [press for press in self.results[name]["inputs"] if inside(press, box_row)])


if __name__ == "__main__":
    unittest.main()
