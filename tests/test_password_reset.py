import os
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock


class PasswordResetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        cls.tmp.close()
        os.environ["SDAC_DB_FILE"] = cls.tmp.name
        import dashboard
        import dashboard_password_reset

        cls.dashboard = dashboard
        cls.reset = dashboard_password_reset

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(cls.tmp.name)
        except OSError:
            pass

    def setUp(self):
        self.reset.REQUEST_ATTEMPTS.clear()
        self.reset.SEND_IN_BACKGROUND = False
        self.addCleanup(setattr, self.reset, "SEND_IN_BACKGROUND", True)
        with self.dashboard.database() as connection:
            connection.execute("DELETE FROM password_reset_tokens")
            connection.execute("DELETE FROM dashboard_admin_users WHERE username IN ('resetme', 'nomail', 'offline')")
            for username, email, disabled, role in (
                ("resetme", "resetme@example.com", 0, "moderator"),
                ("nomail", "", 0, "user"),
                ("offline", "offline@example.com", 1, "user"),
            ):
                connection.execute("""
                    INSERT INTO dashboard_admin_users (
                        username, email, display_name, password_hash, role,
                        disabled, email_verified, created_at, updated_at, guild_ids_json
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, '', '', '[]')
                """, (username, email, username, self.dashboard.generate_password_hash("old-password-123"), role, disabled))
        self.sent = []
        patches = [
            mock.patch.object(self.dashboard, "send_sana_email", side_effect=self.capture_email),
            mock.patch.object(self.dashboard, "smtp_email_status", return_value={"configured": True}),
            mock.patch.object(self.dashboard, "configured_public_url", return_value="https://sana.example"),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def capture_email(self, recipient, subject, body, **kwargs):
        self.sent.append({"to": recipient, "subject": subject, "body": body})
        return True

    def client(self):
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["csrf_token"] = "reset-token"
        return client

    def request_reset(self, client, identifier, origin=""):
        data = {"csrf_token": "reset-token", "identifier": identifier}
        if origin:
            data["from"] = origin
        return client.post("/account/forgot-password", data=data)

    def link_token(self):
        match = re.search(r"https://sana\.example/account/reset-password\?token=([\w-]+)", self.sent[-1]["body"])
        self.assertIsNotNone(match, self.sent[-1]["body"])
        return match.group(1)

    def password_hash(self, username="resetme"):
        with self.dashboard.database() as connection:
            return connection.execute(
                "SELECT password_hash, email_verified FROM dashboard_admin_users WHERE username = ?", (username,),
            ).fetchone()

    def test_login_pages_link_to_forgot_password(self):
        client = self.client()
        account = client.get("/account/login").get_data(as_text=True)
        admin = client.get(f"/admin/login?key={self.dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertIn("/account/forgot-password", account)
        self.assertIn("/account/forgot-password?from=admin", admin)

    def test_reset_by_email_sends_link_and_changes_password(self):
        client = self.client()
        response = self.request_reset(client, "ResetMe@Example.com")
        self.assertEqual(response.status_code, 200)
        self.assertIn("If an account with an email on file matches", response.get_data(as_text=True))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["to"], "resetme@example.com")
        token = self.link_token()

        with self.dashboard.database() as connection:
            stored = connection.execute("SELECT token_hash FROM password_reset_tokens").fetchone()["token_hash"]
        self.assertNotEqual(stored, token)

        page = client.get(f"/account/reset-password?token={token}")
        self.assertIn("resetme", page.get_data(as_text=True))
        done = client.post("/account/reset-password", data={
            "csrf_token": "reset-token", "token": token,
            "password": "brand-new-password", "confirm_password": "brand-new-password",
        })
        self.assertEqual(done.status_code, 302)
        self.assertIn("/account/login", done.headers["Location"])
        row = self.password_hash()
        self.assertTrue(self.dashboard.check_password_hash(row["password_hash"], "brand-new-password"))
        self.assertEqual(row["email_verified"], 1)

        reused = self.client().post("/account/reset-password", data={
            "csrf_token": "reset-token", "token": token,
            "password": "another-password-1", "confirm_password": "another-password-1",
        })
        self.assertIn("invalid, already used or expired", reused.get_data(as_text=True))

    def test_admin_origin_returns_to_admin_login(self):
        client = self.client()
        self.request_reset(client, "resetme", origin="admin")
        token = self.link_token()
        self.assertIn("from=admin", self.sent[-1]["body"])
        done = client.post("/account/reset-password", data={
            "csrf_token": "reset-token", "token": token, "from": "admin",
            "password": "brand-new-password", "confirm_password": "brand-new-password",
        })
        self.assertIn("/admin/login", done.headers["Location"])

    def test_unknown_no_email_and_disabled_accounts_get_same_reply_and_no_email(self):
        client = self.client()
        replies = []
        for identifier in ("nobody@example.com", "nomail", "offline"):
            replies.append(self.request_reset(client, identifier).get_data(as_text=True))
        self.assertEqual(self.sent, [])
        for reply in replies:
            self.assertIn("If an account with an email on file matches", reply)

    def test_short_or_mismatched_passwords_are_rejected(self):
        client = self.client()
        self.request_reset(client, "resetme")
        token = self.link_token()
        short = client.post("/account/reset-password", data={
            "csrf_token": "reset-token", "token": token, "password": "short", "confirm_password": "short",
        })
        self.assertIn("at least 10 characters", short.get_data(as_text=True))
        mismatch = client.post("/account/reset-password", data={
            "csrf_token": "reset-token", "token": token,
            "password": "brand-new-password", "confirm_password": "different-password",
        })
        self.assertIn("did not match", mismatch.get_data(as_text=True))
        self.assertTrue(self.dashboard.check_password_hash(self.password_hash()["password_hash"], "old-password-123"))

    def test_new_request_replaces_old_link_and_hourly_limit_applies(self):
        client = self.client()
        self.request_reset(client, "resetme")
        first = self.link_token()
        self.request_reset(client, "resetme")
        second = self.link_token()
        self.assertIn("invalid, already used or expired", client.get(f"/account/reset-password?token={first}").get_data(as_text=True))
        self.assertIn("Save New Password", client.get(f"/account/reset-password?token={second}").get_data(as_text=True))
        self.request_reset(client, "resetme")
        self.request_reset(client, "resetme")
        self.assertEqual(len(self.sent), 3)

    def test_expired_link_and_changed_email_are_rejected(self):
        with self.dashboard.database() as connection:
            past = datetime.now(timezone.utc) - timedelta(hours=2)
            expired = self.reset.create_reset_token(connection, "resetme", "resetme@example.com", now=past)
            self.assertIsNone(self.reset.valid_token_row(connection, expired))
            fresh = self.reset.create_reset_token(connection, "resetme", "resetme@example.com")
            connection.execute("UPDATE dashboard_admin_users SET email = 'new@example.com' WHERE username = 'resetme'")
            self.assertIsNone(self.reset.valid_token_row(connection, fresh))

    def test_requests_from_one_address_are_rate_limited(self):
        client = self.client()
        for _ in range(self.reset.MAX_REQUESTS_PER_ADDRESS):
            self.request_reset(client, "nobody@example.com")
        limited = self.request_reset(client, "resetme")
        self.assertIn("Too many reset requests", limited.get_data(as_text=True))
        self.assertEqual(self.sent, [])

    def test_email_not_configured_is_explained(self):
        with mock.patch.object(self.dashboard, "smtp_email_status", return_value={"configured": False}):
            response = self.request_reset(self.client(), "resetme")
        self.assertIn("Email is not set up on this server", response.get_data(as_text=True))
        self.assertEqual(self.sent, [])

    def test_other_sessions_are_signed_out_after_reset(self):
        signed_in = self.dashboard.app.test_client()
        with signed_in.session_transaction() as session:
            session["sdac_account_username"] = "resetme"
            session["sdac_account_role"] = "moderator"
        self.assertEqual(signed_in.get("/account").status_code, 200)

        client = self.client()
        self.request_reset(client, "resetme")
        client.post("/account/reset-password", data={
            "csrf_token": "reset-token", "token": self.link_token(),
            "password": "brand-new-password", "confirm_password": "brand-new-password",
        })

        response = signed_in.get("/account")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/account/login", response.headers["Location"])
        with signed_in.session_transaction() as session:
            self.assertNotIn("sdac_account_username", session)


if __name__ == "__main__":
    unittest.main()
