"""Achievements: counts what members do and announces what they unlock (the
bot side; rules are in sana_essentials.py). Counts are kept in memory and saved
together every 15 seconds, so a busy chat isn't a database write per message."""

import asyncio
import time

import discord
from discord import app_commands

from levels import change_member_xp, ensure_levels_schema, features_of, level_settings, voice_earners
from sana_automations import role_refusal
from sana_essentials import (
    METRICS,
    achievement_settings,
    list_achievements,
    member_achievements,
    metric_key,
    now_iso,
    record_activity,
    tier_title,
)
from sana_hub import fill_variables

LISTENER_NAMES = ("on_message", "on_raw_reaction_add", "on_thread_create", "on_thread_member_join", "on_member_update")


class AchievementTracker:
    def __init__(self, bot, deps):
        """deps: database, get_guild_config, feature_enabled, record_problem, level_tracker."""
        self.bot = bot
        self.deps = deps
        self.counts = {}
        self.places = {}
        self.voice_at = 0

    def active(self, guild_id):
        guild_config = self.deps["get_guild_config"](guild_id) if guild_id else {}
        return bool(guild_config) and not guild_config.get("emergency_paused") and self.deps["feature_enabled"](guild_config, "achievements")

    def add(self, member, metric, amount=1, channel=None):
        if member is None or member.bot or not self.active(member.guild.id):
            return
        counts = self.counts.setdefault(member.guild.id, {})
        key = (str(member.id), str(member.display_name), metric)
        counts[key] = counts.get(key, 0) + amount
        if channel is not None:
            self.places[(member.guild.id, str(member.id))] = channel

    # -- what counts -------------------------------------------------------

    async def on_message(self, message):
        if message.guild and not message.webhook_id and isinstance(message.author, discord.Member):
            self.add(message.author, "messages", channel=message.channel)

    async def on_raw_reaction_add(self, payload):
        if payload.guild_id and payload.member:
            guild = self.bot.get_guild(payload.guild_id)
            self.add(payload.member, "reactions", channel=guild.get_channel_or_thread(payload.channel_id) if guild else None)

    async def on_thread_create(self, thread):
        self.add(thread.guild.get_member(thread.owner_id or 0), "threads", channel=thread)

    async def on_thread_member_join(self, member):
        # Whoever starts a thread also joins it, which already counted.
        if member.id != member.thread.owner_id:
            self.add(member.thread.guild.get_member(member.id), "threads", channel=member.thread)

    async def on_member_update(self, before, after):
        if after.premium_since and not before.premium_since:
            self.add(after, "boost")
        for role in set(after.roles) - set(before.roles):
            self.add(after, f"role:{role.id}")

    def count_voice(self):
        """One minute for everyone who is in voice with someone else."""
        now = time.monotonic()
        if now - self.voice_at < 58:
            return
        self.voice_at = now
        for guild in list(self.bot.guilds):
            if not self.active(guild.id):
                continue
            for channel in [*guild.voice_channels, *guild.stage_channels]:
                if guild.afk_channel and channel.id == guild.afk_channel.id:
                    continue
                earning = set(voice_earners([
                    {"id": member.id, "bot": member.bot, "deaf": bool(member.voice and (member.voice.self_deaf or member.voice.deaf))}
                    for member in channel.members]))
                for member in channel.members:
                    if str(member.id) in earning:
                        self.add(member, "voice", channel=channel)

    # -- saving and announcing ---------------------------------------------

    async def flush(self):
        self.count_voice()
        counts, self.counts = self.counts, {}
        places, self.places = self.places, {}
        for guild_id, changes in counts.items():
            settings = achievement_settings(self.deps["get_guild_config"](guild_id))

            def save(guild_id=guild_id, changes=changes, settings=settings):
                with self.deps["database"]() as connection:
                    return record_activity(connection, guild_id, changes, settings["count_earlier"])

            try:
                events = await asyncio.to_thread(save)
            except Exception:
                # Keep the counts, so the next round saves them.
                kept = self.counts.setdefault(guild_id, {})
                for key, amount in changes.items():
                    kept[key] = kept.get(key, 0) + amount
                raise
            guild = self.bot.get_guild(guild_id)
            for event in events if guild else []:
                member = guild.get_member(int(event["user_id"]))
                if member is None:
                    continue
                if event["kind"] == "unlock":
                    await self.reward(guild, member, event)
                    await self.announce(guild, member, event, settings, places.get((guild_id, event["user_id"])))
                elif settings["nearly"]:
                    await self.announce(guild, member, event, settings, places.get((guild_id, event["user_id"])))

    async def reward(self, guild, member, event):
        tier = event["tier"]
        for key, change in (("add_role", member.add_roles), ("remove_role", member.remove_roles)):
            role = guild.get_role(int(tier.get(key) or 0))
            if role is None:
                continue
            refusal = role_refusal(guild, role)
            if not refusal:
                try:
                    await change(role, reason=f"Sana achievement: {event['item']['name']}"[:400])
                    continue
                except discord.HTTPException as error:
                    refusal = f"Discord refused the role change ({error.status})"
            self.deps["record_problem"](guild.id, "", "Achievements", refusal)
        guild_config = self.deps["get_guild_config"](guild.id)
        if tier.get("xp") and features_of(guild_config).get("levels"):
            def give():
                with self.deps["database"]() as connection:
                    ensure_levels_schema(connection)
                    return change_member_xp(connection, guild.id, member.id, member.display_name, "add", tier["xp"], now_iso(),
                                            actor_name="Achievement", source="achievement")
            result = await asyncio.to_thread(give)
            if result["level"] > result["old_level"]:
                await self.deps["level_tracker"]().apply_role_rewards(member, result["level"], level_settings(guild_config))

    async def announce(self, guild, member, event, settings, place):
        item, tier = event["item"], event["tier"]
        title = tier_title(item, tier)
        if settings["announce"] == "off":
            return
        if event["kind"] == "nearly":
            unit = METRICS[item["definition"]["metric"]][1]
            text = f"{member.mention}, you're almost there: {event['amount']:,} of {tier['goal']:,} {unit} for **{title}**."
        else:
            text = fill_variables(settings["message"], {
                "user": member.mention, "user_name": member.display_name, "server": guild.name, "achievement": title,
                "member_count": guild.member_count})
            text = f"{item['definition'].get('emoji') or '🏆'} {text}"
        target = member if settings["announce"] == "dm" else place
        if settings["announce"] == "channel":
            target = guild.get_channel(int(settings["channel"] or 0))
        if target is None:
            return
        try:
            await target.send(text[:2000], allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=[member]))
        except discord.HTTPException as error:
            if settings["announce"] == "channel":
                self.deps["record_problem"](guild.id, settings["channel"], "Achievements", f"Couldn't announce an unlock ({error.status}).")

    # -- /achievements -----------------------------------------------------

    def embed_for(self, guild, member):
        with self.deps["database"]() as connection:
            items = [item for item in list_achievements(connection, guild.id) if item["enabled"]]
            amounts, unlocked = member_achievements(connection, guild.id, member.id)
        lines, done = [], 0
        for item in items:
            definition = item["definition"]
            tiers = definition["tiers"]
            have = [index for index in range(len(tiers)) if (item["id"], index) in unlocked]
            done += bool(have)
            left = next((tier for index, tier in enumerate(tiers) if index not in have), None)
            line = f"{definition.get('emoji') or '🏆'} **{tier_title(item, tiers[have[-1]]) if have else item['name']}**"
            if have:
                line += " ✅"
            if left and definition["metric"] not in ("boost", "role"):
                line += f"\n{min(amounts.get(metric_key(definition), 0), left['goal']):,} of {left['goal']:,} {METRICS[definition['metric']][1]}"
                line += f" for {left['name']}" if left.get("name") else ""
            elif definition.get("description"):
                line += f"\n{definition['description']}"
            lines.append((not have, line))
        lines.sort(key=lambda row: row[0])
        text, shown = "", 0
        for _missing, line in lines:
            if len(text) + len(line) > 3800:
                break
            text, shown = text + line + "\n\n", shown + 1
        if shown < len(lines):
            text += f"…and {len(lines) - shown} more."
        embed = discord.Embed(title=f"{member.display_name}'s achievements"[:256], color=0xC0265A,
                              description=text or "This server hasn't made any achievements yet.")
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"{done} of {len(items)} unlocked")
        return embed


def build_achievements_command(tracker):
    @app_commands.command(name="achievements", description="See your achievements, or another member's")
    @app_commands.guild_only()
    @app_commands.describe(member="Whose achievements to show (yours if empty)")
    async def achievements(interaction: discord.Interaction, member: discord.Member = None):
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(embed=await asyncio.to_thread(tracker.embed_for, interaction.guild, member or interaction.user), ephemeral=True)

    return achievements
