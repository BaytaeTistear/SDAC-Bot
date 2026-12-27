"""Starboards: messages with enough reactions are shown again in a channel of
their own (the bot side; rules are in sana_essentials.py)."""

import asyncio
from datetime import datetime, timedelta, timezone

import discord

from sana_essentials import (
    delete_starboard_post,
    emoji_key,
    save_starboard_post,
    starboard_post,
    starboard_posts_for,
    starboards,
)

LISTENER_NAMES = (
    "on_raw_reaction_add", "on_raw_reaction_remove", "on_raw_reaction_clear", "on_raw_reaction_clear_emoji", "on_raw_message_delete",
)
# Reactions often come in bursts, so wait a moment and count once.
SETTLE_SECONDS = 2


class StarboardKeeper:
    def __init__(self, bot, deps):
        """deps: database, get_guild_config, feature_enabled, record_problem."""
        self.bot = bot
        self.deps = deps
        self.waiting = set()
        self.locks = {}

    def boards(self, guild_id):
        guild_config = self.deps["get_guild_config"](guild_id) if guild_id else {}
        if not guild_config.get("starboards") or guild_config.get("emergency_paused") or not self.deps["feature_enabled"](guild_config, "starboards"):
            return []
        return [board for board in starboards(guild_config) if board["enabled"]]

    async def run_db(self, function, *args):
        def run():
            with self.deps["database"]() as connection:
                return function(connection, *args)
        return await asyncio.to_thread(run)

    # -- events ------------------------------------------------------------

    async def on_raw_reaction_add(self, payload):
        await self.changed(payload, payload.emoji)

    async def on_raw_reaction_remove(self, payload):
        await self.changed(payload, payload.emoji)

    async def on_raw_reaction_clear(self, payload):
        await self.changed(payload, None)

    async def on_raw_reaction_clear_emoji(self, payload):
        await self.changed(payload, payload.emoji)

    async def on_raw_message_delete(self, payload):
        boards = {board["id"]: board for board in self.boards(payload.guild_id)}
        if not boards:
            return
        for post in await self.run_db(starboard_posts_for, payload.guild_id, payload.message_id):
            if boards.get(post["board_id"], {}).get("remove_deleted"):
                await self.take_down(payload.guild_id, post)

    async def changed(self, payload, emoji):
        """A reaction changed: count again shortly, once per message."""
        wanted = [board for board in self.boards(payload.guild_id) if self.watches(board, payload.channel_id, emoji)]
        if not wanted or payload.message_id in self.waiting:
            return
        self.waiting.add(payload.message_id)
        try:
            await asyncio.sleep(SETTLE_SECONDS)
        finally:
            self.waiting.discard(payload.message_id)
        # One at a time per server, so a message is never posted twice.
        async with self.locks.setdefault(payload.guild_id, asyncio.Lock()):
            await self.update(payload.guild_id, payload.channel_id, payload.message_id)

    @staticmethod
    def watches(board, channel_id, emoji):
        if str(channel_id) == board["channel"]:
            return False
        return emoji is None or not board["emojis"] or emoji_key(emoji) in {emoji_key(value) for value in board["emojis"]}

    # -- counting ----------------------------------------------------------

    async def update(self, guild_id, channel_id, message_id):
        guild = self.bot.get_guild(guild_id)
        channel = guild.get_channel_or_thread(channel_id) if guild else None
        if channel is None:
            return
        try:
            message = await channel.fetch_message(message_id)
        except discord.HTTPException:
            return
        for board in self.boards(guild_id):
            try:
                await self.update_board(guild, channel, message, board)
            except discord.Forbidden:
                self.deps["record_problem"](guild_id, board["channel"], f"Starboard: {board['name']}",
                                            "Sana can't post there. She needs Send Messages, Embed Links and Read Message History.")
            except discord.HTTPException as error:
                self.deps["record_problem"](guild_id, board["channel"], f"Starboard: {board['name']}", f"Discord refused it ({error.status}).")

    def allowed(self, guild, channel, message, board, target):
        """May this message be on this board?"""
        places = {str(channel.id), str(getattr(channel, "parent_id", None) or ""), str(getattr(channel, "category_id", None) or "")}
        if not self.watches(board, channel.id, None) or places & set(board["skip_channels"]):
            return False
        if board["only_channels"]:
            if not places & set(board["only_channels"]):
                return False
        elif not self.is_public(guild, channel) and self.is_public(guild, target):
            # Never show a private channel's messages to everyone by accident.
            return False
        if channel.is_nsfw() and not target.is_nsfw():
            return False
        if message.author.bot and not board["bot_messages"]:
            return False
        return not board["max_age_days"] or message.created_at > datetime.now(timezone.utc) - timedelta(days=board["max_age_days"])

    @staticmethod
    def is_public(guild, channel):
        if getattr(channel, "type", None) == discord.ChannelType.private_thread:
            return False
        return channel.permissions_for(guild.default_role).view_channel

    async def count(self, guild, message, board):
        """Different members who reacted with one of the board's emoji."""
        wanted = {emoji_key(value) for value in board["emojis"]}
        roles = set(board["role_ids"])
        members = set()
        for reaction in message.reactions:
            if wanted and emoji_key(reaction.emoji) not in wanted:
                continue
            async for user in reaction.users():
                if user.bot or (user.id == message.author.id and not board["self_star"]):
                    continue
                if roles:
                    member = guild.get_member(user.id)
                    if member is None or not roles & {str(role.id) for role in member.roles}:
                        continue
                members.add(user.id)
        return len(members)

    async def update_board(self, guild, channel, message, board):
        target = guild.get_channel(int(board["channel"]))
        if target is None or not self.allowed(guild, channel, message, board, target):
            return
        post = await self.run_db(starboard_post, board["id"], message.id)
        stars = await self.count(guild, message, board)
        if stars < board["threshold"]:
            if post and board["remove_below"]:
                await self.take_down(guild.id, post)
                return
            if not post:
                return
        if post and post["stars"] == stars:
            return
        content, embed, view = self.render(channel, message, board, stars)
        if post:
            holder = guild.get_channel(int(post["post_channel_id"]))
            try:
                if holder is None:
                    raise LookupError
                await holder.get_partial_message(int(post["post_id"])).edit(content=content, embed=embed, view=view)
                await self.save(guild, board, message, channel, post["post_id"], holder.id, stars)
                return
            except (discord.NotFound, LookupError):
                pass  # The post was deleted, so make a new one.
        sent = await target.send(content=content, embed=embed, view=view, allowed_mentions=discord.AllowedMentions.none())
        await self.save(guild, board, message, channel, sent.id, target.id, stars)

    async def save(self, guild, board, message, channel, post_id, post_channel_id, stars):
        await self.run_db(save_starboard_post, guild.id, board["id"], message.id, channel.id, post_id, post_channel_id, stars)

    async def take_down(self, guild_id, post):
        guild = self.bot.get_guild(int(guild_id))
        holder = guild.get_channel(int(post["post_channel_id"])) if guild else None
        if holder is not None:
            try:
                await holder.get_partial_message(int(post["post_id"])).delete()
            except discord.HTTPException:
                pass  # Already gone.
        await self.run_db(delete_starboard_post, post["board_id"], post["message_id"])

    @staticmethod
    def render(channel, message, board, stars):
        text = message.content
        picture = next((file.url for file in message.attachments
                        if (file.content_type or "").startswith("image/") and not file.is_spoiler()), None)
        for embed in message.embeds:
            text = text or embed.description or embed.title or ""
            picture = picture or (embed.image.url if embed.image else None) or (embed.thumbnail.url if embed.thumbnail else None)
        shown = discord.Embed(description=text[:4000] or None, color=int(board["color"][1:], 16), timestamp=message.created_at)
        shown.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
        if picture:
            shown.set_image(url=picture)
        others = [file.filename for file in message.attachments if file.url != picture]
        if others:
            shown.add_field(name="Attached", value=", ".join(others)[:1000], inline=False)
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Jump to message", url=message.jump_url))
        view.stop()
        return f"{(board['emojis'] or ['⭐'])[0]} **{stars}** {channel.mention}", shown, view
