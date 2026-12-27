"""Welcome and goodbye messages, roles for new members, and the welcome
channel's message (the bot side; rules are in sana_essentials.py)."""

import asyncio
import io

import discord

from sana_automations import role_refusal
from sana_essentials import (
    finish_welcome_post,
    load_image,
    render_banner,
    render_welcome_card,
    waiting_welcome_posts,
    welcome_page_settings,
    welcome_settings,
)
from sana_hub import fill_variables

LISTENER_NAMES = ("on_member_join", "on_member_update", "on_member_remove")


class Welcomer:
    def __init__(self, bot, deps):
        """deps: database, get_guild_config, feature_enabled, record_problem."""
        self.bot = bot
        self.deps = deps

    def settings(self, guild_id):
        """The server's settings, or None while the service is off."""
        guild_config = self.deps["get_guild_config"](guild_id)
        if guild_config.get("emergency_paused") or not self.deps["feature_enabled"](guild_config, "welcome"):
            return None
        return welcome_settings(guild_config)

    def problem(self, guild_id, channel_id, text):
        self.deps["record_problem"](guild_id, channel_id or "", "Welcome", text)

    def image(self, guild_id, kind):
        with self.deps["database"]() as connection:
            return load_image(connection, guild_id, kind)

    # -- members -----------------------------------------------------------

    async def on_member_join(self, member):
        # Where members have to accept the rules first, wait until they have.
        if not member.bot and not getattr(member, "pending", False):
            await self.welcome(member)

    async def on_member_update(self, before, after):
        if not after.bot and before.pending and not after.pending:
            await self.welcome(after)

    async def on_member_remove(self, member):
        settings = self.settings(member.guild.id)
        # Someone who left before accepting the rules was never welcomed.
        if member.bot or getattr(member, "pending", False) or not settings or not settings["leave_on"]:
            return
        await self.post(member, settings["leave_channel"], content=fill_variables(settings["leave_text"], self.values(member, mention=False)))

    @staticmethod
    def values(member, mention=True):
        return {
            "user": member.mention if mention else member.display_name, "user_name": member.display_name,
            "server": member.guild.name, "channel": "", "member_count": member.guild.member_count,
        }

    async def welcome(self, member):
        settings = self.settings(member.guild.id)
        if not settings:
            return
        await self.give_roles(member, settings["role_ids"])
        values = self.values(member)
        if settings["join_on"]:
            message = await self.build(member, settings, values)
            await self.post(member, settings["join_channel"], **message)
        if settings["dm_on"]:
            try:
                await member.send(fill_variables(settings["dm_text"], values)[:2000])
            except discord.HTTPException:
                pass  # Their DMs are closed, which is their choice.

    async def build(self, member, settings, values):
        text = fill_variables(settings["join_text"], values)
        message = {}
        if settings["card_on"]:
            try:
                avatar = await member.display_avatar.replace(size=256, format="png").read()
            except (discord.HTTPException, discord.DiscordException, ValueError):
                avatar = None
            plain = self.values(member, mention=False)
            background = await asyncio.to_thread(self.image, member.guild.id, "welcome_card")
            card = await asyncio.to_thread(
                render_welcome_card, fill_variables(settings["card_title"], plain),
                fill_variables(settings["card_subtitle"], plain), avatar, settings["card_theme"], background)
            message["file"] = discord.File(io.BytesIO(card), "welcome.png")
        if settings["join_style"] == "embed":
            embed = discord.Embed(
                title=fill_variables(settings["join_title"], values)[:256] or None, description=text[:4096] or None,
                color=int(settings["join_color"][1:], 16))
            if "file" in message:
                embed.set_image(url="attachment://welcome.png")
            message["embed"] = embed
        elif text:
            message["content"] = text[:2000]
        return message

    async def post(self, member, channel_id, **message):
        channel = member.guild.get_channel_or_thread(int(channel_id)) if channel_id else None
        if channel is None:
            self.problem(member.guild.id, channel_id, "The channel no longer exists. Choose another one on the Welcome page.")
            return
        # Only the member themself can be pinged, never roles or everyone.
        mentions = discord.AllowedMentions(everyone=False, roles=False, users=[member])
        try:
            await channel.send(allowed_mentions=mentions, **message)
        except discord.Forbidden:
            self.problem(member.guild.id, channel_id, "Sana can't post in that channel. She needs Send Messages, Embed Links and Attach Files.")
        except discord.HTTPException as error:
            self.problem(member.guild.id, channel_id, f"Discord refused the message ({error.status}).")

    async def give_roles(self, member, role_ids):
        roles = []
        for role_id in role_ids:
            role = member.guild.get_role(int(role_id))
            refusal = role_refusal(member.guild, role) if role else "A role for new members no longer exists"
            if refusal:
                self.problem(member.guild.id, "", refusal + ".")
            else:
                roles.append(role)
        if roles:
            try:
                await member.add_roles(*roles, reason="Sana: role for new members")
            except discord.HTTPException as error:
                self.problem(member.guild.id, "", f"Couldn't give the roles for new members ({error.status}).")

    # -- the welcome channel's message --------------------------------------

    async def publish_waiting(self):
        """Post the welcome channel messages asked for on the website."""
        def load():
            with self.deps["database"]() as connection:
                return waiting_welcome_posts(connection)

        for post in await asyncio.to_thread(load):
            guild = self.bot.get_guild(int(post["guild_id"]))
            if guild is None:
                continue
            channel_id = message_id = problem = ""
            try:
                channel_id, message_id = await self.publish(guild, post)
            except ValueError as error:
                problem = str(error)
            except discord.Forbidden:
                problem = "Sana can't post in that channel. She needs Send Messages, Embed Links and Attach Files."
            except discord.HTTPException as error:
                problem = f"Discord refused the message ({error.status})."

            def finish():
                with self.deps["database"]() as connection:
                    finish_welcome_post(connection, post, channel_id, message_id, problem)

            await asyncio.to_thread(finish)

    async def publish(self, guild, post):
        settings = welcome_page_settings(self.deps["get_guild_config"](guild.id))
        channel = guild.get_channel(int(settings["channel"] or 0))
        if channel is None:
            raise ValueError("The channel no longer exists. Choose another one.")
        color = 0xC0265A
        embeds, files = [], []
        if settings["banner_on"]:
            background = await asyncio.to_thread(self.image, guild.id, "welcome_banner")
            banner = await asyncio.to_thread(render_banner, settings["banner_text"], settings["theme"], background)
            files.append(discord.File(io.BytesIO(banner), "banner.png"))
            embeds.append(discord.Embed(color=color).set_image(url="attachment://banner.png"))
        values = {"server": guild.name, "member_count": guild.member_count, "user": "", "user_name": "", "channel": channel.mention}
        for part in settings["sections"]:
            embeds.append(discord.Embed(
                title=fill_variables(part["title"], values)[:256] or None,
                description=fill_variables(part["text"], values)[:4096] or None, color=color))
        view = None
        if settings["links"]:
            view = discord.ui.View()
            for link in settings["links"]:
                view.add_item(discord.ui.Button(label=link["label"], url=link["url"]))
        old_channel = guild.get_channel(int(post["channel_id"] or 0))
        old = old_channel.get_partial_message(int(post["message_id"])) if old_channel and post["message_id"] else None
        if old is not None and old_channel.id == channel.id:
            try:
                await old.edit(embeds=embeds, attachments=files, view=view)
                return str(channel.id), post["message_id"]
            except discord.NotFound:
                old = None
                for file in files:
                    file.reset()
        message = await channel.send(embeds=embeds, files=files, view=view, allowed_mentions=discord.AllowedMentions.none())
        if view is not None:
            view.stop()
        if old is not None:
            try:
                await old.delete()
            except discord.HTTPException:
                pass  # Already gone, or Sana can't see it any more.
        return str(channel.id), str(message.id)
