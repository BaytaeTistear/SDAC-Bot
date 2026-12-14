import asyncio
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import mod_actions
from tests.site_owner import ensure_site_owner

MEMBER = "123456789012345678"
OTHER = "223456789012345678"


class ModActionLogTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "actions.db"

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

    def test_same_type_on_same_member_is_found_at_any_time(self):
        with self.database() as connection:
            mod_actions.record_action(connection, 1, MEMBER, "timeout", target_name="Tooru",
                                      reason="spam", length_text="1 hour", moderator_name="Baytae",
                                      created_at="2020-01-01T00:00:00+00:00")
            mod_actions.record_action(connection, 1, MEMBER, "kick", reason="raid")
            mod_actions.record_action(connection, 1, OTHER, "timeout", reason="other person")
            mod_actions.record_action(connection, 2, MEMBER, "timeout", reason="other server")
            earlier = mod_actions.earlier_actions(connection, 1, MEMBER, "timeout")
            self.assertEqual([row["reason"] for row in earlier], ["spam"])
            self.assertEqual(mod_actions.earlier_actions(connection, 1, MEMBER, "ban"), [])
        heading, lines = mod_actions.repeat_warning("timeout", "Tooru", earlier)
        self.assertEqual(heading, "Tooru has already been timed out once.")
        self.assertIn("Timeout (1 hour) by Baytae on 2020-01-01 00:00 UTC: spam", lines[0])

    def test_notes_never_warn_and_bad_input_is_refused(self):
        with self.database() as connection:
            mod_actions.record_action(connection, 1, MEMBER, "note", reason="watch them")
            self.assertEqual(mod_actions.earlier_actions(connection, 1, MEMBER, "note"), [])
            with self.assertRaises(ValueError):
                mod_actions.record_action(connection, 1, "not-an-id", "warning")
            with self.assertRaises(ValueError):
                mod_actions.record_action(connection, 1, MEMBER, "explode")
            # A length only sticks to actions that have one.
            row = mod_actions.record_action(connection, 1, f"<@{MEMBER}>", "kick", length_text="7 days")
            self.assertEqual((row["target_id"], row["length_text"]), (MEMBER, ""))

    def test_list_and_known_members(self):
        with self.database() as connection:
            mod_actions.record_action(connection, 1, MEMBER, "warning", target_name="Tooru")
            mod_actions.record_action(connection, 1, OTHER, "ban", target_name="Spammer")
            mod_actions.record_action(connection, 9, OTHER, "ban", target_name="Hidden")
            self.assertEqual(len(mod_actions.list_actions(connection, ["1"])), 2)
            self.assertEqual([row["target_name"] for row in mod_actions.list_actions(connection, ["1"], target="spam")], ["Spammer"])
            self.assertEqual([row["action_type"] for row in mod_actions.list_actions(connection, ["1"], target=MEMBER)], ["warning"])
            self.assertEqual(mod_actions.list_actions(connection, ["1"], guild_id="9"), [])
            self.assertEqual(dict(mod_actions.known_members(connection, ["1"])), {MEMBER: "Tooru", OTHER: "Spammer"})


class BotAndDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        cls.tmp.close()
        os.environ["SDAC_DB_FILE"] = cls.tmp.name
        import bot
        import dashboard

        cls.bot = bot
        cls.dashboard = dashboard

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(cls.tmp.name)
        except OSError:
            pass

    def setUp(self):
        with self.dashboard.database() as connection:
            mod_actions.ensure_mod_actions_schema(connection)
            connection.execute("DELETE FROM mod_actions")

    def test_modlog_command_is_registered(self):
        self.assertIn("modlog", self.bot.CORE_SLASH_COMMANDS)
        command = next(command for command in self.bot.tree.get_commands() if command.name == "modlog")
        self.assertEqual({choice.value for choice in command.parameters[1].choices},
                         {key for key, _label, _verb in mod_actions.ACTION_TYPES})

    def test_discord_form_warns_before_a_repeat(self):
        bot = self.bot

        class Response:
            def __init__(self):
                self.sent = []

            async def send_message(self, **kwargs):
                self.sent.append(kwargs)

        target = SimpleNamespace(id=int(MEMBER), display_name="Tooru", mention=f"<@{MEMBER}>", bot=False)
        moderator = SimpleNamespace(id=42, display_name="Baytae")

        def interaction():
            return SimpleNamespace(guild_id=111, user=moderator, response=Response())

        async def submit():
            modal = bot.ModActionModal(target, "timeout")
            modal.reason._value = "spam"
            modal.length._value = "1 hour"
            first = interaction()
            await modal.on_submit(first)
            second = interaction()
            await modal.on_submit(second)
            return first.response.sent[0], second.response.sent[0]

        with mock.patch.object(bot, "audit_interaction"):
            first, second = asyncio.run(submit())
        self.assertIn("Timeout logged", first["embed"].title)
        self.assertNotIn("view", first)
        self.assertEqual(second["embed"].title, "Already done before")
        self.assertIn("Tooru has already been timed out once.", second["embed"].description)
        self.assertIsInstance(second["view"], bot.ConfirmRepeatActionView)
        with self.dashboard.database() as connection:
            self.assertEqual(len(mod_actions.list_actions(connection, ["111"])), 1)

    def login(self, client):
        ensure_site_owner(self.dashboard)
        with client.session_transaction() as session:
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "baytae"
            session["sdac_admin_role"] = "bot_owner"
            session["csrf_token"] = "test-csrf"

    def test_website_form_asks_before_saving_a_repeat(self):
        config = {"guilds": {"111": {"guild_name": "Alpha"}}}
        form = {"csrf_token": "test-csrf", "guild_id": "111", "target_id": MEMBER, "target_name": "Tooru",
                "action_type": "kick", "reason": "raid"}
        with self.dashboard.app.test_client() as client, \
                mock.patch.object(self.dashboard, "load_config", return_value=config):
            self.login(client)
            page = client.get(f"/admin/mod-actions?key={self.dashboard.ADMIN_KEY}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Log an action", page.get_data(as_text=True))

            saved = client.post("/admin/mod-actions", data=form)
            self.assertEqual(saved.status_code, 302)
            self.assertIn("Kick+logged", saved.headers["Location"])

            asked = client.post("/admin/mod-actions", data={**form, "reason": "again"})
            text = asked.get_data(as_text=True)
            self.assertEqual(asked.status_code, 200)
            self.assertIn("Already done before", text)
            self.assertIn("Tooru has already been kicked once.", text)
            self.assertIn('name="confirm_repeat" value="1"', text)
            with self.dashboard.database() as connection:
                self.assertEqual(len(mod_actions.list_actions(connection, ["111"])), 1)

            confirmed = client.post("/admin/mod-actions", data={**form, "reason": "again", "confirm_repeat": "1"})
            self.assertEqual(confirmed.status_code, 302)
            with self.dashboard.database() as connection:
                rows = mod_actions.list_actions(connection, ["111"])
            self.assertEqual([(row["reason"], row["confirmed_repeat"], row["source"]) for row in rows],
                             [("again", 1, "website"), ("raid", 0, "website")])

            listing = client.get(f"/admin/mod-actions?key={self.dashboard.ADMIN_KEY}").get_data(as_text=True)
            self.assertIn("repeat</span>", listing)

            other_server = client.post("/admin/mod-actions", data={**form, "guild_id": "999"})
            self.assertEqual(other_server.status_code, 403)
            bad_id = client.post("/admin/mod-actions", data={**form, "target_id": "abc"})
            self.assertIn("error=1", bad_id.headers["Location"])


if __name__ == "__main__":
    unittest.main()
