import asyncio
import csv
import io
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from tests.site_owner import ensure_site_owner

import discord

import event_log

# The real lookup waits for Discord to write late audit-log entries; tests don't wait.
event_log.AUDIT_RETRY_DELAYS = ()


def memory_database():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    event_log.ensure_event_log_schema(connection)

    @contextmanager
    def database():
        yield connection
        connection.commit()

    return connection, database


class FakeAuditEntry:
    def __init__(self, user, target_id, reason="", age_seconds=1):
        self.user = user
        self.target = SimpleNamespace(id=target_id)
        self.reason = reason
        self.created_at = datetime.now(timezone.utc) - timedelta(seconds=age_seconds)


class FakeGuild:
    def __init__(self, guild_id=111, entries=None, view_audit_log=True):
        self.id = guild_id
        self.entries = entries or {}
        self.me = SimpleNamespace(guild_permissions=SimpleNamespace(view_audit_log=view_audit_log))
        self.channels = {}
        self.sent = []

    def audit_logs(self, limit=6, action=None):
        entries = list(self.entries.get(action, []))

        async def generator():
            for entry in entries:
                yield entry

        return generator()

    def get_channel(self, channel_id):
        return self.channels.get(channel_id)

    def get_channel_or_thread(self, channel_id):
        return self.channels.get(channel_id)


def user(user_id, name, bot=False):
    return SimpleNamespace(id=user_id, name=name, discriminator="0", global_name=None, bot=bot)


def make_logger(guild, config=None):
    connection, database = memory_database()
    fake_bot = SimpleNamespace(
        intents=SimpleNamespace(members=True),
        get_guild=lambda guild_id: guild if guild_id == guild.id else None,
    )
    guild_config = config if config is not None else {}
    logger = event_log.EventLogger(fake_bot, {
        "database": database,
        "get_guild_config": lambda guild_id, create=False: guild_config,
    })
    return logger, connection


def rows(connection):
    return [dict(row) for row in connection.execute("SELECT * FROM discord_event_log ORDER BY id")]


class EventLogStorageTests(unittest.TestCase):
    def test_record_and_prune_keep_recent_events(self):
        connection, _ = memory_database()
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        event_log.record_event(connection, 1, "member_join", created_at=(now - timedelta(days=40)).isoformat())
        event_log.record_event(connection, 1, "member_leave", created_at=(now - timedelta(days=5)).isoformat())

        self.assertEqual(event_log.prune_event_log(connection, 0, now=now), 0)
        self.assertEqual(event_log.prune_event_log(connection, 30, now=now), 1)
        remaining = [row["event_type"] for row in rows(connection)]
        self.assertEqual(remaining, ["member_leave"])

    def test_long_text_is_clipped(self):
        connection, _ = memory_database()
        row = event_log.record_event(connection, 1, "message_delete", before_text="x" * 9000)
        self.assertEqual(len(row["before_text"]), event_log.MAX_TEXT_LENGTH)

    def test_filters_scope_search_group_and_dates(self):
        connection, _ = memory_database()
        event_log.record_event(connection, 111, "message_edit", before_text="hello world", after_text="hello there",
                               created_at="2026-11-30T10:00:00+00:00")
        event_log.record_event(connection, 111, "member_ban", target_name="spammer", actor_name="mod",
                               created_at="2026-12-01T23:30:00+00:00")
        event_log.record_event(connection, 222, "message_delete", before_text="hello other server",
                               created_at="2026-12-01T10:00:00+00:00")

        where, params = event_log.build_event_filters(guild_ids=["111"], search="hello")
        found, total, _, _ = event_log.query_events(connection, where, params)
        self.assertEqual(total, 1)
        self.assertEqual(found[0]["event_type"], "message_edit")

        where, params = event_log.build_event_filters(guild_ids=["111", "222"], group="moderation")
        self.assertEqual([row["event_type"] for row in event_log.query_events(connection, where, params)[0]], ["member_ban"])

        where, params = event_log.build_event_filters(guild_ids=["111", "222"], date_from="2026-12-01", date_to="2026-12-01")
        self.assertEqual(event_log.query_events(connection, where, params)[1], 2)

        where, params = event_log.build_event_filters(guild_ids=[])
        self.assertEqual(event_log.query_events(connection, where, params)[1], 0)

    def test_several_categories_can_be_combined(self):
        connection, _ = memory_database()
        for event_type in ("message_edit", "member_join", "member_ban", "role_create"):
            event_log.record_event(connection, 1, event_type)

        def types(**filters):
            where, params = event_log.build_event_filters(guild_ids=["1"], **filters)
            return sorted(row["event_type"] for row in event_log.query_events(connection, where, params)[0])

        self.assertEqual(types(groups=["messages", "members", "server"]), ["member_join", "message_edit", "role_create"])
        self.assertEqual(types(groups=["moderation"]), ["member_ban"])
        self.assertEqual(types(groups=list(event_log.EVENT_GROUPS)), types())
        self.assertEqual(types(groups=["bogus"]), types())
        self.assertEqual(types(group="members"), ["member_join"])

    def test_sort_by_who_did_it_and_who_was_affected(self):
        connection, _ = memory_database()
        event_log.record_event(connection, 1, "member_roles", target_name="zed", actor_name="bob",
                               created_at="2026-12-01T10:00:00+00:00")
        event_log.record_event(connection, 1, "member_roles", target_name="amy", actor_name="",
                               created_at="2026-12-03T10:00:00+00:00")
        event_log.record_event(connection, 1, "member_ban", target_name="Mia", actor_name="Alice",
                               created_at="2026-12-02T10:00:00+00:00")
        event_log.record_event(connection, 1, "member_kick", target_name="kai", actor_name="bob",
                               created_at="2026-12-04T10:00:00+00:00")
        where, params = event_log.build_event_filters(guild_ids=["1"])

        def order(sort, field):
            return [row[field] for row in event_log.query_events(connection, where, params, sort=sort)[0]]

        self.assertEqual(order("newest", "target_name"), ["kai", "amy", "Mia", "zed"])
        self.assertEqual(order("oldest", "target_name"), ["zed", "Mia", "amy", "kai"])
        self.assertEqual(order("actor", "target_name"), ["Mia", "kai", "zed", "amy"])
        self.assertEqual(order("target", "target_name"), ["amy", "kai", "Mia", "zed"])
        self.assertEqual(order("nonsense", "target_name"), order("newest", "target_name"))
        exported = [row["target_name"] for row in event_log.iter_all_events(connection, where, params, sort="target")]
        self.assertEqual(exported, ["amy", "kai", "Mia", "zed"])
        self.assertEqual(event_log.people_in_events(connection, where, params, "actor_name"), [("bob", 2), ("Alice", 1)])

    def test_role_filter_finds_added_and_removed_roles(self):
        connection, _ = memory_database()
        event_log.record_event(connection, 1, "member_roles", target_name="tooru",
                               before_text="Rewarded VIP, PC", after_text="PC", details="Removed: Rewarded VIP")
        event_log.record_event(connection, 1, "member_roles", target_name="amy",
                               before_text="PC", after_text="PC, Rewarded VIP", details="Added: Rewarded VIP")
        event_log.record_event(connection, 1, "member_roles", target_name="kai", before_text="Rewarded VIP",
                               after_text="Rewarded VIP, Helper", details="Added: Helper")
        event_log.record_event(connection, 1, "member_roles", target_name="mia",
                               details="Added: Helper; Removed: rewarded vip")
        event_log.record_event(connection, 1, "role_update", target_name="Rewarded VIP", before_text="Name: VIP")

        def names(**filters):
            where, params = event_log.build_event_filters(guild_ids=["1"], **filters)
            return sorted(row["target_name"] for row in event_log.query_events(connection, where, params)[0])

        self.assertEqual(names(role="Rewarded VIP", role_change="removed"), ["mia", "tooru"])
        self.assertEqual(names(role="rewarded vip", role_change="added"), ["amy"])
        self.assertEqual(names(role="Rewarded VIP"), ["Rewarded VIP", "amy", "mia", "tooru"])
        self.assertEqual(names(role="Helper", role_change="removed"), [])
        self.assertEqual(names(role_change="removed"), ["Rewarded VIP", "amy", "kai", "mia", "tooru"])
        where, params = event_log.build_event_filters(guild_ids=["1"])
        self.assertEqual(event_log.roles_in_events(connection, where, params),
                         [("Helper", 2), ("Rewarded VIP", 2), ("rewarded vip", 1)])

    def test_pagination(self):
        connection, _ = memory_database()
        for index in range(30):
            event_log.record_event(connection, 1, "member_join", target_id=index,
                                   created_at=f"2026-12-01T10:{index:02d}:00+00:00")
        where, params = event_log.build_event_filters(guild_ids=["1"])
        page_rows, total, page, total_pages = event_log.query_events(connection, where, params, page=2, page_size=25)
        self.assertEqual((total, page, total_pages, len(page_rows)), (30, 2, 2, 5))
        page_rows, _, page, _ = event_log.query_events(connection, where, params, page=99, page_size=25)
        self.assertEqual(page, 2)

    def test_csv_export_has_header_and_neutralises_formulas(self):
        text = event_log.events_to_csv([{
            "created_at": "2026-12-01T00:00:00+00:00",
            "guild_id": "1",
            "event_type": "message_edit",
            "before_text": "=HYPERLINK(\"x\")",
            "after_text": "fine",
        }])
        parsed = list(csv.reader(io.StringIO(text)))
        self.assertEqual(parsed[0], list(event_log.CSV_COLUMNS))
        row = dict(zip(parsed[0], parsed[1]))
        self.assertEqual(row["event_label"], "Message edited")
        self.assertTrue(row["before_text"].startswith("'="))


def snowflake_at(moment, sequence=0):
    return str(((int(moment.timestamp() * 1000) - event_log.DISCORD_EPOCH_MS) << 22) + sequence)


class FillMissingActorsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)
        self.connection, _ = memory_database()
        self.calls = []

    def fetcher(self, pages):
        def fetch(guild_id, action_type, before):
            self.calls.append((guild_id, action_type, before))
            return pages.get((action_type, before), {})
        return fetch

    def test_role_change_gets_the_nearest_matching_entry(self):
        when = self.now - timedelta(days=2)
        event_log.record_event(self.connection, 111, "member_roles", target_id="9", target_name="Tooru",
                               created_at=when.isoformat())
        event_log.record_event(self.connection, 111, "member_roles", target_id="10", target_name="Other",
                               created_at=when.isoformat())
        pages = {(25, None): {
            "users": [{"id": "2", "username": "baytae", "global_name": "Baytae", "discriminator": "0"},
                      {"id": "3", "username": "wrong", "discriminator": "0"}],
            "audit_log_entries": [
                {"id": snowflake_at(when + timedelta(seconds=2)), "user_id": "2", "target_id": "9", "reason": "event over"},
                {"id": snowflake_at(when + timedelta(minutes=30)), "user_id": "3", "target_id": "9"},
                {"id": snowflake_at(when - timedelta(minutes=10)), "user_id": "3", "target_id": "10"},
            ],
        }}
        result = event_log.fill_missing_actors(self.connection, 111, self.fetcher(pages), now=self.now)
        self.assertEqual(result, {"checked": 2, "filled": 1})
        saved = {row["target_id"]: row for row in rows(self.connection)}
        self.assertEqual(saved["9"]["actor_id"], "2")
        self.assertEqual(saved["9"]["actor_name"], "Baytae (baytae)")
        self.assertEqual(saved["9"]["reason"], "event over")
        self.assertEqual(saved["10"]["actor_name"], "")

    def test_events_older_than_discord_keeps_are_left_alone(self):
        event_log.record_event(self.connection, 111, "member_roles", target_id="9",
                               created_at=(self.now - timedelta(days=60)).isoformat())
        event_log.record_event(self.connection, 111, "member_join", target_id="9",
                               created_at=(self.now - timedelta(days=1)).isoformat())
        event_log.record_event(self.connection, 111, "member_ban", target_id="9", actor_id="2", actor_name="mod",
                               created_at=(self.now - timedelta(days=1)).isoformat())
        result = event_log.fill_missing_actors(self.connection, 111, self.fetcher({}), now=self.now)
        self.assertEqual(result, {"checked": 0, "filled": 0})
        self.assertEqual(self.calls, [])

    def test_guessed_nickname_actor_is_corrected_and_pages_are_followed(self):
        when = self.now - timedelta(days=3)
        event_log.record_event(self.connection, 111, "member_nickname", target_id="9", actor_id="9",
                               actor_name="member", created_at=when.isoformat())
        filler = [{"id": snowflake_at(self.now - timedelta(hours=1), index), "user_id": "4", "target_id": "8"}
                  for index in range(100)]
        last = filler[-1]["id"]
        pages = {
            (24, None): {"users": [], "audit_log_entries": filler},
            (24, last): {"users": [{"id": "2", "username": "mod", "discriminator": "0"}],
                         "audit_log_entries": [{"id": snowflake_at(when), "user_id": "2", "target_id": "9"}]},
        }
        result = event_log.fill_missing_actors(self.connection, 111, self.fetcher(pages), now=self.now)
        self.assertEqual(result["filled"], 1)
        self.assertEqual(rows(self.connection)[0]["actor_name"], "mod")
        self.assertEqual([call[2] for call in self.calls], [None, last])

    def test_bulk_delete_matches_on_channel(self):
        when = self.now - timedelta(hours=5)
        event_log.record_event(self.connection, 111, "message_bulk_delete", channel_id="77", created_at=when.isoformat())
        pages = {(73, None): {"users": [{"id": "2", "username": "mod", "discriminator": "0"}],
                              "audit_log_entries": [{"id": snowflake_at(when), "user_id": "2", "target_id": "77"}]}}
        event_log.fill_missing_actors(self.connection, 111, self.fetcher(pages), now=self.now)
        self.assertEqual(rows(self.connection)[0]["actor_id"], "2")


class EventLoggerTests(unittest.TestCase):
    def test_message_edit_records_before_and_after(self):
        guild = FakeGuild()
        guild.channels[5] = SimpleNamespace(id=5, name="general")
        logger, connection = make_logger(guild)
        payload = SimpleNamespace(
            guild_id=111, channel_id=5, message_id=99,
            data={"content": "after text", "author": {"id": "7", "username": "alice"}},
            cached_message=SimpleNamespace(content="before text"),
        )
        asyncio.run(logger.on_raw_message_edit(payload))
        saved = rows(connection)
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["before_text"], "before text")
        self.assertEqual(saved[0]["after_text"], "after text")
        self.assertEqual(saved[0]["channel_name"], "general")

    def test_bot_and_embed_only_edits_are_ignored(self):
        guild = FakeGuild()
        logger, connection = make_logger(guild)
        bot_payload = SimpleNamespace(guild_id=111, channel_id=5, message_id=1,
                                      data={"content": "x", "author": {"id": "1", "bot": True}}, cached_message=None)
        embed_payload = SimpleNamespace(guild_id=111, channel_id=5, message_id=2,
                                        data={"embeds": [], "author": {"id": "1"}}, cached_message=None)
        asyncio.run(logger.on_raw_message_edit(bot_payload))
        asyncio.run(logger.on_raw_message_edit(embed_payload))
        self.assertEqual(rows(connection), [])

    def test_events_in_the_log_channel_are_skipped(self):
        guild = FakeGuild()
        logger, connection = make_logger(guild, {event_log.EVENT_LOG_CONFIG_KEY: 5})
        payload = SimpleNamespace(guild_id=111, channel_id=5, message_id=3, cached_message=None)
        asyncio.run(logger.on_raw_message_delete(payload))
        self.assertEqual(rows(connection), [])

    def test_uncached_delete_is_recorded_with_note(self):
        guild = FakeGuild()
        logger, connection = make_logger(guild)
        payload = SimpleNamespace(guild_id=111, channel_id=6, message_id=3, cached_message=None)
        asyncio.run(logger.on_raw_message_delete(payload))
        saved = rows(connection)
        self.assertEqual(saved[0]["event_type"], "message_delete")
        self.assertIn("not in Sana's message cache", saved[0]["details"])

    def test_member_remove_with_kick_entry_is_a_kick(self):
        moderator = user(2, "mod")
        guild = FakeGuild(entries={discord.AuditLogAction.kick: [FakeAuditEntry(moderator, 9, "spam")]})
        logger, connection = make_logger(guild)
        member = SimpleNamespace(id=9, name="spammer", discriminator="0", global_name=None, guild=guild, roles=[])
        asyncio.run(logger.on_member_remove(member))
        saved = rows(connection)
        self.assertEqual(saved[0]["event_type"], "member_kick")
        self.assertEqual(saved[0]["actor_name"], "mod")
        self.assertEqual(saved[0]["reason"], "spam")

    def test_member_remove_without_audit_entry_is_a_leave(self):
        guild = FakeGuild()
        logger, connection = make_logger(guild)
        member = SimpleNamespace(id=9, name="leaver", discriminator="0", global_name=None, guild=guild, roles=[])
        asyncio.run(logger.on_member_remove(member))
        self.assertEqual(rows(connection)[0]["event_type"], "member_leave")

    def test_old_audit_entries_are_not_used(self):
        moderator = user(2, "mod")
        guild = FakeGuild(entries={discord.AuditLogAction.kick: [FakeAuditEntry(moderator, 9, age_seconds=600)]})
        logger, _ = make_logger(guild)
        actor, _ = asyncio.run(logger.find_audit_entry(guild, "kick", 9))
        self.assertIsNone(actor)

    def test_missing_audit_permission_gives_unknown_actor(self):
        guild = FakeGuild(view_audit_log=False,
                          entries={discord.AuditLogAction.ban: [FakeAuditEntry(user(2, "mod"), 9)]})
        logger, connection = make_logger(guild)
        asyncio.run(logger.on_member_ban(guild, user(9, "spammer")))
        saved = rows(connection)
        self.assertEqual(saved[0]["event_type"], "member_ban")
        self.assertEqual(saved[0]["actor_name"], "")

    def test_missing_audit_permission_is_shown_on_bot_health(self):
        import sana_bot_health

        guild = FakeGuild(view_audit_log=False)
        logger, connection = make_logger(guild)
        asyncio.run(logger.on_member_ban(guild, user(9, "spammer")))
        problems = sana_bot_health.problem_rows(connection)
        self.assertEqual(len(problems), 1)
        self.assertEqual(problems[0]["kind"], "permission")
        self.assertIn("View Audit Log", problems[0]["details"])

    def test_role_change_waits_for_a_late_audit_entry(self):
        moderator = user(2, "Baytae")

        class LateGuild(FakeGuild):
            reads = 0

            def audit_logs(self, limit=6, action=None):
                LateGuild.reads += 1
                if LateGuild.reads == 1:
                    self.entries = {}
                else:
                    self.entries = {discord.AuditLogAction.member_role_update: [FakeAuditEntry(moderator, 9)]}
                return FakeGuild.audit_logs(self, limit, action)

        guild = LateGuild()
        logger, connection = make_logger(guild)
        everyone = SimpleNamespace(id=1, name="@everyone")
        red = SimpleNamespace(id=3, name="Hori Claus Red")
        common = dict(id=9, nick=None, timed_out_until=None, guild=guild, name="member", discriminator="0", global_name=None)
        before = SimpleNamespace(roles=[everyone, red], **common)
        after = SimpleNamespace(roles=[everyone], **common)
        with mock.patch.object(event_log, "AUDIT_RETRY_DELAYS", (0, 0)):
            asyncio.run(logger.on_member_update(before, after))
        saved = rows(connection)
        self.assertEqual(saved[0]["event_type"], "member_roles")
        self.assertEqual(saved[0]["actor_name"], "Baytae")
        self.assertEqual(LateGuild.reads, 2)

    def test_member_update_records_nickname_roles_and_timeout(self):
        moderator = user(2, "mod")
        guild = FakeGuild(entries={
            discord.AuditLogAction.member_update: [FakeAuditEntry(moderator, 9, "cool down")],
            discord.AuditLogAction.member_role_update: [FakeAuditEntry(moderator, 9)],
        })
        logger, connection = make_logger(guild)
        everyone = SimpleNamespace(id=1, name="@everyone")
        helper = SimpleNamespace(id=3, name="Helper")
        until = datetime.now(timezone.utc) + timedelta(hours=1)
        before = SimpleNamespace(id=9, nick="old", roles=[everyone], timed_out_until=None, guild=guild,
                                 name="member", discriminator="0", global_name=None)
        after = SimpleNamespace(id=9, nick="new", roles=[everyone, helper], timed_out_until=until, guild=guild,
                                name="member", discriminator="0", global_name=None)
        asyncio.run(logger.on_member_update(before, after))
        saved = {row["event_type"]: row for row in rows(connection)}
        self.assertEqual(set(saved), {"member_nickname", "member_timeout", "member_roles"})
        self.assertEqual((saved["member_nickname"]["before_text"], saved["member_nickname"]["after_text"]), ("old", "new"))
        self.assertEqual(saved["member_timeout"]["reason"], "cool down")
        self.assertIn("Added: Helper", saved["member_roles"]["details"])

    def test_role_position_only_update_is_ignored(self):
        guild = FakeGuild()
        logger, connection = make_logger(guild)
        permissions = discord.Permissions(0)
        before = SimpleNamespace(id=4, name="Role", hoist=False, mentionable=False, color="#000000",
                                 permissions=permissions, position=1, guild=guild)
        after = SimpleNamespace(id=4, name="Role", hoist=False, mentionable=False, color="#000000",
                                permissions=permissions, position=2, guild=guild)
        asyncio.run(logger.on_guild_role_update(before, after))
        self.assertEqual(rows(connection), [])
        after.name = "Renamed"
        after.permissions = discord.Permissions(kick_members=True)
        asyncio.run(logger.on_guild_role_update(before, after))
        saved = rows(connection)[0]
        self.assertIn("name: Role", saved["before_text"])
        self.assertIn("+kick_members", saved["after_text"])

    def test_log_channel_receives_embed(self):
        guild = FakeGuild()
        sent = []

        class Channel:
            id = 50
            name = "mod-log"

            def permissions_for(self, member):
                return SimpleNamespace(view_channel=True, send_messages=True, embed_links=True)

            async def send(self, **kwargs):
                sent.append(kwargs)

        guild.channels[50] = Channel()
        logger, _ = make_logger(guild, {event_log.EVENT_LOG_CONFIG_KEY: 50})
        asyncio.run(logger.on_member_unban(guild, user(9, "returning")))
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["embed"].title, "Member unbanned")


class MembersIntentFallbackTests(unittest.TestCase):
    def test_refused_members_intent_warns_and_reconnects_without_it(self):
        intents = discord.Intents.default()
        intents.members = True
        client = discord.Client(intents=intents)
        warnings = []
        connect = mock.AsyncMock()

        async def refuse(token):
            raise discord.PrivilegedIntentsRequired(None)

        with mock.patch.object(client, "start", side_effect=refuse), \
                mock.patch.object(client, "connect", connect):
            result = asyncio.run(event_log.start_with_members_fallback(client, "token", warn=warnings.append))

        self.assertFalse(result)
        self.assertEqual(warnings, [event_log.MEMBERS_INTENT_WARNING])
        connect.assert_awaited_once()
        self.assertFalse(client.intents.members)
        self.assertFalse(event_log.members_intent_status(client))

    def test_other_privileged_failures_still_raise(self):
        intents = discord.Intents.default()
        intents.members = False
        client = discord.Client(intents=intents)

        async def refuse(token):
            raise discord.PrivilegedIntentsRequired(None)

        with mock.patch.object(client, "start", side_effect=refuse):
            with self.assertRaises(discord.PrivilegedIntentsRequired):
                asyncio.run(event_log.start_with_members_fallback(client, "token", warn=lambda message: None))


class BotAndDashboardIntegrationTests(unittest.TestCase):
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

    def test_bot_requests_members_intent_and_registers_listeners(self):
        self.assertTrue(self.bot.intents.members)
        self.assertIn("eventlog", self.bot.CORE_SLASH_COMMANDS)
        self.assertIn("eventlog", {command.name for command in self.bot.tree.get_commands()})
        for name in event_log.LISTENER_NAMES:
            self.assertIn(name, self.bot.bot.extra_events)
        self.assertIsNone(self.bot.DEFAULT_GUILD_CONFIG["event_log_channel"])

    def test_cleanup_prunes_event_log_with_audit_retention(self):
        old = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
        with self.bot.database() as connection:
            connection.execute("DELETE FROM discord_event_log")
            event_log.record_event(connection, 1, "member_join", created_at=old)
            event_log.record_event(connection, 1, "member_leave")
        with mock.patch.dict(self.bot.config["limits"], {"audit_retention_days": 365}):
            asyncio.run(self.bot.cleanup_background_data())
        with self.bot.database() as connection:
            remaining = [row["event_type"] for row in connection.execute("SELECT event_type FROM discord_event_log")]
        self.assertEqual(remaining, ["member_leave"])

    def test_dashboard_page_filters_and_csv(self):
        config = {"guilds": {"111": {"guild_name": "Alpha", "event_log_channel": 50}}, "limits": {"audit_retention_days": 90}}
        with self.dashboard.database() as connection:
            connection.execute("DELETE FROM discord_event_log")
            event_log.record_event(connection, 111, "message_edit", before_text="typo herre",
                                   after_text="typo here", target_name="alice")
            event_log.record_event(connection, 111, "member_ban", target_name="spammer", actor_name="mod")
            event_log.record_event(connection, 999, "member_join", target_name="hidden-server-user")
        ensure_site_owner(self.dashboard)
        with self.dashboard.app.test_client() as client:
            with client.session_transaction() as session:
                session["sdac_admin"] = True
                session["sdac_admin_username"] = "baytae"
                session["sdac_admin_role"] = "bot_owner"
            with mock.patch.object(self.dashboard, "load_config", return_value=config):
                page = client.get(f"/admin/event-log?key={self.dashboard.ADMIN_KEY}")
                text = page.get_data(as_text=True)
                self.assertEqual(page.status_code, 200)
                self.assertIn("typo herre", text)
                self.assertIn("typo here", text)
                self.assertIn("spammer", text)
                self.assertNotIn("hidden-server-user", text)
                self.assertIn("kept for 90 days", text)

                filtered = client.get(f"/admin/event-log?key={self.dashboard.ADMIN_KEY}&group=moderation")
                self.assertNotIn("typo herre", filtered.get_data(as_text=True))

                both = client.get(
                    f"/admin/event-log?key={self.dashboard.ADMIN_KEY}&group=messages&group=moderation"
                ).get_data(as_text=True)
                self.assertIn("typo herre", both)
                self.assertIn("spammer", both)
                self.assertIn('name="group" value="messages" checked', both)
                self.assertIn('name="group" value="moderation" checked', both)
                self.assertNotIn('name="group" value="members" checked', both)
                self.assertIn("group=messages&amp;group=moderation", both)

                members_only = client.get(
                    f"/admin/event-log.csv?key={self.dashboard.ADMIN_KEY}&group=messages&group=members"
                ).get_data(as_text=True)
                self.assertIn("typo herre", members_only)
                self.assertNotIn("spammer", members_only)

                export = client.get(f"/admin/event-log.csv?key={self.dashboard.ADMIN_KEY}&q=typo")
                self.assertEqual(export.status_code, 200)
                self.assertEqual(export.mimetype, "text/csv")
                body = export.get_data(as_text=True)
                self.assertIn("typo herre", body)
                self.assertNotIn("spammer", body)

    def test_fill_names_button_fills_in_and_reports(self):
        config = {"guilds": {"111": {"guild_name": "Alpha"}, "222": {"guild_name": "Beta"}}}
        when = datetime.now(timezone.utc) - timedelta(days=1)
        with self.dashboard.database() as connection:
            connection.execute("DELETE FROM discord_event_log")
            event_log.record_event(connection, 111, "member_roles", target_id="9", target_name="Tooru",
                                   created_at=when.isoformat())
            event_log.record_event(connection, 222, "member_roles", target_id="9", created_at=when.isoformat())

        def fake_page(guild_id, action_type, before=None):
            if str(guild_id) == "222":
                raise event_log.AuditLogUnavailable("Sana needs the View Audit Log permission there")
            return {"users": [{"id": "2", "username": "baytae", "discriminator": "0"}],
                    "audit_log_entries": [{"id": snowflake_at(when), "user_id": "2", "target_id": "9"}]}

        ensure_site_owner(self.dashboard)
        with self.dashboard.app.test_client() as client:
            with client.session_transaction() as session:
                session["sdac_admin"] = True
                session["sdac_admin_username"] = "baytae"
                session["sdac_admin_role"] = "bot_owner"
                session["csrf_token"] = "test-csrf"
            with mock.patch.object(self.dashboard, "load_config", return_value=config), \
                    mock.patch.object(self.dashboard, "event_log_audit_page", side_effect=fake_page):
                page = client.get(f"/admin/event-log?key={self.dashboard.ADMIN_KEY}").get_data(as_text=True)
                self.assertIn("Fill in missing names", page)
                refused = client.post("/admin/event-log/fill-names", data={"guild_id": "111"})
                self.assertEqual(refused.status_code, 400)
                done = client.post("/admin/event-log/fill-names", data={"csrf_token": "test-csrf"})
                self.assertEqual(done.status_code, 302)
                self.assertIn("Filled+in+1+of+1", done.headers["Location"])
                self.assertIn("Beta", done.headers["Location"])
                forbidden = client.post("/admin/event-log/fill-names",
                                        data={"csrf_token": "test-csrf", "guild_id": "999"})
                self.assertEqual(forbidden.status_code, 403)
        with self.dashboard.database() as connection:
            names = {row["guild_id"]: row["actor_name"] for row in connection.execute(
                "SELECT guild_id, actor_name FROM discord_event_log")}
        self.assertEqual(names, {"111": "baytae", "222": ""})

    def test_dashboard_sorts_and_links_people(self):
        config = {"guilds": {"111": {"guild_name": "Alpha"}}}
        with self.dashboard.database() as connection:
            connection.execute("DELETE FROM discord_event_log")
            event_log.record_event(connection, 111, "member_roles", target_id="9", target_name="Tooru",
                                   actor_id="2", actor_name="Baytae", created_at="2026-12-01T10:00:00+00:00")
            event_log.record_event(connection, 111, "member_ban", target_id="8", target_name="Akira",
                                   actor_id="3", actor_name="Zoe", created_at="2026-12-02T10:00:00+00:00")
        ensure_site_owner(self.dashboard)
        with self.dashboard.app.test_client() as client:
            with client.session_transaction() as session:
                session["sdac_admin"] = True
                session["sdac_admin_username"] = "baytae"
                session["sdac_admin_role"] = "bot_owner"
            with mock.patch.object(self.dashboard, "load_config", return_value=config):
                newest = client.get("/admin/event-log").get_data(as_text=True)
                self.assertLess(newest.index("Akira"), newest.index("Tooru"))
                self.assertIn('<option value="Baytae" label="1 event">', newest)
                self.assertIn("actor=2", newest)
                self.assertIn("target=9", newest)
                by_actor = client.get("/admin/event-log?sort=actor").get_data(as_text=True)
                self.assertLess(by_actor.index(">Tooru<"), by_actor.index(">Akira<"))
                self.assertIn('<option value="actor" selected>', by_actor)
                self.assertIn("sort=actor", by_actor)
                with self.dashboard.database() as connection:
                    connection.execute("UPDATE discord_event_log SET details = 'Removed: Rewarded VIP' WHERE target_id = '9'")
                removed = client.get("/admin/event-log?role=rewarded+vip&role_change=removed").get_data(as_text=True)
                self.assertIn("1 event found", removed)
                self.assertIn('<option value="removed" selected>', removed)
                self.assertIn('<option value="Rewarded VIP" label="1 change">', removed)
                only_tooru = client.get("/admin/event-log?target=9").get_data(as_text=True)
                self.assertIn("1 event found", only_tooru)

    def test_dashboard_page_requires_login(self):
        with self.dashboard.app.test_client() as client:
            response = client.get("/admin/event-log")
        self.assertEqual(response.status_code, 302)


if __name__ == "__main__":
    unittest.main()
