import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class PreReleaseSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workdir = tempfile.TemporaryDirectory(prefix="sdac-smoke-")
        root = Path(cls.workdir.name)
        os.environ["SDAC_DB_FILE"] = str(root / "sdac-smoke.db")
        os.environ["SDAC_CONFIG_FILE"] = str(root / "config.json")
        os.environ["SDAC_MEDIA_DIR"] = str(root / "media")
        os.environ["SDAC_BACKUP_DIR"] = str(root / "backups")
        os.environ["SDAC_BOT_STATUS_FILE"] = str(root / "bot_status.json")
        (root / "media").mkdir(parents=True, exist_ok=True)
        (root / "backups").mkdir(parents=True, exist_ok=True)
        (root / "config.json").write_text(json.dumps({
            "guilds": {
                "111": {
                    "guild_name": "Smoke Test Server",
                    "features": {
                        "public_gallery": True,
                        "cross_server_gallery": True,
                    },
                }
            }
        }), encoding="utf-8")
        import bot
        import dashboard
        cls.bot = bot
        cls.dashboard = dashboard

    @classmethod
    def tearDownClass(cls):
        cls.workdir.cleanup()

    def test_bot_and_dashboard_imported(self):
        self.assertFalse(hasattr(self.bot, "OWNER_OVERRIDE_USERNAME"))
        self.assertTrue(hasattr(self.dashboard, "app"))
        commands = {command.name for command in self.bot.tree.get_commands()}
        self.assertTrue({"createevent", "createmeetup"}.issubset(commands))

    def test_database_migration_version_is_current(self):
        with self.dashboard.database() as connection:
            row = connection.execute("""
                SELECT version
                FROM schema_version
                WHERE id = 1
            """).fetchone()
            version = int(row["version"]) if row else 0
        self.assertGreaterEqual(version, self.dashboard.DATABASE_SCHEMA_VERSION)

    def test_monthly_submission_top_preserve_insert(self):
        with self.dashboard.database() as connection:
            connection.execute("""
                INSERT INTO submissions (
                    id, guild_id, category, user_id, username, message_text,
                    file_paths, media_paths, media_names, media_types,
                    media_sizes, media_metadata_json, stars, voters,
                    status, submitted_at, created_at
                )
                VALUES (
                    1, '111', 'General', '42', 'tester', 'smoke',
                    '[]', '[]', '[]', '[]', '[]', '{}', 3, '[]',
                    'posted', '2026-07-01T00:00:00+00:00',
                    '2026-07-01T00:00:00+00:00'
                )
            """)
            self.dashboard.preserve_monthly_submission_top(connection, "2026-07")
            row = connection.execute("""
                SELECT COUNT(*) AS count
                FROM monthly_submission_top
                WHERE month = '2026-07'
            """).fetchone()
        self.assertEqual(row["count"], 1)

    def test_public_and_admin_pages_render(self):
        client = self.dashboard.app.test_client()
        for path in ["/", "/account/login", "/servers", "/app", "/manifest.webmanifest", "/sw.js", "/app-icon.svg"]:
            response = client.get(path)
            self.assertLess(response.status_code, 500, path)
        manifest_response = client.get("/manifest.webmanifest")
        self.assertEqual(manifest_response.status_code, 200)
        self.assertEqual(manifest_response.json["short_name"], "Sana-Chan")
        self.assertIn("max-age", manifest_response.headers.get("Cache-Control", ""))
        compressed_response = client.get("/account/login", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(compressed_response.headers.get("Content-Encoding"), "gzip")
        self.assertIn("Accept-Encoding", compressed_response.headers.get("Vary", ""))
        self.assertIn("/sw.js", client.get("/account/login").get_data(as_text=True))
        worker_script = client.get("/sw.js").get_data(as_text=True)
        # The helper must not handle page loads: it showed an old guest page, and blockers
        # in desktop Chrome stopped its requests so Event Log filtering never loaded.
        self.assertNotIn("addEventListener('fetch'", worker_script)
        self.assertNotIn("caches.match", worker_script)
        self.assertIn("caches.delete", worker_script)
        # Owners are real accounts now (no built-in username), and sessions are
        # checked against the database, so the signed-in owner must exist.
        with self.dashboard.database() as connection:
            connection.execute("""
                INSERT INTO dashboard_admin_users (
                    username, password_hash, role, disabled, created_at, updated_at, guild_ids_json
                )
                VALUES ('baytae', 'smoke-test', 'bot_owner', 0, '', '', '[]')
                ON CONFLICT(username) DO UPDATE SET role = 'bot_owner', disabled = 0
            """)
            connection.execute("""
                INSERT INTO dashboard_bot_owners (username, source, created_at, updated_at)
                VALUES ('baytae', 'primary', '', '')
                ON CONFLICT(username) DO UPDATE SET source = 'primary'
            """)
        with client.session_transaction() as session:
            session["sdac_account_username"] = "baytae"
            session["sdac_account_role"] = "bot_owner"
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "baytae"
            session["sdac_admin_role"] = "bot_owner"
        for path in [
            "/account/access",
            "/admin/preview-as?username=baytae&guild_id=111",
            "/admin/users",
            "/admin/server-health",
            "/admin/settings?guild_id=111",
            "/admin/anime-activities",
            "/admin/owner-portal",
            "/admin/go-live-control",
            "/admin/release-notes-preview",
            "/admin/self-tests",
            "/admin/command-audit",
            "/admin/app-store-readiness",
            "/admin/mobile-pass",
            "/admin/empty-states",
            "/admin/permission-simulator",
            "/admin/install-success",
            "/admin/activity-digest",
        ]:
            response = client.get(path)
            self.assertLess(response.status_code, 500, path)
        anime_page = client.get("/admin/anime-activities").get_data(as_text=True)
        self.assertIn("/animeevent", anime_page)
        self.assertIn("screenshot-guess", anime_page)
        self.assertIn("seed_anime_library", anime_page)
        self.assertIn("/sana → Anime Profile → Connect Anime Accounts", anime_page)
        self.assertNotIn("/animeprofileimport", anime_page)
        example_response = client.get("/admin/game-library/example.csv")
        self.assertEqual(example_response.status_code, 200)
        self.assertIn("title,answer,aliases,category", example_response.get_data(as_text=True))
        owner_page = client.get("/admin/owner-portal").get_data(as_text=True)
        self.assertIn("Bot Owner Access Control", owner_page)

if __name__ == "__main__":
    unittest.main(verbosity=2)
