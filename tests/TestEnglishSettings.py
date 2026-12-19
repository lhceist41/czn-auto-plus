"""Guard the Global-client settings overrides.

`src/en/overrides.py` re-shapes the mode settings before the framework builds their config. These assert the
things that fail silently at runtime if they drift: an entity name leaking into the reverse OCR catalog, a route
value getting translated, a long default turning a text box into a multi-line editor, the one-shot migration
either not running or running forever, a roster quietly dropping back to the option picker's slow path, and a
season's settings coming unfolded. Only that last one builds a widget.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import polib

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_game_data  # noqa: E402
from src.en import etched_memory, forms, overrides, picker, row_hints, sections, shop, upload, zero_system  # noqa: E402
from src.en.game_data import CARDS, COMBATANTS, EQUIPMENT, NODE_TYPES, RISK_MODIFIERS  # noqa: E402
from src.en.game_text import DESCRIPTIONS  # noqa: E402
from src.en.framework import import_ui  # noqa: E402
from tests.fakes import EchoApp  # noqa: E402

# Resolved the same way the patch resolves it, so the test cannot drift from what ships.
SEARCH_THRESHOLD = import_ui("tasks.ModifyListDialog", "SHOW_SEARCH_OPTIONS_THRESHOLD")

OCR_PO = REPO_ROOT / "i18n" / "en_US" / "LC_MESSAGES" / "ocr.po"
# The mode files whose settings the user actually sees, and how a setting and a description are declared in them.
MODE_FILES = ("ChaosMode", "SortieMode", "StoryMode")
SETTING_KEY = re.compile(r"""default_config\[['"](.+?)['"]\]""")
UPSTREAM_DESCRIPTION = re.compile(r"""config_description\[['"](.+?)['"]\]""")
# Above this length the widget factory turns a string setting into a multi-line text box.
MAX_LINE_EDIT_DEFAULT = 16
ENTITY_NAMES = set(CARDS) | set(EQUIPMENT) | set(COMBATANTS)
# The Season 5 settings this fork adds to Chaos, and their defaults.
SEASON_FIVE = {etched_memory.ETCHED_MEMORY: [], etched_memory.MEMORY_BONUS: etched_memory.KEEP_BONUS, etched_memory.ENTER_MEMORY_END: True}
# Words that are both a UI button and an entity name. gettext rewrites by exact string with no idea where the
# text sat on screen, so one of the two has to lose. Each entry here is a decision, not an oversight.
REVIEWED_COLLISIONS = {
    # The button that leaves a run. handle_escape only reads it at a fixed point in the bottom-right corner,
    # and abandoning a run matters more to the automation than targeting one card out of 1,472.
    "Retreat",
    # Card type labels. `_card_has_type_below` only looks at boxes of four characters or fewer, so without the
    # rewrite the English label is too long to be read as a type at all and the card above it stops being
    # recognised as a card. The label sits under every card of that type, against one card sharing the name.
    "Attack",
    "Curse",
    # The Story map's node that opens a Chaos, matched whole by handle_observe. The card of that name has no cost and no
    # text beyond "No Action" in the dump, so it is never in the hand and never something a user would name.
    "Observe",
}


class FakeTask:
    """Stands in for a mode task, carrying the attributes the settings are built from."""

    is_custom = True

    def __init__(self):
        self.default_config = {
            "游戏语言": "简体中文",
            "移除卡牌列表": ["剑幕"],
            "装备1号位优先级": ["蚀化臂铠"],
            "主战员优先级": ["米卡"],
            "路线优先级": ["休息", "事件", "小怪", "精英"],
            "刷存档主战员": "海德玛丽",
            "指定面具卡牌": "丢弃最多2张卡牌",
            "面具卡牌刻印": "自身攻击卡牌伤害总量提升30%",
            "刷初始卡牌": "",
            "闪光优先级": ["缕光芒80%"],
            "任务优先级": ["复制", "信用点增加", "移除"],
        }
        self.config_type = {}
        self.config_description = {}
        self.instructions = "placeholder"


def declared_keys(name):
    """Read the settings one mode declares, straight from its source.

    Args:
        name: A mode file under `ok_tasks/`, one of `MODE_FILES`.

    Returns:
        A list of config keys in declaration order. Commented-out lines are skipped, so a setting upstream has parked does not count.
    """
    path = REPO_ROOT / "ok_tasks" / f"{name}.py"
    if not path.exists():
        return []
    return [key for line in path.read_text(encoding="utf-8").splitlines() if not line.strip().startswith("#") for key in SETTING_KEY.findall(line)]


def mode_setting_keys():
    """Read the settings every mode declares, straight from their source.

    Returns:
        A set of config keys.
    """
    return {key for name in MODE_FILES for key in declared_keys(name)}


def upstream_described():
    """Read the settings upstream already writes its own help text for.

    Returns:
        A set of config keys whose Chinese description reaches the user translated through `ok.po`.
    """
    keys = set()
    for name in MODE_FILES:
        path = REPO_ROOT / "ok_tasks" / f"{name}.py"
        if path.exists():
            keys.update(UPSTREAM_DESCRIPTION.findall(path.read_text(encoding="utf-8")))
    return keys


def reshaped(default_config=None):
    """Build a task and re-shape it.

    Args:
        default_config: Settings to declare instead of the full mode's, for a test about one of them.

    Returns:
        The re-shaped `FakeTask`.
    """
    task = FakeTask()
    if default_config is not None:
        task.default_config = dict(default_config)
    overrides.reshape(task)
    return task


class TestGameData(unittest.TestCase):

    def test_rosters_are_populated_and_unique(self):
        """A silently empty roster would render an unusable dropdown."""
        for name, roster in (("CARDS", CARDS), ("EQUIPMENT", EQUIPMENT), ("COMBATANTS", COMBATANTS)):
            with self.subTest(roster=name):
                self.assertGreater(len(roster), 20, f"{name} looks truncated")
                self.assertEqual(len(roster), len(set(roster)), f"{name} has duplicates")
                self.assertTrue(all(entry.strip() for entry in roster), f"{name} has blank entries")

    def test_no_combatant_carries_a_description(self):
        """A combatant sharing a name with a card would otherwise hover as that card's effect text.

        `Narja` is both. The generator drops those, so one card loses its tooltip rather than a combatant
        gaining a wrong one.
        """
        overlap = sorted(set(COMBATANTS) & set(DESCRIPTIONS))
        self.assertEqual([], overlap, f"these combatants would show a card's effect: {overlap}")

    def test_descriptions_cover_most_cards_and_equipment(self):
        """A namespace rename upstream would silently empty the tooltips, which nothing else would catch."""
        for name, roster, floor in (("CARDS", CARDS, 0.9), ("EQUIPMENT", EQUIPMENT, 0.8)):
            with self.subTest(roster=name):
                covered = sum(1 for entry in roster if entry in DESCRIPTIONS) / len(roster)
                self.assertGreater(covered, floor, f"only {covered:.0%} of {name} have effect text")

    def test_descriptions_carry_real_numbers(self):
        """If value resolution breaks, every number reverts to `X` and nothing else here would notice.

        About one description in ten still holds an unresolved value, almost all of them the `cs_` families
        that read through a character-stat table the generator does not load. The ceiling is set well above
        that but far below the ~100% a broken resolver would produce.
        """
        vague = sum(1 for text in DESCRIPTIONS.values() if "X" in text) / len(DESCRIPTIONS)
        self.assertLess(vague, 0.15, f"{vague:.0%} of descriptions still have an unresolved value")

    def test_coefficient_values_are_written_as_percentages(self):
        """A card reading `300 Damage` really deals 300% of attack, so the sign belongs in the tooltip.

        The game appends it for damage, shield and heal effects rather than writing it into the text, so the
        generator has to add it back. Two thirds of descriptions show a percentage once it does.
        """
        showing = sum(1 for text in DESCRIPTIONS.values() if "%" in text) / len(DESCRIPTIONS)
        self.assertGreater(showing, 0.4, f"only {showing:.0%} of descriptions show a percentage")
        self.assertTrue(any(re.match(r"^\d+% ", text) for text in DESCRIPTIONS.values()),
                        "no description opens with a percentage, so the sign is not being appended")

    def test_the_percent_sign_is_never_doubled(self):
        """Some families already write the sign into the text, so appending has to look before it leaps."""
        doubled = sorted(name for name, text in DESCRIPTIONS.items() if "%%" in text)
        self.assertEqual([], doubled, f"these descriptions doubled the percent sign: {doubled[:5]}")

    def test_hit_counts_are_not_turned_into_percentages(self):
        """`50% Damage x 4` reads a count off the same damage effect, and a count is not a percentage."""
        self.assertFalse(any(re.search(r"× *\d+%", text) for text in DESCRIPTIONS.values()))

    def test_node_types_cover_the_route_options(self):
        """Route Priority is described with node-type names, so those must exist in the game data."""
        for expected in ("Safe Zones", "Unidentified Area", "Normal Battle Area", "Elite Battle Area"):
            self.assertIn(expected, NODE_TYPES)


class TestSmartCardPlay(unittest.TestCase):
    """The switch this fork adds, which belongs only on the mode that has to choose its own cards."""

    def test_sortie_gets_it_switched_on(self):
        task = reshaped({overrides.PLAYS_ITS_OWN_CARDS: []})
        self.assertIs(task.default_config[overrides.SMART_CARD_PLAY], True)

    def test_it_is_explained_to_the_user(self):
        task = reshaped({overrides.PLAYS_ITS_OWN_CARDS: []})
        self.assertIn(overrides.SMART_CARD_PLAY, task.config_description)

    def test_a_mode_that_plays_no_cards_does_not_carry_it(self):
        # Chaos leaves the game's own Auto to play its cards, so the switch would mean nothing there.
        task = reshaped({"游戏语言": "简体中文"})
        self.assertNotIn(overrides.SMART_CARD_PLAY, task.default_config)

    def test_the_label_reaches_the_ui_through_the_catalog(self):
        # An English key renders untranslated by luck on the English UI and in English on the Chinese one,
        # which is exactly what the identity entries in zh_CN exist to stop.
        catalog = polib.pofile(str(REPO_ROOT / "i18n" / "zh_CN" / "LC_MESSAGES" / "ok.po"))
        self.assertIn(overrides.SMART_CARD_PLAY, {entry.msgid for entry in catalog})


class TestDesireFaction(unittest.TestCase):
    """The faction the run chases, added fork-side because Season 4 postdates the settings upstream ships."""

    def test_a_mode_that_ranks_card_rewards_gets_it(self):
        task = reshaped({overrides.FARMED_COMBATANT: ""})
        self.assertEqual(overrides.DEFAULT_FACTION, task.default_config[overrides.DESIRE_FACTION])

    def test_it_offers_every_faction(self):
        task = reshaped({overrides.FARMED_COMBATANT: ""})
        self.assertEqual(list(overrides.FACTIONS), task.config_type[overrides.DESIRE_FACTION]["options"])

    def test_it_is_explained_to_the_user(self):
        task = reshaped({overrides.FARMED_COMBATANT: ""})
        self.assertIn(overrides.DESIRE_FACTION, task.config_description)

    def test_sortie_does_not_carry_it(self):
        # Sortie ranks card rewards too, which is what this used to be anchored on, but it has no Desire system.
        task = reshaped({"卡牌奖励优先级": [], "游戏语言": "简体中文"})
        self.assertNotIn(overrides.DESIRE_FACTION, task.default_config)

    def test_the_label_and_its_options_reach_the_ui_through_the_catalog(self):
        catalog = polib.pofile(str(REPO_ROOT / "i18n" / "zh_CN" / "LC_MESSAGES" / "ok.po"))
        msgids = {entry.msgid for entry in catalog}
        for label in (overrides.DESIRE_FACTION, *overrides.FACTIONS):
            with self.subTest(label=label):
                self.assertIn(label, msgids)


class TestBuyCards(unittest.TestCase):
    """The shop's card switch, added fork-side under the shop switch that Chaos and Sortie both declare."""

    def test_it_sits_switched_on_under_the_shop_switch(self):
        # Anchored on upstream's key, so a rename there would drop the switch from both modes without an error.
        self.assertIn(overrides.SHOP_SETTING, mode_setting_keys())
        task = reshaped({"游戏语言": "简体中文", overrides.SHOP_SETTING: False, "优先移除基础牌": True})
        keys = list(task.default_config)
        self.assertEqual(overrides.BUY_CARDS, keys[keys.index(overrides.SHOP_SETTING) + 1])
        self.assertIs(task.default_config[overrides.BUY_CARDS], True)
        self.assertIn(overrides.BUY_CARDS, task.config_description)

    def test_the_meditation_switch_sits_on_under_it_and_replaces_upstreams_rows(self):
        # Left in, upstream's list and threshold would read as settings that still steer Meditation.
        task = reshaped({overrides.SHOP_SETTING: False, "需要冥想的卡牌": [], "多少信用点以上冥想": 0, "只打第一层": True})
        keys = list(task.default_config)
        self.assertEqual(overrides.MEDITATE, keys[keys.index(overrides.BUY_CARDS) + 1])
        self.assertIs(task.default_config[overrides.MEDITATE], True)
        self.assertIn(overrides.MEDITATE, task.config_description)
        self.assertFalse({"需要冥想的卡牌", "多少信用点以上冥想"} & set(keys))

    def test_the_reward_and_extract_switches_sit_under_the_list_they_narrow(self):
        # Anchored on upstream's keys, so a rename there would drop a switch from both modes without an error. A row may also chain under an
        # earlier fork row, as Risk Modifiers does under Sortie Level.
        added, anchors = [], {key: anchor for key, _, anchor in overrides.ADDED_UNDER}
        for key, default, anchor in overrides.ADDED_UNDER:
            with self.subTest(key=key):
                self.assertIn(anchor, [*mode_setting_keys(), *added])
                added.append(key)
                root = anchor
                while root in anchors:
                    root = anchors[root]
                task = reshaped({root: [], "只打第一层": True})
                keys = list(task.default_config)
                self.assertEqual(key, keys[keys.index(anchor) + 1])
                self.assertIs(default, task.default_config[key])
                self.assertIn(key, task.config_description)

    def test_the_label_reaches_the_ui_through_the_catalog(self):
        catalog = polib.pofile(str(REPO_ROOT / "i18n" / "zh_CN" / "LC_MESSAGES" / "ok.po"))
        for label in (overrides.BUY_CARDS, overrides.MEDITATE, *(key for key, _, _ in overrides.ADDED_UNDER)):
            with self.subTest(label=label):
                self.assertIn(label, {entry.msgid for entry in catalog})


class TestSeasonFive(unittest.TestCase):
    """The Memory settings, added fork-side the same way as the Desire faction."""

    def test_only_chaos_carries_them(self):
        chaos = reshaped({overrides.FARMED_COMBATANT: ""})
        sortie = reshaped({"卡牌奖励优先级": [], "游戏语言": "简体中文"})
        for key, default in SEASON_FIVE.items():
            with self.subTest(key=key):
                self.assertEqual(default, chaos.default_config[key])
                self.assertIn(key, chaos.config_description)
                self.assertNotIn(key, sortie.default_config)

    def test_every_boss_memory_can_be_picked(self):
        # A regenerated `game_data.py` that renamed the Memory cards would leave the pick-list silently empty.
        self.assertGreaterEqual(len(etched_memory.MEMORIES), 9)

    def test_the_labels_and_options_reach_the_ui_through_the_catalog(self):
        catalog = polib.pofile(str(REPO_ROOT / "i18n" / "zh_CN" / "LC_MESSAGES" / "ok.po"))
        msgids = {entry.msgid for entry in catalog}
        for label in (*SEASON_FIVE, *etched_memory.BONUSES):
            with self.subTest(label=label):
                self.assertIn(label, msgids)


class TestRiskModifiers(unittest.TestCase):
    """The Risk Modifiers pick-list, which shows each modifier with the stages it adds."""

    def test_each_modifier_is_shown_with_its_stage_cost(self):
        # A re-rip that changed a cost or added a modifier would leave the picker showing the wrong stages, or none.
        for language in ("en_US", "zh_CN"):
            catalog = {entry.msgid: entry.msgstr for entry in polib.pofile(str(REPO_ROOT / "i18n" / language / "LC_MESSAGES" / "ok.po"))}
            for name, cost in RISK_MODIFIERS.items():
                with self.subTest(language=language, name=name):
                    self.assertEqual(f"{name} (+{cost} Stages)", catalog.get(name))

    def test_a_regen_replaces_the_labels_it_wrote(self):
        # Appending on every run would leave a changed cost's old label in the catalog beside the new one.
        source = REPO_ROOT / "i18n" / "en_US" / "LC_MESSAGES" / "ok.po"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ok.po"
            shutil.copyfile(source, path)
            first, *rest = RISK_MODIFIERS
            build_game_data.write_stage_labels(path, {first: 9, **{name: RISK_MODIFIERS[name] for name in rest}})
            catalog = polib.pofile(str(path))
            self.assertEqual([f"{first} (+9 Stages)"], [entry.msgstr for entry in catalog if entry.msgid == first])
            build_game_data.write_stage_labels(path, RISK_MODIFIERS)
            self.assertEqual(source.read_bytes(), path.read_bytes())


class TestSeasonSections(unittest.TestCase):
    """The collapsible headers that fold every mode setting into a group, and the rows they grey out."""

    @classmethod
    def setUpClass(cls):
        # Offscreen has to be chosen before `QApplication` exists.
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ok import og
        from ok.util.config import Config

        cls.qt_app = QApplication.instance() or QApplication([])
        og.app = EchoApp()
        sections.apply()
        config_form = import_ui("tasks.config_form", "ConfigForm")
        assert config_form is not None, "ok-script no longer provides ConfigForm"
        default = {"进入商店": False, shop.BUY_CARDS: True, "指定面具卡牌": "", "面具卡牌刻印": "", "几轮后停止(0为不停止)": 0,
                   zero_system.CODEX: zero_system.ANY, zero_system.CODEX_SEASON: zero_system.ANY}
        config_type = {zero_system.CODEX: {"type": "drop_down", "options": zero_system.CODEX_OPTIONS},
                       zero_system.CODEX_SEASON: {"type": "drop_down", "options": zero_system.SEASON_OPTIONS}}
        cls.folder = tempfile.TemporaryDirectory()
        config = Config("ChaosMode", default, folder=cls.folder.name)
        cls.card = config_form(None, config, default, {}, config_type)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def section(self, title):
        return next(section for section in getattr(self.card, sections.SECTIONS_ATTR) if section.title == title)

    def test_every_shown_setting_is_laid_out(self):
        # A renamed key falls out of its place and no error says so - the row just floats above everything.
        laid_out = sections.LAID_OUT
        self.assertEqual(len(laid_out), len(set(laid_out)))
        shown = set()
        for name in MODE_FILES:
            # Named as the mode, since Story's own row is added by mode name.
            task = type(name, (FakeTask,), {})()
            task.default_config = {key: "" for key in declared_keys(name)}
            overrides.reshape(task)
            shown |= {key for key in task.default_config if not key.startswith("_") and not task.config_type.get(key, {}).get("hidden")}
        self.assertEqual(set(), shown - set(laid_out) - {upload.ROW_KEY})
        # Upstream's Daily rows keep their place for a later port. This fork's Daily carries none of them yet, so none is drawn.
        upstream_daily = {overrides.GARDEN_CAFE, overrides.CAFE_ORDER, overrides.POLICY_OFFICE, overrides.OBJECTIVE_REWARDS, overrides.EXCURSIONS}
        self.assertEqual(set(), set(laid_out) - shown - upstream_daily)

    def test_every_rule_greys_a_row_under_its_controller(self):
        # A rule whose controller is in another section, or below it, greys a row for a reason the user cannot see.
        lists = [sections.TOP, *(keys for _, keys in sections.SECTIONS)]
        for key, rule in row_hints.RULES.items():
            with self.subTest(key=key):
                (keys,) = [keys for keys in lists if key in keys]
                self.assertLess(keys.index(rule.controller), keys.index(key))

    def test_the_titles_reach_the_ui_through_the_catalog(self):
        catalog = polib.pofile(str(REPO_ROOT / "i18n" / "zh_CN" / "LC_MESSAGES" / "ok.po"))
        msgids = {entry.msgid for entry in catalog}
        texts = (*(title for title, _ in sections.SECTIONS), sections.CHANGED, row_hints.CHANGED, *(rule.note for rule in row_hints.RULES.values() if rule.note))
        for text in texts:
            with self.subTest(text=text):
                self.assertIn(text, msgids)

    def test_a_reset_keeps_the_top_rows_first_and_each_section_folded_under_its_header(self):
        # Reset Config re-sorts every row to the top and shows them all.
        self.card.update_config()
        layout = self.card.viewLayout
        sections_built = getattr(self.card, sections.SECTIONS_ATTR)
        self.assertLess(layout.indexOf(self.card.config_widget_by_key["几轮后停止(0为不停止)"]), layout.indexOf(sections_built[0].header))
        for section in sections_built:
            with self.subTest(section=section.title):
                self.assertEqual(layout.indexOf(section.header) + 1, layout.indexOf(section.rows[0]))
                self.assertTrue(all(row.isHidden() for row in section.rows))

    def test_every_tooltip_wraps_inside_the_width_and_keeps_its_words(self):
        # Seven pixels a character stands in for the font, which only the running app has.
        metrics = types.SimpleNamespace(horizontalAdvance=lambda text: 7 * len(text))
        for key, text in overrides.TOOLTIPS.items():
            with self.subTest(key):
                lines = row_hints.wrapped(text, metrics, row_hints.TOOLTIP_MAX_WIDTH).splitlines()
                self.assertEqual(text.split(), " ".join(lines).split())
                self.assertTrue(all(metrics.horizontalAdvance(line) <= row_hints.TOOLTIP_MAX_WIDTH for line in lines))

    def test_a_changed_row_is_marked_counted_and_unlocks_its_dependents(self):
        shop_row = self.card.config_widget_by_key["进入商店"]
        cards_row = self.card.config_widget_by_key[shop.BUY_CARDS]
        pill, count = getattr(shop_row, row_hints.PILL_ATTR), self.section("Safe Zone").count
        self.assertFalse(cards_row.isEnabled())
        shop_row.update_config(True)
        try:
            self.assertFalse(pill.isHidden())
            self.assertFalse(count.isHidden())
            self.assertIn(sections.CHANGED.format(1), count.text())
            self.assertTrue(cards_row.isEnabled())
        finally:
            shop_row.update_config(False)
        self.assertTrue(pill.isHidden())
        self.assertTrue(count.isHidden())

    def test_the_season_list_narrows_to_what_the_chosen_codex_can_carry(self):
        # A season the Codex cannot carry never matches, and a stale one left saved would be hunted with every merge.
        codex_row = self.card.config_widget_by_key[zero_system.CODEX]
        season_row = self.card.config_widget_by_key[zero_system.CODEX_SEASON]
        chaos = "The Kaleidoscope Hatchery"
        tied = zero_system.CHAOS_SEASON[chaos]
        season_row.update_config(next(season for season in zero_system.SEASONS if season != tied))
        codex_row.update_config(chaos)
        try:
            self.assertEqual([zero_system.ANY, tied], season_row.options)
            self.assertEqual(len(season_row.options), season_row.combo_box.count())
            self.assertEqual(zero_system.ANY, self.card.config.get(zero_system.CODEX_SEASON))
        finally:
            codex_row.update_config(zero_system.ANY)
        self.assertEqual(zero_system.SEASON_OPTIONS, season_row.options)


class TestSettingsForm(unittest.TestCase):
    """The patches on the real settings form and Settings page, whose squeezed rows a stand-in could not show."""

    @classmethod
    def setUpClass(cls):
        # Offscreen has to be chosen before `QApplication` exists.
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from ok import og
        from ok.util.config import Config
        from ok.util.GlobalConfig import GlobalConfig, register_basic_options, register_notification_options

        cls.qt_app = QApplication.instance() or QApplication([])
        og.app = EchoApp()
        cls.config_class = Config
        cls.folder = tempfile.TemporaryDirectory()
        cls.config_form = import_ui("tasks.config_form", "ConfigForm")
        cls.list_editor = import_ui("tasks.config_editors", "ListEditor")
        with mock.patch.object(Config, "config_folder", cls.folder.name):
            cls.global_config = GlobalConfig(None)
            register_basic_options(cls.global_config)
            register_notification_options(cls.global_config)
            for section, keys in forms.HIDDEN_SETTINGS.items():
                for key in keys:
                    cls.global_config.get_config(section)[key] = True
            with mock.patch.object(og, "global_config", cls.global_config, create=True):
                forms.apply()
            forms.hide_settings(cls.global_config)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_a_long_description_gets_its_full_height_and_no_more(self):
        # Too short cuts the text off, which is what the form's alignment did. Too tall would spread a short form down the page.
        default = {"long": False, "short": False}
        config = self.config_class("rows", default, folder=self.folder.name)
        form = self.config_form(None, config, default, {"long": "word " * 150, "short": "A line."}, {})
        form.resize(480, 3000)
        form.show()
        self.qt_app.processEvents()
        for row in form.config_widgets:
            with self.subTest(row.key):
                self.assertEqual(row.layout().totalHeightForWidth(row.width()), row.height())

    def test_a_list_row_keeps_its_value_under_the_text_and_only_a_button_on_the_right(self):
        # The wide value column is what left a list row's description a sliver of the row.
        config = self.config_class("lists", {"items": []}, folder=self.folder.name)
        row = self.list_editor({}, config, "items")
        row.resize(640, 200)
        row.show()
        self.qt_app.processEvents()
        self.assertTrue(row.list_label.isHidden(), "an empty list leaves a blank line")
        self.assertEqual(row.modify_button.width(), row.control.width())
        config["items"] = ["Strike"]
        row.update_value()
        self.assertFalse(row.list_label.isHidden())
        self.assertGreater(row._row_layout.itemAt(0).layout().indexOf(row.list_label), 0)

    def test_hidden_settings_are_off_and_gone_from_the_page(self):
        # A hidden switch saved on would keep messaging an app, or serving MCP, with nothing on screen to stop it.
        for section, keys in forms.HIDDEN_SETTINGS.items():
            option, saved = self.global_config.config_options[section], self.global_config.get_config(section)
            form = self.config_form(None, saved, option.default_config, option.config_description, option.config_type)
            shown = {row.key for row in form.config_widgets}
            self.assertTrue(shown, section)
            for key in keys:
                with self.subTest(key):
                    self.assertFalse(saved[key])
                    self.assertNotIn(key, shown)

    def test_ok_scripts_own_mcp_server_stays_off(self):
        """ok-script serves its MCP when the config or the Settings switch says so, and its tools run any Python in the bot."""
        from ok.util.GlobalConfig import ENABLE_MCP_SERVER, basic_options
        from src.config import config

        self.assertIs(False, config["mcp"]["enabled"])
        self.assertIn(ENABLE_MCP_SERVER, forms.HIDDEN_SETTINGS[basic_options.name])


class TestReshape(unittest.TestCase):

    def test_game_language_defaults_to_english(self):
        task = reshaped()
        self.assertEqual("English", task.default_config["游戏语言"])
        self.assertIn("English", task.config_type["游戏语言"]["options"])

    def test_entity_settings_become_pick_lists(self):
        """Typing an entity name by hand is how a config silently stops matching."""
        task = reshaped()
        for key, roster in (("移除卡牌列表", CARDS), ("装备1号位优先级", EQUIPMENT), ("主战员优先级", COMBATANTS)):
            with self.subTest(key=key):
                self.assertEqual(roster, task.config_type[key]["options_available"])
                self.assertEqual([], task.default_config[key], "Chinese defaults cannot match English OCR")

    def test_the_farmed_combatant_can_be_left_unset(self):
        """Upstream skips the Combatants screen for an empty name, and binds whichever name the value is a substring of."""
        task = reshaped()
        opt_out = task.config_type[overrides.FARMED_COMBATANT]["options"][0]
        self.assertEqual(overrides.NO_COMBATANT, opt_out)
        self.assertEqual(opt_out, task.default_config[overrides.FARMED_COMBATANT], "a fresh config favours no one")
        self.assertTrue(opt_out, "an empty opt-out would stop the team being read")
        self.assertEqual([], [name for name in COMBATANTS if opt_out in name or name in opt_out])

    def test_forced_defaults_are_still_declared_upstream(self):
        """A renamed key would leave upstream's default in place with nothing to say so - for the shop, paying Credits to reroll."""
        declared = mode_setting_keys()
        for key, value in overrides.FORCED_DEFAULTS.items():
            with self.subTest(key=key):
                self.assertIn(key, declared)
                self.assertEqual(value, reshaped({key: None}).default_config[key])

    def test_saves_are_kept_by_default(self):
        """Upstream's default deletes every stored save worth 62000 TB or less after a run."""
        self.assertEqual(0, reshaped({"保留大于多少TB的存档": 62000}).default_config["保留大于多少TB的存档"])

    def test_mental_breakdown_heal_starts_off(self):
        """Healing spends a Communication Pass or gold, so a fresh install leaves it to the user."""
        self.assertIs(False, reshaped({"治疗崩溃": True}).default_config["治疗崩溃"])

    def test_number_ranges_are_still_declared_upstream(self):
        """A renamed key would put back ok-script's floor of 1 - the save threshold could no longer reach 0 to keep every save."""
        declared = mode_setting_keys()
        for key, bounds in overrides.NUMBER_RANGES.items():
            with self.subTest(key=key):
                self.assertIn(key, declared)
                self.assertEqual(bounds, reshaped({key: 1}).config_type[key])
        self.assertEqual(0, overrides.NUMBER_RANGES["保留大于多少TB的存档"]["min"])

    def test_route_priority_keeps_its_canonical_values(self):
        """Route values are internal labels built from template feature names, never text read off the screen.

        `recognize_map_connections` maps `enemy_in_map` to `小怪`, so translating the stored value would stop
        the route search matching. Only the display is translated, through `ok.po`.
        """
        task = reshaped()
        self.assertEqual(overrides.ROUTE_NODES, task.default_config["路线优先级"])
        self.assertEqual(overrides.ROUTE_NODES, task.config_type["路线优先级"]["options_available"])

    def test_subsequence_settings_stay_free_text(self):
        """Preferred Epiphany Keywords matches fragments of a card's name and description, so a fixed list would break it."""
        self.assertNotIn("闪光优先级", reshaped().config_type)

    def test_long_string_defaults_declare_a_line_edit(self):
        """The widget is chosen from the default's length, and over 16 characters silently becomes a text box."""
        task = reshaped()
        for key, value in task.default_config.items():
            if isinstance(value, str) and len(value) > MAX_LINE_EDIT_DEFAULT:
                with self.subTest(key=key):
                    self.assertEqual("line_edit", task.config_type.get(key, {}).get("type"),
                                     f"'{key}' defaults to {len(value)} characters and needs an explicit line_edit")

    def test_instructions_are_cleared_only_for_our_modes(self):
        """Upstream leaves ok-script's scaffold placeholder here, but the framework's own tasks are not ours."""
        self.assertIsNone(reshaped().instructions)

        framework_task = FakeTask()
        framework_task.is_custom = False
        overrides.reshape(framework_task)
        self.assertEqual("placeholder", framework_task.instructions)

    def test_the_migration_stamp_is_declared_as_a_default(self):
        """`Config` drops any saved key it does not know about, which would lose the stamp.

        Without this the migration re-seeds the user's settings on every single launch, because the stamp it
        wrote is discarded the moment `Config` rebuilds the file.
        """
        task = reshaped()
        self.assertEqual(overrides.SETTINGS_VERSION, task.default_config.get(overrides.VERSION_KEY))
        self.assertTrue(overrides.VERSION_KEY.startswith("_"), "the stamp must stay out of the settings UI")

    def test_every_mode_setting_has_help_text(self):
        """A setting with no description reads as a bare label, which is how `领取奖励(只使用验证卡)` shipped.

        Upstream writes a few descriptions itself, in Chinese, and those reach the user through `ok.po`. The
        rest are this fork's to supply, so a setting upstream adds later shows up here rather than in the GUI.
        """
        # `overrides.DESCRIPTIONS` is the settings help text. The bare `DESCRIPTIONS` here is card effects.
        described = set(overrides.DESCRIPTIONS) | upstream_described()
        bare = sorted(key for key in mode_setting_keys() - {upload.ROW_KEY, *overrides.DROPPED} if key not in described and not key.startswith("_"))
        self.assertEqual([], bare, f"these settings would render with no help text: {bare}")

    def test_help_text_uses_the_client_s_own_terms(self):
        """Every one of these was a term I invented that the Global client does not use.

        They keep coming back because the Chinese reads literally: `旅行券` really is "travel ticket" and
        `验证卡` really is "verification card". The client says Communication Pass and Loot Certification
        Card, and the shop is Dellang, never Derang.
        """
        wrong = ("travel voucher", "travel ticket", "verification card", "derang shop", "mask card", "flash")
        for key, help_text in overrides.DESCRIPTIONS.items():
            for term in wrong:
                with self.subTest(key=key, term=term):
                    self.assertNotIn(term, help_text.casefold(), f"'{key}' uses a term the client does not")

    def test_descriptions_are_english(self):
        task = reshaped()
        self.assertTrue(task.config_description, "no descriptions were applied")
        for key, text in task.config_description.items():
            with self.subTest(key=key):
                self.assertFalse(any("一" <= ch <= "鿿" for ch in text), f"'{key}' description has Chinese")


class TestMigration(unittest.TestCase):
    """The saved config is re-seeded exactly once, by version stamp rather than by inspecting the values."""

    def run_migration(self, saved):
        """Run the migration against a throwaway config folder.

        Args:
            saved: The config dict to write before migrating.

        Returns:
            The config dict as it stands afterwards.
        """
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "FakeTask.json"
            path.write_text(json.dumps(saved), encoding="utf-8")
            with mock.patch.object(overrides, "get_relative_path", return_value=str(path)):
                overrides.migrate_saved_config(FakeTask())
            return json.loads(path.read_text(encoding="utf-8"))

    def test_upstream_values_are_dropped_once(self):
        result = self.run_migration({"刷存档主战员": "海德玛丽", "任务优先级": ["复制"], "面具卡牌刻印": "自身攻击"})
        self.assertNotIn("刷存档主战员", result)
        self.assertNotIn("任务优先级", result)
        self.assertNotIn("面具卡牌刻印", result)
        self.assertEqual(overrides.SETTINGS_VERSION, result[overrides.VERSION_KEY])

    def test_route_priority_survives(self):
        """Route Priority is supposed to hold Chinese, so the migration must leave it alone."""
        result = self.run_migration({"路线优先级": ["休息", "事件"]})
        self.assertEqual(["休息", "事件"], result["路线优先级"])

    def test_a_stamped_config_is_left_alone(self):
        """Without the stamp this would wipe the user's settings on every launch."""
        saved = {overrides.VERSION_KEY: overrides.SETTINGS_VERSION, "移除卡牌列表": ["Sword Curtain"]}
        self.assertEqual(saved, self.run_migration(saved))

    def test_unmanaged_settings_survive(self):
        """Only the settings this module re-shapes are its to clear."""
        result = self.run_migration({"几轮后停止(0为不停止)": 5})
        self.assertEqual(5, result["几轮后停止(0为不停止)"])

    def test_a_saved_combatants_to_deploy_list_is_dropped_and_the_sortie_run_settings_seed(self):
        # Drafted Combatant replaced the list, and `Config` keeps only what the re-shaped defaults declare.
        from ok.util.config import Config

        task = reshaped({key: [] for key in declared_keys("SortieMode")})
        self.assertNotIn("出战主战员优先级", task.default_config)
        with tempfile.TemporaryDirectory() as folder:
            saved = {overrides.VERSION_KEY: overrides.SETTINGS_VERSION, "出战主战员优先级": ["海德玛丽", "九"]}
            (Path(folder) / "SortieMode.json").write_text(json.dumps(saved), encoding="utf-8")
            config = dict(Config("SortieMode", task.default_config, folder=folder))
        self.assertNotIn("出战主战员优先级", config)
        self.assertEqual({overrides.SORTIE_LEVEL: overrides.KEEP_LEVEL, overrides.HARDCORE: False, overrides.RISK_PICKS: [],
                          overrides.DRAFTED_COMBATANT: overrides.AUTO_DRAFT},
                         {key: config[key] for key in (overrides.SORTIE_LEVEL, overrides.HARDCORE, overrides.RISK_PICKS, overrides.DRAFTED_COMBATANT)})

    def test_a_renamed_switch_keeps_its_saved_value(self):
        """`Config` drops a key it does not declare, so the old name's False would come back as the new name's default True."""
        for why, stamp in (("before the re-seed", {}), ("already stamped", {overrides.VERSION_KEY: overrides.SETTINGS_VERSION})):
            with self.subTest(why):
                result = self.run_migration({**stamp, shop.OLD_BUY_CARDS: False})
                self.assertNotIn(shop.OLD_BUY_CARDS, result)
                self.assertIs(False, result[shop.BUY_CARDS])

    def test_a_saved_old_risk_modifier_name_migrates_in_place_and_matches_the_form_options(self):
        old = "On Ravage, unable to gain AP"
        new = "On Ravage by allies, unable to gain AP"
        other = "Decrease Turn Draw by 1"
        sortie = reshaped({key: [] for key in declared_keys("SortieMode")})
        available = sortie.config_type[overrides.RISK_PICKS]["options_available"]
        # Saved old name becomes the new name and survives ok-script's ListEditor options filter.
        saved = {overrides.VERSION_KEY: overrides.SETTINGS_VERSION, "几轮后停止(0为不停止)": 4, overrides.RISK_PICKS: [old]}
        result = self.run_migration(saved)
        self.assertEqual([new], result[overrides.RISK_PICKS])
        self.assertTrue(all(item in available for item in result[overrides.RISK_PICKS]))
        self.assertEqual(4, result["几轮后停止(0为不停止)"])
        self.assertEqual(overrides.SETTINGS_VERSION, result[overrides.VERSION_KEY])
        # Old and new saved together collapse to one new name at the first one's position.
        for picks, expected in (
            ([old, other, new], [new, other]),
            ([new, other, old], [new, other]),
            ([other, old, new], [other, new]),
        ):
            with self.subTest(picks=picks):
                migrated = self.run_migration({overrides.VERSION_KEY: overrides.SETTINGS_VERSION, overrides.RISK_PICKS: picks})
                self.assertEqual(expected, migrated[overrides.RISK_PICKS])
        # An unknown saved name stays as written (ok-script's row drops it as today).
        unknown = {overrides.VERSION_KEY: overrides.SETTINGS_VERSION, overrides.RISK_PICKS: ["Unknown obsolete modifier"]}
        self.assertEqual(unknown, self.run_migration(unknown))

    def test_current_risk_modifier_names_do_not_rewrite_the_config_file(self):
        new = "On Ravage by allies, unable to gain AP"
        saved = {overrides.VERSION_KEY: overrides.SETTINGS_VERSION, overrides.RISK_PICKS: [new]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "FakeTask.json"
            path.write_text(json.dumps(saved), encoding="utf-8")
            with mock.patch.object(overrides, "get_relative_path", return_value=str(path)), \
                    mock.patch.object(overrides, "write_json_file", wraps=overrides.write_json_file) as writer:
                overrides.migrate_saved_config(FakeTask())
            self.assertEqual(0, writer.call_count)
            self.assertEqual(saved, json.loads(path.read_text(encoding="utf-8")))


class TestPicker(unittest.TestCase):
    """Which rosters get the virtualized option list. How it behaves is covered by `TestOptionPicker`."""

    def test_the_fallback_threshold_still_matches_the_framework(self):
        """`apply()` falls back to a local copy of this number, so drift would change which rosters qualify.

        This also catches an upstream rename: the constant would resolve to None and the comparison would fail.
        """
        self.assertEqual(SEARCH_THRESHOLD, picker.FALLBACK_THRESHOLD)

    def test_only_long_rosters_are_virtualized(self):
        """Upstream builds one real PushButton per option, which costs seconds at the sizes this fork ships."""
        rosters = (("CARDS", CARDS, True), ("EQUIPMENT", EQUIPMENT, True), ("COMBATANTS", COMBATANTS, True),
                   ("ROUTE_NODES", overrides.ROUTE_NODES, False), ("free text", None, False))
        for name, roster, expected in rosters:
            with self.subTest(roster=name):
                self.assertEqual(expected, picker.wants_option_list(roster, SEARCH_THRESHOLD))


class TestCatalogSeparation(unittest.TestCase):

    def test_ocr_catalog_holds_no_entity_names(self):
        """`ocr.po` rewrites English into Chinese, so an entity name there would stop card matching entirely.

        Entity names must reach the handlers as the English the OCR read, because the user's config is English
        too. Only fixed UI anchors belong in that catalog.
        """
        for entry in polib.pofile(str(OCR_PO)):
            if entry.msgid and entry.msgid not in REVIEWED_COLLISIONS:
                with self.subTest(msgid=entry.msgid):
                    self.assertNotIn(entry.msgid, ENTITY_NAMES, f"'{entry.msgid}' is an entity name")

    def test_every_reviewed_collision_is_still_real(self):
        """Drop an entry from the allowlist once it stops colliding, so the list stays a record of live tradeoffs."""
        catalog = {e.msgid for e in polib.pofile(str(OCR_PO)) if e.msgid}
        for word in REVIEWED_COLLISIONS:
            with self.subTest(word=word):
                self.assertIn(word, catalog, f"'{word}' is no longer in ocr.po, remove it from the allowlist")
                self.assertIn(word, ENTITY_NAMES, f"'{word}' no longer collides with an entity name, remove it")


if __name__ == "__main__":
    unittest.main()
