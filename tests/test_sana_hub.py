import asyncio
import io
import os
import re
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace
from unittest import mock

import discord
from PIL import Image

import sana_hub
import sana_services
from sana_automations import AutomationRunner, build_activity
from tests.site_owner import ensure_site_owner

MESSAGE = {"type": "message", "text": "Hi {user}"}


def command(name="rules", **extra):
    return {"trigger": "command", "name": name, "actions": [MESSAGE], **extra}


def memory():
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def picture(size=(300, 200)):
    output = io.BytesIO()
    Image.new("RGB", size, "red").save(output, "PNG")
    return output.getvalue()


class RuleTests(unittest.TestCase):
    def test_premium_counts_its_last_day_then_ends(self):
        guild = {"premium": {"enabled": True, "until": "2026-12-31"}}
        self.assertTrue(sana_hub.premium_status(guild, date(2026, 12, 31))["active"])
        ended = sana_hub.premium_status(guild, date(2027, 1, 1))
        self.assertEqual((ended["active"], ended["expired"]), (False, True))
        self.assertFalse(sana_hub.premium_status({})["active"])
        self.assertEqual(sana_hub.limit_for({"premium": {"enabled": True}}, "commands"), 80)

    def test_limits_duplicates_and_items_waiting_after_premium(self):
        connection = memory()
        premium = {"premium": {"enabled": True}}
        for number in range(12):
            sana_hub.save_item(connection, 1, premium, command(f"c{number}"))
        with self.assertRaisesRegex(ValueError, "limit of 10"):
            sana_hub.save_item(connection, 1, {}, command("another"))
        with self.assertRaisesRegex(ValueError, "already has a /c1"):
            sana_hub.save_item(connection, 1, premium, command("c1"))
        items = sana_hub.mark_running(sana_hub.list_items(connection, 1), {})
        self.assertEqual([item["running"] for item in items], [True] * 10 + [False] * 2)
        self.assertTrue(items[-1]["over_limit"])

    def test_bad_items_are_refused(self):
        bad = [
            command("submit"), command("no spaces"), command(actions=[]), command(actions=[{"type": "message"}]),
            command(actions=[{"type": "react", "emoji": "👍"}]), command(actions=[MESSAGE] * 4),
            {"trigger": "join", "name": "Hello", "actions": [MESSAGE]},
            {"trigger": "leave", "name": "Bye", "actions": [{"type": "dm", "text": "x"}]},
            {"trigger": "keyword", "name": "k", "phrase": "a", "actions": [MESSAGE]},
        ]
        for raw in bad:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                sana_hub.clean_item(raw, 3)

    def test_phrases_match_whole_words(self):
        phrase = {"phrase": "Good  bot", "match": "contains"}
        self.assertTrue(sana_hub.phrase_matches(phrase, "what a GOOD bot!"))
        self.assertFalse(sana_hub.phrase_matches(phrase, "good bottle"))
        self.assertFalse(sana_hub.phrase_matches({**phrase, "match": "exact"}, "a good bot"))
        self.assertFalse(sana_hub.phrase_matches({**phrase, "match": "starts"}, "a good bot"))
        self.assertTrue(sana_hub.phrase_matches({**phrase, "match": "starts"}, "good bot, thanks"))

    def test_a_name_cannot_bring_in_another_variable(self):
        self.assertEqual(sana_hub.fill_variables("{user_name} {x}", {"user_name": "{server}", "server": "S"}), "{server} {x}")

    def test_status_addresses_and_invites(self):
        with self.assertRaises(ValueError):
            sana_hub.clean_presence("online", "streaming", "x", "https://example.com")
        with self.assertRaises(ValueError):
            sana_hub.clean_presence("online", "playing", "")
        for activity in sana_hub.ACTIVITIES:
            wanted = sana_hub.clean_presence("idle", activity, "chess", "https://twitch.tv/sana")
            self.assertEqual(build_activity(wanted) is None, activity == "")
        self.assertEqual(sana_hub.clean_leaderboard_slug("My-Server"), "my-server")
        for value in ("12345", "a", "a/b"):
            with self.assertRaises(ValueError):
                sana_hub.clean_leaderboard_slug(value)
        with self.assertRaises(ValueError):
            sana_hub.clean_invite("javascript:alert(1)")


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.connection = memory()
        self.guild_config = {}
        self.problems = []

        @contextmanager
        def database():
            yield self.connection

        self.member_role = SimpleNamespace(id=5)
        self.member = SimpleNamespace(
            id=9, bot=False, mention="<@9>", display_name="@everyone", roles=[self.member_role],
            send=mock.AsyncMock(), add_roles=mock.AsyncMock(), remove_roles=mock.AsyncMock())
        self.channel = SimpleNamespace(id=50, mention="<#50>", send=mock.AsyncMock())
        self.role = mock.MagicMock(managed=False, permissions=SimpleNamespace(value=0))
        self.role.name = "Fans"
        self.role.is_default.return_value = False
        self.role.__ge__.return_value = False
        self.guild = SimpleNamespace(
            id=1, name="Alpha", member_count=3, me=SimpleNamespace(top_role=object()),
            get_channel_or_thread=lambda channel_id: self.channel if channel_id == 50 else None, get_role=lambda role_id: self.role)
        self.member.guild = self.guild
        self.runner = AutomationRunner(SimpleNamespace(guilds=[self.guild], change_presence=mock.AsyncMock()), {
            "database": database, "get_guild_config": lambda guild_id: self.guild_config,
            "feature_enabled": lambda config, key: config.get("features", {}).get(key, True),
            "is_submission_message": lambda message: message.channel.id == 99,
            "record_problem": lambda *args: self.problems.append(args),
        })

    def save(self, raw):
        sana_hub.save_item(self.connection, 1, {"premium": {"enabled": True}}, raw)

    def say(self, text, channel=None):
        message = SimpleNamespace(guild=self.guild, author=self.member, content=text, channel=channel or self.channel, attachments=[], reference=None, add_reaction=mock.AsyncMock())

        async def go():
            await self.runner.refresh()
            await self.runner.on_message(message)
        asyncio.run(go())
        return message

    def test_phrase_replies_reacts_and_waits(self):
        self.save({"trigger": "keyword", "name": "hi", "phrase": "hello", "cooldown": 60,
                   "actions": [{"type": "message", "text": "Hi {user_name}"}, {"type": "react", "emoji": "👍"}]})
        message = self.say("hello there")
        sent = self.channel.send.await_args.kwargs
        self.assertEqual(sent["content"], "Hi @everyone")
        self.assertFalse(sent["allowed_mentions"].everyone)
        self.assertFalse(sent["allowed_mentions"].roles)
        message.add_reaction.assert_awaited_once_with("👍")
        self.say("hello again")
        self.assertEqual(self.channel.send.await_count, 1)
        self.assertEqual(sana_hub.list_items(self.connection, 1)[0]["use_count"], 1)

    def test_limits_submit_channel_and_service_switch(self):
        self.save({"trigger": "keyword", "name": "hi", "phrase": "hello", "role_ids": ["777"], "actions": [MESSAGE]})
        self.say("hello")
        self.save({"trigger": "keyword", "name": "hi2", "phrase": "yo", "channel_ids": ["51"], "actions": [MESSAGE]})
        self.say("yo")
        self.save({"trigger": "keyword", "name": "hi3", "phrase": "hey", "actions": [MESSAGE]})
        self.say("hey", SimpleNamespace(id=99, send=self.channel.send))
        self.guild_config = {"features": {"bot_maker": False}}
        self.say("hey")
        self.guild_config = {"emergency_paused": True}
        self.say("hey")
        self.channel.send.assert_not_awaited()

    def test_roles_with_powers_are_never_given(self):
        self.save({"trigger": "join", "name": "welcome", "actions": [{"type": "add_role", "role_id": "5"}]})

        async def join():
            await self.runner.refresh()
            await self.runner.on_member_join(self.member)
        asyncio.run(join())
        self.member.add_roles.assert_awaited_once()
        self.role.permissions.value = 8
        asyncio.run(join())
        self.member.add_roles.assert_awaited_once()
        self.assertIn("moderator powers", self.problems[0][3])

    def test_slash_command_runs_and_syncs_only_on_change(self):
        self.save(command(private=True))
        interaction = SimpleNamespace(guild_id=1, guild=self.guild, user=self.member, channel=self.channel,
                                      response=mock.AsyncMock(), followup=mock.AsyncMock())

        async def sync(guild):
            self.runner.mark_synced(guild.id, self.runner.slash_signature(guild.id))

        async def go():
            await self.runner.refresh()
            syncer = mock.AsyncMock(side_effect=sync)
            await self.runner.sync_changed(syncer)
            await self.runner.sync_changed(syncer)
            self.assertEqual(syncer.await_count, 1)
            await self.runner.build_commands(1)[0].callback(interaction)
        asyncio.run(go())
        interaction.response.defer.assert_awaited_once_with(ephemeral=True)
        self.assertEqual(interaction.followup.send.await_args.kwargs["content"], "Hi <@9>")

    def test_failed_sync_waits_before_trying_again(self):
        self.save(command())

        async def go():
            await self.runner.refresh()
            syncer = mock.AsyncMock(side_effect=RuntimeError("no"))
            await self.runner.sync_changed(syncer)
            await self.runner.sync_changed(syncer)
            self.assertEqual(syncer.await_count, 1)
        asyncio.run(go())

    def test_status_is_only_sent_when_it_changes(self):
        wanted = sana_hub.clean_presence("dnd", "watching", "anime")

        async def go():
            for value in (None, wanted, dict(wanted)):
                await self.runner.apply_presence(value)
        asyncio.run(go())
        self.runner.bot.change_presence.assert_awaited_once()
        self.assertEqual(self.runner.bot.change_presence.await_args.kwargs["status"], discord.Status.dnd)


class WebsiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        cls.tmp.close()
        os.environ["SDAC_DB_FILE"] = cls.tmp.name
        import bot
        import dashboard

        cls.bot, cls.dashboard = bot, dashboard

    def setUp(self):
        self.config = {"guilds": {"111": {"guild_name": "Alpha", "features": {"levels": True}},
                                  "222": {"guild_name": "Beta", "leaderboard_slug": "beta-club"}}}
        self.calls = []
        self.fail = {}
        self.site_owner = True
        self.role = "bot_owner"
        with self.dashboard.database() as connection:
            sana_hub.ensure_bot_maker_schema(connection)
            connection.execute("DELETE FROM bot_maker_items")
        ensure_site_owner(self.dashboard)
        real_access = self.dashboard.can_admin_access_guild
        levels = self.dashboard.ROLE_LEVELS

        def access(guild_id, config_data=None, minimum_role="moderator"):
            return real_access(guild_id, config_data, minimum_role) if self.site_owner else levels[self.role] >= levels[minimum_role]

        real_role = self.dashboard.has_admin_role
        for name, value in {
            "load_config": lambda: self.config, "save_config": lambda data: None, "hub_discord_api": self.api,
            "can_admin_access_guild": access,
            "has_admin_role": lambda role, guild_id=None: real_role(role, guild_id) if self.site_owner else levels[self.role] >= levels[role],
        }.items():
            patcher = mock.patch.object(self.dashboard, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = self.dashboard.app.test_client()
        with self.client.session_transaction() as session:
            session.update(sdac_admin=True, sdac_admin_username="baytae", sdac_admin_role="bot_owner", csrf_token="t")

    def api(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if method in self.fail:
            return None, self.fail[method]
        if path == "/users/@me":
            return {"id": "7", "username": "Sana"}, ""
        if path.endswith("/members/7"):
            return {"nick": "Sana!", "roles": ["30"]}, ""
        if path.endswith("/roles"):
            return [{"id": "30", "name": "SanaRole", "position": 5, "permissions": "0", "managed": True},
                    {"id": "31", "name": "Fans", "position": 1, "permissions": "0"},
                    {"id": "32", "name": "Mods", "position": 2, "permissions": "8"}], ""
        if path.endswith("/channels"):
            return [{"id": "50", "name": "general", "type": 0}], ""
        if path.endswith("/emojis") and method == "GET":
            return [{"id": "60", "name": "wave", "animated": False}], ""
        return {}, ""

    def post(self, page, **data):
        return self.client.post(f"/admin/sana{page}", data={"csrf_token": "t", "guild_id": "111", **data})

    def notice(self, response):
        self.assertEqual(response.status_code, 302)
        return response.headers["Location"]

    def test_every_page_opens_with_one_heading_and_marked_tab(self):
        for page in ("", "/bot-maker", "/leaderboard", "/personalizer", "/settings", "/premium", "/emojis"):
            for fail in ({}, {"GET": "Discord could not be reached."}):
                with self.subTest(page=page, fail=fail):
                    self.fail = fail
                    response = self.client.get(f"/admin/sana{page}?guild_id=111")
                    text = response.get_data(as_text=True)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(len(re.findall("<h1", text)), 1)
                    self.assertEqual(text.count('aria-current="page"'), 1)
                    self.assertNotIn("MEE6", text.split("<main>")[1])

    def test_forms_need_a_token_and_a_server_you_manage(self):
        self.assertEqual(self.client.post("/admin/sana", data={"guild_id": "111"}).status_code, 400)
        self.assertEqual(self.post("", guild_id="999", shown_on="levels").status_code, 403)

    def test_dashboard_applies_all_changes_at_once(self):
        features = self.config["guilds"]["111"]["features"]
        # Changed elsewhere while this page was open: must stay as it is.
        features["giveaways"] = True
        place = self.notice(self.post("", on=["polls", "ticketing", "made-up"], shown_on=["levels", "polls"],
                                      shown_off=["ticketing", "giveaways", "made-up"]))
        self.assertIn("Ticketing", place)
        self.assertIn("Levels", place)
        self.assertFalse(features["levels"])
        self.assertTrue(features["ticketing"])
        self.assertTrue(features["giveaways"])
        self.assertNotIn("polls", features)
        self.assertNotIn("made-up", features)
        self.assertIn("Nothing", self.notice(self.post("", on=["polls"], shown_on=["polls"])))

    def test_dashboard_shows_a_ticked_box_for_what_is_on(self):
        text = self.client.get("/admin/sana?guild_id=111").get_data(as_text=True)
        self.assertRegex(text, r'name="on" value="levels" checked')
        self.assertRegex(text, r'name="on" value="ticketing" >')
        self.assertEqual(len(re.findall('name="on"', text)), len(sana_services.SERVICE_KEYS))

    def test_bot_maker_saves_edits_and_deletes(self):
        form = {"action": "save", "trigger": "command", "name": "Rules", "action_type": ["message", "add_role"],
                "action_channel_id": ["", ""], "action_title": ["", ""], "action_color": ["#000000", "#000000"],
                "action_role_id": ["", "31"], "action_emoji": ["", ""], "action_text": ["Be nice", ""]}
        self.assertIn("Saved", self.notice(self.post("/bot-maker", **form)))
        with self.dashboard.database() as connection:
            item = sana_hub.list_items(connection, 111)[0]
        self.assertEqual((item["name"], [row["type"] for row in item["definition"]["actions"]]), ("rules", ["message", "add_role"]))
        page = self.client.get(f"/admin/sana/bot-maker?guild_id=111&edit={item['id']}").get_data(as_text=True)
        self.assertIn("Be nice", page)
        # A role with moderator powers is refused, and what was typed stays.
        refused = self.post("/bot-maker", **{**form, "name": "other", "action_role_id": ["", "32"]})
        self.assertEqual(refused.status_code, 200)
        self.assertIn("hand out one of those roles", refused.get_data(as_text=True))
        self.assertIn("Be nice", refused.get_data(as_text=True))
        # Another server's item can't be touched.
        self.assertIn("error=1", self.notice(self.post("/bot-maker", guild_id="222", action="delete", item_id=item["id"])))
        self.notice(self.post("/bot-maker", action="toggle", item_id=item["id"]))
        self.notice(self.post("/bot-maker", action="delete", item_id=item["id"]))
        with self.dashboard.database() as connection:
            self.assertEqual(sana_hub.list_items(connection, 111), [])

    def test_leaderboard_address_works_and_is_unique(self):
        self.assertIn("error=1", self.notice(self.post("/leaderboard", slug="beta-club")))
        self.notice(self.post("/leaderboard", slug="alpha", invite="https://discord.gg/alpha"))
        page = self.client.get("/levels/alpha")
        self.assertEqual(page.status_code, 200)
        self.assertIn('href="https://discord.gg/alpha"', page.get_data(as_text=True))
        self.assertEqual(self.client.get("/levels/111").status_code, 200)
        self.assertEqual(self.client.get("/levels/nobody").status_code, 404)

    def test_personalizer_sends_only_what_changed(self):
        self.notice(self.post("/personalizer", action="look", nickname="Sana!", nickname_before="Sana!",
                              avatar=(io.BytesIO(picture()), "a.png")))
        method, path, payload = self.calls[-1]
        self.assertEqual((method, path, list(payload)), ("PATCH", "/guilds/111/members/@me", ["avatar"]))
        self.assertTrue(payload["avatar"].startswith("data:image/png;base64,"))
        bad = self.post("/personalizer", action="look", avatar=(io.BytesIO(b"nope"), "a.png"))
        self.assertIn("error=1", self.notice(bad))
        self.notice(self.post("/personalizer", action="presence", status="idle", activity="playing", text="chess"))
        self.assertEqual(self.config["presence"]["text"], "chess")

    def test_settings_are_saved_or_left_alone_when_discord_is_down(self):
        form = {"timezone": "Europe/London", "admin_role_ids": ["31", "999"], "error_channel": "50"}
        self.notice(self.post("/settings", **form))
        guild = self.config["guilds"]["111"]
        self.assertEqual((guild["admin_role_ids"], guild["error_channel"], guild["event_log_channel"]), (["31"], 50, None))
        self.fail = {"GET": "down"}
        self.assertIn("error=1", self.notice(self.post("/settings", timezone="UTC")))
        self.assertEqual(guild["timezone"], "Europe/London")

    def test_emoji_upload_is_shrunk_and_permission_is_explained(self):
        self.notice(self.post("/emojis", action="add", name="sana_wave", image=(io.BytesIO(picture((900, 900))), "e.png")))
        self.assertEqual(self.calls[-1][:2], ("POST", "/guilds/111/emojis"))
        self.notice(self.post("/emojis", action="rename", name="hi", emoji_id="60"))
        self.assertEqual(self.calls[-1], ("PATCH", "/guilds/111/emojis/60", {"name": "hi"}))
        self.fail = {"DELETE": "Discord API returned 403: Missing Permissions"}
        self.assertIn("Manage+Expressions", self.notice(self.post("/emojis", action="delete", emoji_id="60")))

    def test_admins_cannot_change_owner_or_site_owner_options(self):
        self.site_owner, self.role = False, "admin"
        with mock.patch.object(self.dashboard, "guild_options", return_value=[{"id": "111", "name": "Alpha"}]):
            self.assertEqual(self.client.get("/admin/sana/premium").status_code, 200)
            for page, data in (("/premium", {"enabled": "1"}), ("/settings", {"timezone": "UTC"}),
                               ("/personalizer", {"action": "look", "nickname": "x"}),
                               ("/personalizer", {"action": "presence", "status": "idle"})):
                with self.subTest(page=page, data=data):
                    self.assertEqual(self.post(page, **data).status_code, 403)
        self.assertNotIn("premium", self.config["guilds"]["111"])

    def test_premium_is_granted_with_an_end_date(self):
        self.notice(self.post("/premium", enabled="1", until="2099-01-01"))
        self.assertTrue(sana_hub.premium_status(self.config["guilds"]["111"])["active"])

    def test_bot_reserves_its_own_names_and_loads_the_runner(self):
        self.assertLessEqual(self.bot.COMMAND_ALIAS_RESERVED, sana_hub.RESERVED_COMMANDS)
        self.assertIsInstance(self.bot.bot.automations, AutomationRunner)

        async def sync(*, guild=None):
            return self.bot.tree.get_commands(guild=guild)

        guild = SimpleNamespace(id=424242, name="Sync")
        item = {"id": 1, "guild_id": "424242", "trigger_type": "command", "name": "rules", "enabled": True,
                "definition": {"description": "Rules", "actions": [MESSAGE]}}
        with mock.patch.object(self.bot.bot.automations, "items", {"424242": [item]}), \
                mock.patch.object(self.bot, "get_guild_config", return_value={}), \
                mock.patch.object(self.bot.tree, "sync", side_effect=sync):
            names = {row.name for row in asyncio.run(self.bot.sync_guild_slash_commands(guild))}
        self.assertIn("rules", names)
        self.assertIn("createevent", names)


if __name__ == "__main__":
    unittest.main()
