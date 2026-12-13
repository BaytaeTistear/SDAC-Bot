import logging
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import sana_bot_health as health
from database_backend import forget_prepared_databases
from tests.site_owner import ensure_site_owner


NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


class BotHealthStoreTests(unittest.TestCase):
    def setUp(self):
        forget_prepared_databases()
        self.connection = sqlite3.connect(":memory:")

    def tearDown(self):
        self.connection.close()

    def test_repeats_within_the_window_raise_the_count(self):
        first = health.record_problem(self.connection, "permission", guild_id=1, channel_id=2, action="post submission", details="x", now=NOW)
        again = health.record_problem(self.connection, "permission", guild_id=1, channel_id=2, action="post submission", details="x", now=NOW + timedelta(minutes=5))
        later = health.record_problem(self.connection, "permission", guild_id=1, channel_id=2, action="post submission", details="x", now=NOW + timedelta(minutes=30))
        self.assertEqual(first, again)
        self.assertNotEqual(first, later)
        rows = health.problem_rows(self.connection)
        self.assertEqual([row["count"] for row in rows], [1, 2])

    def test_fixed_problems_are_hidden_and_come_back_as_new(self):
        problem = health.record_problem(self.connection, "repost", guild_id=1, details="gone", now=NOW)
        health.resolve_problem(self.connection, problem, "owner", now=NOW)
        self.assertEqual(health.problem_rows(self.connection), [])
        self.assertEqual(len(health.problem_rows(self.connection, include_resolved=True)), 1)
        health.record_problem(self.connection, "repost", guild_id=1, details="gone", now=NOW + timedelta(minutes=1))
        self.assertEqual(len(health.problem_rows(self.connection)), 1)

    def test_server_filter_and_old_problems_are_removed(self):
        health.record_problem(self.connection, "rate_limit", details="global", now=NOW - timedelta(days=40))
        health.record_problem(self.connection, "error", guild_id=5, details="a", now=NOW)
        health.record_problem(self.connection, "error", guild_id=6, details="b", now=NOW)
        self.assertEqual(len(health.problem_rows(self.connection)), 2, "40-day-old problem removed")
        self.assertEqual([row["guild_id"] for row in health.problem_rows(self.connection, ["5"])], ["5"])
        self.assertEqual(health.problem_rows(self.connection, []), [])

    def test_summary_counts_day_and_week(self):
        health.record_problem(self.connection, "permission", guild_id=1, details="a", now=NOW - timedelta(days=3))
        health.record_problem(self.connection, "permission", guild_id=1, details="b", now=NOW - timedelta(hours=2))
        totals = health.summary(health.problem_rows(self.connection), now=NOW)
        self.assertEqual(totals["permission"], {"day": 1, "week": 2})
        self.assertEqual(totals["repost"], {"day": 0, "week": 0})

    def test_unknown_kinds_and_long_details_are_tidied(self):
        health.record_problem(self.connection, "weird", details="word " * 500, now=NOW)
        row = health.problem_rows(self.connection)[0]
        self.assertEqual(row["kind"], "error")
        self.assertLessEqual(len(row["details"]), health.DETAIL_LIMIT)

    def test_discord_errors_are_classified(self):
        forbidden = type("Forbidden", (Exception,), {"status": 403})()
        other = type("HTTPException", (Exception,), {"status": 400})()
        self.assertEqual(health.classify_discord_error(forbidden), "permission")
        self.assertEqual(health.classify_discord_error(other), "repost")

    def test_discord_rate_limit_log_lines_are_recorded(self):
        @contextmanager
        def database():
            yield self.connection

        handler = health.RateLimitLogHandler(database)
        logger = logging.getLogger("sana-test-discord-http")
        logger.addHandler(handler)
        logger.propagate = False
        try:
            logger.warning("We are being rate limited. POST /channels/1/messages responded with 429.")
            logger.warning("Something unrelated")
        finally:
            logger.removeHandler(handler)
        rows = health.problem_rows(self.connection)
        self.assertEqual([row["kind"] for row in rows], ["rate_limit"])

    def test_recording_never_raises(self):
        @contextmanager
        def broken():
            raise RuntimeError("database is down")
            yield  # pragma: no cover

        health.safe_record(broken, "permission", details="x")


class BotHealthPageTests(unittest.TestCase):
    def setUp(self):
        import dashboard

        self.dashboard = dashboard
        self.folder = tempfile.TemporaryDirectory()
        self.original_db_file = dashboard.DB_FILE
        dashboard.DB_FILE = Path(self.folder.name) / "health.db"
        dashboard.clear_runtime_caches()
        dashboard.initialize_database()
        self.config = mock.patch.object(dashboard, "load_config", return_value={"guilds": {"111": {"guild_name": "Health Server"}}})
        self.config.start()
        with dashboard.database() as connection:
            self.problem_id = health.record_problem(
                connection, "permission", guild_id="111", channel_id="222",
                action="post submission", details="Needs Attach Files here.",
            )

    def tearDown(self):
        self.config.stop()
        self.dashboard.DB_FILE = self.original_db_file
        self.dashboard.clear_runtime_caches()
        self.folder.cleanup()

    def owner(self):
        ensure_site_owner(self.dashboard)
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["sdac_account_username"] = "baytae"
            session["csrf_token"] = "test-csrf"
        return client

    def test_page_needs_a_sign_in(self):
        response = self.dashboard.app.test_client().get("/admin/bot-health")
        self.assertIn(response.status_code, (302, 303))

    def test_owner_sees_problems_and_can_mark_them_fixed(self):
        client = self.owner()
        page = client.get("/admin/bot-health").get_data(as_text=True)
        self.assertIn("Bot health", page)
        self.assertIn("Needs Attach Files here.", page)
        self.assertIn("Health Server", page)
        self.assertIn("Missing permission", page)
        fixed = client.post(f"/admin/bot-health/{self.problem_id}/fixed", data={"csrf_token": "test-csrf"})
        self.assertEqual(fixed.status_code, 302)
        page = client.get("/admin/bot-health").get_data(as_text=True)
        self.assertNotIn("Needs Attach Files here.", page)
        self.assertIn("Needs Attach Files here.", client.get("/admin/bot-health?fixed=1").get_data(as_text=True))

    def test_marking_fixed_needs_the_form_token(self):
        response = self.owner().post(f"/admin/bot-health/{self.problem_id}/fixed", data={})
        self.assertEqual(response.status_code, 400)

    def test_sidebar_links_the_page(self):
        page = self.owner().get("/admin/bot-health").get_data(as_text=True)
        self.assertIn('href="/admin/bot-health', page)


if __name__ == "__main__":
    unittest.main()
