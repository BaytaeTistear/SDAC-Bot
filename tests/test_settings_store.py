import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from settings_store import (
    COPY_NOTE_KEY,
    has_unsaved_changes,
    load_settings,
    mark_saved,
    merge_changes,
    read_settings,
    refresh_in_place,
    replace_settings_from_file,
    save_settings,
    settings_version,
    write_settings_copy,
)


class SettingsStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_file = self.root / "sdac.db"
        self.config_file = self.root / "config.json"

    def tearDown(self):
        self.temp.cleanup()

    def connect(self):
        connection = sqlite3.connect(self.db_file, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def load(self):
        connection = self.connect()
        try:
            data = load_settings(connection, self.config_file)
            connection.commit()
            return data
        finally:
            connection.close()

    def save(self, data):
        connection = self.connect()
        try:
            changed = save_settings(connection, data)
            connection.commit()
            return changed
        finally:
            connection.close()

    def stored(self):
        connection = self.connect()
        try:
            return read_settings(connection)
        finally:
            connection.close()

    def test_config_file_is_imported_once(self):
        self.config_file.write_text(json.dumps({
            "limits": {"max_text_length": 900},
            "guilds": {"111": {"guild_name": "Alpha", "categories": {"art": {}}}, "222": {}},
        }), encoding="utf-8")
        data = self.load()
        self.assertEqual(data["limits"], {"max_text_length": 900})
        self.assertEqual(data["guilds"]["111"]["guild_name"], "Alpha")
        self.assertEqual(data["guilds"]["222"], {})

        # Later edits to the file are ignored: the database is the source.
        self.config_file.write_text(json.dumps({"limits": {"max_text_length": 1}, "guilds": {}}), encoding="utf-8")
        self.assertEqual(self.load()["limits"], {"max_text_length": 900})

    def test_missing_config_file_starts_empty(self):
        self.assertEqual(self.load(), {"guilds": {}})
        self.config_file.write_text(json.dumps({"limits": {"x": 1}}), encoding="utf-8")
        self.assertEqual(self.load(), {"guilds": {}})

    def test_bot_and_website_saves_do_not_overwrite_each_other(self):
        self.save({"limits": {"a": 1}, "guilds": {"111": {"guild_name": "Alpha", "submit_channel": None}}})
        bot = self.load()
        website = self.load()

        website["guilds"]["111"]["submit_channel"] = 555
        website["guilds"]["222"] = {"guild_name": "Beta"}
        self.assertTrue(self.save(website))

        # The bot still holds its old copy and changes something else.
        bot["limits"]["b"] = 2
        self.assertTrue(self.save(bot))

        stored = self.stored()
        self.assertEqual(stored["guilds"]["111"]["submit_channel"], 555)
        self.assertEqual(stored["guilds"]["222"], {"guild_name": "Beta"})
        self.assertEqual(stored["limits"], {"a": 1, "b": 2})
        # Saving refreshes the caller's copy too.
        self.assertEqual(bot["guilds"]["111"]["submit_channel"], 555)

    def test_deleting_a_setting_and_a_server(self):
        self.save({"guilds": {"111": {"categories": {"art": {}}, "guild_name": "A"}, "222": {"guild_name": "B"}}})
        data = self.load()
        del data["guilds"]["111"]["categories"]
        del data["guilds"]["222"]
        self.save(data)
        self.assertEqual(self.stored()["guilds"], {"111": {"guild_name": "A"}})

    def test_same_setting_changed_twice_keeps_latest_save(self):
        self.save({"guilds": {"111": {"guild_name": "A"}}})
        first = self.load()
        second = self.load()
        first["guilds"]["111"]["guild_name"] = "First"
        second["guilds"]["111"]["guild_name"] = "Second"
        self.save(first)
        self.save(second)
        self.assertEqual(self.stored()["guilds"]["111"]["guild_name"], "Second")

    def test_merge_changes_merges_nested_dictionaries(self):
        base = {"a": 1, "b": 1}
        self.assertEqual(merge_changes(base, {"a": 2, "b": 1}, {"a": 1, "b": 3}), {"a": 2, "b": 3})

    def test_unchanged_save_writes_nothing(self):
        self.save({"guilds": {"111": {"guild_name": "A"}}})
        connection = self.connect()
        version = settings_version(connection)
        connection.close()
        data = self.load()
        self.assertFalse(self.save(data))
        connection = self.connect()
        self.assertEqual(settings_version(connection), version)
        connection.close()

    def test_unchanged_save_does_not_wait_for_another_write(self):
        self.save({"guilds": {"111": {"guild_name": "A"}}})
        data = self.load()
        busy = self.connect()
        busy.execute("BEGIN IMMEDIATE")
        busy.execute("UPDATE app_settings SET updated_at = updated_at")
        try:
            connection = sqlite3.connect(self.db_file, timeout=0.2)
            connection.row_factory = sqlite3.Row
            try:
                self.assertFalse(save_settings(connection, data))
            finally:
                connection.close()
        finally:
            busy.rollback()
            busy.close()

    def test_unsaved_changes_and_refresh_in_place(self):
        self.save({"guilds": {"111": {"categories": {"art": {}}}}})
        data = self.load()
        categories = data["guilds"]["111"]["categories"]
        self.assertFalse(has_unsaved_changes(data))
        data["guilds"]["111"]["guild_name"] = "Pending"
        self.assertTrue(has_unsaved_changes(data))
        mark_saved(data)
        self.assertFalse(has_unsaved_changes(data))

        refresh_in_place(data, {"guilds": {"111": {"categories": {"art": {}, "music": {}}}}})
        self.assertIs(data["guilds"]["111"]["categories"], categories)
        self.assertIn("music", categories)
        self.assertNotIn("guild_name", data["guilds"]["111"])

    def test_read_only_copy_and_restore_from_file(self):
        self.save({"limits": {"a": 1}, "guilds": {}})
        write_settings_copy(self.stored(), self.config_file)
        copy = json.loads(self.config_file.read_text(encoding="utf-8"))
        self.assertIn(COPY_NOTE_KEY, copy)
        self.assertEqual(copy["limits"], {"a": 1})

        backup = self.root / "backup.json"
        backup.write_text(json.dumps({"limits": {"z": 9}, "guilds": {"333": {"guild_name": "C"}}}), encoding="utf-8")
        connection = self.connect()
        replace_settings_from_file(connection, backup)
        connection.commit()
        connection.close()
        self.assertEqual(self.stored(), {"limits": {"z": 9}, "guilds": {"333": {"guild_name": "C"}}})

        # The copy's note is never stored as a setting.
        connection = self.connect()
        replace_settings_from_file(connection, self.config_file)
        connection.commit()
        connection.close()
        self.assertNotIn(COPY_NOTE_KEY, self.stored())


if __name__ == "__main__":
    unittest.main()
