import asyncio
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import discord

import mod_alerts
from tests.site_owner import ensure_site_owner


def permissions(**flags):
    names = ("administrator", "manage_guild", "ban_members", "kick_members", "moderate_members", "manage_messages")
    return SimpleNamespace(**{name: flags.get(name, False) for name in names})


class FakeMember:
    def __init__(self, member_id, closed_dms=False, **flags):
        self.id = member_id
        self.bot = False
        self.guild_permissions = permissions(**flags)
        self.closed_dms = closed_dms
        self.sent = []

    async def send(self, **kwargs):
        if self.closed_dms:
            raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "Cannot send messages to this user")
        self.sent.append(kwargs["embed"])


class FakeGuild:
    def __init__(self, members):
        self.id = 1
        self.name = "SDAC"
        self.members = {member.id: member for member in members}

    def get_member(self, member_id):
        return self.members.get(member_id)


class ModAlertTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "alerts.db"

    def tearDown(self):
        self.folder.cleanup()

    @contextmanager
    def database(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def choose(self, user_id, *event_types):
        with self.database() as connection:
            return mod_alerts.set_alert_choices(connection, 1, user_id, event_types)

    def test_each_event_is_chosen_separately(self):
        self.assertEqual(self.choose(10, "member_timeout", "member_ban", "not_a_real_event"), ["member_ban", "member_timeout"])
        with self.database() as connection:
            self.assertEqual(mod_alerts.get_alert_choices(connection, 1, 10), ["member_ban", "member_timeout"])
            self.assertEqual(mod_alerts.alert_subscribers(connection, 1, "member_ban"), ["10"])
            self.assertEqual(mod_alerts.alert_subscribers(connection, 1, "member_kick"), [])
            self.assertEqual(mod_alerts.get_alert_choices(connection, 2, 10), [])

    def test_empty_choice_turns_alerts_off(self):
        self.choose(10, "member_ban")
        self.assertEqual(self.choose(10), [])
        with self.database() as connection:
            self.assertEqual(mod_alerts.alert_subscribers(connection, 1, "member_ban"), [])

    def test_every_event_has_a_hint_and_group(self):
        grouped = [event for _group, _title, events in mod_alerts.alert_groups() for event, _label, _hint in events]
        self.assertEqual(sorted(grouped), sorted(mod_alerts.ALERT_EVENT_TYPES))
        self.assertLessEqual(len(grouped), 25)  # Discord select menus hold at most 25 options
        self.assertTrue(all(mod_alerts.EVENT_HINTS.get(event) for event in grouped))

    def test_alerts_go_only_to_current_moderators_who_chose_it(self):
        moderator = FakeMember(10, moderate_members=True)
        actor = FakeMember(11, ban_members=True)
        demoted = FakeMember(12)
        not_chosen = FakeMember(13, administrator=True)
        closed = FakeMember(14, kick_members=True, closed_dms=True)
        guild = FakeGuild([moderator, actor, demoted, not_chosen, closed])
        for user_id in (10, 11, 12, 14, 99):
            self.choose(user_id, "member_ban")
        self.choose(13, "member_kick")
        row = {"event_type": "member_ban", "target_id": "500", "target_name": "spammer",
               "actor_id": "11", "actor_name": "mod", "created_at": "2026-12-12T10:00:00+00:00"}
        sent = asyncio.run(mod_alerts.send_mod_alerts(guild, row, self.database))
        self.assertEqual(sent, 1)
        self.assertEqual(len(moderator.sent), 1)
        self.assertEqual(moderator.sent[0].title, "Member banned")
        self.assertIn("SDAC", moderator.sent[0].author.name)
        self.assertIn("/modalerts", moderator.sent[0].footer.text)
        for member in (actor, demoted, not_chosen, closed):
            self.assertEqual(member.sent, [])

    def test_website_moderators_count_without_discord_permissions(self):
        member = FakeMember(12)
        self.assertFalse(mod_alerts.can_get_alerts(member))
        self.assertTrue(mod_alerts.can_get_alerts(member, {"12"}))

    def test_site_moderator_ids_without_website_tables(self):
        with self.database() as connection:
            self.assertEqual(mod_alerts.site_moderator_ids(connection, 1), set())


class AlertWebsiteTests(unittest.TestCase):
    def setUp(self):
        import dashboard

        self.dashboard = dashboard
        self.folder = tempfile.TemporaryDirectory()
        self.original_db_file = dashboard.DB_FILE
        dashboard.DB_FILE = Path(self.folder.name) / "alerts-site.db"
        dashboard.initialize_database()

    def tearDown(self):
        self.dashboard.DB_FILE = self.original_db_file
        self.folder.cleanup()

    def client(self, discord_id="777"):
        ensure_site_owner(self.dashboard)
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "baytae"
            session["sdac_admin_role"] = "bot_owner"
            session["csrf_token"] = "test-csrf"
            if discord_id:
                session["sdac_discord_user_id"] = discord_id
        return client

    def test_save_and_show_choices(self):
        config = {"guilds": {"111": {"guild_name": "Alpha"}}}
        with self.client() as client, mock.patch.object(self.dashboard, "load_config", return_value=config):
            saved = client.post("/admin/event-log/alerts", data={
                "key": self.dashboard.ADMIN_KEY, "csrf_token": "test-csrf", "guild_id": "111",
                "event_type": ["member_ban", "member_timeout"],
            })
            self.assertEqual(saved.status_code, 302)
            self.assertIn("alerts=1", saved.headers["Location"])
            page = client.get(f"/admin/event-log?key={self.dashboard.ADMIN_KEY}&alerts=1").get_data(as_text=True)
        self.assertIn("Alerts sent to you", page)
        self.assertIn("On: 2 events", page)
        self.assertIn('value="member_ban" checked', page)
        self.assertNotIn('value="member_kick" checked', page)
        with self.dashboard.database() as connection:
            self.assertEqual(mod_alerts.get_alert_choices(connection, "111", "777"), ["member_ban", "member_timeout"])

    def test_other_servers_are_refused(self):
        config = {"guilds": {"111": {"guild_name": "Alpha"}}}
        with self.client() as client, mock.patch.object(self.dashboard, "load_config", return_value=config):
            response = client.post("/admin/event-log/alerts", data={
                "key": self.dashboard.ADMIN_KEY, "csrf_token": "test-csrf", "guild_id": "222",
                "event_type": ["member_ban"],
            })
        self.assertEqual(response.status_code, 403)

    def test_unlinked_account_is_told_to_link_discord(self):
        config = {"guilds": {"111": {"guild_name": "Alpha"}}}
        with self.client(discord_id="") as client, mock.patch.object(self.dashboard, "load_config", return_value=config):
            page = client.get(f"/admin/event-log?key={self.dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertIn("isn't linked to Discord", page)


if __name__ == "__main__":
    unittest.main()
