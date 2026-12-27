"""Moderation: automatic rules for messages, the /mod commands, temporary bans
and the honeypot channel (the bot side; rules are in sana_essentials.py).

Sana never acts on the server's owner, on moderators, or on anyone whose
highest role isn't below her own. Every punishment is written to the Mod
Actions log, and the /mod commands show earlier ones of the same kind first.
"""

import asyncio
import time
from collections import deque
from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands

from mod_actions import earlier_actions, record_action, repeat_warning
from mod_alerts import has_moderator_permission
from sana_essentials import (
    MAX_TIMEOUT_MINUTES,
    RULES,
    add_infraction,
    add_tempban,
    broken_rules,
    clear_infractions,
    due_tempbans,
    honeypot_settings,
    list_infractions,
    moderator_settings,
    parse_length,
    punishment_due,
    remove_tempban,
)

LISTENER_NAMES = ("on_message", "on_message_edit")
SPAM_SECONDS = 5
REPEAT_SECONDS = 60


def length_label(minutes):
    for size, name in ((1440, "day"), (60, "hour"), (1, "minute")):
        if minutes % size == 0:
            count = minutes // size
            return f"{count} {name}{'' if count == 1 else 's'}"


class ModeratorGuard:
    def __init__(self, bot, deps):
        """deps: database, get_guild_config, feature_enabled, record_problem, is_submission_message."""
        self.bot = bot
        self.deps = deps
        self.recent = {}
        self.trapped = {}

    def on(self, guild_config, feature):
        return bool(guild_config) and not guild_config.get("emergency_paused") and self.deps["feature_enabled"](guild_config, feature)

    async def run_db(self, function, *args, **kwargs):
        def run():
            with self.deps["database"]() as connection:
                return function(connection, *args, **kwargs)
        return await asyncio.to_thread(run)

    def problem(self, guild, channel, action, text):
        self.deps["record_problem"](guild.id, getattr(channel, "id", ""), action, text)

    @staticmethod
    def is_protected(member, exempt_roles=()):
        return (
            member.bot or member.id == member.guild.owner_id or has_moderator_permission(member)
            or any(str(role.id) in exempt_roles for role in member.roles)
        )

    # -- messages ----------------------------------------------------------

    async def on_message(self, message):
        if message.guild is None or message.webhook_id or not isinstance(message.author, discord.Member):
            return
        guild_config = self.deps["get_guild_config"](message.guild.id)
        if await self.check_honeypot(message, guild_config):
            return
        await self.check_rules(message, guild_config, new=True)

    async def on_message_edit(self, before, after):
        if after.guild and before.content != after.content and isinstance(after.author, discord.Member):
            await self.check_rules(after, self.deps["get_guild_config"](after.guild.id), new=False)

    async def check_rules(self, message, guild_config, new):
        if not self.on(guild_config, "moderator"):
            return
        settings = moderator_settings(guild_config)
        places = {str(message.channel.id), str(getattr(message.channel, "parent_id", None) or ""), str(getattr(message.channel, "category_id", None) or "")}
        if places & set(settings["exempt_channels"]) or self.is_protected(message.author, settings["exempt_roles"]):
            return
        if self.deps["is_submission_message"](message):
            return
        mentions = len({user.id for user in message.mentions if user.id != message.author.id}) + len(message.role_mentions)
        broken = broken_rules(settings, message.content or "", mentions)
        if new:
            broken += self.repeats(message, settings)
        if not broken:
            return
        chosen = {settings["rules"][rule] for rule in broken}
        if chosen & {"delete", "both"}:
            await self.delete(message)
        warned = next((rule for rule in broken if settings["rules"][rule] in ("warn", "both")), None)
        reason = RULES[warned or broken[0]][0]
        if settings["tell_member"]:
            await self.tell(message, f"{message.author.mention}, that message broke a rule here: **{reason.lower()}**." + (" This counts as a warning." if warned else ""))
        if warned:
            await self.warn(message.author, warned, reason, "Sana", settings)

    def repeats(self, message, settings):
        """Spam and repeated text, from this member's last messages."""
        rules, limits = settings["rules"], settings["limits"]
        if rules["spam"] == "off" and rules["repeated"] == "off":
            return []
        now = time.monotonic()
        if len(self.recent) > 5000:
            self.recent = {key: rows for key, rows in self.recent.items() if rows and now - rows[-1][0] < REPEAT_SECONDS}
        rows = self.recent.setdefault((message.guild.id, message.author.id), deque(maxlen=40))
        text = " ".join((message.content or "").casefold().split())
        rows.append((now, text))
        broken = []
        if rules["spam"] != "off" and sum(now - when < SPAM_SECONDS for when, _text in rows) >= limits["spam"]:
            broken.append("spam")
        if rules["repeated"] != "off" and text and sum(now - when < REPEAT_SECONDS and old == text for when, old in rows) >= limits["repeated"]:
            broken.append("repeated")
        if broken:
            rows.clear()  # Start counting again, so one burst is one warning.
        return broken

    async def delete(self, message):
        try:
            await message.delete()
        except discord.NotFound:
            pass
        except discord.HTTPException:
            self.problem(message.guild, message.channel, "Moderator", "Sana couldn't delete a message. She needs Manage Messages there.")

    async def tell(self, message, text):
        try:
            await message.channel.send(text, delete_after=12, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=[message.author]))
        except discord.HTTPException:
            pass  # The rule was still applied; only the note is missing.

    async def warn(self, member, rule, reason, moderator_name, settings):
        """Add a warning, then any automatic punishment it leads to. Returns
        what happened, or ""."""
        def save(connection):
            add_infraction(connection, member.guild.id, member.id, member.display_name, rule, reason, moderator_name)
            return punishment_due(connection, member.guild.id, member.id, settings["punishments"])

        step = await self.run_db(save)
        if step is None:
            return ""
        why = f"{step['count']} warnings in {length_label(step['hours'] * 60)} (latest: {reason})"
        try:
            await self.punish(member, step["action"], why, step["minutes"], self.bot.user)
        except ValueError as error:
            self.problem(member.guild, None, "Moderator", f"Couldn't punish {member.display_name}: {error}")
            return ""
        return {"timeout": "timed out", "kick": "kicked", "ban": "banned"}[step["action"]]

    # -- punishments -------------------------------------------------------

    async def punish(self, target, action, reason, minutes, moderator, *, guild=None, delete_seconds=0, repeat=False):
        """Do it in Discord, then log it. Raises ValueError with the reason if
        it can't be done. target is a member, or a user for bans."""
        guild = guild or target.guild
        note = f"{reason or 'No reason given'} (by {moderator.display_name})"[:500]
        needed = {"timeout": "Time Out Members", "timeout_removed": "Time Out Members", "kick": "Kick Members"}.get(action, "Ban Members")
        try:
            if action == "timeout":
                await target.timeout(timedelta(minutes=min(minutes or 60, MAX_TIMEOUT_MINUTES)), reason=note)
            elif action == "timeout_removed":
                await target.timeout(None, reason=note)
            elif action == "kick":
                await guild.kick(target, reason=note)
            elif action == "ban":
                await guild.ban(target, reason=note, delete_message_seconds=delete_seconds)
            elif action == "unban":
                await guild.unban(target, reason=note)
        except discord.Forbidden:
            raise ValueError(f"Sana isn't allowed to. She needs {needed}, and a role above theirs.") from None
        except discord.NotFound:
            raise ValueError("Discord couldn't find that ban." if action == "unban" else "Discord couldn't find them.") from None
        except discord.HTTPException as error:
            raise ValueError(f"Discord refused it ({error.status}).") from None

        def save(connection):
            if action == "ban" and minutes:
                add_tempban(connection, guild.id, target.id, target.display_name, minutes)
            elif action in ("ban", "unban"):
                remove_tempban(connection, guild.id, target.id)
            record_action(
                connection, guild.id, target.id, action, target_name=target.display_name, reason=reason or "",
                length_text=length_label(minutes) if minutes else "", moderator_id=moderator.id,
                moderator_name=moderator.display_name, confirmed_repeat=repeat)

        await self.run_db(save)

    async def end_tempbans(self):
        for row in await self.run_db(due_tempbans):
            guild = self.bot.get_guild(int(row["guild_id"]))
            if guild is None or guild.unavailable:
                continue
            try:
                await guild.unban(discord.Object(int(row["user_id"])), reason="Sana: temporary ban ended")
            except discord.NotFound:
                pass  # Someone already unbanned them.
            except discord.HTTPException as error:
                self.problem(guild, None, "Moderator", f"Couldn't end {row['username']}'s temporary ban ({error.status}). Trying again in a minute.")
                continue
            await self.run_db(remove_tempban, row["guild_id"], row["user_id"])

    # -- honeypot ----------------------------------------------------------

    async def check_honeypot(self, message, guild_config):
        """True if the message was in the trap channel."""
        if not self.on(guild_config, "honeypot"):
            return False
        settings = honeypot_settings(guild_config)
        if not settings["channel"] or settings["channel"] not in (str(message.channel.id), str(getattr(message.channel, "parent_id", None) or "")):
            return False
        member = message.author
        if self.is_protected(member, settings["exempt_roles"]):
            return True
        await self.delete(message)
        now = time.monotonic()
        self.trapped = {key: when for key, when in self.trapped.items() if now - when < 60}
        key = (message.guild.id, member.id)
        if key in self.trapped:
            return True  # Several messages at once are one catch.
        self.trapped[key] = now
        reason = "Posted in the honeypot channel"
        seconds = int(settings["delete_hours"]) * 3600
        try:
            if settings["action"] == "softban":
                # A ban is the only way to delete someone's messages everywhere.
                await self.punish(member, "ban", reason, 0, self.bot.user, delete_seconds=seconds)
                await self.punish(member, "unban", "Honeypot: removed, but free to come back", 0, self.bot.user, guild=message.guild)
            else:
                await self.punish(member, settings["action"], reason, 1440 if settings["action"] == "timeout" else 0, self.bot.user,
                                  delete_seconds=seconds)
        except ValueError as error:
            self.trapped.pop(key, None)
            self.problem(message.guild, message.channel, "Honeypot", f"Couldn't act on {member.display_name}: {error}")
        return True


class ConfirmRepeat(discord.ui.View):
    """Asks before doing something that was already done to this member."""

    def __init__(self, moderator_id, run):
        super().__init__(timeout=300)
        self.moderator_id = moderator_id
        self.run = run

    async def interaction_check(self, interaction):
        return interaction.user.id == self.moderator_id

    @discord.ui.button(label="Yes, do it anyway", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, _button):
        self.stop()
        await interaction.response.edit_message(content="Working on it…", embed=None, view=None)
        await interaction.edit_original_response(content=await self.run(True))

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, _button):
        self.stop()
        await interaction.response.edit_message(content="Cancelled. Nothing was done.", embed=None, view=None)


def build_mod_group(guard):
    """The /mod commands. Each one also needs its own Discord permission."""
    group = app_commands.Group(
        name="mod", description="Moderation tools", guild_only=True, default_permissions=discord.Permissions(moderate_members=True))

    async def ready(interaction, permission):
        """Is the service on, and may this person (and Sana) do this?"""
        guild_config = guard.deps["get_guild_config"](interaction.guild_id)
        text = ""
        if not guard.on(guild_config, "moderator"):
            text = "**Moderator** is turned off on this server. An admin can turn it on from the Moderator page on the website."
        elif not getattr(interaction.permissions, permission):
            text = f"You need the **{permission.replace('_', ' ').title()}** permission for that."
        if text:
            await interaction.response.send_message(text, ephemeral=True)
        return not text

    def refusal(interaction, target):
        """Why this person can't act on the target, or ""."""
        guild, me = interaction.guild, interaction.guild.me
        if target.id in (interaction.user.id, me.id):
            return "Pick someone other than yourself or Sana."
        if not isinstance(target, discord.Member):
            return ""
        if target.id == guild.owner_id:
            return "Nobody can do that to the server's owner."
        if interaction.user.id != guild.owner_id and target.top_role >= interaction.user.top_role:
            return "Their highest role isn't below yours."
        if target.top_role >= me.top_role:
            return "Their highest role isn't below Sana's, so Discord won't let her."
        return ""

    async def act(interaction, target, action, reason, done, work):
        """Show earlier actions of this kind first, then do the work."""
        problem = refusal(interaction, target)
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)

        async def run(repeat):
            try:
                extra = await work(repeat)
            except ValueError as error:
                return f"Nothing was done. {error}"
            return f"{target.mention} was {done}." + (f" {extra}" if extra else "")

        earlier = await guard.run_db(earlier_actions, interaction.guild_id, target.id, action)
        if not earlier:
            await interaction.followup.send(await run(False), ephemeral=True)
            return
        heading, lines = repeat_warning(action, target.display_name, earlier)
        embed = discord.Embed(title=heading[:256], description="\n".join(lines)[:3500] + "\n\nAre you sure you want to do it again?", color=0xF5B301)
        await interaction.followup.send(embed=embed, view=ConfirmRepeat(interaction.user.id, run), ephemeral=True)

    def minutes_from(length):
        return parse_length(length) if length else 0

    @group.command(name="warn", description="Warn a member")
    @app_commands.describe(member="Who to warn", reason="What they did")
    async def warn(interaction: discord.Interaction, member: discord.Member, reason: app_commands.Range[str, 1, 500]):
        if not await ready(interaction, "moderate_members"):
            return

        async def work(repeat):
            settings = moderator_settings(guard.deps["get_guild_config"](interaction.guild_id))
            await guard.run_db(record_action, interaction.guild_id, member.id, "warning", target_name=member.display_name, reason=reason,
                               moderator_id=interaction.user.id, moderator_name=interaction.user.display_name, confirmed_repeat=repeat)
            punished = await guard.warn(member, "manual", reason, interaction.user.display_name, settings)
            extra = f"They were also {punished}, because of how many warnings they have." if punished else ""
            try:
                await member.send(f"You were warned in **{interaction.guild.name}**: {reason}")
            except discord.HTTPException:
                extra += " Their DMs are closed, so they weren't told."
            return extra.strip()

        await act(interaction, member, "warning", reason, "warned", work)

    @group.command(name="timeout", description="Stop a member from talking for a while")
    @app_commands.describe(member="Who to time out", length="Like 30m, 2h or 7d (up to 28d)", reason="What they did")
    async def timeout(interaction: discord.Interaction, member: discord.Member, length: str, reason: Optional[app_commands.Range[str, 1, 500]] = None):
        if not await ready(interaction, "moderate_members"):
            return
        try:
            minutes = minutes_from(length)
            if minutes > MAX_TIMEOUT_MINUTES:
                raise ValueError("Discord's longest time out is 28 days.")
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await act(interaction, member, "timeout", reason, f"timed out for {length_label(minutes)}",
                  lambda repeat: guard.punish(member, "timeout", reason, minutes, interaction.user, repeat=repeat))

    @group.command(name="untimeout", description="End a member's time out")
    async def untimeout(interaction: discord.Interaction, member: discord.Member, reason: Optional[app_commands.Range[str, 1, 500]] = None):
        if not await ready(interaction, "moderate_members"):
            return
        await act(interaction, member, "timeout_removed", reason, "freed from their time out",
                  lambda repeat: guard.punish(member, "timeout_removed", reason, 0, interaction.user, repeat=repeat))

    @group.command(name="kick", description="Remove a member; they can join again")
    async def kick(interaction: discord.Interaction, member: discord.Member, reason: Optional[app_commands.Range[str, 1, 500]] = None):
        if not await ready(interaction, "kick_members"):
            return
        await act(interaction, member, "kick", reason, "kicked",
                  lambda repeat: guard.punish(member, "kick", reason, 0, interaction.user, repeat=repeat))

    @group.command(name="ban", description="Ban someone, for good or for a while")
    @app_commands.describe(user="Who to ban", length="Like 7d; leave empty for good", reason="What they did",
                           delete_days="Also delete their messages from this many days")
    async def ban(interaction: discord.Interaction, user: discord.User, length: Optional[str] = None,
                  reason: Optional[app_commands.Range[str, 1, 500]] = None, delete_days: app_commands.Range[int, 0, 7] = 0):
        if not await ready(interaction, "ban_members"):
            return
        try:
            minutes = minutes_from(length)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await act(interaction, user, "ban", reason, f"banned for {length_label(minutes)}" if minutes else "banned",
                  lambda repeat: guard.punish(user, "ban", reason, minutes, interaction.user, guild=interaction.guild,
                                              delete_seconds=delete_days * 86400, repeat=repeat))

    @group.command(name="unban", description="Let someone back in")
    @app_commands.describe(user="Their Discord user ID")
    async def unban(interaction: discord.Interaction, user: discord.User, reason: Optional[app_commands.Range[str, 1, 500]] = None):
        if not await ready(interaction, "ban_members"):
            return
        await act(interaction, user, "unban", reason, "unbanned",
                  lambda repeat: guard.punish(user, "unban", reason, 0, interaction.user, guild=interaction.guild, repeat=repeat))

    @group.command(name="warnings", description="See a member's warnings")
    async def warnings(interaction: discord.Interaction, member: discord.User):
        if not await ready(interaction, "moderate_members"):
            return
        rows = await guard.run_db(list_infractions, interaction.guild_id, member.id, 100)
        lines = [f"<t:{int(discord.utils.parse_time(row['created_at']).timestamp())}:d> {row['reason']} (by {row['moderator_name']})" for row in rows[:15]]
        embed = discord.Embed(title=f"Warnings for {member.display_name}"[:256], description="\n".join(lines)[:4000] or "None.", color=0xC0265A)
        if len(rows) > 15:
            embed.set_footer(text=f"The newest 15 of {len(rows) if len(rows) < 100 else '100 or more'}")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @group.command(name="clearwarnings", description="Remove all of a member's warnings")
    async def clearwarnings(interaction: discord.Interaction, member: discord.User):
        if not await ready(interaction, "ban_members"):
            return
        count = await guard.run_db(clear_infractions, interaction.guild_id, member.id)
        await interaction.response.send_message(f"Removed {count} warning{'' if count == 1 else 's'} from {member.mention}.", ephemeral=True)

    @group.command(name="purge", description="Delete recent messages in this channel")
    @app_commands.describe(count="How many to delete", member="Only messages from this member")
    async def purge(interaction: discord.Interaction, count: app_commands.Range[int, 1, 100], member: Optional[discord.User] = None):
        if not await ready(interaction, "manage_messages"):
            return
        await interaction.response.defer(ephemeral=True)
        left = count

        def wanted(message):
            nonlocal left
            if left <= 0 or message.pinned or (member is not None and message.author.id != member.id):
                return False
            left -= 1
            return True

        try:
            deleted = await interaction.channel.purge(limit=1000 if member else count + 50, check=wanted, reason=f"/mod purge by {interaction.user}")
        except discord.HTTPException:
            await interaction.followup.send("Sana couldn't delete them. She needs Manage Messages and Read Message History here.", ephemeral=True)
            return
        await interaction.followup.send(f"Deleted {len(deleted)} message{'' if len(deleted) == 1 else 's'}. Pinned ones were kept.", ephemeral=True)

    @group.command(name="slowmode", description="Set how long members wait between messages here")
    @app_commands.describe(seconds="0 turns it off")
    async def slowmode(interaction: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]):
        if not await ready(interaction, "manage_channels"):
            return
        try:
            await interaction.channel.edit(slowmode_delay=seconds, reason=f"/mod slowmode by {interaction.user}")
        except discord.HTTPException:
            await interaction.response.send_message("Sana needs the Manage Channels permission for that.", ephemeral=True)
            return
        await interaction.response.send_message(f"Slow mode is now {seconds} seconds." if seconds else "Slow mode is off.", ephemeral=True)

    @group.command(name="user", description="Details about a member")
    async def user(interaction: discord.Interaction, member: discord.Member):
        if not await ready(interaction, "moderate_members"):
            return
        rows = await guard.run_db(list_infractions, interaction.guild_id, member.id, 100)
        embed = discord.Embed(title=str(member)[:256], color=0xC0265A)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="User ID", value=str(member.id))
        embed.add_field(name="Joined Discord", value=discord.utils.format_dt(member.created_at, "D"))
        embed.add_field(name="Joined here", value=discord.utils.format_dt(member.joined_at, "D") if member.joined_at else "Unknown")
        embed.add_field(name="Warnings", value=str(len(rows)))
        embed.add_field(name="Roles", value=" ".join(role.mention for role in reversed(member.roles[1:]))[:1000] or "None", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @group.command(name="role", description="Details about a role")
    async def role_info(interaction: discord.Interaction, role: discord.Role):
        if not await ready(interaction, "moderate_members"):
            return
        embed = discord.Embed(title=role.name[:256], color=role.color)
        for name, value in (("Role ID", role.id), ("Members", len(role.members)), ("Colour", role.color), ("Shown separately", "Yes" if role.hoist else "No"),
                            ("Made on", discord.utils.format_dt(role.created_at, "D"))):
            embed.add_field(name=name, value=str(value))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @group.command(name="server", description="Details about this server")
    async def server(interaction: discord.Interaction):
        if not await ready(interaction, "moderate_members"):
            return
        guild = interaction.guild
        embed = discord.Embed(title=guild.name[:256], color=0xC0265A)
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        for name, value in (("Members", guild.member_count), ("Owner", f"<@{guild.owner_id}>"), ("Channels", len(guild.channels)), ("Roles", len(guild.roles)),
                            ("Boosts", guild.premium_subscription_count), ("Made on", discord.utils.format_dt(guild.created_at, "D"))):
            embed.add_field(name=name, value=str(value))
        await interaction.response.send_message(embed=embed, ephemeral=True)

    return group


def register_essentials(bot, tree, deps):
    """Attach the Essentials features to the bot, and add /mod and /achievements."""
    from sana_achievements import LISTENER_NAMES as ACHIEVEMENT_EVENTS
    from sana_achievements import AchievementTracker, build_achievements_command
    from sana_starboard import LISTENER_NAMES as STARBOARD_EVENTS
    from sana_starboard import StarboardKeeper
    from sana_welcome import LISTENER_NAMES as WELCOME_EVENTS
    from sana_welcome import Welcomer

    bot.welcomer = Welcomer(bot, deps)
    bot.moderator = ModeratorGuard(bot, deps)
    bot.starboards = StarboardKeeper(bot, deps)
    bot.achievements = AchievementTracker(bot, deps)
    for part, names in ((bot.welcomer, WELCOME_EVENTS), (bot.moderator, LISTENER_NAMES),
                        (bot.starboards, STARBOARD_EVENTS), (bot.achievements, ACHIEVEMENT_EVENTS)):
        for name in names:
            bot.add_listener(getattr(part, name), name)
    tree.add_command(build_mod_group(bot.moderator))
    tree.add_command(build_achievements_command(bot.achievements))
