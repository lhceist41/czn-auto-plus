"""Check that nothing this fork runs can send a config to upstream's pool."""

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import config  # noqa: E402
from src.en import upload  # noqa: E402


class FakeTask:
    """A mode, holding only the settings the patch edits."""

    def __init__(self):
        self.default_config = {upload.ROW_KEY: "", "游戏语言": ""}
        self.config_type = {upload.ROW_KEY: {"type": "button"}, "游戏语言": {"type": "drop_down"}}


class TestNoUpload(unittest.TestCase):

    def test_no_shipped_code_reaches_the_pool(self):
        """Upstream's uploader posted the config, the win rate and a machine id to a Supabase database."""
        # The installer packs both entry points beside the two folders (deploy.txt).
        paths = [REPO_ROOT / "main.py", REPO_ROOT / "main_debug.py"]
        for folder in ("ok_tasks", "src"):
            paths.extend((REPO_ROOT / folder).rglob("*.py"))
        for path in paths:
            with self.subTest(path=path.relative_to(REPO_ROOT).as_posix()):
                source = path.read_text(encoding="utf-8").lower()
                self.assertNotIn("supabase", source)
                self.assertNotIn("config_sync", source)

    def test_the_configuration_row_is_removed(self):
        # Popping only the form's half would leave the key in every saved config, and only the default's half would leave the buttons.
        task = FakeTask()
        upload.remove_config_row(task)
        self.assertEqual(({"游戏语言": ""}, ["游戏语言"]), (task.default_config, list(task.config_type)))

    def test_the_upload_setting_is_gone_from_the_settings_tab(self):
        names = [option.name for option in config["global_configs"]]
        self.assertNotIn("配置上传", names)
        self.assertEqual(["_game_language", "OCR设置", "auto_analysis", "Input Variance"], names)


if __name__ == "__main__":
    unittest.main()
