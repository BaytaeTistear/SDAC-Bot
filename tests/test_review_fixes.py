import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dashboard
from tests.bot_source import bot_part_files, combined_bot_source
from tests.site_owner import ensure_site_owner

ROOT = Path(__file__).resolve().parents[1]

try:
    from pyflakes import api as pyflakes_api
    from pyflakes import messages as pyflakes_messages
except ImportError:  # optional: only the release machine has it
    pyflakes_api = None


class _CollectingReporter:
    def __init__(self):
        self.messages = []

    def unexpectedError(self, filename, message):
        self.messages.append(f"{filename}: {message}")

    def syntaxError(self, filename, message, lineno, offset, text):
        self.messages.append(f"{filename}:{lineno}: {message}")

    def flake(self, message):
        if isinstance(message, (pyflakes_messages.UndefinedName, pyflakes_messages.UndefinedLocal)):
            self.messages.append(str(message))


class NoUndefinedNamesTests(unittest.TestCase):
    """A name that doesn't exist only fails when that line runs (this is how
    /startlibrarygame and the Live Status page broke), so check them all."""

    @unittest.skipIf(pyflakes_api is None, "pyflakes is not installed")
    def test_no_undefined_names(self):
        reporter = _CollectingReporter()
        parts = set(bot_part_files())
        for path in sorted(ROOT.glob("*.py")):
            if path.name == "bot.py":
                # bot.py's part files only make sense together with bot.py
                pyflakes_api.check(combined_bot_source(), "bot.py with its part files", reporter)
            elif path.name not in parts:
                pyflakes_api.checkPath(str(path), reporter)
        self.assertEqual(reporter.messages, [])


class ReviewFixTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="sdac-review-")
        root = Path(self.temp_dir.name)
        self.original_db_file = dashboard.DB_FILE
        self.original_config_file = dashboard.CONFIG_FILE
        dashboard.DB_FILE = root / "review.db"
        dashboard.CONFIG_FILE = root / "config.json"
        dashboard.CONFIG_FILE.write_text(json.dumps({"guilds": {"111": {"guild_name": "Alpha"}}}), encoding="utf-8")
        dashboard.initialize_database()
        ensure_site_owner(dashboard, "site-owner")
        self.client = dashboard.app.test_client()
        with self.client.session_transaction() as session:
            session["sdac_account_username"] = "site-owner"
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "site-owner"

    def tearDown(self):
        dashboard.DB_FILE = self.original_db_file
        dashboard.CONFIG_FILE = self.original_config_file
        self.temp_dir.cleanup()

    def test_live_status_and_support_manifest_load(self):
        for path in ("/admin/live-status", "/admin/support-manifest.json"):
            response = self.client.get(f"{path}?key={dashboard.ADMIN_KEY}")
            self.assertEqual(response.status_code, 200, path)

    def test_theme_page_has_no_event_filters(self):
        page = self.client.get(f"/admin/theme?key={dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertNotIn('name="when"', page)

    def test_cookies_are_https_only_for_https_sites(self):
        cases = (
            ({"SANA_PUBLIC_URL": "https://example.test"}, True),
            ({"SANA_PUBLIC_URL": "http://localhost:5000"}, False),
            ({"SANA_PUBLIC_URL": "https://example.test", "SDAC_SECURE_COOKIES": "0"}, False),
            ({"SANA_PUBLIC_URL": "", "SDAC_SECURE_COOKIES": "1"}, True),
        )
        for env, expected in cases:
            base = {"SANA_PUBLIC_URL": "", "SDAC_PUBLIC_URL": "", "SANA_DASHBOARD_URL": "", "SDAC_DASHBOARD_URL": "",
                    "SANA_DOMAIN": "", "SDAC_DOMAIN": "", "SDAC_SECURE_COOKIES": ""}
            with mock.patch.dict(os.environ, {**base, **env}):
                self.assertEqual(dashboard.secure_cookies_wanted(), expected, env)

    def test_settings_are_read_once_per_page_and_copies_are_separate(self):
        opened = []
        original = dashboard.load_settings

        def counting_load(*args, **kwargs):
            opened.append(1)
            return original(*args, **kwargs)

        with dashboard.app.test_request_context("/"), mock.patch.object(dashboard, "load_settings", counting_load):
            first = dashboard.load_config()
            second = dashboard.load_config()
            first["guilds"]["111"]["guild_name"] = "Changed"
            self.assertEqual(second["guilds"]["111"]["guild_name"], "Alpha")
            self.assertEqual(len(opened), 1)

            # saving makes the next load read the database again
            dashboard.save_config(first)
            self.assertEqual(dashboard.load_config()["guilds"]["111"]["guild_name"], "Changed")
            self.assertEqual(len(opened), 2)

    def test_game_library_tags_are_kept(self):
        # a second function with the same name used to replace this one
        self.assertEqual(dashboard.parse_metadata_list("action, Comedy | action; drama"), ["action", "Comedy", "drama"])
        self.assertEqual(dashboard.parse_media_metadata_list('[{"name": "a.png"}, 3]'), [{"name": "a.png"}, {}])

    def test_rarely_used_pages_only_show_when_searched(self):
        page = self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertRegex(page, r'<a class="sdac-sidebar-link sdac-search-only" href="/admin/mobile-pass[^"]*" hidden>Mobile Pass</a>')
        self.assertNotIn('<a class="sdac-sidebar-link" href="/admin/mobile-pass', page)
        # the page itself still opens, and shows its own menu link while open
        page = self.client.get(f"/admin/mobile-pass?key={dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertIn('class="sdac-sidebar-link active sdac-search-only"', page)

    def test_users_are_listed_by_rank_then_name(self):
        from tests.test_roles_and_invites import add_account
        for name in ("zed", "amy", "bob"):
            add_account(name)
        with dashboard.database() as connection:
            dashboard.set_user_server_role(connection, "zed", "111", "admin")
            dashboard.set_user_server_role(connection, "bob", "111", "moderator")
            dashboard.set_user_server_role(connection, "amy", "111", "user")
        page = self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}").get_data(as_text=True)
        order = [page.index(f"{name}&#39;s role on Alpha") if f"{name}&#39;s" in page else page.index(f"{name}'s role on Alpha")
                 for name in ("zed", "bob", "amy")]
        self.assertEqual(order, sorted(order))


if __name__ == "__main__":
    unittest.main()
