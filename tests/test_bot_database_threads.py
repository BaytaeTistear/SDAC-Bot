import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import bot
import dashboard


class GuessRecordingTests(unittest.TestCase):
    """/guess stores its result in a worker thread, so the bot never holds
    the database locked while it talks to Discord."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="sdac-guess-")
        self.original_db = bot.DB_FILE
        self.original_config = copy.deepcopy(bot.config)
        bot.DB_FILE = Path(self.temp_dir.name) / "guess.db"
        bot.initialize_database()
        with bot.database() as connection:
            connection.execute("""
                INSERT INTO guess_games (
                    guild_id, channel_id, answer, answer_display,
                    answer_aliases_json, hints_json, status, started_at
                )
                VALUES ('111', '222', 'naruto', 'Naruto', ?, '[]', 'active', ?)
            """, (json.dumps([{"normalized": "naruto", "display": "Naruto"}]), bot.utc_now_iso()))

    def tearDown(self):
        bot.DB_FILE = self.original_db
        bot.config.clear()
        bot.config.update(self.original_config)
        self.temp_dir.cleanup()

    def attempt(self, guess, user_id="333"):
        return bot.record_guess_attempt(
            "111", "222", user_id, f"user-{user_id}", guess,
            datetime.now(timezone.utc), "2026-12", 60,
        )

    def test_wrong_guess_then_cooldown(self):
        self.assertEqual(self.attempt("sasuke"), {"reply": "Incorrect. You can guess again in 60s."})
        self.assertIn("Wrong guess cooldown", self.attempt("naruto")["reply"])

    def test_correct_guess_scores_once(self):
        result = self.attempt("naruto")
        self.assertNotIn("reply", result)
        self.assertIn("points", result)
        self.assertEqual(self.attempt("naruto")["reply"], "You already guessed this one correctly.")
        with bot.database() as connection:
            winner = connection.execute("SELECT winner_user_id FROM guess_games").fetchone()[0]
        self.assertEqual(winner, "333")

    def test_no_game_in_channel(self):
        result = bot.record_guess_attempt(
            "111", "999", "333", "user", "naruto", datetime.now(timezone.utc), "2026-12", 60,
        )
        self.assertEqual(result, {"reply": "There is no active guessing game in this channel."})


class SharedStylesheetTests(unittest.TestCase):
    def test_pages_link_cached_stylesheets(self):
        client = dashboard.app.test_client()
        page = client.get("/account/login").get_data(as_text=True)
        self.assertIn('id="sdac-dashboard-redesign" href="/assets/look-', page)
        self.assertNotIn("<style id=\"sdac-dashboard-redesign\">", page)
        file_name = page.split('href="/assets/look-', 1)[1].split('"', 1)[0]
        response = client.get(f"/assets/look-{file_name}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/css")
        self.assertIn("immutable", response.headers["Cache-Control"])
        self.assertIn("--ui-bg", response.get_data(as_text=True))
        self.assertEqual(client.get("/assets/look-000000000000.css").status_code, 404)


if __name__ == "__main__":
    unittest.main()
