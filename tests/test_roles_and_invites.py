import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import dashboard
from dashboard_admin_roles import server_role_choices, summary_role
from database_migrations import migration_38_one_place_for_roles
from tests.site_owner import ensure_site_owner


def add_account(username, password="correct horse battery", role="not_added", guild_ids_json="[]"):
    with dashboard.database() as connection:
        connection.execute("""
            INSERT INTO dashboard_admin_users (
                username, email, display_name, password_hash, role, disabled,
                created_at, updated_at, guild_ids_json
            )
            VALUES (?, '', ?, ?, ?, 0, '2026-01-01T00:00:00+00:00',
                    '2026-01-01T00:00:00+00:00', ?)
        """, (username, username, dashboard.generate_password_hash(password), role, guild_ids_json))


def set_password(username, password="correct horse battery"):
    with dashboard.database() as connection:
        connection.execute(
            "UPDATE dashboard_admin_users SET password_hash = ? WHERE username = ?",
            (dashboard.generate_password_hash(password), username),
        )


def server_role(username, guild_id):
    return dashboard.dashboard_user_server_access_map(username).get(guild_id, "not_added")


class RoleHelperTests(unittest.TestCase):
    def test_summary_role(self):
        self.assertEqual(summary_role(True, ["user"]), "bot_owner")
        self.assertEqual(summary_role(False, ["user", "admin", "trusted"]), "admin")
        self.assertEqual(summary_role(False, [], "not_added"), "not_added")
        self.assertEqual(summary_role(False, [], "admin"), "user")

    def test_server_role_choices(self):
        self.assertEqual(server_role_choices("moderator", "user"), [])
        admin_choices = server_role_choices("admin", "user")
        self.assertIn("moderator", admin_choices)
        self.assertNotIn("admin", admin_choices)
        self.assertNotIn("owner", admin_choices)
        self.assertEqual(server_role_choices("admin", "admin"), [])
        self.assertEqual(server_role_choices("admin", "user", is_self=True), [])
        self.assertIn("owner", server_role_choices("owner", "admin"))
        self.assertNotIn("bot_owner", server_role_choices("bot_owner", "user"))


class MigrationTests(unittest.TestCase):
    def test_old_role_storage_moves_to_one_place(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("""
            CREATE TABLE dashboard_admin_users (
                username TEXT PRIMARY KEY, role TEXT, disabled INTEGER DEFAULT 0,
                guild_ids_json TEXT DEFAULT '[]', updated_at TEXT DEFAULT ''
            )
        """)
        connection.execute("""
            CREATE TABLE dashboard_bot_owners (
                username TEXT PRIMARY KEY, source TEXT, created_at TEXT, updated_at TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE dashboard_user_server_access (
                username TEXT NOT NULL, guild_id TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user',
                source TEXT, verified_at TEXT, updated_at TEXT,
                PRIMARY KEY (username, guild_id)
            )
        """)
        connection.executemany(
            "INSERT INTO dashboard_admin_users (username, role, guild_ids_json) VALUES (?, ?, ?)",
            [
                ("site-owner", "bot_owner", '["111","222"]'),
                ("listed-mod", "moderator", '["111","222"]'),
                ("row-admin", "user", "[]"),
                ("nobody", "admin", "[]"),
                ("newcomer", "not_added", "[]"),
            ],
        )
        connection.executemany(
            "INSERT INTO dashboard_user_server_access (username, guild_id, role) VALUES (?, ?, ?)",
            [
                ("site-owner", "111", "bot_owner"),
                ("listed-mod", "111", "admin"),
                ("row-admin", "222", "admin"),
            ],
        )
        migration_38_one_place_for_roles(connection)

        owners = {row["username"] for row in connection.execute("SELECT username FROM dashboard_bot_owners")}
        self.assertEqual(owners, {"site-owner"})
        access = {
            (row["username"], row["guild_id"]): row["role"]
            for row in connection.execute("SELECT username, guild_id, role FROM dashboard_user_server_access")
        }
        self.assertEqual(access, {
            ("listed-mod", "111"): "admin",       # existing row kept
            ("listed-mod", "222"): "moderator",   # copied from the old list
            ("row-admin", "222"): "admin",
        })
        roles = {row["username"]: row["role"] for row in connection.execute("SELECT username, role FROM dashboard_admin_users")}
        self.assertEqual(roles, {
            "site-owner": "bot_owner",
            "listed-mod": "admin",
            "row-admin": "admin",
            "nobody": "user",
            "newcomer": "not_added",
        })
        lists = {row[0] for row in connection.execute("SELECT guild_ids_json FROM dashboard_admin_users")}
        self.assertEqual(lists, {"[]"})


class RolesAndInvitesTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="sdac-roles-")
        root = Path(self.temp_dir.name)
        self.original_db_file = dashboard.DB_FILE
        self.original_config_file = dashboard.CONFIG_FILE
        dashboard.DB_FILE = root / "roles.db"
        dashboard.CONFIG_FILE = root / "config.json"
        dashboard.CONFIG_FILE.write_text(json.dumps({
            "guilds": {
                "111": {"guild_name": "Alpha", "features": {"public_gallery": True}},
                "222": {"guild_name": "Beta", "features": {"public_gallery": True}},
            }
        }), encoding="utf-8")
        dashboard.initialize_database()
        ensure_site_owner(dashboard, "site-owner")
        set_password("site-owner")
        add_account("server-admin")
        add_account("member")
        with dashboard.database() as connection:
            dashboard.set_user_server_role(connection, "server-admin", "111", "admin")
            dashboard.set_user_server_role(connection, "member", "111", "user")
        self.client = dashboard.app.test_client()

    def tearDown(self):
        dashboard.DB_FILE = self.original_db_file
        dashboard.CONFIG_FILE = self.original_config_file
        self.temp_dir.cleanup()

    def sign_in(self, username, client=None):
        client = client or self.client
        with client.session_transaction() as session:
            session["csrf_token"] = "token"
        response = client.post("/account/login", data={
            "csrf_token": "token",
            "identifier": username,
            "password": "correct horse battery",
        })
        self.assertEqual(response.status_code, 302, username)
        with client.session_transaction() as session:
            for old_key in ("sdac_admin_role", "sdac_account_role", "sdac_admin_guild_ids", "sdac_account_guild_ids"):
                self.assertNotIn(old_key, session)
            session["csrf_token"] = "token"

    def users_post(self, **data):
        return self.client.post("/admin/users", data={"csrf_token": "token", "key": dashboard.ADMIN_KEY, **data})

    def test_role_changes_apply_without_signing_in_again(self):
        self.sign_in("member")
        self.assertEqual(self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}").status_code, 302)
        with dashboard.database() as connection:
            dashboard.set_user_server_role(connection, "member", "111", "moderator")
        self.assertEqual(self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}").status_code, 200)
        with dashboard.database() as connection:
            dashboard.set_user_server_role(connection, "member", "111", "user")
        self.assertNotEqual(self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}").status_code, 200)

    def test_users_page_keeps_the_used_part_open_after_saving(self):
        self.sign_in("server-admin")
        page = self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertNotRegex(page, r'<details class="account"[^>]* open')
        self.assertNotRegex(page, r'<details class="panel fold"[^>]* open')

        response = self.users_post(action="set_dashboard_server_role", username="member", guild_id="111", role="moderator")
        self.assertTrue(response.location.endswith("#account-member"), response.location)
        page = self.client.get(response.location).get_data(as_text=True)
        self.assertRegex(page, r'id="account-member" open')
        self.assertIn("Alpha: Moderator", page)
        self.assertEqual(page.count('<div class="notice '), 1)

        response = self.users_post(action="create_invite", guild_id="111", role="user", expires_days="7")
        self.assertIn("section=invites", response.location)
        page = self.client.get(response.location).get_data(as_text=True)
        self.assertRegex(page, r'id="section-invites" open')

        # a message about an account that isn't listed still shows
        page = self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}&account=nobody&notice=Hello").get_data(as_text=True)
        self.assertEqual(page.count('<div class="notice '), 1)

    def test_server_admin_sets_roles_with_the_dropdown(self):
        self.sign_in("server-admin")
        page = self.client.get(f"/admin/users?key={dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertIn("member's role on Alpha", page)
        self.assertNotIn("Grant Full Site Access", page)

        response = self.users_post(action="set_dashboard_server_role", username="member", guild_id="111", role="moderator")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(server_role("member", "111"), "moderator")

        # admins cannot hand out admin, and cannot touch servers they don't run
        self.assertEqual(self.users_post(action="set_dashboard_server_role", username="member", guild_id="111", role="admin").status_code, 403)
        self.assertEqual(self.users_post(action="set_dashboard_server_role", username="member", guild_id="222", role="user").status_code, 403)
        # nor change their own role
        self.assertEqual(self.users_post(action="set_dashboard_server_role", username="server-admin", guild_id="111", role="user").status_code, 403)

        response = self.users_post(action="set_dashboard_server_role", username="member", guild_id="111", role="not_added")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(server_role("member", "111"), "not_added")
        self.assertEqual(dashboard.dashboard_user("member")["role"], "user")

    def test_full_site_access_is_given_only_by_site_owners(self):
        self.sign_in("server-admin")
        self.assertEqual(self.users_post(action="set_site_access", username="member", enabled="1").status_code, 403)

        self.sign_in("site-owner")
        response = self.users_post(action="set_site_access", username="member", enabled="1")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(dashboard.is_bot_owner_username("member"))
        self.assertEqual(dashboard.dashboard_user("member")["role"], "bot_owner")

        response = self.users_post(action="set_site_access", username="member", enabled="0")
        self.assertEqual(response.status_code, 302)
        self.assertFalse(dashboard.is_bot_owner_username("member"))
        self.assertEqual(dashboard.dashboard_user("member")["role"], "user")

        # nobody can remove their own access, and the primary owner always keeps it
        self.assertEqual(self.users_post(action="set_site_access", username="site-owner", enabled="0").status_code, 403)
        ensure_site_owner(dashboard, "second-owner")
        self.sign_in_as_new_owner("second-owner")
        response = self.users_post(action="set_site_access", username="site-owner", enabled="0")
        self.assertIn("error=1", response.location)
        self.assertTrue(dashboard.is_bot_owner_username("site-owner"))

    def sign_in_as_new_owner(self, username):
        set_password(username)
        with dashboard.database() as connection:
            connection.execute(
                "UPDATE dashboard_bot_owners SET source = 'manual' WHERE username = ?",
                (username,),
            )
        self.sign_in(username)

    def create_invite(self, role="moderator", **extra):
        self.sign_in("server-admin")
        response = self.users_post(action="create_invite", guild_id="111", role=role, expires_days="7", **extra)
        self.assertEqual(response.status_code, 302)
        with dashboard.database() as connection:
            row = connection.execute("SELECT code FROM dashboard_invites ORDER BY created_at DESC LIMIT 1").fetchone()
        return row["code"]

    def test_invite_link_gives_role_once_signed_in(self):
        code = self.create_invite()
        add_account("newcomer")

        guest = dashboard.app.test_client()
        page = guest.get(f"/join/{code}").get_data(as_text=True)
        self.assertIn("Alpha", page)
        self.assertIn("Moderator", page)
        self.assertIn("Sign in", page)

        self.sign_in("newcomer", client=guest)
        response = guest.post(f"/join/{code}", data={"csrf_token": "token"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(server_role("newcomer", "111"), "moderator")

        # an invite never lowers a role
        low_code = self.create_invite(role="user")
        guest.post(f"/join/{low_code}", data={"csrf_token": "token"})
        self.assertEqual(server_role("newcomer", "111"), "moderator")

    def test_invite_limits_and_turning_off(self):
        code = self.create_invite(role="user", max_uses="1")
        add_account("first")
        add_account("second")
        first = dashboard.app.test_client()
        self.sign_in("first", client=first)
        first.post(f"/join/{code}", data={"csrf_token": "token"})
        self.assertEqual(server_role("first", "111"), "user")

        second = dashboard.app.test_client()
        self.sign_in("second", client=second)
        response = second.post(f"/join/{code}", data={"csrf_token": "token"})
        self.assertIn("error=1", response.location)
        self.assertEqual(server_role("second", "111"), "not_added")

        open_code = self.create_invite(role="user")
        self.users_post(action="revoke_invite", code=open_code)
        self.assertIn("turned off", second.get(f"/join/{open_code}").get_data(as_text=True))

        expired_code = self.create_invite(role="user")
        with dashboard.database() as connection:
            connection.execute(
                "UPDATE dashboard_invites SET expires_at = ? WHERE code = ?",
                ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), expired_code),
            )
        self.assertIn("expired", second.get(f"/join/{expired_code}").get_data(as_text=True))

    def test_admins_cannot_invite_above_their_role(self):
        self.sign_in("server-admin")
        self.assertEqual(self.users_post(action="create_invite", guild_id="111", role="admin", expires_days="7").status_code, 403)
        self.assertEqual(self.users_post(action="create_invite", guild_id="222", role="user", expires_days="7").status_code, 403)

    def test_new_account_from_invite_returns_to_the_invite(self):
        code = self.create_invite(role="trusted")
        guest = dashboard.app.test_client()
        guest.get(f"/join/{code}")
        with guest.session_transaction() as session:
            session["csrf_token"] = "token"
        response = guest.post("/account/register", data={
            "csrf_token": "token",
            "email": "fresh@example.com",
            "username": "fresh",
            "password": "correct horse battery",
            "confirm_password": "correct horse battery",
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn(f"/join/{code}", response.location)
        guest.post(f"/join/{code}", data={"csrf_token": "token"})
        self.assertEqual(server_role("fresh", "111"), "trusted")

    def test_sign_out_of_admin_signs_out_everywhere(self):
        self.sign_in("server-admin")
        self.client.get("/admin/logout")
        with self.client.session_transaction() as session:
            self.assertNotIn("sdac_account_username", session)


if __name__ == "__main__":
    unittest.main()
