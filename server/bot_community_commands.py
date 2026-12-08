# Part of bot.py: /createevent, /createmeetup, polls, admin roles and the summary and error channels.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

def parse_community_command_datetime(raw_value, label, require_timezone=False):
    value = str(raw_value or "").strip()
    if not value:
        return ""
    normalized = value[:-1] + "+00:00" if value.upper().endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as error:
        raise ValueError(f"{label} must use ISO date/time, for example `2026-11-15T18:00-08:00`.") from error
    if parsed.tzinfo is None:
        if require_timezone:
            raise ValueError(f"{label} needs a time zone, such as `-08:00` or `Z`.")
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def parse_community_command_repeat_times(raw_value):
    values = [line.strip() for line in str(raw_value or "").splitlines() if line.strip()]
    if len(values) > 5:
        raise ValueError("Choose no more than five reminder times.")
    parsed = []
    for value in values:
        result = parse_community_command_datetime(value, "Reminder time", require_timezone=True)
        if datetime.fromisoformat(result) <= datetime.now(timezone.utc):
            raise ValueError("Every reminder time must be in the future.")
        if result in parsed:
            raise ValueError("Each reminder needs a different time.")
        parsed.append(result)
    return sorted(parsed)


def create_community_post_from_command(interaction, post_type, values):
    title = str(values.get("title") or "").strip()[:140]
    description = str(values.get("description") or "").strip()[:3000]
    if not title or not description:
        raise ValueError("A title and description are required.")
    start_at = parse_community_command_datetime(values.get("starts_at"), "Start time", require_timezone=True)
    end_at = parse_community_command_datetime(values.get("ends_at"), "End time", require_timezone=True)
    repeat_times = parse_community_command_repeat_times(values.get("repeat_times"))
    if start_at and end_at and datetime.fromisoformat(end_at) <= datetime.fromisoformat(start_at):
        raise ValueError("The end time must be after the start time.")
    if start_at and any(datetime.fromisoformat(value) >= datetime.fromisoformat(start_at) for value in repeat_times):
        raise ValueError("Choose reminder times before the event starts.")
    contact_url = str(values.get("contact_url") or "").strip()[:300]
    if contact_url and not re.match(r"^https?://", contact_url, re.IGNORECASE):
        raise ValueError("The information link must start with `https://` or `http://`.")
    location = str(values.get("location") or "").strip()[:180]
    host_name = str(values.get("host_name") or "").strip()[:140]
    now = utc_now_iso()
    findings = screen_content(title, description, location, contact_url)
    status = safety_status(findings)
    category = "Events" if post_type == "event" else "Meetups"
    with database() as connection:
        recent = connection.execute(
            "SELECT COUNT(*) FROM community_posts WHERE guild_id = ? AND submitter_user_id = ? AND created_at >= ?",
            (str(interaction.guild_id), str(interaction.user.id), (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()),
        ).fetchone()[0]
        if int(recent or 0) >= 3:
            raise ValueError("You have reached the limit of three event or meetup submissions per hour for this server.")
        cursor = connection.execute(
            """
            INSERT INTO community_posts (
                post_type, category, status, title, description, location,
                starts_at, ends_at, host_name, contact_url, guild_id,
                submitter_name, submitter_contact, submitter_user_id,
                tags, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, '', ?, ?)
            """,
            (
                post_type, category, status, title, description, location,
                start_at, end_at, host_name, contact_url, str(interaction.guild_id),
                str(interaction.user), str(interaction.user.id), now, now,
            ),
        )
        post_id = int(cursor.lastrowid)
        connection.execute(
            "INSERT INTO community_post_announcement_preferences (post_id,repeat_times_json,created_at) VALUES (?,?,?)",
            (post_id, json.dumps(repeat_times), now),
        )
        record_safety_findings(connection, "post", post_id, interaction.guild_id, findings)
        add_admin_audit_log(
            connection, interaction.guild_id, "community_post_submitted",
            interaction.user.id, interaction.user, "community_post", post_id,
            f"Submitted {post_type} through /create{post_type}.",
        )
    return post_id, status, len(repeat_times)


class CommunityCreateStartButton(discord.ui.Button):
    def __init__(self, owner_id, post_type):
        label = "Start Event Guide" if post_type == "event" else "Start Meetup Guide"
        super().__init__(label=label, style=discord.ButtonStyle.primary)
        self.owner_id = int(owner_id)
        self.post_type = post_type

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this guide can use it.", ephemeral=True)
            return
        await interaction.response.send_modal(CommunityCreateDetailsModal(self.owner_id, self.post_type))


class CommunityCreateStartView(discord.ui.View):
    def __init__(self, owner_id, post_type):
        super().__init__(timeout=300)
        self.add_item(CommunityCreateStartButton(owner_id, post_type))


class CommunityCreateDetailsModal(discord.ui.Modal):
    def __init__(self, owner_id, post_type):
        label = "Event" if post_type == "event" else "Meetup"
        super().__init__(title=f"Step 1 of 2 · {label} basics")
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.title_input = discord.ui.TextInput(label="Title", placeholder="What is happening?", max_length=140)
        self.starts_input = discord.ui.TextInput(label="Starts (ISO time with zone, optional)", placeholder="2026-11-15T18:00-08:00", required=False, max_length=40)
        self.ends_input = discord.ui.TextInput(label="Ends (ISO time with zone, optional)", placeholder="2026-11-15T21:00-08:00", required=False, max_length=40)
        self.location_input = discord.ui.TextInput(label="Location (optional)", placeholder="Venue, city, or online", required=False, max_length=180)
        self.host_input = discord.ui.TextInput(label="Host or organizer (optional)", required=False, max_length=140)
        for item in (self.title_input, self.starts_input, self.ends_input, self.location_input, self.host_input):
            self.add_item(item)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This guide belongs to another user.", ephemeral=True)
            return
        values = {
            "title": self.title_input.value,
            "starts_at": self.starts_input.value,
            "ends_at": self.ends_input.value,
            "location": self.location_input.value,
            "host_name": self.host_input.value,
        }
        await interaction.response.send_message(
            "Step 1 saved. Continue to add the event description, link, and optional reminders.",
            view=CommunityCreateDetailsContinueView(self.owner_id, self.post_type, values),
            ephemeral=True,
        )


class CommunityCreateDetailsContinueButton(discord.ui.Button):
    def __init__(self, owner_id, post_type, values):
        label = "Continue to Event Details" if post_type == "event" else "Continue to Meetup Details"
        super().__init__(label=label, style=discord.ButtonStyle.primary)
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.values = dict(values)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the person who opened this guide can continue it.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(
            CommunityCreateDetailsStepTwoModal(self.owner_id, self.post_type, self.values)
        )


class CommunityCreateDetailsContinueView(discord.ui.View):
    def __init__(self, owner_id, post_type, values):
        super().__init__(timeout=300)
        self.add_item(CommunityCreateDetailsContinueButton(owner_id, post_type, values))


class CommunityCreateDetailsStepTwoModal(discord.ui.Modal):
    def __init__(self, owner_id, post_type, values):
        super().__init__(title="Step 2 of 2 · Details and reminders")
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.values = values
        self.description_input = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph, placeholder="Explain what attendees should know.", max_length=3000)
        self.link_input = discord.ui.TextInput(label="Information link (optional)", placeholder="https://example.com", required=False, max_length=300)
        self.reminders_input = discord.ui.TextInput(
            label="Reminder times (optional, max 5)", style=discord.TextStyle.paragraph,
            placeholder="One ISO time per line, with zone: 2026-11-14T18:00-08:00",
            required=False, max_length=1000,
        )
        for item in (self.description_input, self.link_input, self.reminders_input):
            self.add_item(item)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This guide belongs to another user.", ephemeral=True)
            return
        values = dict(self.values)
        values.update({
            "description": self.description_input.value,
            "contact_url": self.link_input.value,
            "repeat_times": self.reminders_input.value,
        })
        try:
            post_id, status, repeat_count = create_community_post_from_command(interaction, self.post_type, values)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        await interaction.response.send_message(
            f"Your {self.post_type} was submitted as `#{post_id}` for moderator review. "
            f"{repeat_count} reminder time(s) saved. "
            + ("The content safety filter flagged it for extra review." if status == "quarantined" else "You'll be notified after review."),
            ephemeral=True,
        )
        event_key = "community_event_submitted" if self.post_type == "event" else "community_meetup_submitted"
        channel_id = configured_notification_channel_id(interaction.guild_id, event_key)
        if channel_id:
            channel = bot.get_channel(int(channel_id))
            if channel is None:
                try:
                    channel = await bot.fetch_channel(int(channel_id))
                except discord.HTTPException:
                    channel = None
            if channel is not None:
                try:
                    await channel.send(
                        f"**{NOTIFICATION_EVENT_LABELS.get(event_key, 'Community submission')}**\n"
                        f"A new {self.post_type} submission `#{post_id}` from {interaction.user.mention} needs review."
                    )
                except discord.HTTPException:
                    pass


async def send_community_create_guide(interaction, post_type):
    if interaction.guild_id is None:
        await interaction.response.send_message("Use this command inside a server.", ephemeral=True)
        return
    if str(interaction.guild_id) not in (config.get("guilds") or {}):
        await interaction.response.send_message("This server is not configured for Sana community events yet.", ephemeral=True)
        return
    label = "event" if post_type == "event" else "meetup"
    await interaction.response.send_message(
        f"**Create a {label} · 3 steps**\n"
        "1. Start the guide and enter the title, time, location, and host.\n"
        "2. Add a description, optional information link, and up to five reminder times.\n"
        "3. Submit it for moderator review. Times must include a zone, such as `-08:00` or `Z`.\n"
        "Approved listings are announced automatically; saved reminders are posted at the times you choose.",
        view=CommunityCreateStartView(interaction.user.id, post_type),
        ephemeral=True,
    )


@tree.command(name="createevent", description="Submit a community event with a guided form")
@app_commands.guild_only()
async def createevent(interaction):
    await send_community_create_guide(interaction, "event")


@tree.command(name="createmeetup", description="Submit a community meetup with a guided form")
@app_commands.guild_only()
async def createmeetup(interaction):
    await send_community_create_guide(interaction, "meetup")


@tree.command(name="createpoll", description="Create an SDAC poll")
@app_commands.guild_only()
@app_commands.describe(
    question="Poll question",
    options="Options separated with |, for example: Red | Blue | Green",
    channel="Optional channel to post the poll in",
)
async def createpoll(
    interaction,
    question: str,
    options: str,
    channel: Optional[discord.TextChannel] = None,
):
    if not await require_admin(interaction):
        return
    try:
        poll_options = parse_poll_options(options)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return
    target_channel = channel or interaction.channel
    now = utc_now_iso()
    with database() as connection:
        cursor = connection.execute("""
            INSERT INTO polls (
                guild_id, channel_id, message_id, question, options_json,
                status, created_by, created_by_name, created_at, closes_at
            )
            VALUES (?, ?, '', ?, ?, 'active', ?, ?, ?, '')
        """, (
            str(interaction.guild_id),
            str(target_channel.id),
            question[:240],
            json.dumps(poll_options, separators=(",", ":")),
            str(interaction.user.id),
            str(interaction.user),
            now,
        ))
        poll_id = cursor.lastrowid
    message = await target_channel.send(
        embed=poll_embed(poll_id, question[:240], poll_options, {}, "active")
    )
    with database() as connection:
        connection.execute(
            "UPDATE polls SET message_id = ? WHERE id = ?",
            (str(message.id), poll_id),
        )
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "discord_create_poll",
            interaction.user.id,
            interaction.user,
            "poll",
            poll_id,
            f"Created poll: {question[:240]}",
        )
    await interaction.response.send_message(
        f"Poll `{poll_id}` created in {target_channel.mention}.",
        ephemeral=True,
    )


@tree.command(name="polls", description="List active SDAC polls")
@app_commands.guild_only()
async def polls(interaction):
    with closing(connect_db()) as connection:
        rows = connection.execute("""
            SELECT id, question, options_json, status
            FROM polls
            WHERE guild_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 10
        """, (str(interaction.guild_id),)).fetchall()
    if not rows:
        await interaction.response.send_message("No polls found.", ephemeral=True)
        return
    lines = []
    for row in rows:
        status = row["status"] or "active"
        lines.append(f"`{row['id']}` [{status}] {row['question']}")
    await interaction.response.send_message("\n".join(lines), ephemeral=True)


@tree.command(name="votepoll", description="Vote in an SDAC poll")
@app_commands.guild_only()
@app_commands.describe(poll_id="Poll ID", option_number="Option number from the poll")
async def votepoll(
    interaction,
    poll_id: int,
    option_number: app_commands.Range[int, 1, 10],
):
    with database() as connection:
        poll = connection.execute("""
            SELECT *
            FROM polls
            WHERE id = ? AND guild_id = ?
            LIMIT 1
        """, (poll_id, str(interaction.guild_id))).fetchone()
        if not poll:
            await interaction.response.send_message("Poll not found on this server.", ephemeral=True)
            return
        if (poll["status"] or "active") != "active":
            await interaction.response.send_message("That poll is closed.", ephemeral=True)
            return
        options = json.loads(poll["options_json"] or "[]")
        option_index = int(option_number) - 1
        if option_index < 0 or option_index >= len(options):
            await interaction.response.send_message("That option number is not valid for this poll.", ephemeral=True)
            return
        now = utc_now_iso()
        connection.execute("""
            INSERT INTO poll_votes (
                poll_id, user_id, username, option_index, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(poll_id, user_id) DO UPDATE SET
                username = excluded.username,
                option_index = excluded.option_index,
                updated_at = excluded.updated_at
        """, (
            poll_id,
            str(interaction.user.id),
            str(interaction.user),
            option_index,
            now,
            now,
        ))
        counts = poll_vote_counts(connection, poll_id)
    await interaction.response.send_message(
        f"Vote saved for poll `{poll_id}`: **{options[option_index]}**",
        ephemeral=True,
    )
    if poll["channel_id"] and poll["message_id"]:
        try:
            channel = bot.get_channel(int(poll["channel_id"])) or await bot.fetch_channel(int(poll["channel_id"]))
            message = await channel.fetch_message(int(poll["message_id"]))
            await message.edit(embed=poll_embed(poll_id, poll["question"], options, counts, poll["status"] or "active"))
        except (discord.DiscordException, ValueError):
            pass


@tree.command(name="closepoll", description="Close an SDAC poll")
@app_commands.guild_only()
@app_commands.describe(poll_id="Poll ID to close")
async def closepoll(interaction, poll_id: int):
    if not await require_admin(interaction):
        return
    with database() as connection:
        poll = connection.execute("""
            SELECT *
            FROM polls
            WHERE id = ? AND guild_id = ?
            LIMIT 1
        """, (poll_id, str(interaction.guild_id))).fetchone()
        if not poll:
            await interaction.response.send_message("Poll not found on this server.", ephemeral=True)
            return
        connection.execute(
            "UPDATE polls SET status = 'closed' WHERE id = ?",
            (poll_id,),
        )
        options = json.loads(poll["options_json"] or "[]")
        counts = poll_vote_counts(connection, poll_id)
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "discord_close_poll",
            interaction.user.id,
            interaction.user,
            "poll",
            poll_id,
            "Closed poll.",
        )
    await interaction.response.send_message(
        f"Poll `{poll_id}` closed.\n{poll_results_text(options, counts)}",
        ephemeral=True,
    )



@tree.command(name="setadminrole", description="Allow a role to manage Sana-Chan")
@app_commands.guild_only()
@app_commands.describe(role="Role that can manage Sana-Chan without Administrator")
async def setadminrole(interaction, role: discord.Role):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    role_ids = {
        str(role_id)
        for role_id in guild_config.get("admin_role_ids", [])
        if str(role_id).strip()
    }
    role_ids.add(str(role.id))
    guild_config["admin_role_ids"] = sorted(role_ids)
    save_config(config)
    audit_interaction(
        interaction,
        "set_admin_role",
        "role",
        role.id,
        f"Added Sana-Chan admin role {role.name}.",
    )
    await interaction.response.send_message(
        f"{role.mention} can now manage Sana-Chan.",
        ephemeral=True,
    )


@tree.command(name="removeadminrole", description="Remove a Sana-Chan admin role")
@app_commands.guild_only()
@app_commands.describe(role="Role to remove from Sana-Chan admin access")
async def removeadminrole(interaction, role: discord.Role):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    role_ids = [
        str(role_id)
        for role_id in guild_config.get("admin_role_ids", [])
        if str(role_id) != str(role.id)
    ]
    guild_config["admin_role_ids"] = role_ids
    save_config(config)
    audit_interaction(
        interaction,
        "remove_admin_role",
        "role",
        role.id,
        f"Removed SDAC admin role {role.name}.",
    )
    await interaction.response.send_message(
        f"{role.mention} can no longer manage Sana-Chan through its role.",
        ephemeral=True,
    )


@tree.command(name="setgamesummarychannel", description="Set guessing game summary channel")
@app_commands.guild_only()
async def setgamesummarychannel(interaction, channel: discord.TextChannel):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["game_summary_channel"] = channel.id
    save_config(config)
    audit_interaction(
        interaction,
        "set_game_summary_channel",
        "channel",
        channel.id,
        f"Game summaries set to {channel.id}.",
    )
    await interaction.response.send_message(
        f"Guessing game summaries will post in {channel.mention}.",
        ephemeral=True,
    )


@tree.command(name="cleargamesummarychannel", description="Use game channel for summaries")
@app_commands.guild_only()
async def cleargamesummarychannel(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["game_summary_channel"] = None
    save_config(config)
    audit_interaction(
        interaction,
        "clear_game_summary_channel",
        "channel",
        "",
        "Game summaries will post in the game channel.",
    )
    await interaction.response.send_message(
        "Guessing game summaries will post in the game channel.",
        ephemeral=True,
    )


@tree.command(name="seterrorchannel", description="Set SDAC error notification channel")
@app_commands.guild_only()
async def seterrorchannel(interaction, channel: discord.TextChannel):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["error_channel"] = channel.id
    save_config(config)
    audit_interaction(
        interaction,
        "set_error_channel",
        "channel",
        channel.id,
        f"Error channel set to {channel.id}.",
    )
    await interaction.response.send_message(
        f"SDAC error notifications will use {channel.mention}.",
        ephemeral=True,
    )


@tree.command(name="clearerrorchannel", description="Clear SDAC error notification channel")
@app_commands.guild_only()
async def clearerrorchannel(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["error_channel"] = None
    save_config(config)
    audit_interaction(
        interaction,
        "clear_error_channel",
        "channel",
        "",
        "Error channel cleared.",
    )
    await interaction.response.send_message(
        "SDAC error channel cleared.",
        ephemeral=True,
    )
