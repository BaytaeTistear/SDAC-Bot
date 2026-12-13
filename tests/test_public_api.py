import tempfile
import unittest
from pathlib import Path

import dashboard_public_api as public_api
from tests.site_owner import ensure_site_owner


class FeedCacheTests(unittest.TestCase):
    def test_answers_expire(self):
        cache = public_api.FeedCache(seconds=30)
        cache.set("/api/stats?", "answer", now=100)
        self.assertEqual(cache.get("/api/stats?", now=129), "answer")
        self.assertIsNone(cache.get("/api/stats?", now=130))

    def test_size_is_capped(self):
        cache = public_api.FeedCache(seconds=30, max_entries=3)
        for index in range(10):
            cache.set(f"/api/server/{index}?", index, now=100)
        self.assertLessEqual(len(cache._entries), 3)
        self.assertEqual(cache.get("/api/server/9?", now=101), 9)


class VisitorLimiterTests(unittest.TestCase):
    def test_limit_and_retry_after(self):
        limiter = public_api.VisitorLimiter(limit=3, window_seconds=60)
        self.assertEqual([limiter.retry_after("a", now=10 + i) for i in range(3)], [0, 0, 0])
        self.assertEqual(limiter.retry_after("a", now=20), 51)
        self.assertEqual(limiter.retry_after("b", now=20), 0, "other visitors are not affected")
        self.assertEqual(limiter.retry_after("a", now=71), 0, "the window moves on")

    def test_reset(self):
        limiter = public_api.VisitorLimiter(limit=1, window_seconds=60)
        limiter.retry_after("a", now=1)
        self.assertGreater(limiter.retry_after("a", now=2), 0)
        limiter.reset()
        self.assertEqual(limiter.retry_after("a", now=3), 0)


class PublicFeedWebsiteTests(unittest.TestCase):
    def setUp(self):
        import dashboard

        self.dashboard = dashboard
        self.folder = tempfile.TemporaryDirectory()
        self.original_db_file = dashboard.DB_FILE
        dashboard.DB_FILE = Path(self.folder.name) / "feeds.db"
        dashboard.initialize_database()
        dashboard.clear_runtime_caches()
        self.limiter = dashboard.app.extensions["sana_feed_limiter"]
        self.cache = dashboard.app.extensions["sana_feed_cache"]

    def tearDown(self):
        self.limiter.limit = public_api.FEED_LIMIT
        self.dashboard.clear_runtime_caches()
        self.dashboard.DB_FILE = self.original_db_file
        self.folder.cleanup()

    def test_feeds_are_shared_cached_and_open_to_other_pages(self):
        client = self.dashboard.app.test_client()
        first = client.get("/api/stats")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers["Access-Control-Allow-Origin"], "*")
        self.assertNotIn("X-Sana-Cache", first.headers)
        second = client.get("/api/stats")
        self.assertEqual(second.headers.get("X-Sana-Cache"), "hit")
        self.assertEqual(second.get_json(), first.get_json())

    def test_bursts_get_429_but_cached_answers_are_free(self):
        self.limiter.limit = 2
        client = self.dashboard.app.test_client()
        self.assertEqual(client.get("/api/stats").status_code, 200)
        self.assertEqual(client.get("/api/servers").status_code, 200)
        # Already cached: served without counting.
        self.assertEqual(client.get("/api/stats").headers.get("X-Sana-Cache"), "hit")
        blocked = client.get("/api/leaderboard")
        self.assertEqual(blocked.status_code, 429)
        self.assertTrue(int(blocked.headers["Retry-After"]) >= 1)
        self.assertIn("error", blocked.get_json())
        # Ordinary pages are never limited.
        self.assertLess(client.get("/status").status_code, 400)

    def test_a_website_change_empties_the_cache(self):
        client = self.dashboard.app.test_client()
        client.get("/api/stats")
        self.assertEqual(client.get("/api/stats").headers.get("X-Sana-Cache"), "hit")
        with self.dashboard.app.test_request_context("/x", method="POST"):
            response = self.dashboard.app.make_response(("ok", 200))
            self.dashboard.app.process_response(response)
        self.assertNotEqual(client.get("/api/stats").headers.get("X-Sana-Cache"), "hit")

    def test_signed_in_answers_are_not_shared(self):
        ensure_site_owner(self.dashboard)
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["sdac_account_username"] = "baytae"
        client.get("/api/servers")
        self.assertNotEqual(client.get("/api/servers").headers.get("X-Sana-Cache"), "hit")
        guest = self.dashboard.app.test_client()
        self.assertNotEqual(guest.get("/api/servers").headers.get("X-Sana-Cache"), "hit")


if __name__ == "__main__":
    unittest.main()
