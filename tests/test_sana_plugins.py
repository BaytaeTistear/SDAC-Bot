import asyncio
import json
import unittest
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

import discord

import sana_community
import sana_economy
import sana_hub
import sana_plugins as rules
from sana_automations import AutomationRunner
from sana_net import SourceProblem
from sana_plugin_bot import Alerts, PluginHub, Poster, register_plugins
from sana_services import SERVICES
from sana_voice import TemporaryChannels
from tests import test_sana_hub
from tests.test_sana_hub import memory

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)  # a Monday


def values(key, kind, on=(), off=(), **fields):
    """A complete item as the website saves it."""
    part = rules.items_kind(key, kind)
    raw = rules.with_defaults(part.sections, fields)
    raw["on"].update({**{name: True for name in on}, **{name: False for name in off}})
    return rules.clean_values(part.sections, raw, part.check)


class RuleTests(unittest.TestCase):
    def test_every_plugin_starts_off_and_every_section_has_a_way_off(self):
        for row in rules.plugin_services():
            self.assertIs(row[4], False, row[0])
        self.assertEqual({row[0] for row in SERVICES} & set(rules.PLUGINS), set(rules.PLUGINS))
        grouped = [key for _label, keys in rules.PAGE_GROUPS for key in keys]
        self.assertEqual(sorted(grouped), sorted(rules.PLUGINS))

    def test_a_switched_off_section_cannot_block_saving(self):
        sections = rules.PLUGINS["giveaways"].items[0].sections
        raw = {**rules.with_defaults(sections, {}), "name": "a", "prize": "b", "channel": "50000000000000000", "ends": "2030-01-01T10:00", "image": "javascript:1"}
        self.assertEqual(rules.clean_values(sections, raw)["image"], "")
        raw["on"]["look"] = True
        with self.assertRaisesRegex(ValueError, "Picture link"):
            rules.clean_values(sections, raw)

    def test_reminders_repeat_once_for_each_slot(self):
        item = values("reminders", "reminder", on=("repeat",), name="r", channel="50000000000000000", start="12:00", every=30, end="13:00")
        self.assertTrue(rules.reminder_due(item, NOW, None))
        self.assertFalse(rules.reminder_due(item, NOW + timedelta(minutes=5), NOW))
        self.assertTrue(rules.reminder_due(item, NOW + timedelta(minutes=31), NOW))
        self.assertFalse(rules.reminder_due(item, NOW + timedelta(minutes=90), NOW))
        self.assertFalse(rules.reminder_due({**item, "days": ["1"]}, NOW, None))

    def test_birthdays_are_read_in_several_ways(self):
        today = date(2026, 12, 28)
        self.assertEqual(rules.parse_birthday("24 December 1999", today=today), (12, 24, 1999))
        self.assertEqual(rules.parse_birthday("29/2", today=today), (2, 29, 0))
        self.assertEqual(rules.next_birthday(2, 29, today), date(2027, 2, 28))
        for text in ("31/2", "tomorrow", "24 December 2030"):
            with self.assertRaises(ValueError):
                rules.parse_birthday(text, today=today)
        with self.assertRaisesRegex(ValueError, "year"):
            rules.parse_birthday("24/12", True, today)


class EconomyTests(unittest.TestCase):
    def setUp(self):
        self.db = memory()

    def test_daily_coins_wait_and_grow_with_a_streak(self):
        claim = lambda now: sana_economy.claim_daily(self.db, 1, 2, "a", 0, now, 100)
        self.assertEqual(claim(NOW), (100, 1, 100))
        with self.assertRaises(sana_economy.NotPossible):
            claim(NOW + timedelta(hours=23))
        self.assertEqual(claim(NOW + timedelta(hours=25))[:2], (110, 2))
        self.assertEqual(claim(NOW + timedelta(hours=80))[:2], (100, 1))

    def test_work_pays_once_after_an_hour(self):
        self.assertEqual(sana_economy.work(self.db, 1, 2, "a", 0, NOW)[1], 0)
        with self.assertRaises(sana_economy.NotPossible):
            sana_economy.work(self.db, 1, 2, "a", 0, NOW + timedelta(minutes=59))
        done, paid = sana_economy.work(self.db, 1, 2, "a", 0, NOW + timedelta(minutes=61))
        self.assertTrue(done is None and 60 <= paid <= 150)

    def test_balances_stay_between_zero_and_the_most(self):
        self.assertEqual(sana_economy.change_coins(self.db, 1, 2, "a", 9_999_999), sana_economy.MAX_COINS)
        self.assertEqual(sana_economy.change_coins(self.db, 1, 2, "a", -9_999_999), 0)

    def test_buying_checks_money_stock_and_one_each(self):
        shop = values("economy", "item", on=("stock",), off=("many",), name="Hat", price=10, stock=2)
        item_id = rules.save_plugin_item(self.db, 1, "economy", "item", shop)
        item = lambda: rules.get_plugin_item(self.db, 1, item_id)
        with self.assertRaisesRegex(sana_economy.NotPossible, "only have 0"):
            sana_economy.buy(self.db, 1, 2, "a", item())
        for user in (2, 3, 4):
            sana_economy.change_coins(self.db, 1, user, "", 100)
        self.assertEqual(sana_economy.buy(self.db, 1, 2, "a", item()), 90)
        with self.assertRaisesRegex(sana_economy.NotPossible, "already have"):
            sana_economy.buy(self.db, 1, 2, "a", item())
        sana_economy.buy(self.db, 1, 3, "b", item())
        with self.assertRaisesRegex(sana_economy.NotPossible, "sold out"):
            sana_economy.buy(self.db, 1, 4, "c", item())
        self.assertEqual(sana_economy.account(self.db, 1, 4)["balance"], 100)

    def test_games_pay_what_they_say(self):
        self.assertEqual([sana_economy.play_guess(10, 50, number)[0] for number in (50, 45, 40, 30, 20)], [90, 20, 10, 0, -10])
        self.assertEqual([sana_economy.play_rps(10, "rock", hers)[0] for hers in ("scissors", "rock", "paper")], [10, 0, -10])
        self.assertEqual([sana_economy.play_roulette(12, chamber)[0] for chamber in (1, 2)], [-12, 2])


def member(user_id=9, roles=(), **more):
    found = mock.MagicMock(id=user_id, bot=False, mention=f"<@{user_id}>", display_name=f"User{user_id}", roles=list(roles))
    for name in ("send", "add_roles", "remove_roles", "move_to", "kick"):
        setattr(found, name, mock.AsyncMock())
    found.guild_permissions = discord.Permissions.none()
    found.configure_mock(**more)
    return found


class BotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db, self.problems = memory(), []
        self.config = {"features": {key: True for key in rules.PLUGINS}}
        self.now = NOW

        @contextmanager
        def database():
            yield self.db

        self.channel = mock.MagicMock(spec=discord.TextChannel, id=50, mention="<#50>")
        self.channel.name = "general"
        self.channel.send = mock.AsyncMock(return_value=SimpleNamespace(id=900))
        self.posted = mock.MagicMock(edit=mock.AsyncMock(), delete=mock.AsyncMock())
        self.channel.get_partial_message.return_value = self.posted
        self.guild = mock.MagicMock(id=1, member_count=3, unavailable=False)
        self.guild.name = "Alpha"
        self.guild.get_channel.side_effect = self.guild.get_channel_or_thread.side_effect = lambda channel_id: self.channel if channel_id == 50 else None
        self.role = mock.MagicMock(id=31, managed=False, mention="<@&31>", permissions=SimpleNamespace(value=0))
        self.role.name = "Fans"
        self.role.is_default.return_value = False
        self.role.__ge__ = lambda one, other: False
        self.guild.get_role.side_effect = lambda role_id: self.role if role_id == 31 else None
        self.people = {}
        self.guild.get_member.side_effect = self.people.get
        self.bot = mock.MagicMock(guilds=[self.guild])
        self.bot.get_guild.side_effect = lambda guild_id: self.guild if guild_id == 1 else None
        self.hub = PluginHub(self.bot, {
            "database": database, "get_guild_config": lambda guild_id: self.config, "feature_enabled": lambda config, key: config["features"].get(key, False),
            "record_problem": lambda *args: self.problems.append(args), "guild_now": lambda config: self.now, "dashboard_url": "https://sana.test"})

    def person(self, user_id, **more):
        self.people[user_id] = member(user_id, guild=self.guild, **more)
        return self.people[user_id]

    async def item(self, key, kind, state=None, **more):
        """Save an item and let the bot read it."""
        item_id = rules.save_plugin_item(self.db, 1, key, kind, values(key, kind, **more))
        if state:
            rules.set_plugin_item(self.db, item_id, state=state)
        await self.hub.refresh()
        return next(item for item in self.hub.items["1"] if item["id"] == item_id)

    def press(self, user, **more):
        found = mock.MagicMock(guild=self.guild, guild_id=1, user=user, channel=self.channel, channel_id=50, data={}, permissions=user.guild_permissions)
        for name in ("defer", "send_message", "edit_message"):
            setattr(found.response, name, mock.AsyncMock())
        found.response.is_done.return_value = False
        found.followup.send = mock.AsyncMock(return_value=SimpleNamespace(id=901))
        found.configure_mock(**more)
        return found

    async def test_all_plugins_register_and_every_command_is_in_the_catalogue(self):
        tree = mock.MagicMock()
        hub = register_plugins(self.bot, tree, self.hub.deps)
        names = set()
        for call in tree.add_command.call_args_list:
            command = call.args[0]
            names |= {inner.qualified_name for inner in getattr(command, "commands", None) or [command]}
        self.assertEqual(names, {name for item in rules.PLUGINS.values() for name in item.commands})
        await hub.refresh()
        self.bot.fetch_guild = mock.AsyncMock()
        failed = []

        async def report(name, error):
            failed.append((name, error))
        self.guild.members = []
        self.db.execute("CREATE TABLE polls (id INTEGER, guild_id TEXT, message_id TEXT, status TEXT, closes_at TEXT)")
        self.guild.invites = mock.AsyncMock(return_value=[])
        await hub.run_quick(report)
        await hub.run_slow(report)
        self.assertEqual(failed, [])

    async def test_embed_is_posted_then_changed_and_a_problem_is_shown(self):
        item = await self.item("embed_messages", "embed", {"publish": "waiting"}, name="Hi", channel="50000000000000000", text="Hello {server}")
        await Poster(self.hub).embeds()
        self.assertEqual(item["state"]["publish"], "failed")
        item["d"]["channel"] = "50"
        for _time in range(2):
            await self.hub.remember(item, publish="waiting")
            await Poster(self.hub).embeds()
        self.assertEqual(self.channel.send.await_count, 1)
        self.assertEqual(self.channel.send.await_args.kwargs["content"], "Hello Alpha")
        self.posted.edit.assert_awaited_once()

    async def test_nothing_runs_when_the_plugin_or_the_item_is_off(self):
        item = await self.item("embed_messages", "embed", {"publish": "waiting"}, name="Hi", channel="50", text="Hello")
        self.config["features"]["embed_messages"] = False
        await Poster(self.hub).embeds()
        self.config["features"]["embed_messages"] = True
        rules.set_plugin_item(self.db, item["id"], enabled=False)
        await self.hub.refresh()
        await Poster(self.hub).embeds()
        self.channel.send.assert_not_awaited()

    async def test_alerts_learn_first_then_post_only_what_is_new(self):
        item = await self.item("alerts_rss", "alert", account="https://a.test/feed", channel="50")
        alerts, entry = Alerts(self.hub), lambda key: {"key": key, "title": f"T{key}", "link": f"https://a.test/{key}", "text": "", "image": ""}
        feed = [entry("1")]

        async def look():
            item["state"].pop("checked", None)
            with mock.patch("sana_plugin_bot.find_account", return_value={"id": "x", "name": "Feed"}), mock.patch("sana_plugin_bot.latest_entries", side_effect=lambda *args: list(feed)):
                await alerts.check()
        await look()
        self.channel.send.assert_not_awaited()
        feed.insert(0, entry("2"))
        await look()
        await look()
        self.assertEqual([call.kwargs["content"] for call in self.channel.send.await_args_list], ["Feed: T2\nhttps://a.test/2"])
        item["state"]["checked"] = "2000-01-01T00:00:00+00:00"  # it was off for long
        feed.insert(0, entry("3"))
        with mock.patch("sana_plugin_bot.latest_entries", side_effect=lambda *args: list(feed)):
            await alerts.check()
        self.assertEqual(self.channel.send.await_count, 1)

    async def test_a_ticket_is_private_limited_and_closed(self):
        tickets = sana_community.Tickets(self.hub)
        ids = "31"
        panel = await self.item("ticketing", "panel", name="Help", channel="50", managers=["310000000000000000"])
        panel["d"]["managers"] = [ids]
        ticket = mock.MagicMock(spec=discord.TextChannel, id=77, mention="<#77>", guild=self.guild, category_id=None)
        ticket.name = "ticket-0001"
        for name in ("send", "set_permissions", "delete", "edit"):
            setattr(ticket, name, mock.AsyncMock())
        self.guild.create_text_channel = mock.AsyncMock(return_value=ticket)
        self.guild.get_channel.side_effect = {50: self.channel, 77: ticket}.get
        opener, helper = self.person(9), self.person(10, roles=[SimpleNamespace(id=31)])
        await tickets.ticket_open(self.press(opener), panel["id"], 0)
        places = self.guild.create_text_channel.await_args.kwargs["overwrites"]
        self.assertFalse(places[self.guild.default_role].view_channel)
        self.assertTrue(places[opener].view_channel and places[self.role].view_channel)
        again = self.press(opener)
        await tickets.ticket_open(again, panel["id"], 0)
        self.assertIn("already have", again.followup.send.await_args.args[0])
        self.guild.create_text_channel.assert_awaited_once()

        inside = dict(channel=ticket, channel_id=77)
        refused = self.press(self.person(11), **inside)
        await tickets.ticket_claim(refused)
        self.assertIn("Only the team", refused.response.send_message.await_args.args[0])
        early = self.press(helper, **inside)
        await tickets.ticket_delete(early)
        ticket.delete.assert_not_awaited()
        await tickets.ticket_close(self.press(opener, **inside))
        ticket.set_permissions.assert_awaited_with(opener, overwrite=None, reason=mock.ANY)
        self.config["plugins"] = {}
        await tickets.ticket_delete(self.press(helper, **inside))
        ticket.delete.assert_awaited_once()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM plugin_tickets").fetchone()[0], 0)

    async def test_a_giveaway_pays_its_winners_once(self):
        giveaways = sana_community.Giveaways(self.hub)
        ends = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
        item = await self.item("giveaways", "giveaway", {"message_id": "900", "channel_id": "50"}, name="Win", channel="50", prize="Coins", gives="coins", amount=100, ends=ends, winners=2)
        for user_id in (1, 2, 3):
            self.person(user_id)
            self.db.execute("INSERT INTO giveaway_entries (item_id, user_id) VALUES (?, ?)", (item["id"], str(user_id)))
        await giveaways.run()
        await giveaways.run()
        rows = self.db.execute("SELECT balance FROM coin_accounts").fetchall()
        self.assertEqual([row["balance"] for row in rows], [100, 100])
        self.assertEqual(len(await giveaways.choose(self.guild, item, 5)), 1)
        self.channel.send.assert_awaited_once()

    def test_drawing_never_repeats_and_follows_the_odds(self):
        self.assertEqual(sorted(sana_community.draw([1, 2, 3], 5, lambda user: 1)), [1, 2, 3])
        wins = sum(sana_community.draw([1, 2], 1, lambda user: 100 if user == 1 else 1) == [1] for _time in range(300))
        self.assertGreater(wins, 270)

    async def test_a_birthday_is_announced_once_and_the_role_ends(self):
        birthdays, person = sana_community.Birthdays(self.hub), self.person(9)
        self.config["plugins"] = {"birthdays": {"channel": "50", "birthday_role": "31", "on": {"role": True, "age_text": True}}}
        rules.ensure_plugins_schema(self.db)
        self.db.execute("INSERT INTO member_birthdays (guild_id, user_id, month, day, year) VALUES ('1', '9', 12, 28, 2000)")
        self.now = NOW.replace(hour=8)
        await birthdays.run()
        self.channel.send.assert_not_awaited()
        self.now = NOW
        await birthdays.run()
        await birthdays.run()
        self.channel.send.assert_awaited_once()
        self.assertIn("26th", self.channel.send.await_args.args[0])
        person.add_roles.assert_awaited_once()
        person.roles.append(self.role)
        self.now = NOW + timedelta(days=1)
        await birthdays.run()
        person.remove_roles.assert_awaited_once()

    async def test_invites_find_the_inviter_and_skip_short_visits(self):
        invites = sana_community.Invites(self.hub)
        rules.ensure_plugins_schema(self.db)
        self.db.execute("INSERT INTO invite_links (guild_id, code, user_id) VALUES ('1', 'abc', '5')")
        invite = lambda uses: [SimpleNamespace(code="abc", uses=uses, inviter=None), SimpleNamespace(code="xyz", uses=4, inviter=None)]
        self.guild.invites = mock.AsyncMock(return_value=invite(0))
        await invites.learn()
        self.guild.invites.return_value = invite(1)
        joined = self.person(9)
        await invites.on_member_join(joined)
        self.assertEqual(invites.totals(self.db, 1, 5), (1, 1))
        await invites.on_member_remove(joined)
        self.assertEqual(invites.totals(self.db, 1, 5), (1, 0))

    async def test_polls_count_one_vote_each_and_end_by_themselves(self):
        self.db.executescript("""
            CREATE TABLE polls (id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id TEXT, channel_id TEXT, message_id TEXT, question TEXT, options_json TEXT, status TEXT,
                                created_by TEXT, created_by_name TEXT, created_at TEXT, closes_at TEXT);
            CREATE TABLE poll_votes (poll_id INTEGER, user_id TEXT, username TEXT, option_index INTEGER, created_at TEXT, updated_at TEXT, PRIMARY KEY (poll_id, user_id));""")
        polls, person = sana_community.Polls(self.hub), self.person(9)
        await polls.create(self.press(person), "Tea?", "Yes\nNo\nYes", "1")
        for choice in ("0", "1"):
            await polls.vote(self.press(person, data={"values": [choice]}), "1")
        self.assertEqual(polls.counts(self.db, 1), {1: 1})
        await polls.end_due()
        self.channel.send.assert_not_awaited()
        self.db.execute("UPDATE polls SET closes_at = ?", ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),))
        await polls.end_due()
        await polls.end_due()
        self.channel.send.assert_awaited_once()
        self.assertIn("**No** with 1 vote.", self.channel.send.await_args.args[0])
        late = self.press(person, data={"values": ["0"]})
        await polls.vote(late, "1")
        self.assertIn("ended", late.response.send_message.await_args.args[0])

    async def test_a_plan_is_approved_once_by_staff_and_ends(self):
        plans, buyer = sana_community.Monetize(self.hub), self.person(9)
        staff = self.person(10, guild_permissions=discord.Permissions(manage_guild=True))
        self.config["plugins"] = {"monetize": {"request_channel": "50"}}
        item = await self.item("monetize", "plan", name="Gold", price="$5", pay_url="https://pay.test/x", roles=["310000000000000000"])
        item["d"]["roles"] = ["31"]
        await plans.plan_paid(self.press(buyer), item["id"])
        self.channel.send.assert_awaited_once()
        nosy = self.press(buyer)
        await plans.plan_yes(nosy, item["id"], 9)
        buyer.add_roles.assert_not_awaited()
        for _time in range(2):
            press = self.press(staff)
            press.message.embeds = []
            await plans.plan_yes(press, item["id"], 9)
        buyer.add_roles.assert_awaited_once()
        buyer.roles.append(self.role)
        until = rules.moment(self.db.execute("SELECT until FROM plan_members").fetchone()["until"])
        self.assertLess(until, datetime.now(timezone.utc) + timedelta(days=31))
        self.db.execute("UPDATE plan_members SET until = ?", ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),))
        await plans.expire()
        buyer.remove_roles.assert_awaited_once()

    async def test_wallet_roles_stay_when_the_blockchain_cannot_be_read(self):
        gating, person = sana_community.Gating(self.hub), self.person(9, roles=[self.role])
        item = await self.item("gating", "ruleset", name="Cats", contract="0x" + "a" * 40, role="310000000000000000")
        item["d"]["role"] = "31"
        self.db.execute("INSERT INTO wallet_links (guild_id, user_id, address) VALUES ('1', '9', '0xabc')")
        for result in (SourceProblem("down"), [False]):
            self.db.execute("UPDATE wallet_links SET checked_at = ''")
            with mock.patch("sana_community.rule_met", side_effect=result):
                await gating.check()
            self.assertEqual(person.remove_roles.await_count, 0 if isinstance(result, SourceProblem) else 1)

    async def test_a_temporary_channel_is_made_and_deleted_when_empty(self):
        voice = TemporaryChannels(self.hub)
        await self.item("temporary_channels", "hub", {"hub_id": "60"})
        lobby = mock.MagicMock(id=60, category=None)
        made = mock.MagicMock(id=61, members=[], guild=self.guild, delete=mock.AsyncMock(), send=mock.AsyncMock())
        self.guild.get_channel.side_effect = {60: lobby, 61: made}.get
        self.guild.create_voice_channel = mock.AsyncMock(return_value=made)
        self.guild.bitrate_limit = 96000
        await voice.tidy()
        person = self.person(9)
        person.voice.channel = lobby
        state = lambda channel: SimpleNamespace(channel=channel)
        await voice.on_voice_state_update(person, state(None), state(lobby))
        self.assertEqual(self.guild.create_voice_channel.await_args.args[0], "#1 - User9's channel")
        person.move_to.assert_awaited_once()
        self.assertIn(61, voice.made)
        await voice.on_voice_state_update(person, state(made), state(None))
        made.delete.assert_awaited_once()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM temporary_voice").fetchone()[0], 0)

    async def test_buttons_of_a_plugin_that_is_off_say_so(self):
        self.hub.add(sana_community.Tickets(self.hub))
        self.config["features"]["ticketing"] = False
        press = self.press(self.person(9), type=discord.InteractionType.component, data={"custom_id": "sanap:ticket_open:1:0"})
        await self.hub.on_interaction(press)
        self.assertIn("turned off", press.response.send_message.await_args.args[0])


class BotMakerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        test_sana_hub.RunnerTests.setUp(self)

    async def run_item(self, raw):
        sana_hub.save_item(self.connection, 1, {}, raw)
        await self.runner.refresh()

    def message(self, text="hi", **more):
        found = mock.MagicMock(guild=self.guild, author=self.member, content=text, channel=self.channel, attachments=[], reference=None)
        for name in ("reply", "delete", "pin", "add_reaction"):
            setattr(found, name, mock.AsyncMock())
        found.configure_mock(**more)
        return found

    async def test_message_conditions(self):
        await self.run_item({"trigger": "message", "name": "pics", "words": "cat\ndog", "skip_words": "fish", "attachment": "image", "reply": "no",
                             "actions": [{"type": "reply", "text": "Cute"}]})
        picture = [SimpleNamespace(content_type="image/png", filename="a.png")]
        for text, files, reference, wanted in (("my cat", picture, None, 1), ("my cat", [], None, 0), ("cat fish", picture, None, 0),
                                               ("bird", picture, None, 0), ("dog", picture, object(), 0)):
            message = self.message(text, attachments=files, reference=reference)
            await self.runner.on_message(message)
            self.assertEqual(message.reply.await_count, wanted, text)

    async def test_role_and_channel_conditions(self):
        base = {"trigger": "message", "actions": [{"type": "delete"}]}
        for number, (more, wanted) in enumerate((({"all_role_ids": ["5"]}, 1), ({"skip_role_ids": ["5"]}, 0), ({"skip_channel_ids": ["50"]}, 0), ({"user_ids": "123456789012345678"}, 0))):
            self.connection.execute("DELETE FROM bot_maker_items") if number else None
            with mock.patch.object(sana_hub, "_digits", str):
                await self.run_item({**base, "name": f"n{number}", **more})
            message = self.message()
            await self.runner.on_message(message)
            self.assertEqual(message.delete.await_count, wanted, more)

    async def test_two_role_automations_cannot_run_for_ever(self):
        await self.run_item({"trigger": "gain_role", "name": "loop", "actions": [{"type": "remove_role", "role_id": "310000000000000000"}]})
        before, after = SimpleNamespace(roles=[]), self.member
        self.member.roles = [mock.MagicMock(id=31)]
        for _time in range(9):
            await self.runner.on_member_update(before, after)
        self.assertEqual(len(self.problems), 1)
        self.assertLessEqual(self.member.remove_roles.await_count, 5)

    async def test_a_button_starts_another_automation(self):
        await self.run_item({"trigger": "message", "name": "ask", "actions": [{"type": "message", "text": "Press", "button": "Go"}]})
        value, _label = sana_hub.button_choices(sana_hub.list_items(self.connection, 1))[0]
        await self.run_item({"trigger": "button", "name": "answer", "button_from": value, "actions": [{"type": "dm", "text": "Hi"}]})
        await self.runner.on_message(self.message())
        button = self.channel.send.await_args.kwargs["view"].children[0]
        press = mock.MagicMock(type=discord.InteractionType.component, data={"custom_id": button.custom_id}, guild=self.guild, user=self.member, message=self.message())
        press.response.defer = mock.AsyncMock()
        await self.runner.on_interaction(press)
        self.member.send.assert_awaited_once()

    def test_actions_need_the_right_trigger_and_copies_start_off(self):
        for trigger, action in (("join", {"type": "pin"}), ("message", {"type": "unreact"}), ("delete", {"type": "reply", "text": "x"}), ("leave", {"type": "xp_add", "amount": 5})):
            with self.subTest(trigger=trigger), self.assertRaises(ValueError):
                sana_hub.save_item(self.connection, 1, {}, {"trigger": trigger, "name": "x", "actions": [action]})
        sana_hub.save_item(self.connection, 1, {}, {"trigger": "message", "name": "w", "words": "one\ntwo", "actions": [{"type": "pin"}]})
        sana_hub.copy_item(self.connection, 1, {}, sana_hub.list_items(self.connection, 1)[0])
        first, copied = sana_hub.list_items(self.connection, 1)
        self.assertEqual((copied["definition"], bool(copied["enabled"])), (first["definition"], False))
        self.assertIn(sana_hub.pick_text("a\n---\nb"), ("a", "b"))


class PageTests(unittest.TestCase):
    base = test_sana_hub.WebsiteTests
    setUpClass = classmethod(lambda cls: cls.base.setUpClass.__func__(cls))
    notice = base.notice
    ROLE, CHANNEL = "31", "50"

    def setUp(self):
        self.base.setUp(self)
        with self.dashboard.database() as connection:
            rules.ensure_plugins_schema(connection)
            for table in ("plugin_items", "plugin_notes", "wallet_links", "wallet_requests"):
                connection.execute(f"DELETE FROM {table}")
        patcher = mock.patch("sana_plugins.digits", lambda value: str(value) if str(value or "").isdigit() else "")
        patcher.start()
        self.addCleanup(patcher.stop)

    def api(self, method, path, payload=None):
        if path == "/applications/@me":
            return {"id": "7"}, ""
        if path == "/applications/7/commands":
            return [{"name": "coins", "type": 1, "description": "Coins", "options": [{"name": "daily", "type": 1, "description": "Free"}, {"name": "work", "type": 1}]},
                    {"name": "sana", "type": 1, "description": "Hub"}, {"name": "Context", "type": 3}], ""
        return self.base.api(self, method, path, payload)

    @property
    def guild(self):
        return self.config["guilds"]["111"]

    def post(self, slug, **data):
        return self.client.post(f"/admin/sana/{slug}", data={"csrf_token": "t", "guild_id": "111", **data})

    def items(self, key):
        with self.dashboard.database() as connection:
            return rules.list_plugin_items(connection, 111, key)

    def test_every_plugin_page_and_form_opens(self):
        for plugin in rules.PLUGINS.values():
            for query in ("", *(f"&new={part.kind}" for part in plugin.items)):
                response = self.client.get(f"/admin/sana/{plugin.slug}?guild_id=111{query}")
                text = response.get_data(as_text=True)
                self.assertEqual(response.status_code, 200, plugin.key)
                self.assertEqual(text.count("<h1"), 1, plugin.key)
                for part in plugin.sections:
                    self.assertEqual(f'name="on" value="{part.key}"' in text, part.on is not None, (plugin.key, part.key))
                for name in plugin.commands:
                    self.assertIn(f'name="commands" value="{name}"', text)

    def test_plugin_sections_and_commands_switch(self):
        self.assertIn("now+on", self.notice(self.post("economy", action="switch", enabled="1")))
        self.assertTrue(self.guild["features"]["economy"])
        self.notice(self.post("economy", action="settings", on=["currency"], currency="Stars", emoji="⭐", game_limit="500", place_mode="allow"))
        settings = rules.plugin_settings(self.guild, "economy")
        self.assertEqual((settings["currency"], settings["on"]["currency"], settings["on"]["gifts"]), ("Stars", True, False))
        self.notice(self.post("economy", action="commands", shown=["coins daily", "coins work", "sana"], commands=["coins work"]))
        self.assertEqual(self.guild["commands_off"], ["coins daily"])
        page = self.client.get("/admin/sana/commands?guild_id=111").get_data(as_text=True)
        self.assertNotIn("Context", page)
        self.notice(self.post("commands", action="commands", shown=["coins daily", "coins work"], commands=["coins daily"]))
        self.assertEqual(self.guild["commands_off"], ["coins work"])

    def test_items_are_saved_copied_switched_and_deleted(self):
        saved = self.post("embed-messages", action="save", kind="embed", name="Rules", channel="50", text="Be nice", publish="1")
        self.assertIn("still+off", self.notice(saved))
        item = self.items("embed_messages")[0]
        self.assertEqual((item["state"]["publish"], item["d"]["text"]), ("waiting", "Be nice"))
        self.notice(self.post("embed-messages", action="duplicate", item_id=item["id"]))
        self.assertEqual([row["enabled"] for row in self.items("embed_messages")], [True, False])
        self.notice(self.post("embed-messages", action="toggle", item_id=item["id"]))
        self.assertFalse(self.items("embed_messages")[0]["enabled"])
        self.assertEqual(self.post("reminders", action="delete", item_id=item["id"]).status_code, 400)
        with self.dashboard.database() as connection:
            rules.set_plugin_item(connection, item["id"], state={"message_id": "5", "channel_id": "50"})
        self.notice(self.post("embed-messages", action="delete", item_id=item["id"]))
        self.assertIn(("DELETE", "/channels/50/messages/5", None), self.calls)
        bad = self.post("embed-messages", action="save", kind="embed", name="Empty", channel="50")
        self.assertIn("Write some text", bad.get_data(as_text=True))

    def test_rows_and_roles_are_checked(self):
        ticket = dict(action="save", kind="panel", name="Help", channel="50", managers=["31"], style="buttons", text="Hi", on=["intro"], intro_text="Hello",
                      types__label=["Bug", ""], types__emoji=["", ""], types__color=["red", "blue"], types__about=["", ""], types__open=["", ""],
                      types__claimed=["", ""], types__closed=["", ""])
        self.notice(self.post("ticketing", **ticket))
        self.assertEqual([(row["label"], row["color"]) for row in self.items("ticketing")[0]["d"]["types"]], [("Bug", "red")])
        shop = dict(action="save", kind="item", name="Mod", price="1", type="role")
        self.assertIn("hand out one of those roles", self.post("economy", **shop, give_role="32").get_data(as_text=True))
        self.notice(self.post("economy", **shop, give_role="31"))

    def test_alert_accounts_are_looked_up_when_saved(self):
        alert = dict(action="save", kind="alert", account="https://a.test/feed", channel="50", text="{title}")
        with mock.patch("dashboard_sana_plugins.find_account", side_effect=SourceProblem("That address isn't an RSS feed.")):
            self.assertIn("an RSS feed", self.post("rss-feeds", **alert).get_data(as_text=True))
        with mock.patch("dashboard_sana_plugins.find_account", return_value={"id": "x", "name": "News"}) as look:
            self.notice(self.post("rss-feeds", **alert))
            item = self.items("alerts_rss")[0]
            self.notice(self.post("rss-feeds", **alert, item_id=item["id"]))
        look.assert_called_once()
        self.assertEqual(item["state"]["account"]["name"], "News")

    def test_giveaways_must_end_later_and_ended_ones_stay_ended(self):
        form = dict(action="save", kind="giveaway", name="G", channel="50", prize="P", gives="custom", winners="1")
        self.assertIn("still to come", self.post("giveaways", **form, ends="2020-01-01T10:00").get_data(as_text=True))
        self.notice(self.post("giveaways", **form, ends="2090-01-01T10:00"))
        item = self.items("giveaways")[0]
        with self.dashboard.database() as connection:
            rules.set_plugin_item(connection, item["id"], state={"ended": "x"})
        self.assertIn("has ended", self.post("giveaways", **form, ends="2090-01-01T10:00", item_id=item["id"]).get_data(as_text=True))

    def test_only_the_owner_changes_paid_plans(self):
        self.site_owner, self.role = False, "admin"
        self.assertEqual(self.post("monetize", action="switch", enabled="1").status_code, 403)
        page = self.client.get("/admin/sana/monetize?guild_id=111").get_data(as_text=True)
        self.assertIn("Only this server", page)
        self.role = "owner"
        self.notice(self.post("monetize", action="switch", enabled="1"))

    def test_wallet_page_links_once(self):
        from sana_web3 import start_request
        self.guild["features"]["gating"] = True
        with self.dashboard.database() as connection:
            token = start_request(connection, 111, 9, "Mia")
        visitor = self.dashboard.app.test_client()
        page = visitor.get(f"/wallet/{token}")
        self.assertIn("Mia", page.get_data(as_text=True))
        self.assertEqual(page.headers["Cache-Control"], "no-store")
        self.assertFalse(visitor.post(f"/wallet/{token}", json={"signature": "0x12"}).get_json()["ok"])
        with mock.patch("sana_web3.signer", return_value="0xabc"):
            self.assertTrue(visitor.post(f"/wallet/{token}", json={"signature": "0x12"}).get_json()["ok"])
            self.assertFalse(visitor.post(f"/wallet/{token}", json={"signature": "0x12"}).get_json()["ok"])
        self.assertEqual(visitor.get(f"/wallet/{token}").status_code, 404)

    def test_bot_maker_form_keeps_the_new_choices(self):
        self.notice(self.post("bot-maker", action="save", trigger="reaction", name="Star", emojis="⭐ 👍", reactions="3", words="art\nphoto", skip_role_ids=["31"], cooldown="0",
                              cooldown_for="server", action_type=["repost"], action_channel_id=["50"]))
        with self.dashboard.database() as connection:
            item = sana_hub.list_items(connection, 111)[0]
        found = item["definition"]
        self.assertEqual((found["emojis"], found["reactions"], found["words"], found["cooldown_for"]), (["⭐", "👍"], 3, ["art", "photo"], "server"))
        page = self.client.get(f"/admin/sana/bot-maker?guild_id=111&edit={item['id']}").get_data(as_text=True)
        self.assertIn("art\nphoto</textarea>", page)
        self.notice(self.post("bot-maker", action="duplicate", item_id=item["id"]))

    def test_switched_off_commands_are_refused_in_discord(self):
        bot = self.bot
        for name, off, allowed in (("coins daily", ["coins daily"], False), ("coins daily", ["coins work"], True), ("setup", ["setup"], True)):
            command = SimpleNamespace(name=name.split()[-1], qualified_name=name, root_parent=SimpleNamespace(name=name.split()[0]) if " " in name else None)
            interaction = mock.MagicMock(guild_id=111, command=command, type=discord.InteractionType.application_command)
            interaction.response.send_message = mock.AsyncMock()
            with mock.patch.object(bot, "get_guild_config", return_value={"commands_off": off, "features": {"economy": True}}):
                self.assertEqual(bool(asyncio.run(bot.sdac_global_interaction_check(interaction))), allowed, (name, off))

    def test_saved_definitions_are_plain_json(self):
        for plugin in rules.PLUGINS.values():
            for part in plugin.items:
                json.dumps(rules.with_defaults(part.sections, {}))


if __name__ == "__main__":
    unittest.main()
