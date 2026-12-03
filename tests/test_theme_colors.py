import json
import tempfile
import unittest
from pathlib import Path

import dashboard
from tests.site_owner import ensure_site_owner


class ThemeColorTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="sdac-theme-")
        root = Path(self.temp_dir.name)
        self.original_db_file = dashboard.DB_FILE
        self.original_config_file = dashboard.CONFIG_FILE
        dashboard.DB_FILE = root / "theme.db"
        dashboard.CONFIG_FILE = root / "config.json"
        dashboard.CONFIG_FILE.write_text(json.dumps({"guilds": {}}), encoding="utf-8")
        dashboard.initialize_database()
        ensure_site_owner(dashboard, "site-owner")
        self.client = dashboard.app.test_client()
        with self.client.session_transaction() as session:
            session["sdac_account_username"] = "site-owner"
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "site-owner"
            session["csrf_token"] = "token"

    def tearDown(self):
        dashboard.DB_FILE = self.original_db_file
        dashboard.CONFIG_FILE = self.original_config_file
        self.temp_dir.cleanup()

    def save_theme(self, **colors):
        data = {"csrf_token": "token", "key": dashboard.ADMIN_KEY}
        for key in dashboard.THEME_COLOR_KEYS:
            data[key] = dashboard.DEFAULT_DASHBOARD_THEME[key]
        for key, color in colors.items():
            data[key] = color
            data[f"use_{key}"] = "1"
        response = self.client.post("/admin/theme", data=data)
        self.assertEqual(response.status_code, 302)

    def page(self):
        response = self.client.get(f"/admin/theme?key={dashboard.ADMIN_KEY}")
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_no_colours_set_keeps_the_normal_look(self):
        self.assertEqual(dashboard.dashboard_theme()["overrides"], {})
        self.assertNotIn("sdac-theme-overrides", self.page())

    def test_old_saved_theme_at_defaults_counts_as_not_set(self):
        config = dashboard.load_config()
        config["dashboard_theme"] = dict(dashboard.DEFAULT_DASHBOARD_THEME, primary="#ff0000")
        dashboard.save_config(config)
        self.assertEqual(dashboard.dashboard_theme()["overrides"], {"primary": "#ff0000"})

    def test_ticked_colours_override_light_and_dark_mode(self):
        self.save_theme(primary="#ff0000", background="#101010", sidebar="#202020")
        theme = dashboard.dashboard_theme()
        self.assertEqual(theme["overrides"], {"primary": "#ff0000", "background": "#101010", "sidebar": "#202020"})
        page = self.page()
        self.assertIn("sdac-theme-overrides", page)
        self.assertIn("html.sdac-dark body.sdac-theme", page)
        self.assertIn("--ui-primary:#ff0000 !important", page)
        self.assertIn("--ui-bg:#101010 !important", page)
        self.assertIn(".sdac-sidebar{background:#202020 !important;}", page)
        self.assertNotIn("--ui-text:", page.split("sdac-theme-overrides", 1)[1].split("</style>", 1)[0])

    def test_unticking_a_colour_goes_back_to_the_page_colour(self):
        self.save_theme(primary="#ff0000", text="#eeeeee")
        self.save_theme(text="#eeeeee")
        self.assertEqual(dashboard.dashboard_theme()["overrides"], {"text": "#eeeeee"})
        self.save_theme()
        self.assertNotIn("sdac-theme-overrides", self.page())

    def test_theme_page_shows_tick_boxes(self):
        self.save_theme(accent="#00ff00")
        page = self.client.get(f"/admin/theme?key={dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertIn('name="use_accent" value="1" checked', page)
        self.assertIn('name="use_primary" value="1" >', page)


if __name__ == "__main__":
    unittest.main()
