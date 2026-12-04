import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import dashboard
from tests.site_owner import ensure_site_owner

ROOT = Path(__file__).resolve().parents[1]

try:
    from pyflakes import api as pyflakes_api
    from pyflakes import messages as pyflakes_messages
    from pyflakes import reporter as pyflakes_reporter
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
        for path in sorted(ROOT.glob("*.py")):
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


if __name__ == "__main__":
    unittest.main()
