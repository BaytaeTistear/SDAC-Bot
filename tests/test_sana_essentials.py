import asyncio
import io
import re
import sqlite3
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

import discord
from PIL import Image

import sana_essentials as rules
from mod_actions import list_actions
from sana_achievements import AchievementTracker
from sana_moderator import ModeratorGuard, build_mod_group, length_label
from sana_starboard import StarboardKeeper
from sana_welcome import Welcomer
from tests import test_sana_hub
from tests.test_sana_hub import memory, picture

ALICE, MOD, BOT = 200000000000000001, 200000000000000002, 200000000000000003


def settings_with(**changes):
    return rules.moderator_settings({"moderator": changes})


class RuleTests(unittest.TestCase):
    def broken(self, text, rule, mentions=0, **changes):
        return rules.broken_rules(settings_with(rules={rule: "delete"}, **changes), text, mentions) == [rule]

    def test_each_message_rule(self):
        self.assertTrue(self.broken("you BADWORD!", "bad_words", words=["badword"]))
        self.assertFalse(self.broken("badwording", "bad_words", words=["badword"]))
        self.assertTrue(self.broken("badwording", "bad_words", words=["badword*"]))
        self.assertTrue(self.broken("join discord.gg/abc", "invites"))
        self.assertTrue(self.broken("https://evil.example/x", "links", allowed_sites=["youtube.com"]))
        self.assertFalse(self.broken("https://www.youtube.com/watch", "links", allowed_sites=["youtube.com"]))
        self.assertTrue(self.broken("https://youtube.com.evil.example", "links", allowed_sites=["youtube.com"]))
        self.assertTrue(self.broken("https://youtube.com@evil.example", "links", allowed_sites=["youtube.com"]))
        self.assertFalse(self.broken("https://discord.gg/abc", "links"))
        self.assertTrue(self.broken("hi", "mentions", mentions=6))
        self.assertTrue(self.broken("😀" * 11, "emojis"))
        self.assertTrue(self.broken("<:wave:123456789012345678>" * 11, "emojis"))
        self.assertTrue(self.broken("STOP SHOUTING AT ME", "caps"))
        self.assertFalse(self.broken("OK LOL", "caps"))
        self.assertTrue(self.broken("h" + "\u0301" * 20, "zalgo"))
        self.assertTrue(self.broken("||a||" * 6, "spoilers"))
        self.assertEqual(rules.broken_rules(settings_with(), "DISCORD.GG/ABC https://x.example"), [])

    def test_punishment_happens_once_and_strictest_wins(self):
        connection = memory()
        steps = [{"count": 2, "hours": 24, "action": "timeout", "minutes": 60}, {"count": 2, "hours": 1, "action": "ban", "minutes": 0}]
        found = []
        for _ in range(3):
            rules.add_infraction(connection, 1, 9, "A", "spam", "Spam")
            found.append((rules.punishment_due(connection, 1, 9, steps) or {}).get("action"))
        self.assertEqual(found, [None, "ban", None])
        self.assertEqual(rules.clear_infractions(connection, 1, 9), 3)

    def test_lengths(self):
        self.assertEqual([rules.parse_length(text) for text in ("30m", "2 hours", "7d", "1w")], [30, 120, 10080, 10080])
        self.assertEqual([length_label(value) for value in (1, 120, 1440, 90)], ["1 minute", "2 hours", "1 day", "90 minutes"])
        for bad in ("", "0m", "soon"):
            with self.assertRaises(ValueError):
                rules.parse_length(bad)

    def test_honeypot_refuses_channels_in_use(self):
        form = {"channel": "50", "action": "ban", "delete_hours": "1", "understood": True}
        with self.assertRaisesRegex(ValueError, "already uses"):
            rules.clean_honeypot(form, {"50": "Submit Channel"})
        with self.assertRaisesRegex(ValueError, "Tick the box"):
            rules.clean_honeypot({**form, "understood": False}, {})

    def test_achievements_unlock_once_and_count_earlier(self):
        from levels import ensure_levels_schema
        connection = memory()
        self.assertEqual(rules.add_starters(connection, 1), 9)
        self.assertEqual(rules.add_starters(connection, 1), 0)
        names = lambda events: [rules.tier_title(event["item"], event["tier"]) for event in events if event["kind"] == "unlock"]
        self.assertEqual(names(rules.record_activity(connection, 1, {("9", "A", "messages"): 1})), ["First words"])
        nearly = rules.record_activity(connection, 1, {("9", "A", "messages"): 74})
        self.assertEqual([event["kind"] for event in nearly], ["nearly"])
        self.assertEqual(names(rules.record_activity(connection, 1, {("9", "A", "messages"): 25})), ["Chatterbox (Bronze)"])
        self.assertEqual(rules.record_activity(connection, 1, {("9", "A", "messages"): 1}), [])
        ensure_levels_schema(connection)
        connection.execute("INSERT INTO level_members (guild_id, user_id, message_count) VALUES ('1', '8', 1500)")
        self.assertEqual(names(rules.record_activity(connection, 1, {("8", "B", "messages"): 1}, True)),
                         ["First words", "Chatterbox (Bronze)", "Chatterbox (Silver)"])
        rules.reset_achievements(connection, 1, 9)
        self.assertEqual(rules.member_achievements(connection, 1, 9), ({}, set()))

    def test_pictures(self):
        for kind, size in rules.IMAGE_SIZES.items():
            self.assertEqual(Image.open(io.BytesIO(rules.prepare_image(picture(), kind))).size, size)
        with self.assertRaises(ValueError):
            rules.prepare_image(b"no", "welcome_card")
        for theme in rules.THEMES:
            self.assertEqual(Image.open(io.BytesIO(rules.render_welcome_card("A" * 80, "b", picture(), theme))).size, rules.CARD_SIZE)
        self.assertEqual(Image.open(io.BytesIO(rules.render_banner("Hi", "sana", picture()))).size, rules.BANNER_SIZE)


class BotCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = memory()
        self.guild_config = {"features": dict.fromkeys(("welcome", "moderator", "honeypot", "starboards", "achievements"), True)}
        self.problems = []

        @contextmanager
        def database():
            yield self.db

        self.channel = mock.MagicMock(spec=discord.TextChannel, id=50, parent_id=None, category_id=None, mention="<#50>")
        self.channel.send = mock.AsyncMock(return_value=SimpleNamespace(id=900))
        self.board_channel = mock.MagicMock(spec=discord.TextChannel, id=60)
        self.board_channel.send = mock.AsyncMock(return_value=SimpleNamespace(id=901))
        for channel in (self.channel, self.board_channel):
            channel.is_nsfw.return_value = False
            channel.permissions_for.return_value = SimpleNamespace(view_channel=True)
        channels = {50: self.channel, 60: self.board_channel}
        self.me = SimpleNamespace(id=BOT, display_name="Sana", top_role=10)
        self.role = mock.MagicMock(id=5, managed=False, permissions=SimpleNamespace(value=0))
        self.role.name = "Fans"
        self.role.is_default.return_value = False
        self.role.__ge__.return_value = False
        self.guild = SimpleNamespace(
            id=1, name="Alpha", member_count=3, owner_id=77, me=self.me, unavailable=False, default_role=object(),
            get_channel=channels.get, get_channel_or_thread=channels.get, get_role=lambda role_id: self.role if role_id == 5 else None,
            get_member=lambda user_id: self.alice if user_id == ALICE else None,
            kick=mock.AsyncMock(), ban=mock.AsyncMock(), unban=mock.AsyncMock())
        self.alice = self.member(ALICE, "Alice")
        self.bot = SimpleNamespace(user=self.me, guilds=[self.guild], get_guild=lambda guild_id: self.guild if guild_id == 1 else None)
        self.deps = {
            "database": database, "get_guild_config": lambda guild_id: self.guild_config,
            "feature_enabled": lambda config, key: config.get("features", {}).get(key, False),
            "is_submission_message": lambda message: False, "record_problem": lambda *args: self.problems.append(args),
            "level_tracker": lambda: None,
        }

    def member(self, user_id, name, **permissions):
        member = mock.MagicMock(spec=discord.Member, id=user_id, bot=False, display_name=name, mention=f"<@{user_id}>", guild=self.guild,
                                roles=[], pending=False, top_role=1, guild_permissions=SimpleNamespace(**permissions), premium_since=None)
        for method in ("send", "add_roles", "remove_roles", "timeout"):
            setattr(member, method, mock.AsyncMock())
        member.display_avatar.replace.return_value.read = mock.AsyncMock(return_value=picture())
        return member

    def message(self, text="", author=None, channel=None, **extra):
        return SimpleNamespace(id=700, guild=self.guild, author=author or self.alice, content=text, channel=channel or self.channel, webhook_id=None,
                               mentions=[], role_mentions=[], delete=mock.AsyncMock(), reactions=[], attachments=[], embeds=[],
                               created_at=datetime.now(timezone.utc), jump_url="https://discord.com/channels/1/50/700", **extra)

    def logged(self):
        return [(row["action_type"], row["moderator_name"]) for row in reversed(list_actions(self.db, [1]))]


class WelcomeTests(BotCase):
    async def test_join_posts_card_gives_role_and_dms(self):
        self.guild_config["welcome"] = {"join_channel": "50", "role_ids": ["5"], "dm_on": True}
        welcomer = Welcomer(self.bot, self.deps)
        await welcomer.on_member_join(self.alice)
        sent = self.channel.send.await_args.kwargs
        self.assertEqual(sent["content"], f"Welcome to Alpha, <@{ALICE}>!")
        self.assertEqual(sent["file"].filename, "welcome.png")
        self.assertFalse(sent["allowed_mentions"].everyone)
        self.alice.add_roles.assert_awaited_once()
        self.alice.send.assert_awaited_once()
        self.role.permissions.value = 8
        await welcomer.on_member_join(self.alice)
        self.alice.add_roles.assert_awaited_once()
        self.assertIn("moderator powers", self.problems[0][3])

    async def test_waits_for_the_rules_and_respects_the_switch(self):
        self.guild_config["welcome"] = {"join_channel": "50", "card_on": False, "leave_on": True, "leave_channel": "50"}
        welcomer = Welcomer(self.bot, self.deps)
        waiting = self.member(ALICE, "Alice")
        waiting.pending = True
        await welcomer.on_member_join(waiting)
        self.channel.send.assert_not_awaited()
        await welcomer.on_member_update(waiting, self.alice)
        self.assertEqual(self.channel.send.await_count, 1)
        await welcomer.on_member_remove(self.alice)
        self.assertEqual(self.channel.send.await_args.kwargs["content"], "Alice has left the server.")
        self.guild_config["features"]["welcome"] = False
        await welcomer.on_member_join(self.alice)
        self.assertEqual(self.channel.send.await_count, 2)

    async def test_welcome_channel_posts_then_edits_and_reports_problems(self):
        self.guild_config["welcome_page"] = {"channel": "50", "links": [{"label": "Site", "url": "https://example.com"}]}
        welcomer = Welcomer(self.bot, self.deps)
        rules.request_welcome_post(self.db, 1)
        await welcomer.publish_waiting()
        self.assertEqual(len(self.channel.send.await_args.kwargs["embeds"]), 3)
        post = rules.welcome_post(self.db, 1)
        self.assertEqual((post["status"], post["message_id"]), ("posted", "900"))
        old = self.channel.get_partial_message.return_value
        old.edit = mock.AsyncMock()
        rules.request_welcome_post(self.db, 1)
        await welcomer.publish_waiting()
        old.edit.assert_awaited_once()
        self.assertEqual(self.channel.send.await_count, 1)
        self.guild_config["welcome_page"]["channel"] = "404"
        rules.request_welcome_post(self.db, 1)
        await welcomer.publish_waiting()
        self.assertEqual(rules.welcome_post(self.db, 1)["status"], "failed")


class ModeratorTests(BotCase):
    def setUp(self):
        super().setUp()
        self.guard = ModeratorGuard(self.bot, self.deps)

    async def test_rule_deletes_warns_and_punishes(self):
        self.guild_config["moderator"] = {"rules": {"invites": "both"}, "punishments": [{"count": 2, "hours": 24, "action": "timeout", "minutes": 60}]}
        for _ in range(2):
            message = self.message("discord.gg/abc")
            await self.guard.on_message(message)
            message.delete.assert_awaited_once()
        self.assertEqual(len(rules.list_infractions(self.db, 1, ALICE)), 2)
        self.assertEqual(self.alice.timeout.await_args.args[0], timedelta(minutes=60))
        self.assertEqual(self.logged(), [("timeout", "Sana")])

    async def test_edits_are_checked_and_moderators_are_not(self):
        self.guild_config["moderator"] = {"rules": {"invites": "delete"}}
        edited = self.message("discord.gg/abc")
        await self.guard.on_message_edit(self.message("hi"), edited)
        edited.delete.assert_awaited_once()
        self.assertEqual(rules.list_infractions(self.db, 1), [])
        for author in (self.member(MOD, "Mod", manage_messages=True), self.member(77, "Owner")):
            message = self.message("discord.gg/abc", author)
            await self.guard.on_message(message)
            message.delete.assert_not_awaited()

    async def test_spam_burst_is_one_warning(self):
        self.guild_config["moderator"] = {"rules": {"spam": "warn", "repeated": "warn"}, "limits": {"spam": 5, "repeated": 3}}
        for number in range(6):
            await self.guard.on_message(self.message(f"message {number}"))
        for _ in range(3):
            await self.guard.on_message(self.message("same"))
        self.assertEqual([row["rule"] for row in rules.list_infractions(self.db, 1)], ["repeated", "spam"])

    async def test_honeypot_softbans_once_and_spares_moderators(self):
        self.guild_config["honeypot"] = {"channel": "50", "action": "softban", "delete_hours": 2}
        await self.guard.on_message(self.message("buy now", self.member(MOD, "Mod", kick_members=True)))
        self.guild.ban.assert_not_awaited()
        await asyncio.gather(*(self.guard.on_message(self.message("buy now")) for _ in range(3)))
        self.assertEqual(self.guild.ban.await_count, 1)
        self.assertEqual(self.guild.ban.await_args.kwargs["delete_message_seconds"], 7200)
        self.guild.unban.assert_awaited_once()
        self.assertEqual(self.logged(), [("ban", "Sana"), ("unban", "Sana")])
        self.guild_config["features"]["honeypot"] = False
        self.guard.trapped.clear()
        await self.guard.on_message(self.message("buy now"))
        self.assertEqual(self.guild.ban.await_count, 1)

    async def test_temporary_ban_ends(self):
        await self.guard.punish(self.alice, "ban", "x", 60, self.me)
        await self.guard.end_tempbans()
        self.guild.unban.assert_not_awaited()
        self.db.execute("UPDATE mod_tempbans SET unban_at = '2020-01-01'")
        await self.guard.end_tempbans()
        self.guild.unban.assert_awaited_once()
        self.assertEqual(rules.due_tempbans(self.db), [])

    def interaction(self, user, **permissions):
        allowed = {name: False for name in ("moderate_members", "kick_members", "ban_members", "manage_messages", "manage_channels")}
        return SimpleNamespace(guild=self.guild, guild_id=1, user=user, permissions=SimpleNamespace(**{**allowed, **permissions}),
                               response=mock.AsyncMock(), followup=mock.AsyncMock())

    async def test_commands_need_permission_rank_and_ask_before_repeating(self):
        kick = build_mod_group(self.guard).get_command("kick").callback
        moderator = self.member(MOD, "Mod")
        moderator.top_role = 5
        interaction = self.interaction(moderator, moderate_members=True)
        await kick(interaction, self.alice, "x")
        self.assertIn("Kick Members", interaction.response.send_message.await_args.args[0])
        self.alice.top_role = 5
        interaction = self.interaction(moderator, kick_members=True)
        await kick(interaction, self.alice, "x")
        self.assertIn("isn't below yours", interaction.response.send_message.await_args.args[0])
        self.guild.kick.assert_not_awaited()
        self.alice.top_role = 1
        await kick(interaction, self.alice, "x")
        self.assertEqual(self.guild.kick.await_count, 1)
        await kick(interaction, self.alice, "again")
        self.assertEqual(self.guild.kick.await_count, 1)
        shown = interaction.followup.send.await_args.kwargs
        self.assertIn("already been kicked once", shown["embed"].title)
        self.assertIn("kicked", await shown["view"].run(True))
        self.assertEqual(self.guild.kick.await_count, 2)
        self.assertEqual(self.logged(), [("kick", "Mod")] * 2)


class Reaction:
    def __init__(self, emoji, *users):
        self.emoji, self.people = emoji, users

    async def users(self):
        for user in self.people:
            yield user


class StarboardTests(BotCase):
    def setUp(self):
        super().setUp()
        self.guild_config["starboards"] = [{"id": "b", "channel": "60", "threshold": 2}]
        self.keeper = StarboardKeeper(self.bot, self.deps)
        self.people = [SimpleNamespace(id=number, bot=False) for number in (1, 2)]
        self.post = self.message("Great shot")
        self.channel.fetch_message = mock.AsyncMock(return_value=self.post)

    async def update(self, *people):
        self.post.reactions = [Reaction("⭐", *people)]
        await self.keeper.update(1, 50, 700)

    async def test_posts_updates_and_takes_down(self):
        await self.update(self.people[0], SimpleNamespace(id=ALICE, bot=False), SimpleNamespace(id=4, bot=True))
        self.board_channel.send.assert_not_awaited()
        await self.update(*self.people)
        self.assertIn("**2**", self.board_channel.send.await_args.kwargs["content"])
        partial = self.board_channel.get_partial_message.return_value
        partial.edit, partial.delete = mock.AsyncMock(), mock.AsyncMock()
        await self.update(*self.people, SimpleNamespace(id=3, bot=False))
        partial.edit.assert_awaited_once()
        await self.update(self.people[0])
        partial.delete.assert_awaited_once()
        self.assertIsNone(rules.starboard_post(self.db, "b", 700))

    async def test_private_and_age_restricted_channels_stay_there(self):
        self.channel.permissions_for.return_value = SimpleNamespace(view_channel=False)
        await self.update(*self.people)
        self.channel.permissions_for.return_value = SimpleNamespace(view_channel=True)
        self.channel.is_nsfw.return_value = True
        await self.update(*self.people)
        self.board_channel.send.assert_not_awaited()

    async def test_burst_counts_once(self):
        payload = SimpleNamespace(guild_id=1, channel_id=50, message_id=700, emoji="⭐")
        self.post.reactions = [Reaction("⭐", *self.people)]
        with mock.patch("sana_starboard.SETTLE_SECONDS", 0.01):
            await asyncio.gather(*(self.keeper.on_raw_reaction_add(payload) for _ in range(5)))
        self.assertEqual(self.channel.fetch_message.await_count, 1)
        self.assertEqual(self.board_channel.send.await_count, 1)


class AchievementTests(BotCase):
    async def test_counts_rewards_and_announces(self):
        tracker = AchievementTracker(self.bot, self.deps)
        tracker.voice_at = float("inf")
        rules.save_achievement(self.db, 1, "Hello", {"emoji": "👋", "metric": "messages", "tiers": [
            {"goal": 2, "name": "", "xp": 0, "add_role": "5", "remove_role": ""}]})
        for _ in range(2):
            await tracker.on_message(self.message("hi"))
        await tracker.flush()
        self.alice.add_roles.assert_awaited_once()
        self.assertEqual(self.channel.send.await_args.args[0], f"👋 <@{ALICE}> unlocked **Hello**!")
        await tracker.flush()
        self.assertEqual(self.channel.send.await_count, 1)
        self.assertEqual(tracker.embed_for(self.guild, self.alice).footer.text, "1 of 1 unlocked")

    async def test_failed_save_keeps_the_counts(self):
        tracker = AchievementTracker(self.bot, self.deps)
        tracker.voice_at = float("inf")
        await tracker.on_message(self.message("hi"))
        with mock.patch("sana_achievements.record_activity", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            await tracker.flush()
        self.assertEqual(list(tracker.counts[1].values()), [1])


class PageTests(unittest.TestCase):
    PAGES = ("welcome", "welcome-channel", "reaction-roles", "moderator", "levels", "achievements", "starboards", "honeypot", "member-of-the-week")
    base = test_sana_hub.WebsiteTests
    setUpClass = classmethod(lambda cls: cls.base.setUpClass.__func__(cls))
    notice = base.notice

    def setUp(self):
        self.base.setUp(self)
        with self.dashboard.database() as connection:
            rules.ensure_essentials_schema(connection)
            for table in ("sana_achievements", "mod_infractions", "sana_welcome_posts", "sana_images"):
                connection.execute(f"DELETE FROM {table}")

    def api(self, method, path, payload=None):
        if method == "POST" and path.endswith("/channels"):
            self.calls.append((method, path, payload))
            return {"id": "88"}, ""
        if path == "/guilds/111" and "GET" not in self.fail:
            return {"id": "111", "owner_id": "1"}, ""
        return self.base.api(self, method, path, payload)

    def post(self, page, **data):
        return self.client.post(f"/admin/sana/{page}", data={"csrf_token": "t", "guild_id": "111", "action": "save", **data})

    @property
    def guild(self):
        return self.config["guilds"]["111"]

    def test_every_page_opens_and_links_to_the_others(self):
        for page in self.PAGES:
            for fail in ({}, {"GET": "Discord could not be reached."}):
                with self.subTest(page=page, fail=fail):
                    self.fail = fail
                    response = self.client.get(f"/admin/sana/{page}?guild_id=111")
                    text = response.get_data(as_text=True)
                    self.assertEqual(response.status_code, 200)
                    main = text.split("<main>")[1]
                    self.assertEqual(len(re.findall("<h1", text)), 1)
                    self.assertEqual(main.count('aria-current="page"'), 1)
                    for other in self.PAGES:
                        self.assertIn(f"/admin/sana/{other}?", main)
                    for box in re.findall(r"<(?:input|select|textarea)\b[^>]*>", main):
                        self.assertNotIn("Undefined", box)

    def test_everything_new_is_off_until_switched_on(self):
        for page, service in (("welcome", "welcome"), ("moderator", "moderator"), ("starboards", "starboards"), ("achievements", "achievements")):
            self.assertIn(": off</h2>", self.client.get(f"/admin/sana/{page}?guild_id=111").get_data(as_text=True))
            self.notice(self.post(page, action="switch", enabled="1"))
            self.assertTrue(self.guild["features"][service])
        self.assertIn("error=1", self.notice(self.post("honeypot", action="switch", enabled="1")))
        self.assertIn("missing: Time Out Members, Kick Members, Ban Members", self.client.get("/admin/sana/moderator?guild_id=111").get_data(as_text=True))

    def test_welcome_saves_and_keeps_what_was_typed(self):
        refused = self.post("welcome", join_on="1", join_text="Hello there")
        self.assertIn("Choose the channel", refused.get_data(as_text=True))
        self.assertIn("Hello there", refused.get_data(as_text=True))
        self.assertIn("hand out one", self.post("welcome", role_ids=["32"]).get_data(as_text=True))
        self.notice(self.post("welcome", join_on="1", join_channel="50", join_text="Hi", role_ids=["31"], image=(io.BytesIO(picture()), "a.png")))
        self.assertEqual(self.guild["welcome"]["role_ids"], ["31"])
        preview = self.client.get("/admin/sana/preview/welcome_card?guild_id=111")
        self.assertEqual((preview.status_code, preview.mimetype), (200, "image/png"))
        self.assertEqual(self.client.get("/admin/sana/preview/nope?guild_id=111").status_code, 404)

    def test_welcome_channel_makes_one_and_asks_the_bot(self):
        self.notice(self.post("welcome-channel", channel="new", banner_on="1", section_title=["Rules"], section_text=["Be kind"], publish="1"))
        self.assertEqual(self.guild["welcome_page"]["channel"], "88")
        with self.dashboard.database() as connection:
            self.assertEqual(len(rules.waiting_welcome_posts(connection)), 1)
        bad = self.post("welcome-channel", channel="50", section_title=["A"], section_text=["b"], link_label=["x"], link_url=["javascript:alert(1)"])
        self.assertIn("must start with https", bad.get_data(as_text=True))

    def test_moderator_saves_and_clears(self):
        form = {"rule_invites": "both", "rule_caps": "delete", "limit_caps": "80", "words": "one\nTwo", "punish_action": ["ban", ""],
                "punish_count": ["3", "3"], "punish_hours": ["24", "24"], "punish_minutes": ["", ""]}
        self.notice(self.post("moderator", **form))
        saved = self.guild["moderator"]
        self.assertEqual((saved["rules"]["invites"], saved["limits"]["caps"], saved["words"]), ("both", 80, ["one", "two"]))
        self.assertEqual(saved["punishments"], [{"action": "ban", "count": 3, "hours": 24, "minutes": 0}])
        self.assertIn("must be 20 to 100", self.post("moderator", **{**form, "limit_caps": "500"}).get_data(as_text=True))
        with self.dashboard.database() as connection:
            rules.add_infraction(connection, 111, ALICE, "<b>Alice</b>", "spam", "Spam")
        self.assertIn("&lt;b&gt;Alice", self.client.get("/admin/sana/moderator?guild_id=111").get_data(as_text=True))
        self.notice(self.post("moderator", action="clear", user_id=str(ALICE)))
        with self.dashboard.database() as connection:
            self.assertEqual(rules.list_infractions(connection, 111), [])

    def test_starboards_and_honeypot(self):
        self.notice(self.post("starboards", name="Best", channel="50", emojis="⭐ 🌟", threshold="4"))
        board = self.guild["starboards"][0]
        self.assertEqual((board["emojis"], board["threshold"]), (["⭐", "🌟"], 4))
        self.notice(self.post("starboards", board_id=board["id"], name="Better", channel="50", threshold="5"))
        self.assertEqual([row["name"] for row in self.guild["starboards"]], ["Better"])
        used = self.post("honeypot", channel="50", action_taken="ban", understood="1")
        self.assertIn("already uses that channel", used.get_data(as_text=True))
        self.notice(self.post("honeypot", channel="new", action_taken="ban", understood="1", post_warning="1"))
        self.assertEqual(self.guild["honeypot"]["channel"], "88")
        self.assertEqual([call[1] for call in self.calls if call[0] == "POST"], ["/guilds/111/channels", "/channels/88/messages"])
        self.notice(self.post("starboards", action="delete", board_id=board["id"]))
        self.assertEqual(self.guild["starboards"], [])

    def test_achievements_make_edit_and_reset(self):
        tier = {"tier_goal": ["10", ""], "tier_name": ["", ""], "tier_xp": ["5", "0"], "tier_add_role": ["31", ""], "tier_remove_role": ["", ""]}
        self.notice(self.post("achievements", name="Ten", metric="messages", **tier))
        with self.dashboard.database() as connection:
            item = rules.list_achievements(connection, 111)[0]
        self.assertEqual(item["definition"]["tiers"], [{"goal": 10, "name": "", "xp": 5, "add_role": "31", "remove_role": ""}])
        self.assertIn('value="Ten"', self.client.get(f"/admin/sana/achievements?guild_id=111&edit={item['id']}").get_data(as_text=True))
        self.assertIn("hand out one", self.post("achievements", name="Bad", metric="messages", **{**tier, "tier_add_role": ["32", ""]}).get_data(as_text=True))
        self.assertIn("user ID, or tick", self.post("achievements", action="reset").get_data(as_text=True))
        self.notice(self.post("achievements", action="reset", everyone="1"))
        self.notice(self.post("achievements", action="starters"))
        self.assertIn("error=1", self.notice(self.post("achievements", guild_id="222", action="delete", item_id=item["id"])))
        self.notice(self.post("achievements", action="delete", item_id=item["id"]))
        with self.dashboard.database() as connection:
            self.assertEqual(len(rules.list_achievements(connection, 111)), 9)


if __name__ == "__main__":
    unittest.main()
