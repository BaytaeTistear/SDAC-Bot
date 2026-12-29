import os
import tempfile
import unittest
from unittest import mock

import dashboard_bot_servers as page
from tests.site_owner import ensure_site_owner


class FakeDiscord:
    def __init__(self, guilds, leave_error=""):
        self.guilds, self.leave_error, self.left = list(guilds), leave_error, []

    def __call__(self, method, path, payload=None):
        if method == "DELETE":
            if self.leave_error:
                return None, self.leave_error
            guild_id = path.rsplit("/", 1)[1]
            self.left.append(guild_id)
            self.guilds = [guild for guild in self.guilds if guild["id"] != guild_id]
            return {}, ""
        after = int(path.split("after=")[1])
        rows = sorted((guild for guild in self.guilds if int(guild["id"]) > after), key=lambda guild: int(guild["id"]))
        return rows[:page.PAGE_SIZE], ""


class ListTests(unittest.TestCase):
    def test_every_page_of_servers_is_read(self):
        discord = FakeDiscord({"id": str(number), "name": f"S{number}"} for number in range(1, 402))
        servers, error = page.bot_servers(discord)
        self.assertEqual((len({row["id"] for row in servers}), error), (401, ""))

    def test_discord_errors_are_passed_on(self):
        self.assertEqual(page.bot_servers(lambda *_args: (None, "No token.")), ([], "No token."))


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        cls.tmp.close()
        os.environ["SDAC_DB_FILE"] = cls.tmp.name
        import dashboard
        cls.dashboard = dashboard

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(cls.tmp.name)
        except OSError:
            pass

    def setUp(self):
        ensure_site_owner(self.dashboard)
        self.discord = FakeDiscord([{"id": "100", "name": "Club", "approximate_member_count": 1234},
                                    {"id": "200", "name": "<b>Other</b>"}])
        patch = mock.patch.object(self.dashboard, "hub_discord_api", lambda *args: self.discord(*args))
        patch.start()
        self.addCleanup(patch.stop)
        self.client = self.dashboard.app.test_client()

    def sign_in(self, role="bot_owner"):
        with self.client.session_transaction() as session:
            session.update(sdac_admin=True, sdac_admin_username="baytae", sdac_admin_role=role, csrf_token="t")

    def leave(self, guild_id="100", **form):
        return self.client.post(f"/admin/bot-servers/{guild_id}/leave", data=form)

    def test_only_full_site_access_can_open_or_remove(self):
        self.assertEqual(self.client.get("/admin/bot-servers").status_code, 302)
        self.sign_in()
        with mock.patch.object(self.dashboard, "has_admin_role", lambda role="moderator": role != "bot_owner"):
            self.assertEqual(self.client.get("/admin/bot-servers").status_code, 403)
            self.assertEqual(self.leave(csrf_token="t", sure="1").status_code, 403)
        self.assertEqual(self.discord.left, [])

    def test_lists_servers_and_asks_before_removing(self):
        self.sign_in()
        body = self.client.get("/admin/bot-servers").get_data(as_text=True)
        self.assertIn("1,234", body)
        self.assertIn("&lt;b&gt;Other&lt;/b&gt;", body)
        body = self.client.get("/admin/bot-servers?leave=100").get_data(as_text=True)
        self.assertIn("Remove Sana from Club?", body)
        self.assertEqual(self.discord.left, [])

    def test_needs_the_token_and_the_ticked_box(self):
        self.sign_in()
        self.assertGreaterEqual(self.leave(sure="1").status_code, 400)
        self.assertIn("Tick the box", self.leave(csrf_token="t").get_data(as_text=True))
        self.assertEqual(self.discord.left, [])

    def test_removes_the_bot_and_writes_the_audit_log(self):
        self.sign_in()
        response = self.leave(csrf_token="t", sure="1")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.discord.left, ["100"])
        with self.dashboard.database() as connection:
            row = connection.execute("SELECT guild_id, details FROM admin_audit_log WHERE action = 'bot_removed_from_guild' ORDER BY id DESC").fetchone()
        self.assertEqual(row[0], "100")
        self.assertIn("Club", row[1])
        self.assertEqual(self.leave(csrf_token="t", sure="1").status_code, 404)

    def test_says_so_when_discord_refuses(self):
        self.sign_in()
        self.discord.leave_error = "Discord API returned 500: oops"
        body = self.leave(csrf_token="t", sure="1").get_data(as_text=True)
        self.assertIn("couldn&#39;t leave Club", body)
        self.assertIn("oops", body)


if __name__ == "__main__":
    unittest.main()
