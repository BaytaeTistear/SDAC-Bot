"""The plugins members talk to: tickets, polls, giveaways, birthdays, invites,
paid plans and wallet roles. Options are in sana_plugins.py, and the shared
engine is in sana_plugin_bot.py."""

import asyncio
import io
import json
import random
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import discord
from discord import app_commands

from levels import change_member_xp, ensure_levels_schema
from sana_essentials import now_iso
from sana_hub import fill_variables
from sana_net import SourceProblem
from sana_plugin_bot import PINK, Part, guild_names, ping, pressed, written_message
from sana_plugins import birthday_in, get_note, local_moment, moment, next_birthday, ordinal, parse_birthday, set_note
from sana_web3 import rule_met, start_request

BUTTONS = {"blue": discord.ButtonStyle.primary, "grey": discord.ButtonStyle.secondary, "green": discord.ButtonStyle.success, "red": discord.ButtonStyle.danger}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def buttons(*rows):
    """A row of buttons that work after a restart: (label, style, custom ID)."""
    view = discord.ui.View(timeout=None)
    for label, style, custom_id in rows:
        view.add_item(discord.ui.Button(label=label, style=style, custom_id=custom_id))
    return view


def plural(count, word):
    return f"{count:,} {word}{'' if count == 1 else 's'}"


# -- tickets ---------------------------------------------------------------

class Tickets(Part):
    KEY = "ticketing"
    TRANSCRIPT_MESSAGES = 5000

    def routes(self):
        return {name: (self.KEY, getattr(self, name)) for name in ("ticket_open", "ticket_claim", "ticket_close", "ticket_reopen", "ticket_delete")}

    def commands(self):
        group = app_commands.Group(name="ticket", description="Look after support tickets", guild_only=True)

        def add(name, about, action):
            async def run(interaction: discord.Interaction):
                await action(interaction)
            group.add_command(app_commands.Command(name=name, description=about, callback=run))
        add("claim", "Take this ticket, so others know you're on it", self.ticket_claim)
        add("close", "Close this ticket", self.ticket_close)
        add("reopen", "Open this ticket again", self.ticket_reopen)
        add("delete", "Delete this ticket and its channel", self.ticket_delete)

        @group.command(name="add", description="Let someone into this ticket")
        async def add_member(interaction: discord.Interaction, member: discord.Member):
            await self.let_in(interaction, member, True)

        @group.command(name="remove", description="Take someone out of this ticket")
        async def remove_member(interaction: discord.Interaction, member: discord.Member):
            await self.let_in(interaction, member, False)
        return [group]

    def quick_jobs(self):
        return [("ticket panels", self.publish)]

    async def publish(self):
        await self.hub.publish_items(self.KEY, "panel", self.panel_message)

    def panel_message(self, guild, item):
        d = item["d"]
        parts = written_message(d, guild_names(guild))
        view = parts["view"] or discord.ui.View(timeout=None)
        if d["style"] == "dropdown":
            menu = discord.ui.Select(custom_id=pressed("ticket_open", item["id"]), placeholder="Open a ticket", options=[
                discord.SelectOption(label=row["label"], value=str(index), description=row["about"] or None, emoji=row["emoji"] or None)
                for index, row in enumerate(d["types"])])
            view.add_item(menu)
        else:
            for index, row in enumerate(d["types"][:5]):
                view.add_item(discord.ui.Button(label=row["label"], emoji=row["emoji"] or None, style=BUTTONS[row["color"]], row=1,
                                                custom_id=pressed("ticket_open", item["id"], index)))
        return {**parts, "view": view}

    def panel(self, guild_id, panel_id):
        return next((item for item in self.hub.of(guild_id, self.KEY, "panel", enabled=None) if item["id"] == int(panel_id)), None)

    def is_team(self, member, panel):
        managers = panel["d"]["managers"] if panel else []
        return member.guild_permissions.manage_guild or any(str(role.id) in managers for role in member.roles)

    async def ticket_open(self, interaction, panel_id, index=None):
        panel = self.panel(interaction.guild_id, panel_id)
        if index is None:
            index = ((interaction.data or {}).get("values") or ["0"])[0]
        if panel is None or not panel["enabled"] or int(index) >= len(panel["d"]["types"]):
            await self.hub.refuse(interaction, "This kind of ticket isn't available any more.")
            return
        kind, guild, member = panel["d"]["types"][int(index)], interaction.guild, interaction.user
        settings = self.hub.settings(guild.id, self.KEY)
        await interaction.response.defer(ephemeral=True)
        async with self.hub.lock("ticket", guild.id, member.id):
            mine = await self.hub.db(self.open_tickets, guild.id, member.id)
            mine = [channel_id for channel_id in mine if guild.get_channel(int(channel_id))]
            if settings["on"]["limit"] and len(mine) >= settings["open_limit"]:
                await interaction.followup.send("You already have " + (f"a ticket: <#{mine[0]}>" if len(mine) == 1 else f"{len(mine)} open tickets") + ".", ephemeral=True)
                return
            number = await self.hub.db(self.next_number, guild.id)
            see = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True)
            places = {guild.default_role: discord.PermissionOverwrite(view_channel=False), member: see, guild.me: see}
            managers = [role for role in map(guild.get_role, map(int, panel["d"]["managers"])) if role]
            places.update({role: see for role in managers})
            try:
                channel = await guild.create_text_channel(
                    f"ticket-{number:04}", category=self.category(guild, kind["open"]), overwrites=places,
                    topic=f"{kind['label']}, opened by {member}"[:1000], reason=f"Sana: ticket opened by {member}"[:400])
            except discord.HTTPException as error:
                self.hub.problem(guild.id, interaction.channel_id, self.KEY, f"Couldn't make a ticket channel ({error.status}). Sana needs Manage Channels and Manage Roles, "
                                 "and a category can hold 50 channels.")
                await interaction.followup.send("Sana couldn't open a ticket. Please tell a moderator.", ephemeral=True)
                return
            await self.hub.db(self.save_ticket, guild.id, channel.id, panel["id"], int(index), number, member)
        text = member.mention
        roles = []
        if panel["d"]["on"]["intro"]:
            text = fill_variables(panel["d"]["intro_text"], guild_names(guild, member))
            if panel["d"]["intro_ping"]:
                roles = managers
                text = " ".join(role.mention for role in managers) + "\n" + text
        await channel.send(text[:2000] or member.mention, view=self.controls(settings, "open"), allowed_mentions=ping(member, roles=roles))
        await interaction.followup.send(f"Your ticket is ready: {channel.mention}", ephemeral=True)

    @staticmethod
    def category(guild, category_id):
        found = guild.get_channel(int(category_id or 0))
        return found if isinstance(found, discord.CategoryChannel) else None

    @staticmethod
    def open_tickets(connection, guild_id, user_id):
        return [row["channel_id"] for row in connection.execute(
            "SELECT channel_id FROM plugin_tickets WHERE guild_id = ? AND opener_id = ? AND status = 'open'", (str(guild_id), str(user_id))).fetchall()]

    @staticmethod
    def next_number(connection, guild_id):
        number = int(get_note(connection, guild_id, "ticket_number") or 0) + 1
        set_note(connection, guild_id, "ticket_number", number)
        return number

    @staticmethod
    def save_ticket(connection, guild_id, channel_id, panel_id, index, number, member):
        connection.execute("INSERT INTO plugin_tickets (channel_id, guild_id, panel_id, type_index, number, opener_id, opener_name, created_at) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (str(channel_id), str(guild_id), panel_id, index, number, str(member.id), member.display_name, now_iso()))

    @staticmethod
    def get_ticket(connection, channel_id):
        row = connection.execute("SELECT * FROM plugin_tickets WHERE channel_id = ?", (str(channel_id),)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def change_ticket(connection, channel_id, **values):
        for name in ("claimed_by", "status"):
            if name in values:
                connection.execute(f"UPDATE plugin_tickets SET {name} = ? WHERE channel_id = ?", (str(values[name]), str(channel_id)))

    @staticmethod
    def forget_ticket(connection, channel_id):
        connection.execute("DELETE FROM plugin_tickets WHERE channel_id = ?", (str(channel_id),))

    @staticmethod
    def controls(settings, status):
        if status == "closed":
            return buttons(("Reopen", BUTTONS["green"], pressed("ticket_reopen")), ("Delete", BUTTONS["red"], pressed("ticket_delete")))
        rows = [("Claim", BUTTONS["green"], pressed("ticket_claim"))] if settings["on"]["claim"] else []
        return buttons(*rows, ("Close", BUTTONS["red"], pressed("ticket_close")))

    async def here(self, interaction, team=True):
        """(ticket, panel) of this channel if this person may act on it."""
        ticket = await self.hub.db(self.get_ticket, interaction.channel_id)
        if ticket is None:
            await self.hub.refuse(interaction, "This only works in a ticket.")
            return None, None
        panel = self.panel(interaction.guild_id, ticket["panel_id"])
        if self.is_team(interaction.user, panel) or (not team and str(interaction.user.id) == ticket["opener_id"]):
            return ticket, panel
        await self.hub.refuse(interaction, "Only the team that answers tickets can do that.")
        return None, None

    async def move(self, channel, panel, ticket, place):
        """Put the ticket in the category for its new state, if one is chosen."""
        kinds = panel["d"]["types"] if panel else []
        category = self.category(channel.guild, kinds[ticket["type_index"]][place]) if ticket["type_index"] < len(kinds) else None
        if category and category.id != channel.category_id:
            try:
                await channel.edit(category=category, sync_permissions=False, reason="Sana: ticket moved")
            except discord.HTTPException as error:
                self.hub.problem(channel.guild.id, channel.id, self.KEY, f"Couldn't move a ticket to another category ({error.status}).")

    async def ticket_claim(self, interaction):
        if not self.hub.settings(interaction.guild_id, self.KEY)["on"]["claim"]:
            await self.hub.refuse(interaction, "Claiming tickets is turned off here.")
            return
        ticket, panel = await self.here(interaction)
        if not ticket:
            return
        if ticket["claimed_by"]:
            await self.hub.refuse(interaction, f"<@{ticket['claimed_by']}> already has this ticket.")
            return
        await interaction.response.defer()
        await self.hub.db(self.change_ticket, interaction.channel_id, claimed_by=interaction.user.id)
        await self.move(interaction.channel, panel, ticket, "claimed")
        await interaction.followup.send(f"{interaction.user.mention} is looking after this ticket.", allowed_mentions=discord.AllowedMentions.none())

    async def ticket_close(self, interaction):
        settings = self.hub.settings(interaction.guild_id, self.KEY)
        ticket, panel = await self.here(interaction, team=not settings["on"]["member_close"])
        if not ticket:
            return
        if ticket["status"] == "closed":
            await self.hub.refuse(interaction, "This ticket is already closed.")
            return
        await interaction.response.defer()
        await self.hub.db(self.change_ticket, interaction.channel_id, status="closed")
        await self.set_opener(interaction.channel, ticket, False)
        await self.move(interaction.channel, panel, ticket, "closed")
        await interaction.followup.send(f"Closed by {interaction.user.mention}. Only the team can see this channel now.",
                                        view=self.controls(settings, "closed"), allowed_mentions=discord.AllowedMentions.none())

    async def set_opener(self, channel, ticket, inside):
        member = channel.guild.get_member(int(ticket["opener_id"]))
        if member:
            await channel.set_permissions(member, overwrite=discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True) if inside else None,
                reason="Sana: ticket reopened" if inside else "Sana: ticket closed")

    async def ticket_reopen(self, interaction):
        ticket, panel = await self.here(interaction)
        if not ticket:
            return
        if ticket["status"] == "open":
            await self.hub.refuse(interaction, "This ticket is already open.")
            return
        await interaction.response.defer()
        await self.hub.db(self.change_ticket, interaction.channel_id, status="open")
        await self.set_opener(interaction.channel, ticket, True)
        await self.move(interaction.channel, panel, ticket, "claimed" if ticket["claimed_by"] else "open")
        await interaction.followup.send(f"<@{ticket['opener_id']}>, this ticket is open again.", view=self.controls(self.hub.settings(interaction.guild_id, self.KEY), "open"),
                                        allowed_mentions=ping(discord.Object(int(ticket["opener_id"]))))

    async def let_in(self, interaction, member, inside):
        ticket, _panel = await self.here(interaction)
        if not ticket:
            return
        await interaction.channel.set_permissions(member, overwrite=discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True) if inside else None, reason=f"Sana: by {interaction.user}"[:400])
        await interaction.response.send_message(f"{member.mention} was {'added to' if inside else 'removed from'} this ticket.",
                                                allowed_mentions=ping(member) if inside else discord.AllowedMentions.none())

    async def ticket_delete(self, interaction):
        ticket, _panel = await self.here(interaction)
        if not ticket:
            return
        settings = self.hub.settings(interaction.guild_id, self.KEY)
        if ticket["status"] == "open":
            await self.hub.refuse(interaction, "Close the ticket first, then delete it.")
            return
        await interaction.response.defer(ephemeral=True)
        channel, on = interaction.channel, settings["on"]
        if on["transcript"] or on["transcript_dm"]:
            text = await self.transcript(channel, ticket)
            send = lambda: discord.File(io.BytesIO(text.encode()), f"{channel.name}.txt")
            title = f"Transcript of #{channel.name}, opened by {ticket['opener_name']} and deleted by {interaction.user.display_name}."
            if on["transcript"]:
                place = channel.guild.get_channel(int(settings["transcript_channel"] or 0))
                try:
                    if place is None:
                        raise SourceProblem
                    await place.send(title[:2000], file=send(), allowed_mentions=discord.AllowedMentions.none())
                except (discord.HTTPException, SourceProblem):
                    # Never lose the conversation because its copy couldn't be kept.
                    await interaction.followup.send("Sana couldn't save the transcript, so the ticket wasn't deleted. Check the transcript channel on the Ticketing page.", ephemeral=True)
                    return
            member = channel.guild.get_member(int(ticket["opener_id"]))
            if on["transcript_dm"] and member:
                try:
                    await member.send(f"Here is your ticket from **{channel.guild.name}**.", file=send())
                except discord.HTTPException:
                    pass
        await channel.delete(reason=f"Sana: ticket deleted by {interaction.user}"[:400])
        await self.hub.db(self.forget_ticket, channel.id)

    async def transcript(self, channel, ticket):
        lines = [f"#{channel.name} in {channel.guild.name}", f"Opened by {ticket['opener_name']} ({ticket['opener_id']}) on {ticket['created_at'][:16].replace('T', ' ')} UTC", ""]
        async for message in channel.history(limit=self.TRANSCRIPT_MESSAGES, oldest_first=True):
            text = message.clean_content or " ".join(embed.title or embed.description or "" for embed in message.embeds)
            files = "".join(f"\n    {attachment.url}" for attachment in message.attachments)
            lines.append(f"[{message.created_at:%Y-%m-%d %H:%M}] {message.author.display_name}: {text}{files}")
        return "\n".join(lines)

    async def on_guild_channel_delete(self, channel):
        if isinstance(channel, discord.TextChannel) and self.hub.of(channel.guild.id, self.KEY, enabled=None):
            await self.hub.db(self.forget_ticket, channel.id)


# -- polls -----------------------------------------------------------------

class PollForm(discord.ui.Modal, title="New poll"):
    question = discord.ui.TextInput(label="Question", max_length=240)
    options = discord.ui.TextInput(label="Options, one on each line (2 to 20)", style=discord.TextStyle.paragraph, max_length=2000)
    hours = discord.ui.TextInput(label="Ends after how many hours (empty: never)", required=False, max_length=5)

    def __init__(self, polls):
        super().__init__()
        self.polls = polls

    async def on_submit(self, interaction):
        await self.polls.create(interaction, str(self.question), str(self.options), str(self.hours))


class Polls(Part):
    """Polls voted on with a menu. They share a table with the website's polls page."""
    KEY = "polls"

    def routes(self):
        return {"vote": (self.KEY, self.vote)}

    def quick_jobs(self):
        return [("polls", self.end_due)]

    def commands(self):
        group = app_commands.Group(name="poll", description="Ask your server something", guild_only=True, default_permissions=discord.Permissions(manage_messages=True))

        @group.command(name="create", description="Make a poll in this channel")
        async def create(interaction: discord.Interaction):
            await interaction.response.send_modal(PollForm(self))

        async def open_polls(interaction, current):
            rows = await self.hub.db(self.find, interaction.guild_id, True)
            return [app_commands.Choice(name=row["question"][:100], value=int(row["id"])) for row in rows if current.casefold() in row["question"].casefold()][:25]

        @group.command(name="end", description="End a poll and show the result")
        @app_commands.autocomplete(poll=open_polls)
        async def end(interaction: discord.Interaction, poll: int):
            row = next((row for row in await self.hub.db(self.find, interaction.guild_id, True) if int(row["id"]) == poll), None)
            if row is None:
                await self.hub.refuse(interaction, "Pick an open poll from the list.")
                return
            await interaction.response.defer(ephemeral=True)
            await self.finish(row)
            await interaction.followup.send("The poll has ended.", ephemeral=True)
        return [group]

    @staticmethod
    def find(connection, guild_id=None, only_open=False, poll_id=None):
        where, values = ["message_id != ''"], []
        for text, value in (("guild_id = ?", guild_id), ("id = ?", poll_id)):
            if value is not None:
                where.append(text)
                values.append(str(value) if "guild" in text else int(value))
        if only_open:
            where.append("status = 'active'")
        return [dict(row) for row in connection.execute(f"SELECT * FROM polls WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT 200", tuple(values)).fetchall()]

    @staticmethod
    def counts(connection, poll_id):
        return {int(row["option_index"]): int(row["total"]) for row in connection.execute(
            "SELECT option_index, COUNT(*) AS total FROM poll_votes WHERE poll_id = ? GROUP BY option_index", (poll_id,)).fetchall()}

    def marks(self, settings, count):
        chosen = settings["emojis"].split() if settings["on"]["look"] else []
        return [chosen[index] if index < len(chosen) else f"{index + 1}." for index in range(count)]

    def embed(self, guild_id, poll, counts):
        settings = self.hub.settings(guild_id, self.KEY)
        options, total = json.loads(poll["options_json"]), sum(counts.values())
        ended = poll["status"] != "active"
        show = ended or settings["on"]["live"]
        lines = []
        for index, (mark, option) in enumerate(zip(self.marks(settings, len(options)), options)):
            line = f"{mark} {option}"
            if show:
                share = counts.get(index, 0) / total if total else 0
                if settings["bars"] or not settings["on"]["look"]:
                    line += f"\n`{'█' * round(share * 14):░<14}` {share:.0%} ({counts.get(index, 0):,})"
                else:
                    line += f": {share:.0%} ({counts.get(index, 0):,})"
            lines.append(line)
        color = int(settings["color"][1:], 16) if settings["on"]["look"] else PINK
        embed = discord.Embed(title=poll["question"][:256], description="\n".join(lines)[:4096], color=color)
        text = plural(total, "vote")
        closes = moment(poll["closes_at"]) if poll["closes_at"] else None
        if closes and not ended:
            embed.add_field(name="Ends", value=discord.utils.format_dt(closes, "R"))
        embed.set_footer(text=f"Ended with {text}" if ended else text)
        return embed

    def view(self, guild_id, poll):
        settings, options = self.hub.settings(guild_id, self.KEY), json.loads(poll["options_json"])
        marks = self.marks(settings, len(options))
        view = discord.ui.View(timeout=None)
        view.add_item(discord.ui.Select(custom_id=pressed("vote", poll["id"]), placeholder="Vote", options=[
            discord.SelectOption(label=option[:100], value=str(index), emoji=None if mark.endswith(".") else mark) for index, (mark, option) in enumerate(zip(marks, options))]))
        return view

    async def create(self, interaction, question, options, hours):
        options = list(dict.fromkeys(line.strip()[:100] for line in options.splitlines() if line.strip()))
        if not 2 <= len(options) <= 20:
            await self.hub.refuse(interaction, "A poll needs 2 to 20 different options, one on each line.")
            return
        closes = ""
        if hours.strip():
            try:
                length = float(hours.replace(",", "."))
                if not 0 < length <= 8760:
                    raise ValueError
            except ValueError:
                await self.hub.refuse(interaction, "Write the hours as a number, such as 24.")
                return
            closes = (datetime.now(timezone.utc) + timedelta(hours=length)).isoformat()
        await interaction.response.defer()

        def save(connection):
            cursor = connection.execute(
                "INSERT INTO polls (guild_id, channel_id, message_id, question, options_json, status, created_by, created_by_name, created_at, closes_at) "
                "VALUES (?, ?, '', ?, ?, 'active', ?, ?, ?, ?)",
                (str(interaction.guild_id), str(interaction.channel_id), question, json.dumps(options), str(interaction.user.id), str(interaction.user), now_iso(), closes))
            return cursor.lastrowid

        poll = {"id": await self.hub.db(save), "question": question, "options_json": json.dumps(options), "status": "active", "closes_at": closes}
        message = await interaction.followup.send(embed=self.embed(interaction.guild_id, poll, {}), view=self.view(interaction.guild_id, poll), wait=True)
        await self.hub.db(lambda connection: connection.execute("UPDATE polls SET message_id = ? WHERE id = ?", (str(message.id), poll["id"])))

    async def vote(self, interaction, poll_id):
        settings = self.hub.settings(interaction.guild_id, self.KEY)
        if settings["on"]["vote_roles"] and settings["vote_role_ids"]:
            has = any(str(role.id) in settings["vote_role_ids"] for role in interaction.user.roles)
            if has != (settings["vote_mode"] == "allow"):
                await self.hub.refuse(interaction, "Your roles can't vote in polls here.")
                return
        rows = await self.hub.db(self.find, interaction.guild_id, True, poll_id)
        choice = int(((interaction.data or {}).get("values") or ["0"])[0])
        if not rows or choice >= len(json.loads(rows[0]["options_json"])):
            await self.hub.refuse(interaction, "This poll has ended.")
            return

        def save(connection):
            connection.execute(
                "INSERT INTO poll_votes (poll_id, user_id, username, option_index, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(poll_id, user_id) DO UPDATE SET username = excluded.username, option_index = excluded.option_index, updated_at = excluded.updated_at",
                (int(poll_id), str(interaction.user.id), str(interaction.user), choice, now_iso(), now_iso()))
            return self.counts(connection, int(poll_id))
        counts = await self.hub.db(save)
        await interaction.response.edit_message(embed=self.embed(interaction.guild_id, rows[0], counts), view=self.view(interaction.guild_id, rows[0]))
        await interaction.followup.send(f"You voted for **{json.loads(rows[0]['options_json'])[choice]}**. Pick again to change it.", ephemeral=True)

    async def end_due(self):
        for poll in await self.hub.db(self.find, None, True):
            closes = moment(poll["closes_at"]) if poll["closes_at"] else None
            if closes and closes <= datetime.now(timezone.utc) and self.hub.on(poll["guild_id"], self.KEY):
                await self.finish(poll)

    async def finish(self, poll):
        def close(connection):
            connection.execute("UPDATE polls SET status = 'closed' WHERE id = ?", (poll["id"],))
            return self.counts(connection, poll["id"])
        counts = await self.hub.db(close)
        guild = self.bot.get_guild(int(poll["guild_id"]))
        channel = guild.get_channel_or_thread(int(poll["channel_id"] or 0)) if guild else None
        if channel is None:
            return
        settings, options = self.hub.settings(guild.id, self.KEY), json.loads(poll["options_json"])
        message = channel.get_partial_message(int(poll["message_id"]))
        try:
            await message.edit(embed=self.embed(guild.id, {**poll, "status": "closed"}, counts), view=None)
        except discord.HTTPException:
            pass
        if settings["on"]["results"]:
            best = max(counts.values(), default=0)
            winner = ", ".join(options[index] for index, count in sorted(counts.items()) if count == best and index < len(options)) if best else "nobody, as there were no votes"
            text = fill_variables(settings["results_text"], {"question": poll["question"], "winner": winner, "votes": plural(best, "vote"), "total": plural(sum(counts.values()), "vote")})
            try:
                await channel.send(text[:2000], reference=message.to_reference(fail_if_not_exists=False), allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as error:
                self.hub.problem(guild.id, channel.id, self.KEY, f"Couldn't post a poll's result ({error.status}).")


# -- giveaways -------------------------------------------------------------

def draw(entries, count, luck):
    """Pick winners without picking anyone twice. entries are user IDs, and
    luck(user) is how many times the normal chance they have."""
    pool, winners = {user: max(1, luck(user)) for user in entries}, []
    generator = random.SystemRandom()
    while pool and len(winners) < count:
        users = list(pool)
        winner = generator.choices(users, [pool[user] for user in users])[0]
        winners.append(winner)
        del pool[winner]
    return winners


class Giveaways(Part):
    KEY = "giveaways"

    def routes(self):
        return {"giveaway": (self.KEY, self.enter)}

    def quick_jobs(self):
        return [("giveaways", self.run)]

    def commands(self):
        group = app_commands.Group(name="giveaway", description="Run giveaways", guild_only=True, default_permissions=discord.Permissions(manage_guild=True))

        def choices(ended):
            async def suggest(interaction, current):
                rows = [item for item in self.hub.of(interaction.guild_id, self.KEY, "giveaway") if item["state"].get("message_id") and bool(item["state"].get("ended")) == ended]
                return [app_commands.Choice(name=item["name"][:100], value=item["id"]) for item in reversed(rows) if current.casefold() in item["name"].casefold()][:25]
            return suggest

        def pick(interaction, item_id, ended):
            return next((item for item in self.hub.of(interaction.guild_id, self.KEY, "giveaway")
                         if item["id"] == item_id and item["state"].get("message_id") and bool(item["state"].get("ended")) == ended), None)

        @group.command(name="end", description="End a giveaway now and draw the winners")
        @app_commands.autocomplete(giveaway=choices(False))
        async def end(interaction: discord.Interaction, giveaway: int):
            item = pick(interaction, giveaway, False)
            await interaction.response.defer(ephemeral=True)
            if item:
                await self.finish(interaction.guild, item)
            await interaction.followup.send("The winners are drawn." if item else "Pick a running giveaway from the list.", ephemeral=True)

        @group.command(name="reroll", description="Draw one more winner for a giveaway that ended")
        @app_commands.autocomplete(giveaway=choices(True))
        async def reroll(interaction: discord.Interaction, giveaway: int):
            item = pick(interaction, giveaway, True)
            await interaction.response.defer(ephemeral=True)
            if not item:
                await interaction.followup.send("Pick a giveaway that has ended from the list.", ephemeral=True)
                return
            winners = await self.choose(interaction.guild, item, 1)
            if winners:
                await self.announce(interaction.guild, item, winners, "New winner")
            text = f"{winners[0].mention} won. The earlier winners keep what Sana gave them." if winners else "Everyone who entered has already won or left."
            await interaction.followup.send(text, ephemeral=True)

        @group.command(name="list", description="The giveaways running now")
        async def running(interaction: discord.Interaction):
            rows = [item for item in self.hub.of(interaction.guild_id, self.KEY, "giveaway") if item["state"].get("message_id") and not item["state"].get("ended")]
            lines = [f"**{item['d']['prize']}** in <#{item['d']['channel']}>, ends {discord.utils.format_dt(self.end_of(item), 'R')}" for item in rows]
            await interaction.response.send_message("\n".join(lines)[:2000] or "No giveaways are running.", ephemeral=True)
        return [group]

    def end_of(self, item):
        return local_moment(item["d"]["ends"], self.hub.now(item["guild_id"]).tzinfo) or datetime.now(timezone.utc)

    @staticmethod
    def entries(connection, item_id, fresh=False):
        rows = connection.execute("SELECT user_id, won FROM giveaway_entries WHERE item_id = ?", (item_id,)).fetchall()
        return [int(row["user_id"]) for row in rows if not (fresh and row["won"])]

    def message(self, guild, item, count=0, winners=None):
        d, on = item["d"], item["d"]["on"]
        look = on["look"]
        embed = discord.Embed(title=(d["title"] if look and d["title"] else f"🎉 {d['prize']}")[:256], color=int(d["color"][1:], 16) if look else PINK,
                              description=fill_variables(d["body"], guild_names(guild))[:4000] if look and d["body"] else None)
        if look:
            if d["author"]:
                embed.set_author(name=d["author"])
            if d["footer"]:
                embed.set_footer(text=d["footer"])
            if d["image"]:
                embed.set_image(url=d["image"])
            if d["title"]:
                embed.add_field(name="Prize", value=d["prize"])
        embed.add_field(name="Winners", value=str(d["winners"]) if winners is None else ", ".join(user.mention for user in winners)[:1000] or "Nobody entered")
        embed.add_field(name="Ends" if winners is None else "Ended", value=discord.utils.format_dt(self.end_of(item) if winners is None else datetime.now(timezone.utc), "R"))
        if on["only_roles"] and d["role_ids"]:
            embed.add_field(name="Only for", value=" ".join(f"<@&{role_id}>" for role_id in d["role_ids"])[:1000], inline=False)
        view = None
        if winners is None:
            label = f"Enter ({count:,})" if self.hub.settings(guild.id, self.KEY)["on"]["show_count"] else "Enter"
            view = buttons((label, BUTTONS["blue"], pressed("giveaway", item["id"])))
        return {"content": None, "embed": embed, "view": view}

    async def enter(self, interaction, item_id):
        item = next((item for item in self.hub.of(interaction.guild_id, self.KEY, "giveaway") if item["id"] == int(item_id)), None)
        if item is None or item["state"].get("ended") or self.end_of(item) <= datetime.now(timezone.utc):
            await self.hub.refuse(interaction, "This giveaway has ended.")
            return
        d = item["d"]
        if d["on"]["only_roles"] and d["role_ids"] and not any(str(role.id) in d["role_ids"] for role in interaction.user.roles):
            await self.hub.refuse(interaction, "This giveaway is only for some roles, and you don't have one of them.")
            return

        def switch(connection):
            key = (item["id"], str(interaction.user.id))
            if connection.execute("SELECT 1 FROM giveaway_entries WHERE item_id = ? AND user_id = ?", key).fetchone():
                connection.execute("DELETE FROM giveaway_entries WHERE item_id = ? AND user_id = ?", key)
                return False
            connection.execute("INSERT INTO giveaway_entries (item_id, user_id, username) VALUES (?, ?, ?)", (*key, interaction.user.display_name))
            return True
        inside = await self.hub.db(switch)
        await interaction.response.send_message("You're in. Good luck! Press the button again to leave." if inside else "You left the giveaway.", ephemeral=True)

    async def run(self):
        counts = {}
        for guild, item in list(self.hub.working(self.KEY, "giveaway")):
            state = item["state"]
            if state.get("ended"):
                continue
            if state.get("message_id") and self.end_of(item) <= datetime.now(timezone.utc):
                await self.finish(guild, item)
            elif state.get("publish") == "waiting" or state.get("message_id"):
                counts[item["id"]] = count = len(await self.hub.db(self.entries, item["id"]))
                if state.get("publish") != "waiting" and self.hub.settings(guild.id, self.KEY)["on"]["show_count"] and count != int(state.get("shown") or 0):
                    channel = guild.get_channel(int(state.get("channel_id") or 0))
                    try:
                        if channel:
                            await channel.get_partial_message(int(state["message_id"])).edit(view=self.message(guild, item, count)["view"])
                    except discord.HTTPException:
                        pass
                    await self.hub.remember(item, shown=count)
        await self.hub.publish_items(self.KEY, "giveaway", lambda guild, item: self.message(guild, item, counts.get(item["id"], 0)))

    async def choose(self, guild, item, count):
        entries = await self.hub.db(self.entries, item["id"], True)
        members = {user: guild.get_member(user) for user in entries}
        odds = {row["role"]: row["times"] for row in item["d"]["odds"]} if item["d"]["on"]["odds"] else {}
        luck = lambda user: max([odds.get(str(role.id), 1) for role in members[user].roles] or [1])
        winners = draw([user for user, member in members.items() if member], count, luck)

        def mark(connection):
            for user in winners:
                connection.execute("UPDATE giveaway_entries SET won = 1 WHERE item_id = ? AND user_id = ?", (item["id"], str(user)))
        await self.hub.db(mark)
        return [members[user] for user in winners]

    async def finish(self, guild, item):
        # Marked as ended first, so a restart half-way can't hand out prizes twice.
        async with self.hub.lock("giveaway", item["id"]):
            if item["state"].get("ended"):
                return
            await self.hub.remember(item, ended=now_iso())
        winners = await self.choose(guild, item, item["d"]["winners"])
        channel = guild.get_channel(int(item["state"].get("channel_id") or 0))
        if channel:
            parts = self.message(guild, item, winners=winners)
            try:
                await channel.get_partial_message(int(item["state"]["message_id"])).edit(embed=parts["embed"], view=None)
            except discord.HTTPException:
                pass
        await self.announce(guild, item, winners, "The winner is" if len(winners) == 1 else "The winners are")

    async def announce(self, guild, item, winners, intro):
        d = item["d"]
        channel = guild.get_channel(int(item["state"].get("channel_id") or 0))
        if winners and d["gives"] != "custom":
            await self.reward(guild, d, winners)
        if channel:
            text = f"🎉 {intro} {', '.join(user.mention for user in winners)}! Prize: **{d['prize']}**" if winners else f"Nobody entered the giveaway for **{d['prize']}**."
            try:
                await channel.send(text[:2000], allowed_mentions=ping(*winners))
            except discord.HTTPException as error:
                self.hub.problem(guild.id, channel.id, self.KEY, f"Couldn't announce the winners ({error.status}).")
        if self.hub.settings(guild.id, self.KEY)["on"]["dm_winners"]:
            for user in winners:
                try:
                    await user.send(f"You won **{d['prize']}** in **{guild.name}**! 🎉")
                except discord.HTTPException:
                    pass

    async def reward(self, guild, d, winners):
        from sana_economy import change_coins
        key = {"xp": "levels", "coins": "economy"}[d["gives"]]
        if not self.hub.deps["feature_enabled"](self.hub.config(guild.id), key):
            self.hub.problem(guild.id, d["channel"], self.KEY, f"The prize wasn't handed out, because {'Levels' if key == 'levels' else 'Economy'} is off.")
            return

        def give(connection):
            for user in winners:
                if key == "levels":
                    ensure_levels_schema(connection)
                    change_member_xp(connection, guild.id, user.id, user.display_name, "add", d["amount"], now_iso(), actor_name="Giveaway", source="giveaway")
                else:
                    change_coins(connection, guild.id, user.id, user.display_name, d["amount"])
        async with self.hub.lock("coins", guild.id):
            await self.hub.db(give)


# -- birthdays -------------------------------------------------------------

class Birthdays(Part):
    KEY = "birthdays"

    def quick_jobs(self):
        return [("birthdays", self.run)]

    def commands(self):
        group = app_commands.Group(name="birthday", description="Birthdays in this server", guild_only=True)
        example = "Like 24 December, 24/12 (day first) or 24 December 1999"

        @group.command(name="set", description="Save your birthday")
        @app_commands.describe(date=example)
        async def set_mine(interaction: discord.Interaction, date: app_commands.Range[str, 3, 30]):
            await self.save(interaction, interaction.user, date)

        @group.command(name="forget", description="Remove your birthday")
        async def forget_mine(interaction: discord.Interaction):
            await self.forget(interaction, interaction.user)

        @group.command(name="show", description="Show your birthday, or another member's")
        async def show(interaction: discord.Interaction, member: Optional[discord.Member] = None):
            member = member or interaction.user
            row = next((row for row in await self.hub.db(self.rows, interaction.guild_id) if row["user_id"] == str(member.id)), None)
            text = f"{member.display_name}'s birthday is on {row['day']} {MONTHS[row['month'] - 1]}." if row else f"{member.display_name} hasn't saved a birthday."
            await interaction.response.send_message(text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

        @group.command(name="next", description="The next ten birthdays")
        async def coming(interaction: discord.Interaction):
            today = self.hub.now(interaction.guild_id).date()
            rows = [(next_birthday(row["month"], row["day"], today), row["user_id"]) for row in await self.hub.db(self.rows, interaction.guild_id)
                    if interaction.guild.get_member(int(row["user_id"]))]
            lines = [f"**{when.day} {MONTHS[when.month - 1]}**: <@{user_id}>" + (" (today!)" if when == today else "") for when, user_id in sorted(rows)[:10]]
            embed = discord.Embed(title="Next birthdays", description="\n".join(lines) or "Nobody has saved a birthday yet. Add yours with /birthday set.", color=PINK)
            await interaction.response.send_message(embed=embed, ephemeral=True)

        @group.command(name="set-for", description="Save another member's birthday (moderators)")
        @app_commands.describe(date=example)
        async def set_for(interaction: discord.Interaction, member: discord.Member, date: app_commands.Range[str, 3, 30]):
            if await self.moderator(interaction):
                await self.save(interaction, member, date)

        @group.command(name="forget-for", description="Remove another member's birthday (moderators)")
        async def forget_for(interaction: discord.Interaction, member: discord.User):
            if await self.moderator(interaction):
                await self.forget(interaction, member)
        return [group]

    async def moderator(self, interaction):
        if interaction.permissions.manage_guild:
            return True
        await self.hub.refuse(interaction, "You need the **Manage Server** permission for that.")
        return False

    @staticmethod
    def rows(connection, guild_id):
        return [dict(row) for row in connection.execute("SELECT * FROM member_birthdays WHERE guild_id = ?", (str(guild_id),)).fetchall()]

    async def save(self, interaction, member, text):
        settings = self.hub.settings(interaction.guild_id, self.KEY)
        try:
            month, day, year = parse_birthday(text, settings["on"]["need_year"], self.hub.now(interaction.guild_id).date())
        except ValueError as error:
            await self.hub.refuse(interaction, str(error))
            return

        def write(connection):
            connection.execute(
                "INSERT INTO member_birthdays (guild_id, user_id, username, month, day, year) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(guild_id, user_id) DO UPDATE SET username = excluded.username, month = excluded.month, day = excluded.day, year = excluded.year",
                (str(interaction.guild_id), str(member.id), member.display_name, month, day, year))
        await self.hub.db(write)
        await interaction.response.send_message(f"Saved: {day} {MONTHS[month - 1]}{f' {year}' if year else ''}.", ephemeral=True)

    async def forget(self, interaction, member):
        await self.hub.db(lambda connection: connection.execute("DELETE FROM member_birthdays WHERE guild_id = ? AND user_id = ?", (str(interaction.guild_id), str(member.id))))
        await interaction.response.send_message("That birthday is removed.", ephemeral=True)

    async def run(self):
        for guild in list(self.bot.guilds):
            if not self.hub.on(guild.id, self.KEY):
                continue
            settings, now = self.hub.settings(guild.id, self.KEY), self.hub.now(guild.id)
            today, year = now.date(), str(now.year)
            for row in await self.hub.db(self.rows, guild.id):
                member = guild.get_member(int(row["user_id"]))
                if row["role_until"] and row["role_until"] < today.isoformat():
                    if member:
                        await self.hub.change_role(member, settings["birthday_role"], False, self.KEY, "Their birthday is over")
                    await self.mark(row, "role_until", "")
                if member is None or now.hour < settings["hour"] or row["announced"] == year or birthday_in(today.year, row["month"], row["day"]) != today:
                    continue
                await self.mark(row, "announced", year)
                if settings["on"]["role"] and settings["birthday_role"] and not await self.hub.change_role(member, settings["birthday_role"], True, self.KEY, "It's their birthday"):
                    await self.mark(row, "role_until", today.isoformat())
                channel = guild.get_channel(int(settings["channel"] or 0))
                if settings["on"]["announce"] and channel:
                    with_age = settings["on"]["age_text"] and row["year"]
                    text = fill_variables(settings["text_age" if with_age else "text"], guild_names(guild, member, age=ordinal(today.year - row["year"])))
                    try:
                        await channel.send(text[:2000], allowed_mentions=ping(member))
                    except discord.HTTPException as error:
                        self.hub.problem(guild.id, channel.id, self.KEY, f"Couldn't post a birthday message ({error.status}).")

    async def mark(self, row, column, value):
        assert column in ("announced", "role_until")
        await self.hub.db(lambda connection: connection.execute(
            f"UPDATE member_birthdays SET {column} = ? WHERE guild_id = ? AND user_id = ?", (value, row["guild_id"], row["user_id"])))


# -- invites ---------------------------------------------------------------

class Invites(Part):
    KEY = "invite_tracker"

    def __init__(self, hub):
        super().__init__(hub)
        self.uses = {}

    def quick_jobs(self):
        return [("invite tracker", self.learn)]

    def commands(self):
        group = app_commands.Group(name="invites", description="Who invited whom", guild_only=True)

        @group.command(name="mine", description="Your own invite link, and how many joined with it")
        async def mine(interaction: discord.Interaction):
            await interaction.response.defer(ephemeral=True)
            try:
                link = await self.link_for(interaction.guild, interaction.user)
            except SourceProblem as error:
                await interaction.followup.send(str(error), ephemeral=True)
                return
            totals = await self.hub.db(self.totals, interaction.guild_id, interaction.user.id)
            await interaction.followup.send(f"Your link: {link}\n{self.score(totals)}", ephemeral=True)

        @group.command(name="who", description="Who invited a member")
        async def who(interaction: discord.Interaction, member: discord.User):
            row = await self.hub.db(lambda connection: connection.execute(
                "SELECT inviter_id FROM invite_joins WHERE guild_id = ? AND user_id = ?", (str(interaction.guild_id), str(member.id))).fetchone())
            text = f"{member.mention} was invited by <@{row['inviter_id']}>." if row else f"Sana doesn't know who invited {member.mention}."
            await interaction.response.send_message(text, ephemeral=True)

        @group.command(name="leaderboard", description="Who invited the most members")
        async def leaderboard(interaction: discord.Interaction):
            rows = await self.hub.db(self.best, interaction.guild_id)
            lines = [f"**{place}.** <@{row['inviter_id']}>: {int(row['total']):,}" for place, row in enumerate(rows, start=1)]
            embed = discord.Embed(title="Most invites", description="\n".join(lines) or "Nobody has invited anyone yet. Get your link with /invites mine.", color=PINK)
            await interaction.response.send_message(embed=embed)
        return [group]

    @staticmethod
    def score(totals):
        joined, counted = totals
        return f"{plural(counted, 'invite')}" + (f" ({joined - counted} more left early)" if joined > counted else "")

    @staticmethod
    def totals(connection, guild_id, user_id):
        row = connection.execute("SELECT COUNT(*) AS joined, COALESCE(SUM(counted), 0) AS counted FROM invite_joins WHERE guild_id = ? AND inviter_id = ?",
                                 (str(guild_id), str(user_id))).fetchone()
        return int(row["joined"]), int(row["counted"])

    @staticmethod
    def best(connection, guild_id):
        return connection.execute("SELECT inviter_id, SUM(counted) AS total FROM invite_joins WHERE guild_id = ? GROUP BY inviter_id "
                                  "HAVING SUM(counted) > 0 ORDER BY total DESC LIMIT 15", (str(guild_id),)).fetchall()

    async def link_for(self, guild, member):
        async with self.hub.lock("invite", guild.id, member.id):
            row = await self.hub.db(lambda connection: connection.execute(
                "SELECT code FROM invite_links WHERE guild_id = ? AND user_id = ?", (str(guild.id), str(member.id))).fetchone())
            if row and row["code"] in self.uses.get(guild.id, {row["code"]: 0}):
                return f"https://discord.gg/{row['code']}"
            settings = self.hub.settings(guild.id, self.KEY)
            channel = guild.get_channel(int(settings["channel"] or 0)) or next(
                (place for place in guild.text_channels if place.permissions_for(guild.default_role).view_channel), None)
            try:
                if channel is None:
                    raise SourceProblem("An admin has to choose a channel for new members on the Invite Tracker page first.")
                invite = await channel.create_invite(max_age=0, max_uses=0, unique=True, reason=f"Sana: invite link for {member}"[:400])
            except discord.HTTPException as error:
                raise SourceProblem(f"Sana couldn't make a link ({error.status}). She needs the Create Invite permission.") from None

            def save(connection):
                connection.execute("DELETE FROM invite_links WHERE guild_id = ? AND user_id = ?", (str(guild.id), str(member.id)))
                connection.execute("INSERT INTO invite_links (guild_id, code, user_id) VALUES (?, ?, ?)", (str(guild.id), invite.code, str(member.id)))
            await self.hub.db(save)
            self.uses.setdefault(guild.id, {})[invite.code] = 0
            return invite.url

    async def read(self, guild):
        try:
            return {invite.code: invite for invite in await guild.invites()}
        except discord.HTTPException:
            self.hub.problem(guild.id, "", self.KEY, "Sana can't see who used which invite. She needs the Manage Server permission.")
            return None

    async def learn(self):
        """Learn how often each invite was used, before anyone joins."""
        for guild in list(self.bot.guilds):
            if guild.id not in self.uses and self.hub.on(guild.id, self.KEY):
                found = await self.read(guild)
                self.uses[guild.id] = {code: invite.uses or 0 for code, invite in (found or {}).items()}

    async def on_invite_create(self, invite):
        if invite.guild and invite.guild.id in self.uses:
            self.uses[invite.guild.id].setdefault(invite.code, 0)

    async def on_member_join(self, member):
        guild = member.guild
        if member.bot or not self.hub.on(guild.id, self.KEY):
            return
        async with self.hub.lock("invites", guild.id):
            before, found = self.uses.get(guild.id), await self.read(guild)
            if found is None or before is None:
                if found is not None:
                    self.uses[guild.id] = {code: invite.uses or 0 for code, invite in found.items()}
                return
            used = next((code for code, invite in found.items() if (invite.uses or 0) > before.get(code, 0)), None)
            # Count one use only: if two people join at once, the second one finds the other.
            self.uses[guild.id] = {code: before.get(code, 0) + (code == used) for code in found}
        if used is None:
            return
        settings = self.hub.settings(guild.id, self.KEY)
        row = await self.hub.db(lambda connection: connection.execute(
            "SELECT user_id FROM invite_links WHERE guild_id = ? AND code = ?", (str(guild.id), used)).fetchone())
        inviter_id = int(row["user_id"]) if row else 0
        if not inviter_id and settings["on"]["own_invites"] and found[used].inviter and not found[used].inviter.bot:
            inviter_id = found[used].inviter.id
        if not inviter_id or inviter_id == member.id:
            return
        inviter = guild.get_member(inviter_id)

        def save(connection):
            # Someone who comes back still belongs to whoever invited them first.
            connection.execute(
                "INSERT INTO invite_joins (guild_id, user_id, username, inviter_id, inviter_name, joined_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(guild_id, user_id) DO UPDATE SET username = excluded.username, joined_at = excluded.joined_at, left_at = '', counted = 1",
                (str(guild.id), str(member.id), member.display_name, str(inviter_id), inviter.display_name if inviter else "", now_iso()))
            return self.totals(connection, guild.id, inviter_id)
        totals = await self.hub.db(save)
        channel = guild.get_channel(int(settings["announce_channel"] or 0))
        if settings["on"]["announce"] and channel:
            text = fill_variables(settings["announce_text"], guild_names(guild, member, inviter=f"<@{inviter_id}>", invites=plural(totals[1], "invite")))
            try:
                await channel.send(text[:2000], allowed_mentions=ping(member))
            except discord.HTTPException as error:
                self.hub.problem(guild.id, channel.id, self.KEY, f"Couldn't say who invited someone ({error.status}).")

    async def on_member_remove(self, member):
        if member.bot or not self.hub.on(member.guild.id, self.KEY):
            return
        settings = self.hub.settings(member.guild.id, self.KEY)

        def leave(connection):
            key = (str(member.guild.id), str(member.id))
            row = connection.execute("SELECT joined_at FROM invite_joins WHERE guild_id = ? AND user_id = ?", key).fetchone()
            if row:
                early = settings["on"]["early_leave"] and datetime.now(timezone.utc) - moment(row["joined_at"]) < timedelta(hours=settings["early_hours"])
                connection.execute("UPDATE invite_joins SET left_at = ?" + (", counted = 0" if early else "") + " WHERE guild_id = ? AND user_id = ?", (now_iso(), *key))
        await self.hub.db(leave)


# -- a message that belongs to a whole plugin ------------------------------

class PanelPart(Part):
    """A plugin with one message of its own, which the website asks to post.
    Its state is the note "<plugin>_panel" (JSON)."""
    KEY = ""
    CHANNEL = ""

    async def publish_panel(self):
        for guild in list(self.bot.guilds):
            if not self.hub.on(guild.id, self.KEY):
                continue
            state = json.loads(await self.hub.db(get_note, guild.id, f"{self.KEY}_panel") or "{}")
            if state.get("status") != "waiting":
                continue
            channel_id = self.hub.settings(guild.id, self.KEY)[self.CHANNEL]
            try:
                message_id = await self.hub.put_message(guild, channel_id, state.get("channel_id"), state.get("message_id"), self.panel(guild))
                state = {"status": "posted", "channel_id": channel_id, "message_id": str(message_id)}
            except SourceProblem as error:
                state = {**state, "status": "failed", "problem": str(error)}
            await self.hub.db(set_note, guild.id, f"{self.KEY}_panel", json.dumps(state))


# -- paid plans ------------------------------------------------------------

class Monetize(PanelPart):
    KEY, CHANNEL = "monetize", "promo_channel"

    def routes(self):
        return {name: (self.KEY, getattr(self, name)) for name in ("plan", "plan_paid", "plan_yes", "plan_no")}

    def quick_jobs(self):
        return [("plans message", self.publish_panel)]

    def slow_jobs(self):
        return [("plans", self.expire)]

    def panel(self, guild):
        plans = self.hub.of(guild.id, self.KEY, "plan")
        embed = discord.Embed(title=f"Support {guild.name}"[:256], description=self.hub.settings(guild.id, self.KEY)["promo_text"] or None, color=PINK)
        for item in plans:
            embed.add_field(name=f"{item['d']['name']}: {item['d']['price']}"[:256], value=self.about(item["d"], 250), inline=False)
        return {"content": None, "embed": embed, "view": buttons(*((item["d"]["name"][:80], BUTTONS["blue"], pressed("plan", item["id"])) for item in plans)) if plans else None}

    @staticmethod
    def about(d, limit=1500):
        lines = [d["about"]] if d["about"] else []
        if d["on"]["perks"]:
            lines += [f"{row['emoji'] or '•'} {row['text']}" for row in d["perks"]]
        lines.append("Roles: " + " ".join(f"<@&{role_id}>" for role_id in d["roles"]))
        text = "\n".join(lines)
        return text if len(text) <= limit else text[:limit - 1] + "…"

    def find(self, guild_id, item_id):
        return next((item for item in self.hub.of(guild_id, self.KEY, "plan") if item["id"] == int(item_id)), None)

    async def plan(self, interaction, item_id):
        item = self.find(interaction.guild_id, item_id)
        if item is None:
            await self.hub.refuse(interaction, "This plan isn't offered any more.")
            return
        d = item["d"]
        embed = discord.Embed(title=f"{d['name']}: {d['price']}"[:256], description=self.about(d), color=PINK)
        embed.add_field(name="How it works", value=f"1. Pay with the button below, on {re.sub(r'^https?://(www[.])?', '', d['pay_url']).split('/')[0]}. The payment goes to this server's owner, not to Sana.\n"
                                                   f"2. Press “I've paid”.\n3. The team checks it and you get your roles for {plural(d['days'], 'day')}.")
        view = buttons(("I've paid", BUTTONS["green"], pressed("plan_paid", item["id"])))
        view.add_item(discord.ui.Button(label="Pay", style=discord.ButtonStyle.link, url=d["pay_url"]))
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    async def plan_paid(self, interaction, item_id):
        item, guild = self.find(interaction.guild_id, item_id), interaction.guild
        channel = guild.get_channel(int(self.hub.settings(guild.id, self.KEY)["request_channel"] or 0))
        if item is None or channel is None:
            await self.hub.refuse(interaction, "This server can't take subscriptions right now. Ask its owner.")
            return
        note = f"paid:{item['id']}:{interaction.user.id}"
        asked = moment(await self.hub.db(get_note, guild.id, note))
        if asked and datetime.now(timezone.utc) - asked < timedelta(hours=24):
            await self.hub.refuse(interaction, "The team already knows, and will check your payment soon.")
            return
        await interaction.response.defer(ephemeral=True)
        embed = discord.Embed(title="Check a payment", color=PINK,
                              description=f"{interaction.user.mention} ({interaction.user}) says they paid for **{item['d']['name']}** ({item['d']['price']}).\n"
                                          "Look for the payment first, then approve it.")
        await channel.send(embed=embed, view=buttons(("Approve", BUTTONS["green"], pressed("plan_yes", item["id"], interaction.user.id)),
                                                     ("Decline", BUTTONS["red"], pressed("plan_no", item["id"], interaction.user.id))))
        await self.hub.db(set_note, guild.id, note, now_iso())
        await interaction.followup.send("Thanks! The team will check your payment, and then you get your roles.", ephemeral=True)

    async def answer(self, interaction, item_id, user_id, text):
        """Only the first press counts: replace the buttons with what happened."""
        if not interaction.permissions.manage_guild:
            await self.hub.refuse(interaction, "You need the **Manage Server** permission to check payments.")
            return False

        def take(connection):
            waiting = get_note(connection, interaction.guild_id, f"paid:{item_id}:{user_id}")
            set_note(connection, interaction.guild_id, f"paid:{item_id}:{user_id}", "")
            return waiting
        async with self.hub.lock("payment", item_id, user_id):
            waiting = await self.hub.db(take)
        if not waiting:
            await self.hub.refuse(interaction, "Someone already answered this one.")
            return False
        embed = interaction.message.embeds[0] if interaction.message.embeds else discord.Embed(color=PINK)
        embed.add_field(name=text, value=f"by {interaction.user.mention}")
        await interaction.response.edit_message(embed=embed, view=None)
        return True

    async def plan_no(self, interaction, item_id, user_id):
        if await self.answer(interaction, item_id, user_id, "Declined"):
            await self.tell(interaction.guild.get_member(int(user_id)), f"The team of **{interaction.guild.name}** couldn't find your payment. Ask them if you think that's wrong.")

    async def plan_yes(self, interaction, item_id, user_id):
        item, guild = self.find(interaction.guild_id, item_id), interaction.guild
        member = guild.get_member(int(user_id))
        if item is None or member is None:
            await self.hub.refuse(interaction, "That plan or that member is gone.")
            return
        async with self.hub.lock("plan", item_id, user_id):
            if not await self.answer(interaction, item_id, user_id, "Approved"):
                return

            def save(connection):
                key = (str(guild.id), item["id"], str(member.id))
                row = connection.execute("SELECT until FROM plan_members WHERE guild_id = ? AND item_id = ? AND user_id = ?", key).fetchone()
                now = datetime.now(timezone.utc)
                until = max(now, moment(row["until"]) if row else now) + timedelta(days=item["d"]["days"])
                connection.execute("INSERT INTO plan_members (guild_id, item_id, user_id, username, until) VALUES (?, ?, ?, ?, ?) "
                                   "ON CONFLICT(guild_id, item_id, user_id) DO UPDATE SET username = excluded.username, until = excluded.until, warned = 0",
                                   (*key, member.display_name, until.isoformat()))
                return bool(row), until
            renewed, until = await self.hub.db(save)
        problems = [await self.hub.change_role(member, role_id, True, self.KEY, f"Subscribed to {item['d']['name']}") for role_id in item["d"]["roles"]]
        problems = [text for text in problems if text]
        if problems:
            await interaction.followup.send("Some roles couldn't be given: " + "; ".join(problems)[:1500], ephemeral=True)
        await self.tell(member, f"Your **{item['d']['name']}** plan in **{guild.name}** is active until {discord.utils.format_dt(until, 'D')}. Thank you!")
        settings = self.hub.settings(guild.id, self.KEY)
        part = "renewed" if renewed else "welcome"
        channel = guild.get_channel(int(settings[f"{part}_channel"] or 0))
        if settings["on"][part] and channel:
            await channel.send(fill_variables(settings[f"{part}_text"], guild_names(guild, member, plan=item["d"]["name"]))[:2000], allowed_mentions=ping(member))

    async def tell(self, member, text):
        if member:
            try:
                await member.send(text)
            except discord.HTTPException:
                pass

    async def expire(self):
        """End plans that are over. This also runs for plans that were switched off
        or changed, so nobody keeps a role they no longer pay for."""
        rows = await self.hub.db(lambda connection: [dict(row) for row in connection.execute("SELECT * FROM plan_members").fetchall()])
        now = datetime.now(timezone.utc)
        for row in rows:
            guild = self.bot.get_guild(int(row["guild_id"]))
            if guild is None or guild.unavailable or not self.hub.on(guild.id, self.KEY):
                continue
            settings = self.hub.settings(guild.id, self.KEY)
            plans = {item["id"]: item for item in self.hub.of(guild.id, self.KEY, "plan", enabled=None)}
            item, member, until = plans.get(row["item_id"]), guild.get_member(int(row["user_id"])), moment(row["until"])
            key = (row["guild_id"], row["item_id"], row["user_id"])
            if until > now:
                if settings["on"]["warn_end"] and not row["warned"] and until - now < timedelta(days=settings["warn_days"]) and item:
                    await self.hub.db(lambda connection, key=key: connection.execute("UPDATE plan_members SET warned = 1 WHERE guild_id = ? AND item_id = ? AND user_id = ?", key))
                    await self.tell(member, f"Your **{item['d']['name']}** plan in **{guild.name}** ends {discord.utils.format_dt(until, 'R')}. Pay again before then to keep it.")
                continue
            await self.hub.db(lambda connection, key=key: connection.execute("DELETE FROM plan_members WHERE guild_id = ? AND item_id = ? AND user_id = ?", key))
            if member is None or item is None:
                continue
            others = [plans[other["item_id"]] for other in rows if other["guild_id"] == row["guild_id"] and other["user_id"] == row["user_id"]
                      and other["item_id"] != row["item_id"] and moment(other["until"]) > now and other["item_id"] in plans]
            keep = {role_id for other in others for role_id in other["d"]["roles"]}
            for role_id in item["d"]["roles"]:
                if role_id not in keep:
                    await self.hub.change_role(member, role_id, False, self.KEY, f"{item['d']['name']} ended")
            await self.tell(member, f"Your **{item['d']['name']}** plan in **{guild.name}** has ended.")
            if settings["on"]["kick_end"] and not others and member.id != guild.owner_id:
                try:
                    await member.kick(reason=f"Sana: {item['d']['name']} ended"[:400])
                except discord.HTTPException as error:
                    self.hub.problem(guild.id, "", self.KEY, f"Couldn't remove a member whose plan ended ({error.status}). Sana needs Kick Members.")


# -- wallets ---------------------------------------------------------------

class Gating(PanelPart):
    KEY, CHANNEL = "gating", "channel"

    def routes(self):
        return {"wallet": (self.KEY, self.connect), "wallet_remove": (self.KEY, self.disconnect)}

    def quick_jobs(self):
        return [("wallet message", self.publish_panel)]

    def slow_jobs(self):
        return [("wallet roles", self.check)]

    def panel(self, guild):
        embed = discord.Embed(title="Verify your wallet", description=self.hub.settings(guild.id, self.KEY)["text"] or None, color=PINK)
        return {"content": None, "embed": embed, "view": buttons(("Connect wallet", BUTTONS["blue"], pressed("wallet")), ("Forget my wallet", BUTTONS["grey"], pressed("wallet_remove")))}

    async def connect(self, interaction):
        token = await self.hub.db(start_request, interaction.guild_id, interaction.user.id, interaction.user)
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Open the page", style=discord.ButtonStyle.link, url=f"{self.hub.deps['dashboard_url']}/wallet/{token}"))
        await interaction.response.send_message("This link is only for you and works for 15 minutes. You only sign a text: never approve a transaction for this.", view=view, ephemeral=True)

    async def disconnect(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await self.hub.db(lambda connection: connection.execute("DELETE FROM wallet_links WHERE guild_id = ? AND user_id = ?", (str(interaction.guild_id), str(interaction.user.id))))
        for role_id in {item["d"]["role"] for item in self.hub.of(interaction.guild_id, self.KEY, "ruleset")}:
            await self.hub.change_role(interaction.user, role_id, False, self.KEY, "Wallet removed")
        await interaction.followup.send("Your wallet and its roles are removed.", ephemeral=True)

    async def check(self):
        rows = await self.hub.db(lambda connection: [dict(row) for row in connection.execute("SELECT * FROM wallet_links ORDER BY checked_at").fetchall()])
        done = 0
        for row in rows:
            guild = self.bot.get_guild(int(row["guild_id"]))
            member = guild.get_member(int(row["user_id"])) if guild else None
            if member is None or not self.hub.on(guild.id, self.KEY):
                continue
            settings, checked = self.hub.settings(guild.id, self.KEY), moment(row["checked_at"])
            if checked and (not settings["on"]["recheck"] or datetime.now(timezone.utc) - checked < timedelta(hours=settings["recheck_hours"])):
                continue
            if done >= 20:
                break
            done += 1
            met, unsure = {}, set()
            for item in self.hub.of(guild.id, self.KEY, "ruleset"):
                role_id = item["d"]["role"]
                try:
                    met[role_id] = await asyncio.to_thread(rule_met, item["d"], row["address"]) or met.get(role_id, False)
                except SourceProblem as error:
                    # Not being able to look is no reason to take a role away.
                    unsure.add(role_id)
                    self.hub.problem(guild.id, "", self.KEY, f"{item['name']}: {error}")
            for role_id, has in met.items():
                if has or role_id not in unsure:
                    await self.hub.change_role(member, role_id, has, self.KEY, "What their wallet holds")
            await self.hub.db(lambda connection, row=row: connection.execute(
                "UPDATE wallet_links SET checked_at = ? WHERE guild_id = ? AND user_id = ?", (now_iso(), row["guild_id"], row["user_id"])))
