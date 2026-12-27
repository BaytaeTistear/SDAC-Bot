"""The bot side the plugins share, and the plugins that mostly post things:
embed messages, reminders, alerts, NFT sales, statistics channels, searches,
crypto and /help. What each plugin offers is in sana_plugins.py.

PluginHub keeps the servers' items in memory (read again every 15 seconds),
sends button presses to the right plugin, and runs each plugin's jobs.
"""

import asyncio
import time
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands

from sana_automations import role_refusal
from sana_essentials import now_iso
from sana_hub import fill_variables, list_items
from sana_net import SourceProblem, big, coin, find_account, latest_entries, nft_collection, nft_events, outside_count, search, top_coins
from sana_plugins import (
    ALERT_KEYS,
    COUNTERS,
    CURRENCIES,
    PLUGINS,
    command_is_off,
    list_plugin_items,
    moment,
    plugin_settings,
    reminder_due,
    set_plugin_item,
)
from sana_web3 import gas_prices

ROUTE = "sanap:"
PINK = 0xC0265A
QUIET = discord.AllowedMentions.none()


def pressed(route, *parts):
    """The custom ID of a button or menu that still works after a restart."""
    return ROUTE + ":".join([route, *map(str, parts)])


def ping(*users, roles=()):
    return discord.AllowedMentions(everyone=False, users=list(users), roles=list(roles), replied_user=False)


def guild_names(guild, member=None, **more):
    values = {"server": guild.name, "member_count": guild.member_count, **more}
    if member is not None:
        values.update(user=getattr(member, "mention", f"<@{member.id}>"), user_name=member.display_name)
    return values


def link_view(rows):
    view = discord.ui.View(timeout=None)
    for row in rows[:5]:
        view.add_item(discord.ui.Button(style=discord.ButtonStyle.link, url=row["url"], label=row["label"] or None, emoji=row["emoji"] or None))
    return view


def written_message(d, values):
    """content, embed and view for a message written on the website."""
    embed = None
    if d["on"].get("embed"):
        embed = discord.Embed(title=fill_variables(d["title"], values)[:256] or None, description=fill_variables(d["body"], values)[:4096] or None,
                              color=int(d["color"][1:], 16))
        if d["author"]:
            embed.set_author(name=fill_variables(d["author"], values)[:256])
        if d["footer"]:
            embed.set_footer(text=fill_variables(d["footer"], values)[:2048])
        if d.get("image"):
            embed.set_image(url=d["image"])
        if d.get("thumbnail"):
            embed.set_thumbnail(url=d["thumbnail"])
        for row in d["fields"]:
            embed.add_field(name=fill_variables(row["name"], values)[:256], value=fill_variables(row["value"], values)[:1024])
    view = link_view(d["links"]) if d["on"].get("buttons") and d["links"] else None
    return {"content": fill_variables(d["text"], values)[:2000] or None, "embed": embed, "view": view}


class Part:
    """One group of plugins. Subclasses say which button routes, slash commands
    and jobs they have."""

    def __init__(self, hub):
        self.hub = hub
        self.bot = hub.bot

    def routes(self):
        return {}

    def commands(self):
        return []

    def quick_jobs(self):
        return []

    def slow_jobs(self):
        return []


class PluginHub:
    def __init__(self, bot, deps):
        """deps: the hub_deps of bot.py, with guild_now and dashboard_url."""
        self.bot = bot
        self.deps = deps
        self.items = {}
        self.parts = []
        self.handlers = {}
        self.locks = {}
        self.told = {}

    def add(self, part):
        self.parts.append(part)
        self.handlers.update(part.routes())
        return part

    # -- shared tools ------------------------------------------------------

    async def db(self, function, *args, **kwargs):
        def run():
            with self.deps["database"]() as connection:
                return function(connection, *args, **kwargs)
        return await asyncio.to_thread(run)

    def lock(self, *key):
        """One at a time for the same thing, such as one server's coins."""
        if len(self.locks) > 2000:
            self.locks = {name: lock for name, lock in self.locks.items() if lock.locked()}
        return self.locks.setdefault(key, asyncio.Lock())

    def config(self, guild_id):
        return self.deps["get_guild_config"](guild_id) or {}

    def on(self, guild_id, key):
        guild_config = self.config(guild_id)
        return bool(guild_config) and not guild_config.get("emergency_paused") and self.deps["feature_enabled"](guild_config, key)

    def settings(self, guild_id, key):
        return plugin_settings(self.config(guild_id), key)

    def now(self, guild_id):
        return self.deps["guild_now"](self.config(guild_id))

    def of(self, guild_id, key, kind=None, enabled=True):
        """A server's items for a plugin, from memory."""
        return [item for item in self.items.get(str(guild_id), []) if item["plugin"] == key and (kind is None or item["kind"] == kind)
                and (enabled is None or item["enabled"] == enabled)]

    def working(self, key, kind=None):
        """(server, item) for every item that should be running now."""
        for guild in list(self.bot.guilds):
            if self.of(guild.id, key, kind) and self.on(guild.id, key):
                for item in self.of(guild.id, key, kind):
                    yield guild, item

    async def remember(self, item, **state):
        """Save what the bot knows about an item. None forgets a value."""
        for name, value in state.items():
            if value is None:
                item["state"].pop(name, None)
            else:
                item["state"][name] = value
        await self.db(set_plugin_item, item["id"], state=state)

    def problem(self, guild_id, channel_id, key, text):
        """Tell the server's admins, but not about the same thing every minute."""
        name = (str(guild_id), key, text)
        if self.told.get(name, 0) > time.monotonic():
            return
        if len(self.told) > 1000:
            self.told.clear()
        self.told[name] = time.monotonic() + 6 * 3600
        self.deps["record_problem"](guild_id, channel_id or "", PLUGINS[key].label, text)

    async def change_role(self, member, role_id, give, key, reason=""):
        """Give or take a role. Returns why it didn't work, or ""."""
        role = member.guild.get_role(int(role_id or 0))
        if role is None:
            return "the role no longer exists" if give else ""
        if (role in member.roles) == give:
            return ""
        refusal = role_refusal(member.guild, role)
        if not refusal:
            try:
                await (member.add_roles if give else member.remove_roles)(role, reason=(reason or f"Sana: {PLUGINS[key].label}")[:400])
                return ""
            except discord.HTTPException as error:
                refusal = f"Discord refused the role change ({error.status})"
        self.problem(member.guild.id, "", key, refusal)
        return refusal

    async def put_message(self, guild, channel_id, old_channel_id, old_message_id, parts, mentions=None):
        """Post a message, or change the one posted before. Raises SourceProblem."""
        channel = guild.get_channel_or_thread(int(channel_id or 0))
        if channel is None:
            raise SourceProblem("The channel no longer exists. Choose another one.")
        try:
            if old_message_id and str(old_channel_id) == str(channel_id):
                try:
                    await channel.get_partial_message(int(old_message_id)).edit(
                        content=parts["content"], embed=parts["embed"], view=parts["view"], allowed_mentions=QUIET)
                    return int(old_message_id)
                except discord.NotFound:
                    pass
            given = {name: value for name, value in parts.items() if value is not None}
            message = await channel.send(**given, allowed_mentions=mentions or QUIET)
        except discord.Forbidden:
            raise SourceProblem(f"Sana can't post in #{channel.name}. Give her View Channel, Send Messages and Embed Links there.") from None
        except discord.HTTPException as error:
            raise SourceProblem(f"Discord refused the message: {error.text or error.status}"[:300]) from None
        if old_message_id and old_channel_id and str(old_channel_id) != str(channel_id):
            old = guild.get_channel_or_thread(int(old_channel_id))
            if old is not None:
                try:
                    await old.get_partial_message(int(old_message_id)).delete()
                except discord.HTTPException:
                    pass
        return message.id

    async def publish_items(self, key, kind, build, mentions=None):
        """Post every item the website asked to publish. build(guild, item) makes the message."""
        for guild, item in self.working(key, kind):
            state = item["state"]
            if state.get("publish") != "waiting":
                continue
            try:
                message_id = await self.put_message(guild, item["d"]["channel"], state.get("channel_id"), state.get("message_id"), build(guild, item), mentions)
            except SourceProblem as error:
                await self.remember(item, publish="failed", problem=str(error))
            else:
                await self.remember(item, publish="posted", problem=None, message_id=str(message_id), channel_id=item["d"]["channel"])

    async def refuse(self, interaction, text):
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)

    # -- running -----------------------------------------------------------

    async def refresh(self):
        items = {}
        for item in await self.db(list_plugin_items):
            items.setdefault(item["guild_id"], []).append(item)
        self.items = items

    async def on_interaction(self, interaction):
        """Buttons and menus Sana posted, also ones from before a restart."""
        custom_id = str((interaction.data or {}).get("custom_id") or "")
        if interaction.type is not discord.InteractionType.component or not custom_id.startswith(ROUTE) or not interaction.guild:
            return
        route, *parts = custom_id[len(ROUTE):].split(":")
        key, handler = self.handlers.get(route, ("", None))
        if handler is None:
            return
        if not self.on(interaction.guild_id, key):
            await self.refuse(interaction, f"**{PLUGINS[key].label}** is turned off on this server.")
            return
        try:
            await handler(interaction, *parts)
        except discord.NotFound:
            pass  # The message or the interaction is gone, so there is nobody to answer.
        except discord.HTTPException as error:
            self.problem(interaction.guild_id, interaction.channel_id, key, f"Discord refused something ({error.status}: {error.text})"[:300])
            await self.refuse(interaction, "That didn't work. Sana may be missing a permission here, so ask an admin to look at her Bot Access page.")

    async def run_jobs(self, jobs, report):
        for name, job in jobs:
            try:
                await job()
            except Exception as error:
                await report(name, error)

    async def run_quick(self, report):
        await self.run_jobs([("plugins", self.refresh), *(job for part in self.parts for job in part.quick_jobs())], report)

    async def run_slow(self, report):
        await self.run_jobs([job for part in self.parts for job in part.slow_jobs()], report)


# -- posting ---------------------------------------------------------------

class Poster(Part):
    """Embed Messages and Reminder."""

    def quick_jobs(self):
        return [("embed messages", self.embeds), ("reminders", self.reminders)]

    async def embeds(self):
        await self.hub.publish_items("embed_messages", "embed", lambda guild, item: written_message(item["d"], guild_names(guild)),
                                     discord.AllowedMentions(everyone=False, users=True, roles=True))

    async def reminders(self):
        for guild, item in list(self.hub.working("reminders", "reminder")):
            d, state = item["d"], item["state"]
            now = self.hub.now(guild.id)
            if not reminder_due(d, now, moment(state.get("last"))):
                continue
            channel = guild.get_channel(int(d["channel"] or 0))
            if channel is None:
                await self.hub.remember(item, last=now_iso(), problem="The channel no longer exists. Choose another one.")
                continue
            last_id = str(getattr(channel, "last_message_id", "") or "")
            if d["on"]["quiet"] and state.get("message_id") and last_id == state["message_id"]:
                await self.hub.remember(item, last=now_iso())
                continue
            parts = {name: value for name, value in written_message(d, guild_names(guild)).items() if value is not None}
            # Saved first: sending one twice is worse than missing one.
            await self.hub.remember(item, last=now_iso())
            try:
                message = await channel.send(**parts, allowed_mentions=discord.AllowedMentions(everyone=False, users=True, roles=True))
            except discord.HTTPException as error:
                await self.hub.remember(item, problem=f"Discord refused it ({error.status}). Check that Sana can post in the channel.")
                continue
            if d["on"]["replace"] and state.get("message_id"):
                try:
                    await channel.get_partial_message(int(state["message_id"])).delete()
                except discord.HTTPException:
                    pass
            await self.hub.remember(item, message_id=str(message.id), problem=None)


class Alerts(Part):
    """Every social alert, NFT sales, and the role for members who are live."""

    EVERY = {"twitch": 60, "kick": 90}
    MAX_AT_ONCE = 5

    def slow_jobs(self):
        return [("alerts", self.check), ("NFT sales", self.check_nfts)]

    async def check(self):
        waiting = [(source, guild, item) for key, source in ALERT_KEYS.items() for guild, item in self.hub.working(key, "alert")]
        gate = asyncio.Semaphore(5)

        async def one(source, guild, item):
            async with gate:
                try:
                    await self.check_one(source, guild, item)
                except discord.HTTPException as error:
                    await self.failed(guild, item, f"Discord refused the message ({error.status}). Check that Sana can post in the channel.")

        for result in await asyncio.gather(*(one(*row) for row in waiting), return_exceptions=True):
            if isinstance(result, Exception):
                raise result

    async def failed(self, guild, item, text):
        if item["state"].get("problem") != text:
            await self.hub.remember(item, problem=text)
        self.hub.problem(guild.id, item["d"].get("channel"), item["plugin"], f"{item['name']}: {text}")

    async def check_one(self, source, guild, item):
        d, state = item["d"], item["state"]
        checked = moment(state.get("checked"))
        now = datetime.now(timezone.utc)
        if checked and (now - checked).total_seconds() < self.EVERY.get(source, 300) - 5:
            return
        try:
            account = state.get("account")
            if not account or state.get("asked") != d["account"]:
                account = await asyncio.to_thread(find_account, source, d["account"])
                await self.hub.remember(item, account=account, asked=d["account"], seen=None)
            entries = await asyncio.to_thread(latest_entries, source, account)
        except SourceProblem as error:
            await self.hub.remember(item, checked=now.isoformat())
            await self.failed(guild, item, str(error))
            return
        if not d["on"].get("reposts", True):
            entries = [entry for entry in entries if not entry.get("repost")]
        seen = state.get("seen")
        fresh = [entry for entry in entries if entry["key"] not in (seen or [])]
        if seen is None:
            # The first look only learns what is already there.
            fresh = fresh[:1] if d["on"]["latest"] else []
        elif checked and now - checked > timedelta(days=1):
            fresh = []  # It was off for a while, so don't catch up on old news.
        channel = guild.get_channel_or_thread(int(d["channel"] or 0))
        if fresh and channel is None:
            await self.failed(guild, item, "The channel no longer exists. Choose another one.")
            return
        # Remember them before posting, so a restart can't post them twice.
        keys = [entry["key"] for entry in entries]
        await self.hub.remember(item, checked=now.isoformat(), seen=(keys + [key for key in seen or [] if key not in keys])[:80], problem=None)
        for entry in reversed(fresh[:self.MAX_AT_ONCE]):
            if entry.get("adult") and not getattr(channel, "is_nsfw", lambda: False)():
                continue
            await self.post(guild, channel, d, account["name"], entry)

    async def post(self, guild, channel, d, name, entry):
        text = fill_variables(d["text"], {"name": name, "title": entry["title"], "link": entry["link"], "server": guild.name})
        role = guild.get_role(int(d["ping_role"] or 0)) if d["on"]["ping"] else None
        embed = None
        if d["on"]["look"]:
            embed = discord.Embed(title=entry["title"][:256] or name[:256], url=entry["link"] or None, description=entry["text"][:1000] or None, color=PINK)
            embed.set_author(name=name[:256])
            if entry["image"]:
                (embed.set_image if d["wide"] else embed.set_thumbnail)(url=entry["image"])
        content = f"{role.mention} {text}" if role else text
        await channel.send(content=content[:2000] or None, embed=embed, allowed_mentions=ping(roles=[role] if role else []))

    async def check_nfts(self):
        for guild, item in list(self.hub.working("nft_sales", "collection")):
            d, state = item["d"], item["state"]
            now = int(time.time())
            if now - int(state.get("checked_at") or 0) < 120:
                continue
            after, seen = max(int(state.get("after") or now), now - 86400), state.get("seen") or []
            try:
                collection = await asyncio.to_thread(nft_collection, d["account"])
                rows = []
                for part, kind, word in (("sales", "sale", "sold for"), ("listings", "listing", "listed for")):
                    if d["on"][part]:
                        rows += [(row, word) for row in await asyncio.to_thread(nft_events, collection["slug"], kind, after)]
            except SourceProblem as error:
                await self.hub.remember(item, checked_at=now)
                await self.failed(guild, item, str(error))
                continue
            channel = guild.get_channel(int(d["channel"] or 0))
            if channel is None:
                await self.failed(guild, item, "The channel no longer exists. Choose another one.")
                continue
            rows = sorted((row for row in rows if row[0]["key"] not in seen), key=lambda row: row[0]["at"])
            newest = max([after, *(row["at"] for row, _word in rows)])
            await self.hub.remember(item, checked_at=now, after=newest, seen=([row["key"] for row, _word in rows] + seen)[:100], problem=None)
            for row, word in rows[-10:]:
                embed = discord.Embed(title=f"{row['title']} {word} {row['price']}"[:256], url=row["link"], color=PINK)
                embed.set_author(name=collection["name"][:256])
                if row["image"]:
                    embed.set_image(url=row["image"])
                try:
                    await channel.send(embed=embed)
                except discord.HTTPException as error:
                    await self.failed(guild, item, f"Discord refused the message ({error.status}). Check that Sana can post in the channel.")
                    break

    async def on_presence_update(self, before, after):
        """The Twitch role while streaming. Discord only sends this with the Presence Intent."""
        if after.bot or not self.hub.on(after.guild.id, "alerts_twitch"):
            return
        live = lambda member: any(isinstance(activity, discord.Streaming) and "twitch" in str(activity.url).lower() for activity in member.activities)
        if live(before) == live(after):
            return
        settings = self.hub.settings(after.guild.id, "alerts_twitch")
        if not settings["on"]["live_role"]:
            return
        allowed = not settings["live_only"] or any(str(role.id) in settings["live_only"] for role in after.roles)
        if live(after) and not allowed:
            return
        for role_id in settings["live_roles"]:
            await self.hub.change_role(after, role_id, live(after), "alerts_twitch", "Streaming on Twitch")


class Counters(Part):
    """Statistics Channels: locked voice channels with a number as their name."""

    MINUTES = 20

    def slow_jobs(self):
        return [("statistics channels", self.update)]

    async def update(self):
        for guild in list(self.bot.guilds):
            items = self.hub.of(guild.id, "statistics_channels", "counter", enabled=None)
            if not items:
                continue
            running = self.hub.on(guild.id, "statistics_channels")
            paused = bool(self.hub.config(guild.id).get("emergency_paused"))
            online = None
            for item in items:
                if not (running and item["enabled"]):
                    # A number that no longer changes would be wrong, so its channel goes.
                    if item["state"].get("channel_id") and not paused:
                        await self.remove(guild, item)
                    continue
                checked = moment(item["state"].get("checked"))
                changed = item["state"].get("made_from") != item["d"]
                if checked and not changed and datetime.now(timezone.utc) - checked < timedelta(minutes=self.MINUTES):
                    continue
                if item["d"]["metric"] in ("online", "peak") and online is None:
                    online = (await self.bot.fetch_guild(guild.id, with_counts=True)).approximate_presence_count or 0
                await self.update_one(guild, item, online)

    async def number(self, guild, item, online):
        metric, d = item["d"]["metric"], item["d"]
        if COUNTERS[metric][1]:
            return await asyncio.to_thread(outside_count, metric, d["account"], d["currency"])
        if metric in ("humans", "bots"):
            bots = sum(member.bot for member in guild.members)
            return f"{(guild.member_count or 0) - bots if metric == 'humans' else bots:,}"
        if metric == "peak":
            peak = max(online, int(item["state"].get("peak") or 0))
            if peak != item["state"].get("peak"):
                await self.hub.remember(item, peak=peak)
            return f"{peak:,}"
        role = guild.get_role(int(d["count_role"] or 0))
        value = {
            "members": guild.member_count, "online": online, "text_channels": len(guild.text_channels), "voice_channels": len(guild.voice_channels),
            "channels": len(guild.channels), "roles": len(guild.roles) - 1, "boosts": guild.premium_subscription_count, "role": len(role.members) if role else 0,
        }[metric]
        return f"{value or 0:,}"

    async def update_one(self, guild, item, online):
        now = now_iso()
        try:
            name = item["d"]["template"].replace("{count}", await self.number(guild, item, online))[:100]
        except SourceProblem as error:
            await self.hub.remember(item, checked=now, made_from=item["d"], problem=str(error))
            return
        channel = guild.get_channel(int(item["state"].get("channel_id") or 0))
        try:
            if channel is None:
                settings = self.hub.settings(guild.id, "statistics_channels")
                category = guild.get_channel(int(settings["category"] or 0)) if settings["on"]["category"] else None
                channel = await guild.create_voice_channel(
                    name, category=category if isinstance(category, discord.CategoryChannel) else None, reason="Sana: Statistics Channels",
                    overwrites={guild.default_role: discord.PermissionOverwrite(connect=False),
                                guild.me: discord.PermissionOverwrite(connect=True, view_channel=True, manage_channels=True)})
            elif channel.name != name:
                # Discord makes a third name change in 10 minutes wait, so don't let it hold up the rest.
                await asyncio.wait_for(channel.edit(name=name, reason="Sana: Statistics Channels"), 15)
        except asyncio.TimeoutError:
            return
        except discord.HTTPException as error:
            await self.hub.remember(item, checked=now, made_from=item["d"],
                                    problem=f"Discord refused it ({error.status}). Sana needs Manage Channels and Connect.")
            return
        await self.hub.remember(item, checked=now, made_from=item["d"], channel_id=str(channel.id), problem=None)

    async def remove(self, guild, item):
        channel = guild.get_channel(int(item["state"]["channel_id"]))
        if channel is not None:
            try:
                await channel.delete(reason="Sana: this counter was turned off")
            except discord.HTTPException as error:
                self.hub.problem(guild.id, channel.id, "statistics_channels", f"Couldn't delete a counter's channel ({error.status}).")
        await self.hub.remember(item, channel_id=None, checked=None)


# -- looking things up -----------------------------------------------------

def found_embed(found):
    embed = discord.Embed(title=str(found["title"])[:256], url=found["url"], description=found["text"][:2000] or None, color=PINK)
    if found["image"]:
        embed.set_image(url=found["image"])
    for name, value in found["facts"]:
        if value:
            embed.add_field(name=name, value=str(value)[:1000], inline=len(str(value)) < 40)
    return embed


class Lookups(Part):
    """Search Anything, the crypto commands, /help and /dashboard."""

    def commands(self):
        return [self.search_group(), self.crypto_command(), self.nft_command(), self.gas_command(), self.help_command(), self.dashboard_command()]

    async def answer(self, interaction, work, private=False):
        """Think for a moment, then show what work() returns (an embed) or why it couldn't."""
        await interaction.response.defer(ephemeral=private)
        try:
            embed = await asyncio.to_thread(work)
        except SourceProblem as error:
            embed = discord.Embed(description=str(error), color=0x6B7280)
        await interaction.followup.send(embed=embed or discord.Embed(description="Nothing was found.", color=0x6B7280), ephemeral=private)

    def search_group(self):
        group = app_commands.Group(name="search", description="Look something up", guild_only=True)
        places = {"anime": "anime on Kitsu", "manga": "manga on Kitsu", "pokemon": "a Pokémon", "urban": "a word on Urban Dictionary",
                  "youtube": "videos on YouTube", "twitch": "a streamer on Twitch", "imgur": "pictures on Imgur"}

        def add(kind, about):
            async def run(interaction: discord.Interaction, search_for: app_commands.Range[str, 1, 100]):
                settings = self.hub.settings(interaction.guild_id, "search")
                if kind == "urban" and settings["on"]["adult_channels"] and not getattr(interaction.channel, "is_nsfw", lambda: False)():
                    await self.hub.refuse(interaction, "Urban Dictionary only works in age-restricted channels here.")
                    return

                def work():
                    found = search(kind, search_for)
                    return found_embed(found) if found else None
                await self.answer(interaction, work, settings["on"]["private"])
            command = app_commands.Command(name=kind, description=f"Search for {about}", callback=run)
            group.add_command(command)
        for kind, about in places.items():
            add(kind, about)
        return group

    def crypto_command(self):
        async def suggest(interaction, current):
            settings = self.hub.settings(interaction.guild_id, "crypto")
            names = [name.strip() for name in settings["coins"].split(",") if name.strip()] if settings["on"]["suggest"] else []
            if not names:
                try:
                    names = await asyncio.wait_for(asyncio.to_thread(top_coins), 2)
                except (SourceProblem, asyncio.TimeoutError):
                    names = ["Bitcoin", "Ethereum"]
            return [app_commands.Choice(name=name[:100], value=name[:100]) for name in names if current.casefold() in name.casefold()][:25]

        @app_commands.command(name="crypto", description="A cryptocurrency's price, rank and change")
        @app_commands.guild_only()
        @app_commands.describe(cryptocurrency="Its name or symbol")
        @app_commands.autocomplete(cryptocurrency=suggest)
        async def crypto(interaction: discord.Interaction, cryptocurrency: app_commands.Range[str, 1, 100]):
            settings = self.hub.settings(interaction.guild_id, "crypto")
            currency = settings["currency"] if settings["on"]["currency"] else "usd"

            def work():
                row = coin(cryptocurrency, currency)
                change = float(row.get("price_change_percentage_24h") or 0)
                embed = discord.Embed(title=f"{row['name']} ({row['symbol'].upper()})"[:256], url=f"https://www.coingecko.com/en/coins/{row['id']}",
                                      color=0x2E9E5B if change >= 0 else 0xC23B3B)
                embed.set_thumbnail(url=row["image"])
                for name, value in (("Price", f"{big(row['current_price'])} {CURRENCIES[currency]}"), ("Rank", f"#{row.get('market_cap_rank') or '?'}"),
                                    ("Change in 24 hours", f"{'🟢 ↗️' if change >= 0 else '🔴 ↘️'} {change:+.2f}%"),
                                    ("Market cap", big(row.get("market_cap"))), ("Volume in 24 hours", big(row.get("total_volume")))):
                    embed.add_field(name=name, value=value)
                embed.set_footer(text="From CoinGecko")
                return embed
            await self.answer(interaction, work)
        return crypto

    def nft_command(self):
        @app_commands.command(name="nft", description="An NFT collection's floor price, owners and sales")
        @app_commands.guild_only()
        @app_commands.describe(collection="Its name or link on OpenSea")
        async def nft(interaction: discord.Interaction, collection: app_commands.Range[str, 1, 200]):
            def work():
                found = nft_collection(collection)
                total = found.get("total") or {}
                periods = {row.get("interval"): row for row in found.get("intervals") or []}
                embed = discord.Embed(title=found["name"][:256], url=f"https://opensea.io/collection/{found['slug']}", color=PINK)
                if found["image"]:
                    embed.set_thumbnail(url=found["image"])
                unit = total.get("floor_price_symbol") or "ETH"
                floor = float(total.get("floor_price") or 0)
                change = lambda name: f"{float((periods.get(name) or {}).get('volume_change') or 0) * 100:+.1f}%"
                for name, value in (("Floor price", f"{big(floor)} {unit}"), ("Average price", f"{big(total.get('average_price'))} {unit}"),
                                    ("Volume", f"{big(total.get('volume'))} {total.get('volume_symbol') or 'ETH'}"), ("Sales", big(total.get("sales"))),
                                    ("Owners", big(total.get("num_owners"))), ("Minted", big(found["minted"])),
                                    ("Market cap", f"{big(floor * found['minted'])} {unit}"),
                                    ("Volume change, 24 hours", change("one_day")), ("Volume change, 7 days", change("seven_day"))):
                    embed.add_field(name=name, value=value)
                embed.set_footer(text="From OpenSea")
                return embed
            await self.answer(interaction, work)
        return nft

    def gas_command(self):
        @app_commands.command(name="gas", description="What an Ethereum transaction costs right now")
        @app_commands.guild_only()
        async def gas(interaction: discord.Interaction):
            dollars = self.hub.settings(interaction.guild_id, "gas")["on"]["estimates"]

            def work():
                prices, costs = gas_prices(dollars)
                embed = discord.Embed(title="Ethereum gas", color=PINK)
                for name, value in prices.items():
                    embed.add_field(name=name.title(), value=f"{value:,.3g} gwei")
                for name, values in costs:
                    embed.add_field(name=f"{name}, about", value=" / ".join(f"${value:,.2f}" if value >= 0.01 else "under $0.01" for value in values), inline=False)
                if costs:
                    embed.set_footer(text="Slow / average / fast")
                return embed
            await self.answer(interaction, work)
        return gas

    def help_command(self):
        @app_commands.command(name="help", description="The commands you can use in this server")
        @app_commands.guild_only()
        async def help_(interaction: discord.Interaction):
            guild_config = self.hub.config(interaction.guild_id)
            settings = self.hub.settings(interaction.guild_id, "help")
            embed = discord.Embed(title=f"Commands in {interaction.guild.name}"[:256], color=PINK,
                                  description=settings["note"][:500] or None if settings["on"]["custom_note"] else None)
            for label, lines in self.command_lines(guild_config, interaction.permissions):
                text = ""
                for line in lines:
                    if len(text) + len(line) > 1000:
                        break
                    text += line + "\n"
                if len(embed) + len(label) + len(text) < 5800 and len(embed.fields) < 24:
                    embed.add_field(name=label, value=text, inline=False)
            if settings["on"]["custom_commands"] and self.deps_on(guild_config, "bot_maker"):
                rows = [row for row in await self.hub.db(list_items, interaction.guild_id) if row["enabled"] and row["trigger_type"] == "command"]
                text = "\n".join(f"`/{row['name']}` {row['definition'].get('description', '')}" for row in rows)[:1000]
                if text and len(embed) + len(text) < 5900:
                    embed.add_field(name="Made for this server", value=text, inline=False)
            await interaction.response.send_message(embed=embed, ephemeral=True)
        return help_

    def deps_on(self, guild_config, key):
        return self.hub.deps["feature_enabled"](guild_config, key)

    def command_lines(self, guild_config, permissions):
        """(service, lines) for the commands that are on and that this member may use."""
        from sana_services import SERVICE_LABELS, service_for_command
        groups = {}
        for command in sorted(self.bot.tree.get_commands(), key=lambda command: command.name):
            service = service_for_command(command.name)
            if service and not self.deps_on(guild_config, service):
                continue
            if command.default_permissions and not command.default_permissions <= permissions:
                continue
            children = command.commands if isinstance(command, app_commands.Group) else [command]
            for child in children:
                if not command_is_off(guild_config, child.qualified_name):
                    groups.setdefault(SERVICE_LABELS.get(service, "Sana"), []).append(f"`/{child.qualified_name}` {child.description}")
        return groups.items()

    def dashboard_command(self):
        @app_commands.command(name="dashboard", description="Get a link to Sana's website")
        @app_commands.guild_only()
        async def dashboard(interaction: discord.Interaction):
            address = self.hub.deps["dashboard_url"]
            view = link_view([{"url": f"{address}/admin/sana?guild_id={interaction.guild_id}", "label": "Open the dashboard", "emoji": ""}])
            await interaction.response.send_message("Change Sana's settings for this server on the website.", view=view, ephemeral=True)
        return dashboard


def register_plugins(bot, tree, deps):
    """Attach every plugin to the bot. They all do nothing until switched on."""
    from sana_community import Birthdays, Gating, Giveaways, Invites, Monetize, Polls, Tickets
    from sana_economy import Economy
    from sana_voice import TemporaryChannels

    hub = PluginHub(bot, deps)
    for kind in (Poster, Alerts, Counters, Lookups, Tickets, Polls, Giveaways, Birthdays, Invites, Monetize, Gating, Economy, TemporaryChannels):
        part = hub.add(kind(hub))
        for name in dir(part):
            if name.startswith("on_"):
                bot.add_listener(getattr(part, name), name)
        for command in part.commands():
            tree.add_command(command)
    bot.add_listener(hub.on_interaction, "on_interaction")
    bot.plugins = hub
    return hub
