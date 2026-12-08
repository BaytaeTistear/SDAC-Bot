import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

from tests.bot_source import ROOT, bot_part_files, class_source, combined_bot_source


class BotPartFileTests(unittest.TestCase):
    """bot.py is split into part files that it runs in its own namespace."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        cls.tmp.close()
        os.environ["SDAC_DB_FILE"] = cls.tmp.name
        import bot

        cls.bot = bot

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(cls.tmp.name)
        except OSError:
            pass

    def test_every_part_is_loaded_once_and_exists(self):
        parts = bot_part_files()
        self.assertGreaterEqual(len(parts), 10)
        self.assertEqual(len(parts), len(set(parts)))
        for name in parts:
            self.assertTrue((ROOT / name).is_file(), name)
            self.assertTrue((ROOT / "server" / name).is_file(), f"server/{name}")
        on_disk = {path.name for path in ROOT.glob("bot_*.py")} - {"bot_constants.py"}
        self.assertEqual(on_disk, set(parts), "a bot_*.py file is not loaded by bot.py")

    def test_parts_are_in_every_install_update_and_release_list(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            import release_readiness
        finally:
            sys.path.pop(0)
        lists = [ROOT / relative for relative in release_readiness.PACKAGE_FILES]
        for name in bot_part_files():
            self.assertIn(name, release_readiness.CORE_PYTHON_FILES)
            self.assertIn(name, release_readiness.MIRRORED_FILES)
            for path in lists:
                self.assertIn(name, path.read_text(encoding="utf-8"), f"{name} missing from {path.relative_to(ROOT)}")

    def test_parts_define_names_on_the_bot_module(self):
        bot = self.bot
        self.assertTrue(bot.rank.callback.__code__.co_filename.endswith("bot_level_commands.py"))
        self.assertTrue(bot.submit.callback.__code__.co_filename.endswith("bot_submit_commands.py"))
        self.assertIs(bot.tree.get_command("rank"), bot.rank)
        self.assertEqual(bot.SDACHubView.__module__, bot.__name__)
        self.assertIn("class SDACHubView", class_source(bot.SDACHubView))

    def test_parts_are_not_separate_modules(self):
        for name in bot_part_files():
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# Part of bot.py"), name)
            self.assertNotIn(name[:-3], sys.modules, f"{name} was imported as a module")

    def test_website_command_audit_reads_the_parts(self):
        import dashboard

        _, names, _ = dashboard.command_cleanup_audit_rows()
        declared = set(re.findall(r'@tree\.command\(name="([^"]+)"', combined_bot_source()))
        self.assertEqual(set(names), declared)
        self.assertTrue({"sana", "submit", "rank", "xp", "rankcolor"} <= set(names))


if __name__ == "__main__":
    unittest.main()
