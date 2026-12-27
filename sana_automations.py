"""Runs Bot Maker commands and automations, and Sana's status, in the bot.

The website saves them (see sana_hub.py). The bot re-reads them every 15
seconds with refresh(), so nothing is looked up in the database for each chat
message, and slash commands are sent to Discord again only when they changed.
"""

import asyncio
import time

import discord
from discord import app_commands

from sana_hub import (
    DANGEROUS_ROLE_BITS,
    count_use,
    fill_variables,
    list_items,
    mark_running,
    phrase_matches,
)

SYNC_RETRY_SECONDS = 300
LISTENER_NAMES = ("on_message", "on_member_join", "on_member_remove")


class StepProblem(Exception):
    """An action that couldn't be done, with a reason a person can act on."""


def role_refusal(guild, role):
    """Why Sana won't hand out a role, or "". Checked each time, because the
    role may have changed since it was picked on the website."""
    if role.managed or role.is_default() or role.permissions.value & DANGEROUS_ROLE_BITS:
        return f"{role.name} has moderator powers or belongs to a bot, so Sana won't change it"
    if role >= guild.me.top_role:
        return f"{role.name} is above Sana's own role"
    return ""


class AutomationRunner:
    def __init__(self, bot, deps):
        """deps: database, get_guild_config, feature_enabled, service_off_message,
        is_submission_message(message), record_problem(guild_id, channel_id, action, details)."""
        self.bot = bot
        self.deps = deps
        self.items = {}
        self.synced = {}
        self.retry_at = {}
        self.last_used = {}
        self.presence = None

    # -- loading -----------------------------------------------------------

    def _load(self):
        with self.deps["database"]() as connection:
            return list_items(connection)

    async def refresh(self):
        items = {}
        for item in await asyncio.to_thread(self._load):
            items.setdefault(item["guild_id"], []).append(item)
        self.items = items

    def running(self, guild_id, trigger):
        items = self.items.get(str(guild_id))
        if not items:
            return []
        guild_config = self.deps["get_guild_config"](guild_id)
        if guild_config.get("emergency_paused") or not self.deps["feature_enabled"](guild_config, "bot_maker"):
            return []
        return [item for item in mark_running(items, guild_config) if item["running"] and item["trigger_type"] == trigger]

    # -- slash commands ----------------------------------------------------

    def slash_signature(self, guild_id):
        return tuple((item["name"], item["definition"].get("description", "")) for item in self.running(guild_id, "command"))

    def build_commands(self, guild_id):
        return [self._command(name, description) for name, description in self.slash_signature(guild_id)]

    def _command(self, name, description):
        async def callback(interaction: discord.Interaction):
            await self.run_command(interaction, name)

        return app_commands.Command(name=name, description=description or "Custom command", callback=callback)

    def mark_synced(self, guild_id, signature):
        self.synced[str(guild_id)] = signature
        self.retry_at.pop(str(guild_id), None)

    async def sync_changed(self, sync_guild):
        """Send a server's slash commands to Discord again if they changed."""
        for guild in list(self.bot.guilds):
            key = str(guild.id)
            if self.slash_signature(guild.id) == self.synced.get(key, ()) or time.monotonic() < self.retry_at.get(key, 0):
                continue
            try:
                await sync_guild(guild)
            except Exception as error:
                # Discord limits how often commands can be sent, so wait.
                self.retry_at[key] = time.monotonic() + SYNC_RETRY_SECONDS
                self.deps["record_problem"](guild.id, "", "Bot Maker commands", str(error)[:300])

    async def run_command(self, interaction, name):
        item = next((row for row in self.running(interaction.guild_id, "command") if row["name"] == name), None)
        if item is None:
            await interaction.response.send_message("This command isn't available any more.", ephemeral=True)
            return
        definition = item["definition"]
        channel_ids = definition.get("channel_ids") or []
        if channel_ids and not self._in_channels(interaction.channel, channel_ids):
            await interaction.response.send_message(
                "Use this command in " + ", ".join(f"<#{channel_id}>" for channel_id in channel_ids[:5]) + ".", ephemeral=True,
            )
            return
        if not self._has_role(interaction.user, definition):
            await interaction.response.send_message("You need a certain role to use this command.", ephemeral=True)
            return
        wait = self._cooldown_left(item, interaction.user.id)
        if wait:
            await interaction.response.send_message(f"Wait {wait} more second{'' if wait == 1 else 's'} to use this again.", ephemeral=True)
            return
        replies = any(action["type"] in ("message", "embed") and not action.get("channel_id") for action in definition["actions"])
        await interaction.response.defer(ephemeral=bool(definition.get("private")) or not replies)
        problems = await self.run(item, interaction.guild, interaction.user, channel=interaction.channel, send=interaction.followup.send)
        if problems:
            await interaction.followup.send("Some of it didn't work: " + "; ".join(problems)[:1500], ephemeral=True)
        elif not replies:
            await interaction.followup.send("Done.", ephemeral=True)

    # -- other triggers ----------------------------------------------------

    async def on_message(self, message):
        if message.guild is None or message.author.bot or str(message.guild.id) not in self.items:
            return
        items = self.running(message.guild.id, "keyword")
        if not items or self.deps["is_submission_message"](message):
            return
        for item in items:
            definition = item["definition"]
            channel_ids = definition.get("channel_ids") or []
            if not phrase_matches(definition, message.content):
                continue
            if channel_ids and not self._in_channels(message.channel, channel_ids):
                continue
            if not self._has_role(message.author, definition) or self._cooldown_left(item, message.author.id):
                continue
            await self.run(item, message.guild, message.author, channel=message.channel, message=message, send=message.channel.send)

    async def on_member_join(self, member):
        if not member.bot:
            for item in self.running(member.guild.id, "join"):
                await self.run(item, member.guild, member)

    async def on_member_remove(self, member):
        if not member.bot:
            for item in self.running(member.guild.id, "leave"):
                await self.run(item, member.guild, member)

    @staticmethod
    def _in_channels(channel, channel_ids):
        """In one of the channels, or in a thread of one."""
        return str(getattr(channel, "id", "")) in channel_ids or str(getattr(channel, "parent_id", None) or "") in channel_ids

    @staticmethod
    def _has_role(member, definition):
        wanted = set(definition.get("role_ids") or [])
        return not wanted or any(str(role.id) in wanted for role in getattr(member, "roles", ()))

    def _cooldown_left(self, item, user_id):
        """Seconds left to wait, or 0 (which also starts the wait)."""
        seconds = int(item["definition"].get("cooldown") or 0)
        if not seconds:
            return 0
        now = time.monotonic()
        ready = self.last_used.get((item["id"], user_id), 0)
        if ready > now:
            return int(ready - now) + 1
        if len(self.last_used) > 5000:
            self.last_used = {key: value for key, value in self.last_used.items() if value > now}
        self.last_used[(item["id"], user_id)] = now + seconds
        return 0

    # -- actions -----------------------------------------------------------

    async def run(self, item, guild, member, channel=None, message=None, send=None):
        """Do every action. Returns what went wrong, one text per action."""
        values = {
            "user": member.mention,
            "user_name": member.display_name,
            "server": guild.name,
            "channel": getattr(channel, "mention", ""),
            "member_count": guild.member_count,
        }
        problems = []
        for action in item["definition"].get("actions") or []:
            try:
                await self._act(action, guild, member, values, message, send)
            except StepProblem as error:
                problems.append(str(error))
            except discord.Forbidden:
                problems.append("Sana isn't allowed to do that (check her permissions)")
            except discord.HTTPException as error:
                problems.append(f"Discord refused it ({error.status})")
        for problem in problems:
            self.deps["record_problem"](guild.id, getattr(channel, "id", ""), f"Bot Maker: {item['name']}", problem)
        await asyncio.to_thread(self._count, item["id"])
        return problems

    def _count(self, item_id):
        with self.deps["database"]() as connection:
            count_use(connection, item_id)

    async def _act(self, action, guild, member, values, message, send):
        kind = action["type"]
        # Only the member who set it off can be pinged, never roles or everyone.
        mentions = discord.AllowedMentions(everyone=False, roles=False, users=[member], replied_user=False)
        if kind in ("message", "embed"):
            if action.get("channel_id"):
                target = guild.get_channel_or_thread(int(action["channel_id"]))
                if target is None:
                    raise StepProblem("the channel no longer exists")
                send = target.send
            if send is None:
                raise StepProblem("no channel is set")
            if kind == "message":
                await send(content=fill_variables(action["text"], values)[:2000], allowed_mentions=mentions)
                return
            embed = discord.Embed(
                title=fill_variables(action.get("title"), values)[:256] or None,
                description=fill_variables(action.get("text"), values)[:4096] or None,
                color=int(action.get("color", "#c0265a")[1:], 16),
            )
            await send(embed=embed, allowed_mentions=mentions)
        elif kind == "dm":
            try:
                await member.send(content=fill_variables(action["text"], values)[:2000], allowed_mentions=mentions)
            except discord.Forbidden:
                raise StepProblem("their DMs are closed") from None
        elif kind in ("add_role", "remove_role"):
            role = guild.get_role(int(action["role_id"]))
            if role is None:
                raise StepProblem("the role no longer exists")
            refusal = role_refusal(guild, role)
            if refusal:
                raise StepProblem(refusal)
            change = member.add_roles if kind == "add_role" else member.remove_roles
            await change(role, reason="Sana Bot Maker")
        elif kind == "react" and message is not None:
            try:
                await message.add_reaction(action["emoji"])
            except discord.HTTPException:
                raise StepProblem("the emoji can't be used here") from None

    # -- status ------------------------------------------------------------

    async def apply_presence(self, wanted):
        """Show the status chosen on the website, if it isn't showing already."""
        if not isinstance(wanted, dict) or not wanted or wanted == self.presence:
            return
        await self.bot.change_presence(status=discord.Status(wanted.get("status", "online")), activity=build_activity(wanted))
        self.presence = dict(wanted)


def build_activity(wanted):
    kind, text = wanted.get("activity"), wanted.get("text", "")
    if not kind:
        return None
    if kind == "custom":
        return discord.CustomActivity(name=text)
    if kind == "streaming":
        return discord.Streaming(name=text, url=wanted.get("url"))
    return discord.Activity(type=discord.ActivityType[kind], name=text)


def register_automation_listeners(bot, deps):
    """Attach the listeners with bot.add_listener (keeps existing @bot.event handlers)."""
    runner = AutomationRunner(bot, deps)
    for name in LISTENER_NAMES:
        bot.add_listener(getattr(runner, name), name)
    return runner
