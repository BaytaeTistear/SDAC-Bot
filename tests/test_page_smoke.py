"""Load every page of the website, signed out and as the site owner.

The list of pages comes from the website's own route table, so a new page is
covered the moment it exists. A page passes when it answers without a server
error (below 500) and, if it is HTML, its template rendered completely.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.site_owner import ensure_site_owner


# Pages that leave the site, sign out, or start a sign-in with another service:
# loading them proves nothing about templates and would end the test session.
SKIPPED = {
    "/account/logout",
    "/admin/logout",
    "/account/oauth/start",
    "/account/oauth/callback",
    "/admin/oauth/start",
    "/admin/oauth/callback",
    "/account/anilist/start",
    "/account/anilist/callback",
    "/account/mal/start",
    "/account/mal/callback",
    "/account/discord/refresh",
    "/app/login/complete",
}

CONFIG = {"guilds": {"111": {
    "guild_name": "Smoke Server",
    "features": {"public_gallery": True, "cross_server_gallery": True, "levels": True, "event_log": True},
    "categories": {"screenshots": "1234567890"},
}}}


def page_routes(app):
    return sorted({
        rule.rule
        for rule in app.url_map.iter_rules()
        if "GET" in rule.methods and not rule.arguments and rule.rule not in SKIPPED
    })


class PageSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import dashboard

        cls.dashboard = dashboard
        cls.folder = tempfile.TemporaryDirectory()
        root = Path(cls.folder.name)
        (root / "media").mkdir()
        (root / "config.json").write_text(json.dumps(CONFIG), encoding="utf-8")
        cls.original_db_file = dashboard.DB_FILE
        dashboard.DB_FILE = root / "smoke.db"
        cls.patches = [
            mock.patch.object(dashboard, "MEDIA_DIR", root / "media"),
            mock.patch.object(dashboard, "load_config", return_value=json.loads(json.dumps(CONFIG))),
        ]
        for patch in cls.patches:
            patch.start()
        dashboard.clear_runtime_caches()
        dashboard.initialize_database()
        ensure_site_owner(dashboard)

    @classmethod
    def tearDownClass(cls):
        for patch in reversed(cls.patches):
            patch.stop()
        cls.dashboard.DB_FILE = cls.original_db_file
        cls.dashboard.clear_runtime_caches()
        cls.folder.cleanup()

    def owner_client(self):
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["sdac_account_username"] = "baytae"
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "baytae"
            session["csrf_token"] = "smoke-csrf"
        return client

    def sweep(self, client):
        failures = []
        routes = page_routes(self.dashboard.app)
        self.assertGreater(len(routes), 100, "the route table looks wrong")
        for route in routes:
            self.dashboard.app.extensions["sana_feed_limiter"].reset()
            try:
                response = client.get(route)
            except Exception as error:  # a crash is a failure, not a test error
                failures.append(f"{route}: raised {type(error).__name__}: {error}")
                continue
            if response.status_code >= 500:
                failures.append(f"{route}: {response.status_code}")
            elif response.mimetype == "text/html" and response.status_code == 200:
                body = response.get_data(as_text=True)
                if "{{" in body and "}}" in body and "<script" not in body.split("{{", 1)[0][-2000:]:
                    # Leftover template markers outside scripts mean a page
                    # was rendered as plain text by mistake.
                    if "{{ " in body and " }}" in body:
                        failures.append(f"{route}: template markers left in the page")
                if "</html>" not in body.lower():
                    failures.append(f"{route}: page ends early")
            response.close()
        return failures

    def test_every_page_loads_for_the_site_owner(self):
        self.assertEqual(self.sweep(self.owner_client()), [])

    def test_every_page_loads_signed_out(self):
        self.assertEqual(self.sweep(self.dashboard.app.test_client()), [])

    def test_admin_pages_need_a_sign_in(self):
        client = self.dashboard.app.test_client()
        open_admin_pages = []
        for route in page_routes(self.dashboard.app):
            if not route.startswith("/admin") or route in {"/admin/login"}:
                continue
            response = client.get(route)
            if response.status_code == 200:
                open_admin_pages.append(route)
            response.close()
        self.assertEqual(open_admin_pages, [])

    def test_the_old_admin_key_alone_opens_nothing(self):
        """SDAC_ADMIN_KEY no longer grants anything by itself: with the key
        but no staff sign-in, admin pages still send visitors to sign in."""
        client = self.dashboard.app.test_client()
        with mock.patch.object(self.dashboard, "ADMIN_KEY", "old-shared-key"):
            for route in ("/admin", "/admin/settings", "/admin/users", "/admin/custom-pages"):
                response = client.get(f"{route}?key=old-shared-key")
                self.assertNotEqual(response.status_code, 200, route)
                self.assertNotIn(b"Sign out", response.data, route)
                response.close()
        with self.dashboard.app.test_request_context("/admin?key=wrong"), \
                mock.patch.object(self.dashboard, "ADMIN_KEY", "old-shared-key"):
            self.assertFalse(self.dashboard.has_valid_key())


if __name__ == "__main__":
    unittest.main()
