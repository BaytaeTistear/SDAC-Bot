import os
import sqlite3
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from database_migrations import migration_37_site_owner_without_built_in_name


def owner_tables(connection):
    connection.row_factory = sqlite3.Row
    connection.execute("""
        CREATE TABLE dashboard_admin_users (
            username TEXT PRIMARY KEY, password_hash TEXT, role TEXT,
            disabled INTEGER DEFAULT 0, created_at TEXT
        )
    """)
    connection.execute("""
        CREATE TABLE dashboard_bot_owners (
            username TEXT PRIMARY KEY, source TEXT, created_at TEXT, updated_at TEXT
        )
    """)


def owner_rows(connection):
    return {
        row["username"]: row["source"]
        for row in connection.execute("SELECT username, source FROM dashboard_bot_owners")
    }


class SiteOwnerMigrationTests(unittest.TestCase):
    def test_built_in_owner_row_is_removed_when_that_account_does_not_exist(self):
        connection = sqlite3.connect(":memory:")
        owner_tables(connection)
        connection.execute("INSERT INTO dashboard_bot_owners VALUES ('baytae', 'bootstrap', '', '')")
        migration_37_site_owner_without_built_in_name(connection)
        self.assertEqual(owner_rows(connection), {})

    def test_existing_built_in_owner_account_becomes_the_primary_owner(self):
        connection = sqlite3.connect(":memory:")
        owner_tables(connection)
        connection.execute("INSERT INTO dashboard_admin_users VALUES ('baytae', 'x', 'owner', 0, '2026-01-01')")
        connection.execute("INSERT INTO dashboard_bot_owners VALUES ('baytae', 'bootstrap', '', '')")
        migration_37_site_owner_without_built_in_name(connection)
        self.assertEqual(owner_rows(connection), {"baytae": "primary"})

    def test_oldest_full_site_access_account_becomes_primary_when_none_is_marked(self):
        connection = sqlite3.connect(":memory:")
        owner_tables(connection)
        connection.executemany("INSERT INTO dashboard_admin_users VALUES (?, 'x', ?, 0, ?)", [
            ("newer-owner", "bot_owner", "2026-05-01"),
            ("first-owner", "bot_owner", "2026-02-01"),
            ("moderator", "moderator", "2026-01-01"),
        ])
        connection.execute("INSERT INTO dashboard_bot_owners VALUES ('baytae', 'bootstrap', '', '')")
        migration_37_site_owner_without_built_in_name(connection)
        self.assertEqual(owner_rows(connection), {"first-owner": "primary"})

    def test_existing_primary_owner_is_kept(self):
        connection = sqlite3.connect(":memory:")
        owner_tables(connection)
        connection.execute("INSERT INTO dashboard_admin_users VALUES ('main', 'x', 'bot_owner', 0, '2026-03-01')")
        connection.execute("INSERT INTO dashboard_admin_users VALUES ('other', 'x', 'bot_owner', 0, '2026-01-01')")
        connection.execute("INSERT INTO dashboard_bot_owners VALUES ('main', 'primary', '', '')")
        connection.execute("INSERT INTO dashboard_bot_owners VALUES ('other', 'manual', '', '')")
        migration_37_site_owner_without_built_in_name(connection)
        self.assertEqual(owner_rows(connection), {"main": "primary", "other": "manual"})


class SignedInSessionTests(unittest.TestCase):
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
        with self.dashboard.database() as connection:
            for username in ("baytae", "session-mod"):
                connection.execute("DELETE FROM dashboard_admin_users WHERE username = ?", (username,))
                connection.execute("DELETE FROM dashboard_bot_owners WHERE username = ?", (username,))
                connection.execute("DELETE FROM dashboard_user_server_access WHERE username = ?", (username,))
            connection.execute("""
                INSERT INTO dashboard_admin_users (
                    username, email, password_hash, role, disabled, created_at, updated_at, guild_ids_json
                )
                VALUES ('session-mod', 'session-mod@example.test', 'x', 'moderator', 0, '', '', '[]')
            """)

    def signed_in_client(self):
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["sdac_account_username"] = "session-mod"
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "session-mod"
            session["sdac_admin_role"] = "moderator"
        client.get("/account")
        return client

    def test_signing_up_as_baytae_does_not_grant_full_site_access(self):
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["csrf_token"] = "token"
        response = client.post("/account/register", data={
            "csrf_token": "token",
            "email": "someone@example.test",
            "username": "baytae",
            "password": "long enough password",
            "confirm_password": "long enough password",
        })
        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(self.dashboard.dashboard_user("baytae"))
        self.assertFalse(self.dashboard.is_bot_owner_username("baytae"))
        self.assertFalse(self.dashboard.is_primary_owner_username("baytae"))

    def test_disabled_account_is_signed_out_on_next_page(self):
        client = self.signed_in_client()
        with client.session_transaction() as session:
            self.assertEqual(session.get("sdac_account_username"), "session-mod")
        with self.dashboard.database() as connection:
            connection.execute("UPDATE dashboard_admin_users SET disabled = 1 WHERE username = 'session-mod'")
        client.get("/account")
        with client.session_transaction() as session:
            self.assertNotIn("sdac_account_username", session)
            self.assertNotIn("sdac_admin", session)

    def test_deleted_account_is_signed_out_on_next_page(self):
        client = self.signed_in_client()
        with self.dashboard.database() as connection:
            connection.execute("DELETE FROM dashboard_admin_users WHERE username = 'session-mod'")
        client.get("/")
        with client.session_transaction() as session:
            self.assertNotIn("sdac_admin_username", session)

    def test_password_change_after_sign_in_ends_that_session(self):
        client = self.signed_in_client()
        with client.session_transaction() as session:
            signed_in_at = session["sdac_signed_in_at"]
        with self.dashboard.database() as connection:
            connection.execute(
                "UPDATE dashboard_admin_users SET password_changed_at = ? WHERE username = 'session-mod'",
                (signed_in_at + "1",),
            )
        client.get("/account")
        with client.session_transaction() as session:
            self.assertNotIn("sdac_account_username", session)

    def test_active_account_stays_signed_in(self):
        client = self.signed_in_client()
        client.get("/account")
        with client.session_transaction() as session:
            self.assertEqual(session.get("sdac_account_username"), "session-mod")


class BotOwnerCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import bot

        cls.bot = bot

    def interaction(self, user_id, name="baytae", owner_id="42", team_ids=()):
        team = SimpleNamespace(members=[SimpleNamespace(id=int(i)) for i in team_ids]) if team_ids else None
        application = SimpleNamespace(owner=SimpleNamespace(id=int(owner_id)), team=team)
        return SimpleNamespace(
            user=SimpleNamespace(id=int(user_id), name=name),
            client=SimpleNamespace(application=application),
        )

    def test_username_baytae_alone_is_not_a_bot_owner(self):
        with mock.patch.object(self.bot, "discord_user_is_site_owner", return_value=False):
            self.assertFalse(self.bot.bot_owner_only(self.interaction(999)))

    def test_application_owner_and_team_members_are_bot_owners(self):
        with mock.patch.object(self.bot, "discord_user_is_site_owner", return_value=False):
            self.assertTrue(self.bot.bot_owner_only(self.interaction(42, name="anyone")))
            self.assertTrue(self.bot.bot_owner_only(self.interaction(77, name="anyone", team_ids=(77,))))

    def test_linked_full_site_access_account_is_a_bot_owner(self):
        with mock.patch.object(self.bot, "discord_user_is_site_owner", return_value=True):
            self.assertTrue(self.bot.bot_owner_only(self.interaction(555, name="someone")))


if __name__ == "__main__":
    unittest.main()
