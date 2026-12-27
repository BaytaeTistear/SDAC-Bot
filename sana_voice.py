"""Temporary Channels: joining a hub gives a member a voice channel of their
own, which goes away again. Options are in sana_plugins.py."""

import asyncio
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands

from sana_essentials import now_iso
from sana_plugin_bot import PINK, Part
from sana_plugins import ensure_plugins_schema, moment

COMMANDS = {
    "lock": "Nobody new can join", "unlock": "Everyone can join again", "hide": "Nobody else can see the channel", "reveal": "Everyone can see it again",
    "claim": "Take over a channel whose owner left", "clean": "Delete every empty temporary channel (channel moderators)",
    "kick": "Disconnect a member", "ban": "Disconnect a member and keep them out", "unban": "Let a member in again",
    "transfer": "Make someone else the owner", "limit": "How many can join (0 is no limit)", "rename": "Give the channel another name",
}


class TemporaryChannels(Part):
    KEY = "temporary_channels"

    def __init__(self, hub):
        super().__init__(hub)
        self.made = {}
        self.loaded = False

    def quick_jobs(self):
        return [("temporary channels", self.tidy)]

    # -- storage (kept in memory too, as every voice change is checked) ----

    async def load(self):
        def read(connection):
            ensure_plugins_schema(connection)
            return [dict(row) for row in connection.execute("SELECT * FROM temporary_voice").fetchall()]
        self.made = {int(row["channel_id"]): row for row in await self.hub.db(read)}
        self.loaded = True

    async def change(self, channel_id, **values):
        row = self.made[channel_id]
        row.update({name: str(value) for name, value in values.items()})
        await self.hub.db(lambda connection: connection.execute(
            "UPDATE temporary_voice SET owner_id = ?, owner_left_at = ?, empty_since = ? WHERE channel_id = ?",
            (row["owner_id"], row["owner_left_at"], row["empty_since"], str(channel_id))))

    async def forget(self, channel_id):
        self.made.pop(channel_id, None)
        await self.hub.db(lambda connection: connection.execute("DELETE FROM temporary_voice WHERE channel_id = ?", (str(channel_id),)))

    def hub_of(self, row):
        return next((item for item in self.hub.of(row["guild_id"], self.KEY, "hub", enabled=None) if item["id"] == int(row["hub_id"])), None)

    @staticmethod
    def hub_channel(item):
        return int(item["d"]["hub"] or item["state"].get("hub_id") or 0)

    # -- making and deleting -----------------------------------------------

    async def on_voice_state_update(self, member, before, after):
        if before.channel == after.channel or not self.loaded:
            return
        if after.channel is not None and self.hub.on(member.guild.id, self.KEY):
            item = next((item for item in self.hub.of(member.guild.id, self.KEY, "hub") if self.hub_channel(item) == after.channel.id), None)
            if item and not member.bot:
                await self.make(member, after.channel, item)
        if after.channel is not None and after.channel.id in self.made:
            row = self.made[after.channel.id]
            if row["empty_since"] or (row["owner_left_at"] and row["owner_id"] == str(member.id)):
                await self.change(after.channel.id, empty_since="", owner_left_at="" if row["owner_id"] == str(member.id) else row["owner_left_at"])
        if before.channel is not None and before.channel.id in self.made:
            row, item = self.made[before.channel.id], self.hub_of(self.made[before.channel.id])
            if not before.channel.members:
                if item is None or not item["d"]["on"]["keep"]:
                    await self.delete(before.channel)
                    return
                await self.change(before.channel.id, empty_since=now_iso())
            if row["owner_id"] == str(member.id):
                await self.change(before.channel.id, owner_left_at=now_iso())

    async def make(self, member, hub_channel, item):
        guild, d = member.guild, item["d"]
        on = d["on"]
        async with self.hub.lock("voice", guild.id):
            if member.voice is None or member.voice.channel != hub_channel:
                return
            used = {int(row["number"]) for row in self.made.values() if int(row["hub_id"]) == item["id"]}
            number = next(value for value in range(1, len(used) + 2) if value not in used)
            places = dict(hub_channel.category.overwrites) if on["sync"] and hub_channel.category else {}
            places[guild.me] = discord.PermissionOverwrite(view_channel=True, connect=True, manage_channels=True, move_members=True, send_messages=True)
            owner = discord.PermissionOverwrite(view_channel=True, connect=True, speak=True, send_messages=True)
            for switch, name in (("owner_channel", "manage_channels"), ("owner_priority", "priority_speaker"), ("owner_move", "move_members")):
                # Discord only lets Sana give what she has herself.
                if on[switch] and getattr(guild.me.guild_permissions, name):
                    setattr(owner, name, True)
            places[member] = owner
            more = {}
            if on["user_limit"]:
                more["user_limit"] = d["limit"]
            if on["bitrate"]:
                more["bitrate"] = min(int(guild.bitrate_limit), d["kbps"] * 1000)
            name = d["name"].replace("{index}", str(number)).replace("{username}", member.display_name).replace("{user_name}", member.display_name)[:100]
            try:
                channel = await guild.create_voice_channel(name, category=hub_channel.category, overwrites=places, reason=f"Sana: temporary channel for {member}"[:400], **more)
            except discord.HTTPException as error:
                self.hub.problem(guild.id, hub_channel.id, self.KEY, f"Couldn't make a channel ({error.status}). Sana needs Manage Channels, Manage Roles and Move Members, "
                                 "and a category can hold 50 channels.")
                return
            row = {"channel_id": str(channel.id), "guild_id": str(guild.id), "hub_id": item["id"], "number": number, "owner_id": str(member.id), "owner_left_at": "", "empty_since": ""}
            self.made[channel.id] = row
            await self.hub.db(lambda connection: connection.execute(
                "INSERT INTO temporary_voice (channel_id, guild_id, hub_id, number, owner_id) VALUES (?, ?, ?, ?, ?)",
                (row["channel_id"], row["guild_id"], row["hub_id"], row["number"], row["owner_id"])))
        try:
            await member.move_to(channel, reason="Sana: their temporary channel")
        except discord.HTTPException:
            await self.delete(channel)  # They left in the meantime.
            return
        if self.hub.settings(guild.id, self.KEY)["on"]["usage"]:
            lines = [f"`/voice {name}` {about}" for name, about in COMMANDS.items() if name != "clean"]
            embed = discord.Embed(title=f"{member.display_name}'s channel"[:256], description="You can change this channel with:\n" + "\n".join(lines), color=PINK)
            try:
                message = await channel.send(embed=embed)
                await message.pin(reason="Sana: how /voice works")
            except discord.HTTPException:
                pass

    async def delete(self, channel):
        try:
            await channel.delete(reason="Sana: this temporary channel is empty")
        except discord.NotFound:
            pass
        except discord.HTTPException as error:
            self.hub.problem(channel.guild.id, channel.id, self.KEY, f"Couldn't delete an empty channel ({error.status}).")
            return
        await self.forget(channel.id)

    async def on_guild_channel_delete(self, channel):
        if channel.id in self.made:
            await self.forget(channel.id)

    async def tidy(self):
        """Make missing hubs, and delete channels that have been empty for long enough."""
        if not self.loaded:
            await self.load()
        for guild, item in list(self.hub.working(self.KEY, "hub")):
            hub_id = self.hub_channel(item)
            if guild.get_channel(hub_id) is None and (hub_id == 0 or not item["d"]["hub"]):
                try:
                    channel = await guild.create_voice_channel("➕ Join to create", reason="Sana: Temporary Channels")
                except discord.HTTPException as error:
                    await self.hub.remember(item, problem=f"Sana couldn't make the hub ({error.status}). She needs Manage Channels.")
                    continue
                await self.hub.remember(item, hub_id=str(channel.id), problem=None)
        for channel_id, row in list(self.made.items()):
            guild = self.bot.get_guild(int(row["guild_id"]))
            if guild is None or guild.unavailable:
                continue
            channel = guild.get_channel(channel_id)
            if channel is None:
                await self.forget(channel_id)
                continue
            if channel.members:
                continue
            item = self.hub_of(row)
            keep = item["d"]["keep_minutes"] if item and item["d"]["on"]["keep"] else None
            if keep is None:
                await self.delete(channel)
            elif not row["empty_since"]:
                await self.change(channel_id, empty_since=now_iso())
            elif keep and datetime.now(timezone.utc) - moment(row["empty_since"]) >= timedelta(minutes=keep):
                await self.delete(channel)

    # -- /voice ------------------------------------------------------------

    def is_moderator(self, member, settings):
        return member.guild_permissions.manage_channels or (settings["on"]["moderators"] and any(str(role.id) in settings["moderator_roles"] for role in member.roles))

    async def mine(self, interaction, owner=True):
        """The temporary channel this person is in, if they may change it."""
        settings = self.hub.settings(interaction.guild_id, self.KEY)
        channel = interaction.user.voice.channel if interaction.user.voice else None
        text = ""
        if channel is None or channel.id not in self.made:
            text = "Join your temporary channel first."
        elif settings["on"]["only_here"] and interaction.channel_id != channel.id:
            text = f"Use this in the chat of {channel.mention}."
        elif owner and self.made[channel.id]["owner_id"] != str(interaction.user.id) and not self.is_moderator(interaction.user, settings):
            text = f"Only the owner, <@{self.made[channel.id]['owner_id']}>, can do that."
        if text:
            await self.hub.refuse(interaction, text)
            return None
        return channel

    def is_safe(self, member, settings):
        """Members whom an owner can't kick or ban."""
        return self.is_moderator(member, settings) or (settings["on"]["ignored"] and any(str(role.id) in settings["ignored_roles"] for role in member.roles))

    def commands(self):
        group = app_commands.Group(name="voice", description="Change your temporary voice channel", guild_only=True)

        def everyone(name, permission, value, done):
            async def run(interaction: discord.Interaction):
                channel = await self.mine(interaction)
                if channel is None:
                    return
                category, role = channel.category, interaction.guild.default_role
                places = channel.overwrites_for(role)
                # Going back means going back to what the category says.
                setattr(places, permission, False if value is False else getattr(category.overwrites_for(role), permission) if category else None)
                await channel.set_permissions(role, overwrite=places, reason=f"Sana: /voice {name} by {interaction.user}"[:400])
                await interaction.response.send_message(done, ephemeral=True)
            group.add_command(app_commands.Command(name=name, description=COMMANDS[name], callback=run))

        everyone("lock", "connect", False, "Nobody new can join now.")
        everyone("unlock", "connect", None, "The channel is open again.")
        everyone("hide", "view_channel", False, "Others can't see the channel now.")
        everyone("reveal", "view_channel", None, "Others can see the channel again.")

        async def take_out(interaction, member, ban):
            channel = await self.mine(interaction)
            if channel is None:
                return
            if member.id == interaction.user.id or self.is_safe(member, self.hub.settings(interaction.guild_id, self.KEY)):
                await self.hub.refuse(interaction, "You can't do that to them.")
                return
            if ban:
                await channel.set_permissions(member, connect=False, view_channel=True, reason=f"Sana: /voice ban by {interaction.user}"[:400])
            inside = bool(member.voice and member.voice.channel == channel)
            if inside:
                await member.move_to(None, reason=f"Sana: by {interaction.user}"[:400])
            text = f"{member.mention} can't join any more." if ban else f"{member.mention} was disconnected." if inside else "They aren't in this channel."
            await interaction.response.send_message(text, ephemeral=True)

        @group.command(name="kick", description=COMMANDS["kick"])
        async def kick(interaction: discord.Interaction, member: discord.Member):
            await take_out(interaction, member, False)

        @group.command(name="ban", description=COMMANDS["ban"])
        async def ban(interaction: discord.Interaction, member: discord.Member):
            await take_out(interaction, member, True)

        @group.command(name="unban", description=COMMANDS["unban"])
        async def unban(interaction: discord.Interaction, member: discord.Member):
            channel = await self.mine(interaction)
            if channel:
                await channel.set_permissions(member, overwrite=None, reason=f"Sana: /voice unban by {interaction.user}"[:400])
                await interaction.response.send_message(f"{member.mention} can join again.", ephemeral=True)

        @group.command(name="limit", description=COMMANDS["limit"])
        async def limit(interaction: discord.Interaction, members: app_commands.Range[int, 0, 99]):
            channel = await self.mine(interaction)
            if channel:
                await channel.edit(user_limit=members, reason=f"Sana: /voice limit by {interaction.user}"[:400])
                await interaction.response.send_message(f"Up to {members} can join." if members else "There is no limit now.", ephemeral=True)

        @group.command(name="rename", description=COMMANDS["rename"])
        async def rename(interaction: discord.Interaction, name: app_commands.Range[str, 1, 90]):
            channel = await self.mine(interaction)
            if channel is None:
                return
            await interaction.response.defer(ephemeral=True)
            try:
                await asyncio.wait_for(channel.edit(name=name, reason=f"Sana: /voice rename by {interaction.user}"[:400]), 10)
            except asyncio.TimeoutError:
                await interaction.followup.send("Discord only allows two new names in 10 minutes. Try again later.", ephemeral=True)
                return
            await interaction.followup.send("The channel has its new name.", ephemeral=True)

        @group.command(name="transfer", description=COMMANDS["transfer"])
        async def transfer(interaction: discord.Interaction, member: discord.Member):
            channel = await self.mine(interaction)
            if channel is None:
                return
            if member.bot or not member.voice or member.voice.channel != channel:
                await self.hub.refuse(interaction, "Pick someone who is in the channel.")
                return
            await self.give_to(channel, member)
            await interaction.response.send_message(f"{member.mention} owns this channel now.")

        @group.command(name="claim", description=COMMANDS["claim"])
        async def claim(interaction: discord.Interaction):
            channel = await self.mine(interaction, owner=False)
            if channel is None:
                return
            row = self.made[channel.id]
            item = self.hub_of(row)
            left = moment(row["owner_left_at"])
            if item and not item["d"]["on"]["claiming"]:
                await self.hub.refuse(interaction, "Taking over channels is turned off here.")
            elif row["owner_id"] == str(interaction.user.id):
                await self.hub.refuse(interaction, "It's already yours.")
            elif left is None:
                await self.hub.refuse(interaction, "The owner is still here.")
            elif item and datetime.now(timezone.utc) - left < timedelta(minutes=item["d"]["lock_minutes"]):
                await self.hub.refuse(interaction, f"You can claim it {discord.utils.format_dt(left + timedelta(minutes=item['d']['lock_minutes']), 'R')}, if the owner isn't back.")
            else:
                await self.give_to(channel, interaction.user)
                await interaction.response.send_message(f"{interaction.user.mention} owns this channel now.")

        @group.command(name="clean", description=COMMANDS["clean"])
        async def clean(interaction: discord.Interaction):
            if not self.is_moderator(interaction.user, self.hub.settings(interaction.guild_id, self.KEY)):
                await self.hub.refuse(interaction, "Only channel moderators can do that.")
                return
            await interaction.response.defer(ephemeral=True)
            count = 0
            for channel_id, row in list(self.made.items()):
                channel = interaction.guild.get_channel(channel_id) if row["guild_id"] == str(interaction.guild_id) else None
                if channel and not channel.members:
                    await self.delete(channel)
                    count += 1
            await interaction.followup.send(f"Deleted {count} empty channel{'' if count == 1 else 's'}.", ephemeral=True)
        return [group]

    async def give_to(self, channel, member):
        old = channel.guild.get_member(int(self.made[channel.id]["owner_id"]))
        places = channel.overwrites_for(old) if old else discord.PermissionOverwrite(view_channel=True, connect=True)
        await channel.set_permissions(member, overwrite=places, reason="Sana: new owner")
        if old:
            await channel.set_permissions(old, overwrite=discord.PermissionOverwrite(view_channel=True, connect=True), reason="Sana: no longer the owner")
        await self.change(channel.id, owner_id=member.id, owner_left_at="")
