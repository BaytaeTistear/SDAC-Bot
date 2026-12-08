import asyncio
import html
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.error import HTTPError

import levels
import sana_services
from tests.site_owner import ensure_site_owner


def memory_database():
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.row_factory = sqlite3.Row
    levels.ensure_levels_schema(connection)

    @contextmanager
    def database():
        yield connection
        connection.commit()

    return connection, database


class LevelMathTests(unittest.TestCase):
    def test_level_curve(self):
        self.assertEqual(levels.xp_for_next_level(0), 100)
        self.assertEqual(levels.xp_for_next_level(1), 155)
        self.assertEqual(levels.level_from_xp(99), 0)
        self.assertEqual(levels.level_from_xp(100), 1)
        self.assertEqual(levels.level_from_xp(254), 1)
        self.assertEqual(levels.level_from_xp(255), 2)
        self.assertEqual(levels.level_progress(300), (2, 45, 220))

    def test_role_rewards_stack_or_replace(self):
        rewards = levels.clean_role_rewards([
            {"level": 5, "role_id": "50"}, {"level": 10, "role_id": "100"}, {"level": 20, "role_id": "200"},
        ])
        self.assertEqual(levels.reward_role_changes(rewards, 12, stack=True), ({"50", "100"}, set()))
        self.assertEqual(levels.reward_role_changes(rewards, 12, stack=False), ({"100"}, {"50", "200"}))
        self.assertEqual(levels.reward_role_changes(rewards, 2, stack=False), (set(), set()))

    def test_settings_are_cleaned(self):
        settings = levels.level_settings({"levels": {
            "announce": "everywhere", "xp_rate": "99", "no_xp_channels": "1, 2 x", "motw_day": "Funday",
            "motw_time": "25:00", "message": "", "announce_channel": "abc",
        }})
        self.assertEqual(settings["announce"], "current")
        self.assertEqual(settings["xp_rate"], 5.0)
        self.assertEqual(settings["no_xp_channels"], ["1", "2"])
        self.assertEqual(settings["motw_day"], "monday")
        self.assertEqual(settings["motw_time"], "12:00")
        self.assertEqual(settings["message"], levels.DEFAULT_LEVEL_UP_MESSAGE)
        self.assertIsNone(settings["announce_channel"])

    def test_message_placeholders_ignore_other_braces(self):
        self.assertEqual(levels.fill_message("{player} hit {level} {unknown}", player="@a", level=3), "@a hit 3 {unknown}")

    def test_new_services_are_off_and_old_ones_on(self):
        features = sana_services.default_features()
        for key in ("levels", "activity_streaks", "member_of_week", "member_anniversaries"):
            self.assertFalse(features[key], key)
        for key in ("submissions", "guessing_games", "event_log", "reaction_roles", "daily_quotes"):
            self.assertTrue(features[key], key)
        self.assertEqual(sana_services.service_for_command("rank"), "levels")
        self.assertEqual(sana_services.service_for_command("createpoll"), "polls")
        self.assertIsNone(sana_services.service_for_command("sana"))


class LevelDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.connection, self.database = memory_database()

    def test_xp_and_streaks(self):
        award = lambda day, amount=20: levels.award_xp(self.connection, 1, 9, "Amy", amount, day, "now")
        self.assertEqual(award("2026-12-01")["streak"], 1)
        self.assertEqual(award("2026-12-01")["streak"], 1)
        self.assertEqual(award("2026-12-02")["streak"], 2)
        result = award("2026-12-04", 100)
        self.assertEqual((result["streak"], result["best_streak"]), (1, 2))
        self.assertEqual((result["old_level"], result["level"]), (0, 1))
        row = levels.member_row(self.connection, 1, 9)
        self.assertEqual((row["xp"], row["message_count"]), (160, 4))
        self.assertEqual(levels.shown_streak(row, "2026-12-05"), 1)
        self.assertEqual(levels.shown_streak(row, "2026-12-06"), 0)
        days = self.connection.execute("SELECT day, xp, messages FROM level_daily_activity ORDER BY day").fetchall()
        self.assertEqual([tuple(day) for day in days], [("2026-12-01", 40, 2), ("2026-12-02", 20, 1), ("2026-12-04", 100, 1)])

    def test_leaderboards(self):
        for user, xp in (("1", 500), ("2", 900), ("3", 100)):
            levels.award_xp(self.connection, 7, user, f"user{user}", xp, "2026-12-01", "now")
        levels.award_xp(self.connection, 7, "3", "user3", 1, "2026-12-02", "now")
        top = levels.xp_leaderboard(self.connection, 7)
        self.assertEqual([row["user_id"] for row in top], ["2", "1", "3"])
        self.assertEqual(levels.member_rank(self.connection, 7, 500), 2)
        current, best = levels.streak_leaderboards(self.connection, 7, "2026-12-02")
        self.assertEqual(current[0]["user_id"], "3")
        self.assertEqual(current[0]["streak"], 2)
        self.assertEqual(len(best), 3)

    def test_member_of_the_week_rewards_daily_activity(self):
        # A: 300 XP in one evening. B: 200 XP spread over 7 days (200 * 1.7 = 340 beats 300 * 1.1 = 330)
        levels.award_xp(self.connection, 1, "A", "A", 300, "2026-11-30", "now")
        for offset in range(7):
            day = (date(2026, 11, 30) + timedelta(days=offset)).isoformat()
            levels.award_xp(self.connection, 1, "B", "B", 200 // 7 + (200 % 7 if offset == 0 else 0), day, "now")
        winner = levels.claim_member_of_week(self.connection, 1, date(2026, 12, 7), "now")
        self.assertEqual(winner["user_id"], "B")
        self.assertEqual(winner["active_days"], 7)
        self.assertIsNone(levels.claim_member_of_week(self.connection, 1, date(2026, 12, 7), "now"))
        # next week B can't win twice in a row
        levels.award_xp(self.connection, 1, "B", "B", 999, "2026-12-08", "now")
        levels.award_xp(self.connection, 1, "A", "A", 10, "2026-12-08", "now")
        winner = levels.claim_member_of_week(self.connection, 1, date(2026, 12, 14), "now")
        self.assertEqual((winner["user_id"], winner["previous_user_id"]), ("A", "B"))
        # a quiet week is still recorded, so it isn't checked again
        self.assertEqual(levels.claim_member_of_week(self.connection, 1, date(2026, 12, 28), "now"), {"previous_user_id": "A"})
        self.assertEqual([row["user_id"] for row in levels.member_of_week_history(self.connection, 1)], ["A", "B"])

    def test_week_post_date(self):
        monday_noon = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(levels.week_post_date(monday_noon, "monday", "12:00"), date(2026, 12, 7))
        self.assertIsNone(levels.week_post_date(monday_noon - timedelta(minutes=1), "monday", "12:00"))
        self.assertEqual(levels.week_post_date(monday_noon + timedelta(hours=23), "monday", "12:00"), date(2026, 12, 7))
        self.assertIsNone(levels.week_post_date(monday_noon + timedelta(days=3), "monday", "12:00"))

    def test_anniversaries(self):
        self.assertEqual(levels.anniversary_years(date(2024, 12, 6), date(2026, 12, 6)), 2)
        self.assertEqual(levels.anniversary_years(date(2026, 12, 6), date(2026, 12, 6)), 0)
        self.assertEqual(levels.anniversary_years(date(2024, 2, 29), date(2025, 2, 28)), 1)
        self.assertEqual(levels.anniversary_years(date(2024, 2, 29), date(2028, 2, 28)), 0)
        self.assertEqual(levels.anniversary_years(date(2024, 2, 29), date(2028, 2, 29)), 4)
        self.assertEqual(levels.ordinal(1), "1st")
        self.assertEqual(levels.ordinal(12), "12th")
        self.assertEqual(levels.ordinal(23), "23rd")

    def test_earliest_join_date_is_kept(self):
        first = levels.remember_join_dates(self.connection, 1, [("5", "Amy", "2023-01-01T00:00:00+00:00")], "now")
        again = levels.remember_join_dates(self.connection, 1, [("5", "Amy", "2026-06-01T00:00:00+00:00")], "now")
        self.assertEqual(first, again)
        self.assertEqual(again["5"], "2023-01-01T00:00:00+00:00")
        self.assertEqual(levels.claim_anniversaries(self.connection, 1, [("5", 3)], "2026-01-01"), [("5", 3)])
        self.assertEqual(levels.claim_anniversaries(self.connection, 1, [("5", 3)], "2026-01-01"), [])


MEE6_PAGE = {
    "players": [
        {"id": "111", "username": "amy", "xp": 1000, "level": 4, "message_count": 50},
        {"id": "222", "username": "bob", "xp": 255, "message_count": 12},
        {"id": "not-a-user", "xp": 5},
    ],
    "role_rewards": [{"rank": 5, "role": {"id": "900", "name": "Regular"}}],
}


class Mee6ImportTests(unittest.TestCase):
    def setUp(self):
        self.connection, self.database = memory_database()

    def test_parse(self):
        players, rewards = levels.parse_mee6_pages(MEE6_PAGE)
        self.assertEqual([player["user_id"] for player in players], ["111", "222"])
        self.assertEqual(players[1]["level"], 2)
        self.assertEqual(rewards, [{"level": 5, "role_id": "900", "role_name": "Regular"}])
        with self.assertRaises(levels.LevelImportError):
            levels.parse_mee6_pages({"something": "else"})

    def test_import_twice_does_not_double_and_keeps_sana_xp(self):
        levels.award_xp(self.connection, 1, "111", "amy", 20, "2026-12-01", "now")
        players, _ = levels.parse_mee6_pages(MEE6_PAGE)
        self.assertEqual(levels.apply_import(self.connection, 1, players, "now"), (1, 1))
        self.assertEqual(levels.member_row(self.connection, 1, "111")["xp"], 1020)
        self.assertEqual(levels.apply_import(self.connection, 1, players, "now"), (0, 2))
        row = levels.member_row(self.connection, 1, "111")
        self.assertEqual((row["xp"], row["message_count"], row["level"]), (1020, 51, levels.level_from_xp(1020)))
        self.assertEqual(levels.member_row(self.connection, 1, "222")["xp"], 255)

    def test_staging(self):
        players, rewards = levels.parse_mee6_pages(MEE6_PAGE)
        levels.stage_import(self.connection, 1, "file", players, rewards, "now")
        staged = levels.staged_import(self.connection, 1)
        self.assertEqual((len(staged["players"]), staged["total_xp"]), (2, 1255))
        levels.discard_staged_import(self.connection, 1)
        self.assertIsNone(levels.staged_import(self.connection, 1))

    def test_private_leaderboard_message(self):
        def opener(request, timeout=0):
            raise HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))

        with self.assertRaises(levels.LevelImportError) as caught:
            levels.fetch_mee6_leaderboard("123", opener=opener)
        self.assertIn("private", str(caught.exception))

    def test_fetch_reads_every_page(self):
        calls = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def opener(request, timeout=0):
            calls.append(request.full_url)
            players = [{"id": str(index), "xp": 1} for index in range(levels.MEE6_PAGE_SIZE if len(calls) == 1 else 3)]
            return Response(json.dumps({"players": players}).encode())

        pages = levels.fetch_mee6_leaderboard("123", opener=opener)
        self.assertEqual(len(pages), 2)
        self.assertIn("page=1", calls[1])


class FakeRole:
    def __init__(self, role_id):
        self.id = role_id


class FakeMember:
    def __init__(self, member_id, guild, roles=()):
        self.id = member_id
        self.guild = guild
        self.bot = False
        self.name = f"member{member_id}"
        self.display_name = self.name
        self.mention = f"<@{member_id}>"
        self.roles = list(roles)
        self.added = []

    async def add_roles(self, *roles, reason=None):
        self.added.extend(roles)
        self.roles.extend(roles)

    async def remove_roles(self, *roles, reason=None):
        self.roles = [role for role in self.roles if role not in roles]


class FakeChannel:
    def __init__(self, channel_id):
        self.id = channel_id
        self.parent_id = None
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append(content)


class FakeGuild:
    def __init__(self, guild_id=1):
        self.id = guild_id
        self.name = "Test Server"
        self.role_objects = {900: FakeRole(900)}

    def get_role(self, role_id):
        return self.role_objects.get(role_id)

    def get_channel(self, channel_id):
        return None


class LevelTrackerTests(unittest.TestCase):
    def setUp(self):
        self.connection, self.database = memory_database()
        self.config = {"features": {"levels": True}, "levels": {"role_rewards": [{"level": 1, "role_id": "900"}]}}
        self.tracker = levels.LevelTracker(None, {
            "database": self.database,
            "get_guild_config": lambda guild_id, create=False: self.config,
            "guild_now": lambda guild_config: datetime(2026, 12, 7, 12, tzinfo=timezone.utc),
        }, rng=SimpleNamespace(randint=lambda low, high: 25))
        self.guild = FakeGuild()
        self.channel = FakeChannel(5)

    def message(self, member):
        return SimpleNamespace(guild=self.guild, author=member, channel=self.channel, webhook_id=None)

    def test_level_up_gives_role_and_announces_once_per_minute(self):
        member = FakeMember(9, self.guild)
        levels.award_xp(self.connection, 1, 9, "member9", 80, "2026-12-07", "now")
        asyncio.run(self.tracker.on_message(self.message(member)))
        self.assertEqual(levels.member_row(self.connection, 1, 9)["xp"], 105)
        self.assertEqual([role.id for role in member.added], [900])
        self.assertEqual(self.channel.sent, ["🎉 <@9> just reached **level 1**!"])
        asyncio.run(self.tracker.on_message(self.message(member)))  # cooldown: no XP
        self.assertEqual(levels.member_row(self.connection, 1, 9)["xp"], 105)

    def test_nothing_happens_when_switched_off_or_in_a_no_xp_channel(self):
        member = FakeMember(9, self.guild)
        self.config["features"]["levels"] = False
        asyncio.run(self.tracker.on_message(self.message(member)))
        self.assertIsNone(levels.member_row(self.connection, 1, 9))
        self.config["features"]["levels"] = True
        self.config["levels"]["no_xp_channels"] = ["5"]
        asyncio.run(self.tracker.on_message(self.message(member)))
        self.assertIsNone(levels.member_row(self.connection, 1, 9))

    def test_streaks_alone_count_activity_without_level_messages(self):
        self.config["features"] = {"levels": False, "activity_streaks": True}
        member = FakeMember(9, self.guild)
        levels.award_xp(self.connection, 1, 9, "member9", 80, "2026-12-06", "now")
        asyncio.run(self.tracker.on_message(self.message(member)))
        self.assertEqual(levels.member_row(self.connection, 1, 9)["current_streak"], 2)
        self.assertEqual(self.channel.sent, [])
        self.assertEqual(member.added, [])


class LevelWebsiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import dashboard

        cls.dashboard = dashboard

    def setUp(self):
        dashboard = self.dashboard
        self.temp_dir = tempfile.TemporaryDirectory(prefix="sdac-levels-")
        root = Path(self.temp_dir.name)
        self.original = (dashboard.DB_FILE, dashboard.CONFIG_FILE)
        dashboard.DB_FILE = root / "levels.db"
        dashboard.CONFIG_FILE = root / "config.json"
        dashboard.CONFIG_FILE.write_text(json.dumps({"guilds": {"111": {"guild_name": "Alpha"}}}), encoding="utf-8")
        dashboard.initialize_database()
        ensure_site_owner(dashboard, "site-owner")
        self.client = dashboard.app.test_client()
        with self.client.session_transaction() as session:
            session["sdac_account_username"] = "site-owner"
            session["sdac_admin"] = True
            session["sdac_admin_username"] = "site-owner"
        self.api = mock.patch.object(dashboard, "levels_discord_api", lambda method, path: (None, "offline in tests"))
        self.api.start()

    def tearDown(self):
        self.api.stop()
        self.dashboard.DB_FILE, self.dashboard.CONFIG_FILE = self.original
        self.temp_dir.cleanup()

    def csrf(self):
        with self.client.session_transaction() as session:
            return session.get("csrf_token") or session.get("_csrf_token") or ""

    def post(self, path, data, **kwargs):
        self.client.get(f"{path}?key={self.dashboard.ADMIN_KEY}&guild_id=111")
        token = self.csrf()
        return self.client.post(path, data={"key": self.dashboard.ADMIN_KEY, "guild_id": "111", "csrf_token": token, **data}, **kwargs)

    def features(self):
        return self.dashboard.load_config()["guilds"]["111"]["features"]

    def test_services_page_lists_every_service_and_saves(self):
        page = self.client.get(f"/admin/services?key={self.dashboard.ADMIN_KEY}&guild_id=111").get_data(as_text=True)
        for label in sana_services.SERVICE_LABELS.values():
            self.assertIn(html.escape(label, quote=False), page)
        response = self.post("/admin/services", {"service_levels": "1", "service_submissions": "1"})
        self.assertEqual(response.status_code, 302)
        features = self.features()
        self.assertTrue(features["levels"])
        self.assertTrue(features["submissions"])
        self.assertFalse(features["guessing_games"])

    def test_settings_page_no_longer_resets_services(self):
        self.post("/admin/services", {f"service_{key}": "1" for key in sana_services.SERVICE_KEYS})
        page = self.client.get(f"/admin/settings?key={self.dashboard.ADMIN_KEY}").get_data(as_text=True)
        self.assertIn("Turn services on or off on the Services page", page)
        self.assertNotIn('name="feature_levels"', page)

    def test_levels_page_settings_and_import(self):
        page = self.client.get(f"/admin/levels?key={self.dashboard.ADMIN_KEY}&guild_id=111").get_data(as_text=True)
        self.assertIn("Import from MEE6", page)
        self.assertIn('placeholder="Role ID"', page)  # Discord unavailable: typed IDs instead
        self.post("/admin/levels", {"action": "save_levels", "announce": "channel", "announce_channel": "555",
                                    "xp_rate": "1.5", "message": "{player} is level {level}"})
        stored = self.dashboard.load_config()["guilds"]["111"]["levels"]
        self.assertEqual((stored["announce"], stored["announce_channel"], stored["xp_rate"]), ("channel", "555", 1.5))
        self.post("/admin/levels", {"action": "save_rewards", "reward_level_1": "5", "reward_role_1": "900",
                                    "stack_rewards": "0", "also_sync": "1"})
        stored = self.dashboard.load_config()["guilds"]["111"]["levels"]
        self.assertEqual(stored["role_rewards"][0]["role_id"], "900")
        self.assertFalse(stored["stack_rewards"])
        self.assertTrue(stored["role_sync_requested"])

        upload = (io.BytesIO(json.dumps(MEE6_PAGE).encode()), "leaderboard.json")
        response = self.post("/admin/levels", {"action": "upload_mee6", "mee6_file": upload}, content_type="multipart/form-data")
        self.assertIn("Read+2+members", response.headers["Location"].replace("%20", "+"))
        page = self.client.get(f"/admin/levels?key={self.dashboard.ADMIN_KEY}&guild_id=111").get_data(as_text=True)
        self.assertIn("Ready to import", page)
        self.post("/admin/levels", {"action": "confirm_import", "use_rewards": "1"})
        with self.dashboard.database() as connection:
            row = levels.member_row(connection, "111", "111")
        self.assertEqual(row["xp"], 1000)
        self.assertEqual(self.dashboard.load_config()["guilds"]["111"]["levels"]["role_rewards"][0]["role_name"], "Regular")

    def test_mee6_fetch_errors_are_shown(self):
        with mock.patch.object(levels, "urlopen", side_effect=HTTPError("u", 403, "Forbidden", {}, io.BytesIO(b""))):
            response = self.post("/admin/levels", {"action": "fetch_mee6"})
        self.assertIn("error=1", response.headers["Location"])

    def test_public_leaderboard_only_when_switched_on(self):
        self.assertEqual(self.client.get("/levels/111").status_code, 404)
        self.post("/admin/services", {"service_levels": "1", "service_activity_streaks": "1"})
        with self.dashboard.database() as connection:
            levels.ensure_levels_schema(connection)
            levels.award_xp(connection, "111", "9", "Amy", 300, "2026-12-01", "now")
        with self.client.session_transaction() as session:
            session.clear()
        page = self.client.get("/levels/111").get_data(as_text=True)
        self.assertIn("Amy", page)
        self.assertIn("Top 10 current streaks", page)
        self.assertIn("Alpha", self.client.get("/levels").get_data(as_text=True))


class BotLevelCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        cls.tmp.close()
        os.environ["SDAC_DB_FILE"] = cls.tmp.name
        import bot

        cls.bot = bot

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(cls.tmp.name)
        except OSError:
            pass

    def test_commands_and_listeners_are_registered(self):
        names = {command.name for command in self.bot.tree.get_commands()}
        self.assertTrue({"rank", "leaderboard"} <= names)
        for name in levels.LISTENER_NAMES:
            self.assertIn(name, self.bot.bot.extra_events)
        self.assertFalse(self.bot.DEFAULT_FEATURES["levels"])

    def test_switched_off_service_blocks_its_commands(self):
        sent = []

        async def send_message(text, ephemeral=False):
            sent.append(text)

        interaction = SimpleNamespace(
            guild_id=1, command=SimpleNamespace(name="createpoll"),
            response=SimpleNamespace(send_message=send_message), user=SimpleNamespace(id=2),
        )
        with mock.patch.object(self.bot, "refresh_config_from_database", lambda: None), \
                mock.patch.object(self.bot, "get_guild_config", lambda guild_id, create=True: {"features": {"polls": False}}):
            allowed = asyncio.run(self.bot.sdac_global_interaction_check(interaction))
        self.assertFalse(allowed)
        self.assertIn("Polls", sent[0])


if __name__ == "__main__":
    unittest.main()


class LevelExtrasTests(unittest.TestCase):
    """Role XP bonuses, admin XP changes, the saved cooldown, role warnings and rank cards."""

    def setUp(self):
        self.connection, self.database = memory_database()

    def test_role_bonus_uses_the_best_role(self):
        settings = levels.level_settings({"levels": {"role_multipliers": [
            {"role_id": "1", "multiplier": "1.5"}, {"role_id": "2", "multiplier": 2},
            {"role_id": "3", "multiplier": 0.5}, {"role_id": "x", "multiplier": 3},
        ]}})
        self.assertEqual([item["role_id"] for item in settings["role_multipliers"]], ["2", "1"])
        self.assertEqual(levels.role_multiplier(settings, [1, 2]), 2.0)
        self.assertEqual(levels.role_multiplier(settings, ["1"]), 1.5)
        self.assertEqual(levels.role_multiplier(settings, []), 1.0)

    def test_xp_changes(self):
        self.assertEqual(levels.xp_after_change(500, "add", 100), 600)
        self.assertEqual(levels.xp_after_change(500, "remove", 900), 0)
        self.assertEqual(levels.xp_after_change(500, "set_xp", 42), 42)
        self.assertEqual(levels.xp_after_change(500, "set_level", 2), 255)
        with self.assertRaises(ValueError):
            levels.xp_after_change(0, "set_level", levels.MAX_LEVEL + 1)
        levels.award_xp(self.connection, 1, 9, "Amy", 300, "2026-12-07", "now")
        result = levels.change_member_xp(self.connection, 1, 9, "", "remove", 250, "later")
        self.assertEqual((result["old_level"], result["level"], result["xp"]), (2, 0, 50))
        row = levels.member_row(self.connection, 1, 9)
        self.assertEqual((row["username"], row["current_streak"]), ("Amy", 1))  # not activity
        self.assertEqual(levels.weekly_xp(self.connection, 1, "2026-12-01", "2026-12-08")["9"], (300, 1))

    def test_find_member_by_id_mention_or_name(self):
        levels.award_xp(self.connection, 1, 9, "Amy", 30, "2026-12-07", "now")
        self.assertEqual(levels.find_level_member(self.connection, 1, "<@9>")[0]["username"], "Amy")
        self.assertEqual(levels.find_level_member(self.connection, 1, "amy")[0]["user_id"], "9")
        self.assertEqual(levels.find_level_member(self.connection, 1, "12345")[0]["user_id"], "12345")
        row, problem = levels.find_level_member(self.connection, 1, "Bob")
        self.assertIsNone(row)
        self.assertIn("Bob", problem)

    def test_cooldown_is_saved_so_restarts_do_not_reset_it(self):
        start = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
        self.assertIsNotNone(levels.award_xp(self.connection, 1, 9, "Amy", 20, "2026-12-07", start.isoformat(), 60))
        soon = (start + timedelta(seconds=30)).isoformat()
        self.assertIsNone(levels.award_xp(self.connection, 1, 9, "Amy", 20, "2026-12-07", soon, 60))
        later = (start + timedelta(seconds=61)).isoformat()
        self.assertEqual(levels.award_xp(self.connection, 1, 9, "Amy", 20, "2026-12-07", later, 60)["xp"], 40)

    def test_role_problems(self):
        roles = [
            {"id": "1", "name": "@everyone", "position": 0, "permissions": "0"},
            {"id": "10", "name": "Sana", "position": 5, "permissions": str(levels.MANAGE_ROLES_BIT)},
            {"id": "20", "name": "Low", "position": 2, "permissions": "0"},
            {"id": "30", "name": "High", "position": 8, "permissions": "0"},
            {"id": "40", "name": "Booster", "position": 1, "permissions": "0", "managed": True},
        ]
        overall, problems = levels.role_problems(roles, ["10"], "1")
        self.assertEqual(overall, "")
        self.assertNotIn("20", problems)
        self.assertIn("Move Sana's role above it", problems["30"])
        self.assertIn("integration", problems["40"])
        roles[1]["permissions"] = "0"
        overall, _ = levels.role_problems(roles, ["10"], "1")
        self.assertIn("Manage Roles", overall)

    def test_rank_card_is_a_png(self):
        png = levels.render_rank_card("Amy", 3, 40, 245, 1, 555, streak=4)
        self.assertTrue(png.startswith(b"\x89PNG"))
        from PIL import Image
        self.assertEqual(Image.open(io.BytesIO(png)).size, levels.RANK_CARD_SIZE)

    def test_tracker_uses_role_bonus_and_admin_lowering_takes_higher_roles(self):
        config = {"features": {"levels": True}, "levels": {
            "role_rewards": [{"level": 1, "role_id": "900"}, {"level": 5, "role_id": "901"}],
            "role_multipliers": [{"role_id": "77", "multiplier": 2}],
        }}
        tracker = levels.LevelTracker(None, {
            "database": self.database,
            "get_guild_config": lambda guild_id, create=False: config,
            "guild_now": lambda guild_config: datetime(2026, 12, 7, 12, tzinfo=timezone.utc),
        }, rng=SimpleNamespace(randint=lambda low, high: 20))
        guild = FakeGuild()
        guild.role_objects[901] = FakeRole(901)
        member = FakeMember(9, guild, roles=[FakeRole(77)])
        asyncio.run(tracker.on_message(SimpleNamespace(guild=guild, author=member, channel=FakeChannel(5), webhook_id=None)))
        self.assertEqual(levels.member_row(self.connection, 1, 9)["xp"], 40)
        member.roles += [guild.role_objects[900], guild.role_objects[901]]
        settings = levels.level_settings(config)
        asyncio.run(tracker.apply_role_rewards(member, 2, settings, take_higher=True))
        self.assertEqual(sorted(role.id for role in member.roles), [77, 900])


class LevelWebsiteExtrasTests(LevelWebsiteTests):
    """The XP bonus, XP change and role warning parts of the Levels page."""

    def test_xp_bonuses_and_rank_card_setting_save(self):
        self.post("/admin/levels", {"action": "save_multipliers", "multiplier_role_1": "77", "multiplier_value_1": "1.5"})
        self.post("/admin/levels", {"action": "save_levels", "announce": "current", "xp_rate": "1", "rank_card": "text"})
        stored = self.dashboard.load_config()["guilds"]["111"]["levels"]
        self.assertEqual(stored["role_multipliers"], [{"role_id": "77", "multiplier": 1.5}])
        self.assertEqual(stored["rank_card"], "text")
        response = self.post("/admin/levels", {"action": "save_multipliers", "multiplier_role_1": "77", "multiplier_value_1": "9"})
        self.assertIn("error=1", response.headers["Location"])

    def test_change_xp_updates_level_roles(self):
        self.post("/admin/levels", {"action": "save_rewards", "reward_level_1": "1", "reward_role_1": "900",
                                    "reward_level_2": "3", "reward_role_2": "901", "stack_rewards": "1"})
        with self.dashboard.database() as connection:
            levels.ensure_levels_schema(connection)
            levels.award_xp(connection, "111", "9", "Amy", 600, "2026-12-07", "now")
        calls = []

        def api(method, path):
            calls.append((method, path))
            if path == "/guilds/111/members/9":
                return {"roles": ["900", "901"]}, ""
            return {}, ""

        self.api.stop()
        with mock.patch.object(self.dashboard, "levels_discord_api", api):
            response = self.post("/admin/levels", {"action": "change_xp", "member": "Amy", "change": "set_level", "amount": "1"})
        self.api.start()
        self.assertNotIn("error=1", response.headers["Location"])
        with self.dashboard.database() as connection:
            self.assertEqual(levels.member_row(connection, "111", "9")["xp"], 100)
        self.assertIn(("DELETE", "/guilds/111/members/9/roles/901"), calls)
        self.assertNotIn(("DELETE", "/guilds/111/members/9/roles/900"), calls)

    def test_roles_sana_cannot_give_are_flagged(self):
        self.post("/admin/levels", {"action": "save_rewards", "reward_level_1": "5", "reward_role_1": "30", "stack_rewards": "1"})

        def api(method, path):
            if path.endswith("/roles"):
                return [{"id": "111", "name": "@everyone", "position": 0, "permissions": "0"},
                        {"id": "10", "name": "Sana", "position": 5, "permissions": str(levels.MANAGE_ROLES_BIT)},
                        {"id": "30", "name": "High", "position": 8, "permissions": "0"}], ""
            if path == "/users/@me":
                return {"id": "500"}, ""
            if path == "/guilds/111/members/500":
                return {"roles": ["10"]}, ""
            return [], ""

        self.api.stop()
        with mock.patch.object(self.dashboard, "levels_discord_api", api):
            page = self.client.get(f"/admin/levels?key={self.dashboard.ADMIN_KEY}&guild_id=111").get_data(as_text=True)
        self.api.start()
        self.assertIn("Sana can&#39;t give this role", page.replace("Sana can't", "Sana can&#39;t"))
        self.assertIn("Move Sana", page)


class BotXpCommandTests(BotLevelCommandTests):
    def test_xp_command_is_registered_for_admins(self):
        command = self.bot.tree.get_command("xp")
        self.assertIsNotNone(command)
        self.assertEqual(sana_services.service_for_command("xp"), "levels")
        self.assertTrue(command.default_permissions.manage_guild)
