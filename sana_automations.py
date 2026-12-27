"""Runs Bot Maker commands and automations, and Sana's status, in the bot.

The website saves them (see sana_hub.py). The bot re-reads them every 15
seconds with refresh(), so nothing is looked up in the database for each chat
message, and slash commands are sent to Discord again only when they changed.
"""

import asyncio
import time

import discord
from discord import app_commands

from sana_essentials import now_iso
from sana_hub import (
    DANGEROUS_ROLE_BITS,
    attachment_kind,
    count_use,
    fill_variables,
    list_items,
    mark_running,
    message_allowed,
    phrase_matches,
    pick_text,
)

SYNC_RETRY_SECONDS = 300
LISTENER_NAMES = ("on_message", "on_message_edit", "on_message_delete", "on_raw_reaction_add", "on_interaction", "on_member_update",
                  "on_voice_state_update", "on_thread_create", "on_member_join", "on_member_remove")
BUTTON = "sanam:"
# One automation can set off another by giving or taking a role. This stops two
# of them from going round and round on the same member.
ROLE_RUNS, ROLE_WINDOW = 5, 60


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
        self.role_runs = {}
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
        if not self._right_place(interaction.channel, definition):
            await interaction.response.send_message(
                "Use this command in " + ", ".join(f"<#{channel_id}>" for channel_id in channel_ids[:5]) + "." if channel_ids
                else "This command can't be used in this channel.", ephemeral=True,
            )
            return
        if not self._right_member(interaction.user, definition):
            await interaction.response.send_message("Your roles can't use this command.", ephemeral=True)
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
        await self.message_happened("keyword", message, message.author)
        await self.message_happened("message", message, message.author)

    async def on_message_edit(self, before, after):
        if after.guild and not after.author.bot and before.content != after.content:
            await self.message_happened("edit", after, after.author)

    async def on_message_delete(self, message):
        if message.guild and not message.author.bot:
            await self.message_happened("delete", message, message.author)

    async def message_happened(self, trigger, message, member, extra=None, allowed=None):
        """Run every automation for something that happened to a message.
        allowed(definition) is one more check that a trigger can add."""
        items = self.running(message.guild.id, trigger)
        if not items or (trigger != "button" and self.deps["is_submission_message"](message)):
            return
        kinds = [attachment_kind(file.content_type, file.filename) for file in message.attachments]
        for item in items:
            definition = item["definition"]
            if trigger == "keyword" and not phrase_matches(definition, message.content):
                continue
            if allowed and not allowed(definition):
                continue
            if not message_allowed(definition, message.content, kinds, message.reference is not None):
                continue
            if self.fits(item, message.channel, member):
                await self.run(item, message.guild, member, channel=message.channel, message=message, send=message.channel.send, extra=extra)

    async def on_raw_reaction_add(self, payload):
        if not payload.guild_id or not payload.member or payload.member.bot:
            return
        code = str(payload.emoji)
        wanted = lambda definition: not definition.get("emojis") or code in definition["emojis"]
        items = [item for item in self.running(payload.guild_id, "reaction") if wanted(item["definition"])]
        channel = payload.member.guild.get_channel_or_thread(payload.channel_id) if items else None
        if channel is None:
            return
        try:
            message = await channel.fetch_message(payload.message_id)
        except discord.HTTPException:
            return
        count = next((reaction.count for reaction in message.reactions if str(reaction.emoji) == code), 1)
        await self.message_happened(
            "reaction", message, payload.member, extra=(payload.emoji, payload.member),
            allowed=lambda definition: wanted(definition) and definition.get("reactions", 0) in (0, count))

    async def on_interaction(self, interaction):
        """A button Sana posted for the "presses a button" trigger."""
        custom_id = str((interaction.data or {}).get("custom_id") or "")
        if interaction.type is not discord.InteractionType.component or not custom_id.startswith(BUTTON) or interaction.guild is None:
            return
        await interaction.response.defer()
        name = custom_id[len(BUTTON):]
        await self.message_happened("button", interaction.message, interaction.user, allowed=lambda definition: definition.get("button") == name)

    async def on_member_update(self, before, after):
        if after.bot or before.roles == after.roles:
            return
        for trigger, roles in (("gain_role", set(after.roles) - set(before.roles)), ("lose_role", set(before.roles) - set(after.roles))):
            changed = {str(role.id) for role in roles}
            for item in self.running(after.guild.id, trigger) if changed else []:
                wanted = set(item["definition"].get("trigger_role_ids") or [])
                if (not wanted or wanted & changed) and self.fits(item, None, after) and not self._going_round(item, after):
                    await self.run(item, after.guild, after)

    def _going_round(self, item, member):
        now, key = time.monotonic(), (item["id"], member.id)
        if len(self.role_runs) > 5000:
            self.role_runs.clear()
        runs = [when for when in self.role_runs.get(key, []) if now - when < ROLE_WINDOW]
        self.role_runs[key] = runs + [now]
        if len(runs) == ROLE_RUNS:
            self.deps["record_problem"](member.guild.id, "", f"Bot Maker: {item['name']}", "Stopped, because two automations keep changing the same member's roles.")
        return len(runs) >= ROLE_RUNS

    async def on_voice_state_update(self, member, before, after):
        if member.bot or before.channel == after.channel:
            return
        for trigger, channel in (("voice_leave", before.channel), ("voice_join", after.channel)):
            for item in self.running(member.guild.id, trigger) if channel else []:
                if self.fits(item, channel, member):
                    await self.run(item, member.guild, member, channel=channel)

    async def on_thread_create(self, thread):
        items = self.running(thread.guild.id, "thread")
        member = thread.guild.get_member(thread.owner_id or 0) if items else None
        if member is None or member.bot:
            return
        for item in items:
            if self.fits(item, thread, member):
                await self.run(item, thread.guild, member, channel=thread, send=thread.send, extra=thread)

    async def on_member_join(self, member):
        if not member.bot:
            for item in self.running(member.guild.id, "join"):
                if self.fits(item, None, member):
                    await self.run(item, member.guild, member)

    async def on_member_remove(self, member):
        if not member.bot:
            for item in self.running(member.guild.id, "leave"):
                if self.fits(item, None, member):
                    await self.run(item, member.guild, member)

    @staticmethod
    def _in_channels(channel, channel_ids):
        """In one of the channels, or in a thread of one."""
        return str(getattr(channel, "id", "")) in channel_ids or str(getattr(channel, "parent_id", None) or "") in channel_ids

    @classmethod
    def _right_place(cls, channel, definition):
        wanted, skipped = definition.get("channel_ids") or [], definition.get("skip_channel_ids") or []
        return (not wanted or cls._in_channels(channel, wanted)) and not cls._in_channels(channel, skipped)

    @staticmethod
    def _right_member(member, definition):
        mine = {str(role.id) for role in getattr(member, "roles", ())}
        some, every, none, users = (set(definition.get(key) or []) for key in ("role_ids", "all_role_ids", "skip_role_ids", "user_ids"))
        return (not some or bool(some & mine)) and every <= mine and not none & mine and (not users or str(member.id) in users)

    def fits(self, item, channel, member):
        """The place, the member and the wait. This also starts the wait."""
        definition = item["definition"]
        return ((channel is None or self._right_place(channel, definition)) and self._right_member(member, definition)
                and not self._cooldown_left(item, member.id))

    def _cooldown_left(self, item, user_id):
        """Seconds left to wait, or 0 (which also starts the wait)."""
        seconds = int(item["definition"].get("cooldown") or 0)
        if not seconds:
            return 0
        if item["definition"].get("cooldown_for") == "server":
            user_id = 0
        now = time.monotonic()
        ready = self.last_used.get((item["id"], user_id), 0)
        if ready > now:
            return int(ready - now) + 1
        if len(self.last_used) > 5000:
            self.last_used = {key: value for key, value in self.last_used.items() if value > now}
        self.last_used[(item["id"], user_id)] = now + seconds
        return 0

    # -- actions -----------------------------------------------------------

    async def run(self, item, guild, member, channel=None, message=None, send=None, extra=None):
        """Do every action. Returns what went wrong, one text per action. extra is the
        thread for the thread trigger, or (emoji, member) for a reaction."""
        values = {
            "user": member.mention,
            "user_name": member.display_name,
            "server": guild.name,
            "user.mention": member.mention,
            "user.name": member.display_name,
            "user.id": member.id,
            "server.name": guild.name,
            "server.id": guild.id,
            "server.member_count": guild.member_count,
            "channel": getattr(channel, "mention", ""),
            "channel.name": getattr(channel, "name", ""),
            "channel.id": getattr(channel, "id", ""),
            "member_count": guild.member_count,
        }
        problems = []
        for index, action in enumerate(item["definition"].get("actions") or []):
            view = discord.utils.MISSING
            if action.get("button"):
                view = discord.ui.View(timeout=None)
                view.add_item(discord.ui.Button(label=action["button"], custom_id=f"{BUTTON}{item['id']}:{index}"))
            try:
                await self._act(action, guild, member, values, message, send, extra, view)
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

    async def _act(self, action, guild, member, values, message, send, extra, view):
        kind = action["type"]
        more = {} if view is discord.utils.MISSING else {"view": view}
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
                await send(content=fill_variables(pick_text(action["text"]), values)[:2000], allowed_mentions=mentions, **more)
                return
            embed = discord.Embed(
                title=fill_variables(action.get("title"), values)[:256] or None,
                description=fill_variables(pick_text(action.get("text")), values)[:4096] or None,
                color=int(action.get("color", "#c0265a")[1:], 16),
            )
            await send(embed=embed, allowed_mentions=mentions, **more)
        elif kind == "dm":
            try:
                await member.send(content=fill_variables(pick_text(action["text"]), values)[:2000], allowed_mentions=mentions)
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
                for emoji in action["emoji"].split()[:10]:
                    await message.add_reaction(emoji)
            except discord.HTTPException:
                raise StepProblem("the emoji can't be used here") from None
        elif kind == "reply" and message is not None:
            await message.reply(content=fill_variables(pick_text(action["text"]), values)[:2000], allowed_mentions=mentions, mention_author=False, **more)
        elif kind == "thread" and message is not None:
            thread = await message.create_thread(name=fill_variables(action["title"], values)[:100], reason="Sana Bot Maker")
            if action.get("text"):
                await thread.send(fill_variables(pick_text(action["text"]), values)[:2000], allowed_mentions=mentions)
        elif kind == "repost" and message is not None:
            target = guild.get_channel_or_thread(int(action["channel_id"]))
            if target is None:
                raise StepProblem("the channel no longer exists")
            await target.send(embed=repost_embed(message))
        elif kind == "pin" and message is not None:
            await message.pin(reason="Sana Bot Maker")
        elif kind == "delete" and message is not None:
            try:
                await message.delete()
            except discord.NotFound:
                pass
        elif kind == "unreact" and message is not None and extra:
            await message.remove_reaction(*extra)
        elif kind == "thread_message" and extra is not None:
            await extra.send(fill_variables(pick_text(action["text"]), values)[:2000], allowed_mentions=mentions, **more)
        elif kind == "thread_add" and extra is not None:
            for user_id in action["user_ids"]:
                await extra.add_user(discord.Object(int(user_id)))
        elif kind in ("coins_add", "coins_take", "xp_add", "xp_take"):
            await self._reward(action, guild, member)

    async def _reward(self, action, guild, member):
        """Give or take coins or XP."""
        from levels import change_member_xp, ensure_levels_schema
        from sana_economy import change_coins
        what, _, mode = action["type"].partition("_")
        if not self.deps["feature_enabled"](self.deps["get_guild_config"](guild.id), "economy" if what == "coins" else "levels"):
            raise StepProblem("Economy is off" if what == "coins" else "Levels is off")

        def change():
            with self.deps["database"]() as connection:
                if what == "coins":
                    change_coins(connection, guild.id, member.id, member.display_name, action["amount"] * (1 if mode == "add" else -1))
                else:
                    ensure_levels_schema(connection)
                    change_member_xp(connection, guild.id, member.id, member.display_name, "add" if mode == "add" else "remove", action["amount"], now_iso(),
                                     actor_name="Bot Maker", source="automation")
        if what == "coins":
            async with self.bot.plugins.lock("coins", guild.id):
                await asyncio.to_thread(change)
        else:
            await asyncio.to_thread(change)

    # -- status ------------------------------------------------------------

    async def apply_presence(self, wanted):
        """Show the status chosen on the website, if it isn't showing already."""
        if not isinstance(wanted, dict) or not wanted or wanted == self.presence:
            return
        await self.bot.change_presence(status=discord.Status(wanted.get("status", "online")), activity=build_activity(wanted))
        self.presence = dict(wanted)


def repost_embed(message):
    """A message as an embed, with its picture and a link to where it was."""
    text = message.content or ""
    files = list(message.attachments)
    picture = next((file for file in files if attachment_kind(file.content_type, file.filename) == "image"), None)
    others = "\n".join(f"[{file.filename}]({file.url})" for file in files if file is not picture)
    embed = discord.Embed(description=f"{text[:3500]}\n\n{others}".strip()[:4000] or None, color=0xC0265A, timestamp=message.created_at)
    embed.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
    embed.add_field(name="From", value=f"{message.channel.mention} ([open]({message.jump_url}))")
    if picture:
        embed.set_image(url=picture.url)
    return embed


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
