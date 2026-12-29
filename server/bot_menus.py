# Part of bot.py: command help, the /sana hub and its submenus, and the buttons, menus and forms
# for community posting, daily quotes, anime profiles, submission setup and
# guessing-game scheduling.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

def command_help_chunks(title, commands, intro=""):
    lines = [f"**{title}**"]
    if intro:
        lines.append(intro)
    for command, description in commands:
        lines.append(f"- `{command}` - {description}")
    chunks = []
    current = ""
    for line in lines:
        next_value = f"{current}\n{line}" if current else line
        if len(next_value) > 1900 and current:
            chunks.append(current)
            current = line
        else:
            current = next_value
    if current:
        chunks.append(current)
    return chunks


async def send_command_help(interaction, title, commands, intro=""):
    chunks = command_help_chunks(title, commands, intro)
    if not chunks:
        chunks = [f"**{title}**\nNo commands are listed."]
    await interaction.response.send_message(chunks[0], ephemeral=True)
    for chunk in chunks[1:]:
        await interaction.followup.send(chunk, ephemeral=True)


class CommandHelpSelect(discord.ui.Select):
    def __init__(self, groups):
        self.groups = groups
        options = [
            discord.SelectOption(label=label[:100], value=label)
            for label in groups
        ]
        super().__init__(
            placeholder="Choose a command category",
            min_values=1,
            max_values=1,
            options=options[:25],
        )

    async def callback(self, interaction):
        label = self.values[0]
        commands = self.groups.get(label, [])
        chunks = command_help_chunks(label, commands)
        await interaction.response.edit_message(content=chunks[0], view=self.view)
        for chunk in chunks[1:]:
            await interaction.followup.send(chunk, ephemeral=True)


class CommandHelpView(discord.ui.View):
    def __init__(self, groups):
        super().__init__(timeout=300)
        self.add_item(CommandHelpSelect(groups))


async def send_command_help_menu(interaction, title, groups, intro=""):
    first_label = next(iter(groups))
    chunks = command_help_chunks(title, groups[first_label], intro)
    await interaction.response.send_message(
        chunks[0],
        view=CommandHelpView(groups),
        ephemeral=True,
    )
    for chunk in chunks[1:]:
        await interaction.followup.send(chunk, ephemeral=True)


SDAC_HUB_USER_OPTIONS = [
    ("submit", "Submit Media", "Start the existing guided submission flow."),
    ("events", "Events", "View or submit Events and Meetups."),
    ("quotes", "Quotes", "Submit a quote or view an approved quote."),
    ("guess", "Guessing Games", "See the small set of guessing actions users need."),
    ("anime", "Anime Profile", "Save, view, or import anime profile data."),
    ("public_help", "User Help", "Browse user commands by category."),
]

SDAC_HUB_ADMIN_OPTIONS = [
    ("setup", "Setup", "Open setup, status, tests, and diagnostics."),
    ("submission_admin", "Submissions", "Set submit channel, create categories, and open or pause submissions."),
    ("backup", "Backups", "See the short backup setup path."),
    ("moderation", "Moderation", "See approval and moderation setup shortcuts."),
    ("games", "Games", "Create, schedule, inspect, or cancel guessing games."),
    ("admin_help", "Admin Help", "Browse advanced admin commands by category."),
]



def sdac_hub_content(is_admin=False, notice=""):
    lines = [
        "**Sana-Chan Control Center**",
        "Use the buttons below instead of memorizing individual commands.",
    ]
    if notice:
        lines.extend(["", notice])
    lines.extend([
        "",
        "**Common user paths**",
        "- Submit media: guided upload and category lookup.",
        "- Events and Meetups: browse approved posts or submit one for admin review.",
        "- Guessing games: answer, hint, and active-game lookup.",
        "- Anime profile: save, view, import from MyAnimeList, or list activities.",
    ])
    if is_admin:
        lines.extend([
            "",
            "**Admin paths**",
            "- Setup: wizard, status, tests, and diagnostics.",
            "- Backups: provider guide, target setup, test backup, and status.",
            "- Moderation: approval, filters, reasons, and permission checks.",
            "- Games: create, start, schedule, inspect, and cancel guessing games.",
        ])
    return "\n".join(lines)[:1900]


def sdac_submenu_content(section_key, notice=""):
    submenu = SDAC_SUBMENUS.get(section_key, {})
    title = submenu.get("title", "Sana-Chan")
    lines = [f"**{title}**", "Choose one action below. This submenu only shows actions for this section."]
    if notice:
        lines.extend(["", notice])
    return "\n".join(lines)[:1900]


class SDACHubSelect(discord.ui.Select):
    def __init__(self, is_admin):
        self.is_admin = bool(is_admin)
        options = [
            discord.SelectOption(label=label, value=value, description=description[:100])
            for value, label, description in SDAC_HUB_USER_OPTIONS
        ]
        if is_admin:
            options.extend(
                discord.SelectOption(label=label, value=value, description=description[:100])
                for value, label, description in SDAC_HUB_ADMIN_OPTIONS
            )
        super().__init__(
            placeholder="Choose a section",
            min_values=1,
            max_values=1,
            options=options[:25],
        )

    async def callback(self, interaction):
        action = self.values[0]
        if action in SDAC_SUBMENUS and await handle_sana_instant_action(interaction, action, self.is_admin, action):
            return
        if action == "refresh_home":
            await interaction.response.edit_message(
                content=sdac_hub_content(self.is_admin, "Refreshed just now."),
                view=SDACHubView(self.is_admin),
            )
            return
        if action == "public_help":
            await interaction.response.edit_message(
                content=(
                    "**Main Sana-Chan Commands**\n"
                    "- `/sana` opens this mobile-friendly control panel\n"
                    "- `/submit` starts guided media submission\n"
                    "- `/guess answer` answers an active guessing game\n"
                    "- `/hint` shows the active game hint"
                ),
                view=self.view,
            )
            return
        if action == "admin_help":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Admin Actions**\n"
                    "Use `/sana` buttons for setup, setup tests, diagnostics, backups, and moderation. "
                    "Set `SANA_SIMPLIFIED_COMMANDS=0` or `SDAC_SIMPLIFIED_COMMANDS=0` before startup only if you need the legacy direct slash commands."
                ),
                view=self.view,
            )
            return
        if action in {"setup", "submission_admin", "backup", "moderation", "games"} and not admin_only(interaction):
            await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
            return
        await interaction.response.edit_message(
            content=sdac_submenu_content(action),
            view=SDACSubmenuView(self.is_admin, action),
        )


def sana_categories_content(guild_id):
    guild_config = get_guild_config(guild_id, create=False)
    submit_channel_id = guild_config.get("submit_channel")
    submit_channel = bot.get_channel(submit_channel_id) if submit_channel_id else None
    timezone_name = guild_config.get("timezone", DEFAULT_GUILD_CONFIG["timezone"])
    lines = [
        "**Sana-Chan Configuration**",
        f"Submit channel: {submit_channel.mention if submit_channel else 'Not set'}",
        f"Timezone: `{timezone_name}`",
        f"Weekly day: {guild_config.get('weekly_top_day', 'sunday').title()}",
        f"Weekly time: {guild_config['daily_top_time_utc']} {timezone_name}",
        f"Approval: {'Enabled' if guild_config['approval_enabled'] else 'Disabled'}",
        "",
    ]
    if not guild_config["categories"]:
        lines.append("No categories are set.")
    else:
        lines.append("**Categories:**")
        for category, channel_id in sorted(guild_config["categories"].items()):
            channel = bot.get_channel(channel_id)
            destination = channel.mention if channel else f"Unknown channel `{channel_id}`"
            lines.append(f"- `{category}` -> {destination}")
    return "\n".join(lines)[:1900]


def active_guess_game_content(interaction, include_answer=False):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        return "Guessing games are currently disabled for this server."
    timezone_info = get_guild_timezone(guild_config)
    with database() as connection:
        game = connection.execute("""
            SELECT *
            FROM guess_games
            WHERE guild_id = ?
              AND channel_id = ?
              AND status = 'active'
            ORDER BY started_at DESC, id DESC
            LIMIT 1
        """, (str(interaction.guild_id), str(interaction.channel_id))).fetchone()
        correct_rows = []
        if game:
            correct_rows = connection.execute("""
                SELECT username, guessed_at
                FROM guess_correct_guesses
                WHERE game_id = ?
                ORDER BY guessed_at ASC
            """, (game["id"],)).fetchall()
    if not game:
        return "There is no active guessing game in this channel."
    started_at = parse_database_datetime(game["started_at"])
    started_display = (
        started_at.astimezone(timezone_info).strftime("%Y-%m-%d %H:%M")
        if started_at else (game["started_at"] or "unknown")
    )
    try:
        hints = json.loads(game["hints_json"] or "[]")
    except (TypeError, json.JSONDecodeError):
        hints = []
    hint_level = int(game["hint_level"] or 0)
    correct_names = [row["username"] for row in correct_rows]
    correct_display = ", ".join(correct_names[:20]) if correct_names else "Nobody"
    if len(correct_names) > 20:
        correct_display += f" and {len(correct_names) - 20} more"
    lines = [
        f"**Active Guessing Game {game['id']}**",
        f"Channel: {channel_display(game['channel_id'])}",
        f"Started by: {game['starter_username']}",
        f"Started: `{started_display}` `{guild_config.get('timezone', 'UTC')}`",
        f"Prompt: {game['prompt_text'] or '(none)'}",
        f"Hints revealed: `{hint_level}` of `{len(hints)}`",
        f"Next auto hint: `{game['next_hint_at'] or 'disabled'}`",
        f"Correct guessers: {correct_display}",
    ]
    if include_answer:
        try:
            aliases = json.loads(game["answer_aliases_json"] or "[]")
        except (TypeError, json.JSONDecodeError):
            aliases = []
        alias_display = ", ".join(alias.get("display", "") for alias in aliases[1:] if alias.get("display")) or "(none)"
        lines.extend([
            f"Answer: `{game['answer_display']}`",
            f"Aliases: {alias_display}",
            f"Hint category: {game['hint_category'] or '(none)'}",
            f"Hint: {format_hint_text_for_display(game['hint_text']) or '(none)'}",
            f"Media: `{game['media_name']}` ({game['media_type']})",
            f"Library item: `{game['library_item_id'] or 'none'}`",
        ])
    return "\n".join(lines)[:1900]


def current_hint_content(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        return "Guessing games are currently disabled for this server."
    with database() as connection:
        game = connection.execute("""
            SELECT hint_text, hint_revealed_at
            FROM guess_games
            WHERE guild_id = ?
              AND channel_id = ?
              AND status = 'active'
            ORDER BY started_at DESC, id DESC
            LIMIT 1
        """, (str(interaction.guild_id), str(interaction.channel_id))).fetchone()
    if not game:
        return "There is no active guessing game in this channel."
    if not game["hint_revealed_at"] or not game["hint_text"]:
        return "No hint has been revealed yet."
    return f"**Hint:** {format_hint_text_for_display(game['hint_text'])}"


async def handle_sana_instant_action(interaction, action, is_admin, section_key):
    if action == "submit_categories":
        await interaction.response.edit_message(
            content=sana_categories_content(interaction.guild_id),
            view=SDACSubmenuView(is_admin, section_key),
        )
        return True
    if action == "guess_hint":
        await interaction.response.edit_message(
            content=current_hint_content(interaction),
            view=SDACSubmenuView(is_admin, section_key),
        )
        return True
    if action == "guess_active":
        await interaction.response.edit_message(
            content=active_guess_game_content(interaction, include_answer=False),
            view=SDACSubmenuView(is_admin, section_key),
        )
        return True
    if action == "games_active":
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can inspect active game details.", ephemeral=True)
            return True
        await interaction.response.edit_message(
            content=active_guess_game_content(interaction, include_answer=True),
            view=SDACSubmenuView(is_admin, section_key),
        )
        return True
    if action == "moderation_permissions":
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
            return True
        # Discord may have to be asked about each channel, so answer first.
        await interaction.response.defer()
        await interaction.edit_original_response(
            content=await permission_check_message(interaction.guild, get_guild_config(interaction.guild_id, create=False)),
            view=SDACSubmenuView(is_admin, section_key),
        )
        return True
    return False


def submission_admin_panel_content(guild_id, guild=None, notice=""):
    guild_config = get_guild_config(guild_id, create=False)
    submit_channel_id = guild_config.get("submit_channel")
    submit_channel = guild.get_channel(int(submit_channel_id)) if guild and submit_channel_id else None
    submit_label = submit_channel.mention if submit_channel else (f"Unknown channel `{submit_channel_id}`" if submit_channel_id else "Not set")
    paused = bool(guild_config.get("emergency_paused"))
    reason = (guild_config.get("emergency_reason") or "No reason provided.") if paused else ""
    categories = guild_config.get("categories") or {}
    category_lines = []
    for category, channel_id in sorted(categories.items()):
        channel = guild.get_channel(int(channel_id)) if guild and channel_id else None
        destination = channel.mention if channel else f"Unknown channel `{channel_id}`"
        category_lines.append(f"- `{category}` -> {destination}")
    if not category_lines:
        category_lines.append("- No repost categories are configured yet.")

    lines = [
        "**Submission Setup**",
        "Use these controls to manage the submission channel, repost categories, and whether users can submit right now.",
        "",
        f"Submit channel: {submit_label}",
        f"Status: {'Paused' if paused else 'Open'}",
    ]
    if paused:
        lines.append(f"Pause reason: {reason}")
    if notice:
        lines.extend(["", notice])
    lines.extend(["", "**Categories**"])
    lines.extend(category_lines[:12])
    if len(category_lines) > 12:
        lines.append(f"- ...and {len(category_lines) - 12} more.")
    return "\n".join(lines)[:1900]


async def set_submission_pause_from_sana(interaction, paused, reason="", *, edit_message=True):
    if not admin_only(interaction):
        await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
        return
    reason = (reason or "").strip()[:300]
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["emergency_paused"] = bool(paused)
    guild_config["emergency_reason"] = reason if paused else ""
    save_config(config)
    audit_interaction(
        interaction,
        "sana_submission_pause" if paused else "sana_submission_open",
        "guild",
        interaction.guild_id,
        reason or ("Paused submissions from /sana." if paused else "Opened submissions from /sana."),
    )
    notice = (
        f"Submissions are paused. Reason: {reason or 'No reason provided.'}"
        if paused
        else "Submissions are open again."
    )
    if edit_message:
        await interaction.response.edit_message(
            content=submission_admin_panel_content(interaction.guild_id, interaction.guild, notice),
            view=SubmissionSetupView(True, interaction.user.id),
        )
    else:
        await interaction.response.send_message(notice, ephemeral=True)


async def handle_sana_submission_admin_action(interaction, action, is_admin, section_key):
    if not str(action or "").startswith("submission_"):
        return False
    if not admin_only(interaction):
        await interaction.response.send_message("Only admins can use submission setup controls.", ephemeral=True)
        return True
    if action == "submission_setup_panel":
        await interaction.response.edit_message(
            content=submission_admin_panel_content(interaction.guild_id, interaction.guild),
            view=SubmissionSetupView(is_admin, interaction.user.id),
        )
        return True
    if action == "submission_set_channel":
        await interaction.response.edit_message(
            content="**Set Submit Channel**\nChoose the channel where users should run `/submit`.",
            view=SubmissionChannelOnlyView(is_admin, interaction.user.id),
        )
        return True
    if action == "submission_create_category":
        await interaction.response.edit_message(
            content="**Create Category**\nChoose the repost destination channel. Sana-Chan will ask for the category name next.",
            view=SubmissionCategoryOnlyView(is_admin, interaction.user.id),
        )
        return True
    if action == "submission_open":
        await set_submission_pause_from_sana(interaction, False)
        return True
    if action == "submission_pause":
        await interaction.response.send_modal(SubmissionPauseReasonModal(interaction.user.id))
        return True
    return False


COMMUNITY_POSTING_EVENT_KEYS = {
    "event": "community_event_approved",
    "meetup": "community_meetup_approved",
}

COMMUNITY_POSTING_LABELS = {
    "event": "Events",
    "meetup": "Meetups",
}


def community_posting_event_key(post_type):
    return COMMUNITY_POSTING_EVENT_KEYS.get(str(post_type or "").strip().lower(), "")


def community_posting_setup_content(post_type="", channel=None, enabled=None, step=1, notice=""):
    lines = [
        "**Events And Meetups Discord Posting**",
        "Set where approved community posts should be announced.",
        "",
        "**Step 1:** choose Events or Meetups.",
        "**Step 2:** choose the Discord channel and whether posting is enabled.",
        "**Step 3:** confirm and save.",
    ]
    if post_type:
        lines.append(f"\nSelected: `{COMMUNITY_POSTING_LABELS.get(post_type, post_type.title())}`")
    if channel:
        lines.append(f"Channel: {channel.mention}")
    if enabled is not None:
        lines.append(f"Posting: `{'enabled' if enabled else 'disabled'}`")
    if notice:
        lines.extend(["", notice])
    return "\n".join(lines)[:1900]


async def save_community_posting_route(interaction, post_type, channel, enabled):
    event_key = community_posting_event_key(post_type)
    if not event_key:
        return "Choose Events or Meetups first."
    if enabled and channel is None:
        return "Choose a channel before enabling Discord posts."
    now = utc_now_iso()
    with database() as connection:
        connection.execute("""
            INSERT INTO admin_notifications (
                guild_id, event_key, channel_id, enabled, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, event_key) DO UPDATE SET
                channel_id = excluded.channel_id,
                enabled = excluded.enabled,
                updated_at = excluded.updated_at
        """, (
            str(interaction.guild_id),
            event_key,
            str(channel.id) if channel else "",
            1 if enabled else 0,
            now,
            now,
        ))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "set_community_posting_route",
            interaction.user.id,
            interaction.user,
            "notification",
            event_key,
            f"{event_key} -> {channel.id if channel else 'disabled'}; enabled={enabled}.",
        )
    if enabled:
        return f"Approved {COMMUNITY_POSTING_LABELS[post_type]} will post to {channel.mention}."
    return f"Approved {COMMUNITY_POSTING_LABELS[post_type]} will not post to Discord."


class CommunityPostingKindSelect(discord.ui.Select):
    def __init__(self, owner_id):
        options = [
            discord.SelectOption(label="Events", value="event", description="Announcements for approved community Events."),
            discord.SelectOption(label="Meetups", value="meetup", description="Announcements for approved community Meetups."),
        ]
        super().__init__(placeholder="Step 1: choose Events or Meetups", min_values=1, max_values=1, options=options, row=0)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can configure community posting.", ephemeral=True)
            return
        post_type = self.values[0]
        await interaction.response.edit_message(
            content=community_posting_setup_content(post_type, step=2),
            view=CommunityPostingSetupView(self.owner_id, post_type),
        )


class CommunityPostingChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id, post_type, selected_channel_id=None):
        super().__init__(placeholder="Step 2: choose the announcement channel", min_values=1, max_values=1, channel_types=[discord.ChannelType.text], row=0)
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.selected_channel_id = int(selected_channel_id) if selected_channel_id else None

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can configure community posting.", ephemeral=True)
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message("Choose a normal text channel Sana-Chan can view.", ephemeral=True)
            return
        await interaction.response.edit_message(
            content=community_posting_setup_content(self.post_type, channel=channel, step=2, notice="Now choose whether approved posts should be sent there."),
            view=CommunityPostingSetupView(self.owner_id, self.post_type, channel.id),
        )


class CommunityPostingModeButton(discord.ui.Button):
    def __init__(self, owner_id, post_type, channel_id, enabled):
        label = "Post Messages" if enabled else "Do Not Post"
        style = discord.ButtonStyle.primary if enabled else discord.ButtonStyle.secondary
        super().__init__(label=label, style=style, row=2)
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.channel_id = int(channel_id) if channel_id else None
        self.enabled = bool(enabled)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can configure community posting.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if self.channel_id else None
        if self.enabled and channel is None:
            await interaction.response.send_message("Choose a channel before enabling Discord posts.", ephemeral=True)
            return
        await interaction.response.edit_message(
            content=community_posting_setup_content(self.post_type, channel=channel, enabled=self.enabled, step=3, notice="Confirm to save this route."),
            view=CommunityPostingConfirmView(self.owner_id, self.post_type, self.channel_id, self.enabled),
        )


class CommunityPostingConfirmButton(discord.ui.Button):
    def __init__(self, owner_id, post_type, channel_id, enabled):
        super().__init__(label="Confirm", style=discord.ButtonStyle.primary, row=0)
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.channel_id = int(channel_id) if channel_id else None
        self.enabled = bool(enabled)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can configure community posting.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if self.channel_id else None
        result = await save_community_posting_route(interaction, self.post_type, channel, self.enabled)
        await interaction.response.edit_message(
            content=community_posting_setup_content(self.post_type, channel=channel, enabled=self.enabled, step=3, notice=result),
            view=SDACSubmenuView(True, "events"),
        )


class CommunityPostingBackButton(discord.ui.Button):
    def __init__(self, owner_id, post_type="", channel_id=None):
        super().__init__(label="Back", style=discord.ButtonStyle.secondary, row=3)
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.channel_id = int(channel_id) if channel_id else None

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if self.post_type:
            await interaction.response.edit_message(
                content=community_posting_setup_content(self.post_type, step=2),
                view=CommunityPostingSetupView(self.owner_id, self.post_type, self.channel_id),
            )
            return
        await interaction.response.edit_message(
            content=community_posting_setup_content(step=1),
            view=CommunityPostingSetupView(self.owner_id),
        )


class CommunityPostingSetupView(discord.ui.View):
    def __init__(self, owner_id, post_type="", channel_id=None):
        super().__init__(timeout=300)
        self.owner_id = int(owner_id)
        self.post_type = post_type
        self.channel_id = int(channel_id) if channel_id else None
        if not post_type:
            self.add_item(CommunityPostingKindSelect(owner_id))
        else:
            self.add_item(CommunityPostingChannelSelect(owner_id, post_type, self.channel_id))
            self.add_item(ChannelIdButton("Use Channel ID", owner_id, "community_posting", row=1, post_type=post_type))
            self.add_item(CommunityPostingModeButton(owner_id, post_type, self.channel_id, True))
            self.add_item(CommunityPostingModeButton(owner_id, post_type, self.channel_id, False))
            self.add_item(CommunityPostingBackButton(owner_id))
        self.add_item(SDACBackButton(True))


class CommunityPostingConfirmView(discord.ui.View):
    def __init__(self, owner_id, post_type, channel_id, enabled):
        super().__init__(timeout=300)
        self.add_item(CommunityPostingConfirmButton(owner_id, post_type, channel_id, enabled))
        self.add_item(CommunityPostingBackButton(owner_id, post_type, channel_id))
        self.add_item(SDACBackButton(True))


async def handle_sana_events_action(interaction, action, is_admin, section_key):
    if action != "events_posting_setup":
        return False
    if not admin_only(interaction):
        await interaction.response.send_message("Only admins can configure community posting.", ephemeral=True)
        return True
    await interaction.response.edit_message(
        content=community_posting_setup_content(step=1),
        view=CommunityPostingSetupView(interaction.user.id),
    )
    return True



def quote_queue_content(guild_id, notice=""):
    with database() as connection:
        rows = connection.execute("""
            SELECT id, quote_text, speaker, category, source_text,
                   submitter_name, created_at
            FROM community_quotes
            WHERE guild_id = ? AND status = 'pending'
            ORDER BY id ASC
            LIMIT 10
        """, (str(guild_id),)).fetchall()
    lines = ["**Quote Approval Queue**"]
    if notice:
        lines.extend([notice, ""])
    if not rows:
        lines.append("No quotes are waiting for approval.")
    for row in rows:
        quote_text = str(row["quote_text"] or "").replace("\n", " ").strip()
        if len(quote_text) > 180:
            quote_text = quote_text[:177] + "..."
        lines.append(
            f"`#{row['id']}` “{quote_text}” — **{row['speaker']}** "
            f"[{row['category'] or 'Community'}] "
            f"(submitted by {row['submitter_name'] or 'unknown'})"
        )
        if row["source_text"]:
            lines.append(f"Source: {row['source_text']}")
    lines.append("\nUse **Approve Or Reject** and enter the quote ID.")
    return "\n".join(lines)[:1900]


def approved_quote_content(guild_id):
    with database() as connection:
        row = connection.execute("""
            SELECT id, quote_text, speaker, category, source_text, context_text
            FROM community_quotes
            WHERE guild_id = ? AND status = 'approved'
            ORDER BY RANDOM()
            LIMIT 1
        """, (str(guild_id),)).fetchone()
    if not row:
        return "**Community Quotes**\nNo approved quotes are available yet."
    return f"**Community Quote `#{row['id']}`**\n{quote_display_text(row)}"


def quote_setup_content(guild_id, guild=None, notice=""):
    guild_config = get_guild_config(guild_id, create=False)
    channel_id = guild_config.get("quote_channel")
    channel = guild.get_channel(int(channel_id)) if guild and channel_id else None
    channel_label = channel.mention if channel else (f"`{channel_id}`" if channel_id else "Not set")
    lines = [
        "**Daily Quote Setup**",
        f"Channel: {channel_label}",
        f"Daily time: `{guild_config.get('quote_time_local', '09:00')}` {guild_config.get('timezone', 'UTC')}",
        "",
        "Choose a channel below, use **Channel ID** as a fallback, and set the local posting time.",
    ]
    if notice:
        lines.extend(["", notice])
    return "\n".join(lines)[:1900]


def save_quote_channel(interaction, channel):
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["quote_channel"] = channel.id
    save_config(config)
    audit_interaction(
        interaction,
        "set_daily_quote_channel",
        "channel",
        channel.id,
        "Set the daily approved quote channel.",
    )


def quote_submitter_dm_text(row, status, review_notes=""):
    status = str(status or "").strip().casefold()
    if status == "submitted":
        heading = f"Sana-Chan received community quote #{row['id']}."
        status_line = "Status: Pending admin review"
    else:
        heading = f"Community quote #{row['id']} was {status}."
        status_line = f"Status: {status.title()}"
    lines = [heading, status_line, quote_display_text(row)]
    if review_notes:
        lines.append(f"Reviewer note: {str(review_notes).strip()[:500]}")
    lines.append(f"Track your quotes: {DASHBOARD_BASE_URL}/quotes#my-quotes")
    return "\n".join(lines)[:1900]


async def send_quote_submitter_dm(client, row, status, review_notes=""):
    user_id = str(row["submitter_user_id"] or "").strip()
    if not user_id.isdigit():
        return False
    with database() as connection:
        preference = connection.execute(
            """
            SELECT notify_discord
            FROM dashboard_admin_users
            WHERE discord_user_id = ? AND disabled = 0
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()
    if preference and not int(preference["notify_discord"] or 0):
        return False
    try:
        user = client.get_user(int(user_id)) or await client.fetch_user(int(user_id))
        await user.send(quote_submitter_dm_text(row, status, review_notes))
        return True
    except (discord.Forbidden, discord.HTTPException, discord.NotFound):
        return False


class QuoteSubmissionModal(discord.ui.Modal, title="Submit A Quote"):
    quote_input = discord.ui.TextInput(
        label="Quote",
        placeholder="Enter the quote exactly as it should appear",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=1000,
    )
    speaker_input = discord.ui.TextInput(
        label="Who said it?",
        placeholder="Person or character name",
        required=True,
        max_length=160,
    )
    category_input = discord.ui.TextInput(
        label="Category",
        placeholder="Community, Funny, Inspirational, Anime...",
        required=False,
        max_length=40,
    )
    source_input = discord.ui.TextInput(
        label="Source",
        placeholder="Episode, event, stream, or conversation",
        required=False,
        max_length=200,
    )
    context_input = discord.ui.TextInput(
        label="Context",
        placeholder="Optional context for reviewers",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=500,
    )

    async def on_submit(self, interaction):
        quote_text = str(self.quote_input.value or "").strip()
        speaker = str(self.speaker_input.value or "").strip()
        if not quote_text or not speaker:
            await interaction.response.send_message("The quote and speaker are required.", ephemeral=True)
            return
        category = normalized_quote_category(self.category_input.value)
        source_text = str(self.source_input.value or "").strip()[:200]
        context_text = str(self.context_input.value or "").strip()[:500]
        normalized_hash = quote_fingerprint(quote_text, speaker)
        now = utc_now_iso()
        with database() as connection:
            duplicate = find_duplicate_quote(connection, interaction.guild_id, normalized_hash)
            if duplicate:
                await interaction.response.send_message(
                    f"That quote is already {duplicate['status']} as quote `#{duplicate['id']}`.",
                    ephemeral=True,
                )
                return
            cursor = connection.execute("""
                INSERT INTO community_quotes (
                    guild_id, quote_text, speaker, status,
                    submitter_user_id, submitter_name, source_text, context_text,
                    category, normalized_hash, created_at, updated_at
                )
                VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(interaction.guild_id),
                quote_text,
                speaker,
                str(interaction.user.id),
                str(interaction.user),
                source_text,
                context_text,
                category,
                normalized_hash,
                now,
                now,
            ))
            quote_id = int(cursor.lastrowid)
            submitted_row = connection.execute(
                "SELECT * FROM community_quotes WHERE id = ?",
                (quote_id,),
            ).fetchone()
        await interaction.response.send_message(
            f"Quote `#{quote_id}` was submitted for admin approval.",
            ephemeral=True,
        )
        await send_quote_submitter_dm(interaction.client, submitted_row, "submitted")


class QuoteReviewModal(discord.ui.Modal, title="Review A Quote"):
    quote_id_input = discord.ui.TextInput(label="Quote ID", placeholder="123", required=True, max_length=12)
    decision_input = discord.ui.TextInput(label="Decision", placeholder="approve or reject", required=True, max_length=12)
    notes_input = discord.ui.TextInput(
        label="Review notes (optional)",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=500,
    )

    async def on_submit(self, interaction):
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can review quotes.", ephemeral=True)
            return
        raw_id = str(self.quote_id_input.value or "").strip().lstrip("#")
        decision = str(self.decision_input.value or "").strip().casefold()
        if not raw_id.isdigit() or decision not in {"approve", "approved", "reject", "rejected"}:
            await interaction.response.send_message(
                "Enter a numeric quote ID and use `approve` or `reject`.",
                ephemeral=True,
            )
            return
        status = "approved" if decision.startswith("approve") else "rejected"
        now = utc_now_iso()
        with database() as connection:
            row = connection.execute("""
                SELECT *
                FROM community_quotes
                WHERE id = ? AND guild_id = ? AND status = 'pending'
            """, (int(raw_id), str(interaction.guild_id))).fetchone()
            if not row:
                await interaction.response.send_message(
                    "That pending quote was not found in this server.",
                    ephemeral=True,
                )
                return
            connection.execute("""
                UPDATE community_quotes
                SET status = ?, reviewed_at = ?, reviewed_by = ?,
                    review_notes = ?, updated_at = ?
                WHERE id = ? AND guild_id = ?
            """, (
                status,
                now,
                str(interaction.user),
                str(self.notes_input.value or "").strip(),
                now,
                int(raw_id),
                str(interaction.guild_id),
            ))
            add_admin_audit_log(
                connection,
                interaction.guild_id,
                f"{status}_community_quote",
                interaction.user.id,
                interaction.user,
                "community_quote",
                raw_id,
                str(self.notes_input.value or "").strip(),
            )
        await interaction.response.send_message(f"Quote `#{raw_id}` is now **{status}**.", ephemeral=True)
        await send_quote_submitter_dm(
            interaction.client,
            row,
            status,
            str(self.notes_input.value or "").strip(),
        )


class QuoteChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id):
        super().__init__(
            placeholder="Choose the daily quote channel",
            min_values=1,
            max_values=1,
            channel_types=[discord.ChannelType.text],
            row=0,
        )
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id or not admin_only(interaction):
            await interaction.response.send_message("Only the admin who opened this setup can use it.", ephemeral=True)
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message("Choose a text channel Sana-Chan can view.", ephemeral=True)
            return
        save_quote_channel(interaction, channel)
        await interaction.response.edit_message(
            content=quote_setup_content(interaction.guild_id, interaction.guild, f"Daily quotes will post to {channel.mention}."),
            view=QuoteSetupView(self.owner_id),
        )


class QuoteChannelIdModal(discord.ui.Modal, title="Daily Quote Channel ID"):
    channel_id_input = discord.ui.TextInput(
        label="Channel ID or mention",
        placeholder="123456789012345678 or #channel",
        required=True,
        max_length=40,
    )

    def __init__(self, owner_id):
        super().__init__()
        self.owner_id = int(owner_id)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id or not admin_only(interaction):
            await interaction.response.send_message("Only the admin who opened this setup can use it.", ephemeral=True)
            return
        channel = await resolve_text_channel_by_id(interaction.guild, self.channel_id_input.value)
        if channel is None:
            await interaction.response.send_message(
                "I could not access that channel ID. Check the ID and Sana-Chan's View Channel permission.",
                ephemeral=True,
            )
            return
        save_quote_channel(interaction, channel)
        await interaction.response.edit_message(
            content=quote_setup_content(interaction.guild_id, interaction.guild, f"Daily quotes will post to {channel.mention}."),
            view=QuoteSetupView(self.owner_id),
        )


class QuoteScheduleModal(discord.ui.Modal, title="Daily Quote Time"):
    time_input = discord.ui.TextInput(
        label="Local time (24-hour HH:MM)",
        placeholder="09:00",
        required=True,
        max_length=5,
    )

    def __init__(self, owner_id, current_time):
        super().__init__()
        self.owner_id = int(owner_id)
        self.time_input.default = str(current_time or "09:00")

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id or not admin_only(interaction):
            await interaction.response.send_message("Only the admin who opened this setup can use it.", ephemeral=True)
            return
        raw_time = str(self.time_input.value or "").strip()
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", raw_time):
            await interaction.response.send_message("Use a valid 24-hour time such as `09:00` or `18:30`.", ephemeral=True)
            return
        guild_config = get_guild_config(interaction.guild_id)
        guild_config["quote_time_local"] = raw_time
        save_config(config)
        audit_interaction(
            interaction,
            "set_daily_quote_time",
            "guild",
            interaction.guild_id,
            f"Daily quote time set to {raw_time} {guild_config.get('timezone', 'UTC')}.",
        )
        await interaction.response.edit_message(
            content=quote_setup_content(interaction.guild_id, interaction.guild, f"Daily quote time saved as `{raw_time}`."),
            view=QuoteSetupView(self.owner_id),
        )


class QuoteChannelIdButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Channel ID", style=discord.ButtonStyle.secondary, row=1)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        await interaction.response.send_modal(QuoteChannelIdModal(self.owner_id))


class QuoteScheduleButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Posting Time", style=discord.ButtonStyle.secondary, row=1)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        guild_config = get_guild_config(interaction.guild_id, create=False)
        await interaction.response.send_modal(
            QuoteScheduleModal(self.owner_id, guild_config.get("quote_time_local", "09:00"))
        )


class QuoteDisableButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Disable Daily Quote", style=discord.ButtonStyle.danger, row=2)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id or not admin_only(interaction):
            await interaction.response.send_message("Only the admin who opened this setup can use it.", ephemeral=True)
            return
        guild_config = get_guild_config(interaction.guild_id)
        guild_config["quote_channel"] = None
        save_config(config)
        audit_interaction(
            interaction,
            "disable_daily_quote",
            "guild",
            interaction.guild_id,
            "Disabled the daily quote channel.",
        )
        await interaction.response.edit_message(
            content=quote_setup_content(interaction.guild_id, interaction.guild, "Daily quote posting is disabled."),
            view=QuoteSetupView(self.owner_id),
        )


class QuoteSetupView(discord.ui.View):
    def __init__(self, owner_id):
        super().__init__(timeout=300)
        self.add_item(QuoteChannelSelect(owner_id))
        self.add_item(QuoteChannelIdButton(owner_id))
        self.add_item(QuoteScheduleButton(owner_id))
        self.add_item(QuoteDisableButton(owner_id))
        self.add_item(SDACBackButton(True, row=4))


async def handle_sana_quotes_action(interaction, action, is_admin, section_key):
    if not str(action or "").startswith("quote_"):
        return False
    if action == "quote_submit":
        await interaction.response.send_modal(QuoteSubmissionModal())
        return True
    if action == "quote_random":
        await interaction.response.edit_message(
            content=approved_quote_content(interaction.guild_id),
            view=SDACSubmenuView(is_admin, section_key),
        )
        return True
    if not admin_only(interaction):
        await interaction.response.send_message("Only admins can use quote moderation and setup controls.", ephemeral=True)
        return True
    if action == "quote_queue":
        await interaction.response.edit_message(
            content=quote_queue_content(interaction.guild_id),
            view=SDACSubmenuView(True, section_key),
        )
        return True
    if action == "quote_review":
        await interaction.response.send_modal(QuoteReviewModal())
        return True
    if action == "quote_channel_setup":
        await interaction.response.edit_message(
            content=quote_setup_content(interaction.guild_id, interaction.guild),
            view=QuoteSetupView(interaction.user.id),
        )
        return True
    return False


class SDACSubmenuSelect(discord.ui.Select):
    def __init__(self, is_admin, section_key, row=0):
        self.is_admin = bool(is_admin)
        self.section_key = section_key
        submenu = SDAC_SUBMENUS[section_key]
        options = [
            discord.SelectOption(label=label, value=value, description=description[:100])
            for value, label, description in submenu["options"]
        ]
        super().__init__(
            placeholder=submenu.get("placeholder", "Choose an action"),
            min_values=1,
            max_values=1,
            options=options[:25],
            row=row,
        )

    async def callback(self, interaction):
        action = self.values[0]
        if await handle_sana_instant_action(interaction, action, self.is_admin, self.section_key):
            return
        if action == "setup_doctor":
            if await run_sana_doctor_action(interaction, self.is_admin, self.section_key):
                return
        if await handle_sana_submission_admin_action(interaction, action, self.is_admin, self.section_key):
            return
        if await handle_sana_events_action(interaction, action, self.is_admin, self.section_key):
            return
        if await handle_sana_quotes_action(interaction, action, self.is_admin, self.section_key):
            return
        if await handle_sana_anime_action(interaction, action, self.is_admin, self.section_key):
            return
        if action == "setup_wizard":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            guild_config = get_guild_config(interaction.guild_id)
            audit_interaction(
                interaction,
                "open_setup_wizard_from_hub",
                "guild",
                interaction.guild_id,
                "Opened Discord setup wizard from /sana.",
            )
            await interaction.response.edit_message(
                content=setup_wizard_content(guild_config, page=1),
                view=SetupWizardView(interaction.user.id, interaction.guild_id, 1),
            )
            return
        if action == "setup_admin_role":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.send_modal(SetupAdminRoleModal())
            return
        if action == "setup_bot_name":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.send_modal(
                SetupBotNicknameModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "setup_bot_image":
            if not bot_owner_only(interaction):
                await interaction.response.send_message("Only bot owners can change the global bot image.", ephemeral=True)
                return
            await interaction.response.send_modal(
                SetupBotAvatarModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "setup_command_alias":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.send_modal(
                SetupCommandAliasModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "setup_sync_commands":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            guild_config = get_guild_config(interaction.guild_id, create=False)
            synced_global, synced = await sync_public_and_guild_slash_commands(interaction.guild)
            audit_interaction(
                interaction,
                "sync_commands_from_hub",
                "guild",
                interaction.guild_id,
                f"Published {len(synced_global)} global and synced {len(synced)} guild command(s) from /sana.",
            )
            lines = [
                "**Sana-Chan Command Sync**",
                f"Published {len(synced_global)} global command(s) and synced {len(synced)} server command(s).",
            ]
            lines.extend(command_sync_status_lines(interaction.guild, guild_config))
            lines.append("Discord may take a minute to refresh the command picker.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "setup_status":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            guild_config = get_guild_config(interaction.guild_id, create=False)
            await interaction.response.edit_message(
                content=setup_wizard_content(
                    guild_config,
                    page=1,
                    notice="Choose `Open Setup Wizard` in `/sana` to change these settings.",
                ),
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "setup_test":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            guild_config = get_guild_config(interaction.guild_id, create=False)
            lines = await setup_test_lines(interaction.guild, guild_config)
            status, summary = save_setup_test_run(interaction, lines)
            audit_interaction(
                interaction,
                "run_setup_test_from_hub",
                "guild",
                interaction.guild_id,
                f"Ran setup test from /sana: {summary}",
            )
            lines.insert(1, f"Saved result: `{status}`.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "diagnostics":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            lines = await diagnostic_lines(interaction)
            status, summary = save_setup_test_run(interaction, lines)
            audit_interaction(
                interaction,
                "run_diagnostics_from_hub",
                "guild",
                interaction.guild_id,
                f"Ran diagnostics from /sana: {summary}",
            )
            lines.insert(1, f"Saved diagnostic result: `{status}`.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "live_status":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            lines = await live_status_lines(interaction)
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "self_tests":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            lines = await self_test_lines(interaction)
            status, summary = save_setup_test_run(interaction, lines)
            audit_interaction(
                interaction,
                "run_self_tests_from_hub",
                "guild",
                interaction.guild_id,
                f"Ran self tests from /sana: {summary}",
            )
            lines.insert(1, f"Saved self-test result: `{status}`.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "games_set_channel":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can set the guessing channel.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Set Guessing Channel**\n"
                    "Choose the default channel where guessing games should start. "
                    "Start Library Game and Bulk Schedule will offer this saved channel first."
                ),
                view=SetGuessingChannelView(self.is_admin, self.section_key, interaction.user.id),
            )
            return
        if action == "games_start_library":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can start library games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Start Library Game**\n"
                    "Choose the channel where players should guess. After that, Sana-Chan "
                    "will ask for an optional library item ID, category filter, and random mode."
                ),
                view=StartLibraryGameWizardView(self.is_admin, self.section_key, interaction.user.id, interaction.guild_id),
            )
            return
        if action == "games_schedule":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can schedule games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Schedule Game**\n"
                    "Choose the channel where the scheduled game should start. After that, Sana-Chan "
                    "will ask for the start time and optional library filters."
                ),
                view=ScheduleGameWizardView(self.is_admin, interaction.user.id, interaction.guild_id),
            )
            return
        if action == "games_bulk_schedule":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can bulk schedule games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Bulk Schedule Games**\n"
                    "Choose the channel where scheduled games should start. After that, Sana-Chan "
                    "will ask how often to post new questions and optional library filters."
                ),
                view=BulkScheduleGameWizardView(self.is_admin, interaction.user.id, interaction.guild_id),
            )
            return
        if action == "games_cancel_scheduled":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can cancel scheduled games.", ephemeral=True)
                return
            pending_count = count_cancellable_scheduled_games(interaction.guild_id)
            await interaction.response.edit_message(
                content=(
                    "**Cancel Scheduled Games**\n"
                    f"This will cancel `{pending_count}` queued or starting scheduled game(s) for this server. "
                    "Current live games will not be closed."
                ),
                view=CancelScheduledGamesView(self.is_admin, self.section_key, interaction.user.id),
            )
            return
        if action == "games_cancel":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can cancel guessing games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Cancel Game**\n"
                    "This will cancel the active guessing game in this channel without revealing the answer."
                ),
                view=CancelActiveGameView(self.is_admin, self.section_key, interaction.user.id, interaction.channel_id),
            )
            return
        if action == "games_timeout":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can change guessing-game timeout.", ephemeral=True)
                return
            await interaction.response.send_modal(GuessTimeoutModal(interaction.user.id))
            return
        await interaction.response.edit_message(
            content=sdac_submenu_content(self.section_key, SDAC_SUBMENU_DETAILS.get(action, "Action selected.")),
            view=SDACSubmenuView(self.is_admin, self.section_key),
        )


def clean_profile_text(value, limit=500):
    value = re.sub(r"[\r\n\t]+", " ", str(value or ""))
    value = re.sub(r"\s{2,}", " ", value).strip()
    return value[:limit]


def join_profile_titles(titles, fallback="Not set", limit=500):
    cleaned = []
    seen = set()
    for title in titles or []:
        title = clean_profile_text(title, 120)
        key = title.casefold()
        if not title or key in seen:
            continue
        seen.add(key)
        cleaned.append(title)
        text = ", ".join(cleaned)
        if len(text) >= limit:
            break
    return (", ".join(cleaned) or fallback)[:limit]


def save_anime_profile_sections(
    guild_id,
    user_id,
    username,
    anime_favorites="",
    anime_watching="",
    manga_favorites="",
    manga_reading="",
    mal_profile_url="",
    anilist_profile_url="",
    anime_preview_images=None,
    manga_preview_images=None,
    anime_completed="",
    anime_planned="",
    anime_on_hold="",
    manga_completed="",
    manga_planned="",
    manga_on_hold="",
):
    with database() as connection:
        connection.execute("""
            INSERT INTO anime_profiles (
                guild_id, user_id, username, favorites, watching,
                manga_favorites, manga_reading, mal_profile_url, anilist_profile_url,
                anime_preview_images, manga_preview_images, anime_completed,
                anime_planned, anime_on_hold, manga_completed, manga_planned,
                manga_on_hold, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET
                username = excluded.username,
                favorites = excluded.favorites,
                watching = excluded.watching,
                manga_favorites = excluded.manga_favorites,
                manga_reading = excluded.manga_reading,
                mal_profile_url = excluded.mal_profile_url,
                anilist_profile_url = excluded.anilist_profile_url,
                anime_preview_images = excluded.anime_preview_images,
                manga_preview_images = excluded.manga_preview_images,
                anime_completed = excluded.anime_completed,
                anime_planned = excluded.anime_planned,
                anime_on_hold = excluded.anime_on_hold,
                manga_completed = excluded.manga_completed,
                manga_planned = excluded.manga_planned,
                manga_on_hold = excluded.manga_on_hold,
                updated_at = excluded.updated_at
        """, (
            str(guild_id),
            str(user_id),
            str(username),
            clean_profile_text(anime_favorites),
            clean_profile_text(anime_watching),
            clean_profile_text(manga_favorites),
            clean_profile_text(manga_reading),
            clean_profile_text(mal_profile_url, 300),
            clean_profile_text(anilist_profile_url, 300),
            json.dumps(list(anime_preview_images or [])[:3]),
            json.dumps(list(manga_preview_images or [])[:3]),
            clean_profile_text(anime_completed),
            clean_profile_text(anime_planned),
            clean_profile_text(anime_on_hold),
            clean_profile_text(manga_completed),
            clean_profile_text(manga_planned),
            clean_profile_text(manga_on_hold),
            utc_now_iso(),
        ))


def load_anime_profile_row(guild_id, user_id):
    queries = [
        """
            SELECT username, favorites, watching, manga_favorites, manga_reading,
                   mal_profile_url, anilist_profile_url, anime_preview_images,
                   manga_preview_images, anime_completed, anime_planned,
                   anime_on_hold, manga_completed, manga_planned, manga_on_hold,
                   mal_profile_json, anilist_profile_json,
                   updated_at
            FROM anime_profiles
            WHERE guild_id = ? AND user_id = ?
        """,
        """
            SELECT username, favorites, watching, manga_favorites, manga_reading,
                   mal_profile_url, NULL AS anilist_profile_url, anime_preview_images,
                   manga_preview_images, NULL AS anime_completed,
                   NULL AS anime_planned, NULL AS anime_on_hold,
                   NULL AS manga_completed, NULL AS manga_planned,
                   NULL AS manga_on_hold, NULL AS mal_profile_json,
                   NULL AS anilist_profile_json, updated_at
            FROM anime_profiles
            WHERE guild_id = ? AND user_id = ?
        """,
        """
            SELECT username, favorites, watching,
                   NULL AS manga_favorites, NULL AS manga_reading,
                   NULL AS mal_profile_url, NULL AS anilist_profile_url,
                   NULL AS anime_preview_images, NULL AS manga_preview_images,
                   NULL AS anime_completed, NULL AS anime_planned,
                   NULL AS anime_on_hold, NULL AS manga_completed,
                   NULL AS manga_planned, NULL AS manga_on_hold,
                   NULL AS mal_profile_json, NULL AS anilist_profile_json,
                   updated_at
            FROM anime_profiles
            WHERE guild_id = ? AND user_id = ?
        """,
    ]
    last_error = None
    for query in queries:
        try:
            with database() as connection:
                return connection.execute(query, (str(guild_id), str(user_id))).fetchone()
        except Exception as error:
            message = str(error).casefold()
            if not any(marker in message for marker in ("no such column", "does not exist", "undefined column")):
                raise
            last_error = error
    if last_error:
        raise last_error
    return None


def safe_profile_image_list(raw_value):
    if isinstance(raw_value, list):
        values = raw_value
    else:
        try:
            values = json.loads(str(raw_value or "[]"))
        except (TypeError, ValueError, json.JSONDecodeError):
            return []
    if not isinstance(values, list):
        return []
    return [
        str(value)
        for value in values
        if str(value).startswith(("http://", "https://"))
    ][:3]


ANIME_PROFILE_SNAPSHOT_KEYS = (
    "username", "mal_profile_url", "anilist_profile_url",
    "anime_favorites", "anime_watching", "anime_completed",
    "anime_planned", "anime_on_hold", "manga_favorites",
    "manga_reading", "manga_completed", "manga_planned",
    "manga_on_hold", "anime_preview_images", "manga_preview_images",
)


def anime_profile_snapshot(summary, provider):
    snapshot = {
        key: summary.get(key, []) if key.endswith("_images") else str(summary.get(key) or "")
        for key in ANIME_PROFILE_SNAPSHOT_KEYS
    }
    snapshot["provider"] = str(provider or "").casefold()
    snapshot["synced_at"] = utc_now_iso()
    return snapshot


def safe_anime_profile_snapshot(raw_value):
    try:
        value = raw_value if isinstance(raw_value, dict) else json.loads(str(raw_value or "{}"))
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def profile_top_five_text(value):
    return clean_profile_text(value, 500) or "Not set"


def anime_provider_detail_sections(guild_id, user_id, provider):
    row = load_anime_profile_row(guild_id, user_id)
    provider = str(provider or "").casefold()
    provider_name = "MyAnimeList" if provider == "mal" else "AniList"
    snapshot_key = "mal_profile_json" if provider == "mal" else "anilist_profile_json"
    snapshot = safe_anime_profile_snapshot(row[snapshot_key]) if row else {}
    if not snapshot:
        message = (
            f"No separate {provider_name} snapshot has been saved yet. "
            f"Use **Sync {provider_name}** first."
        )
        return message, ""
    url_key = "mal_profile_url" if provider == "mal" else "anilist_profile_url"
    heading = f"**{provider_name}: {snapshot.get('username') or row['username'] or 'Profile'}**"
    if snapshot.get(url_key):
        heading += f"\n{snapshot[url_key]}"
    anime = "\n".join([
        heading,
        "__Anime — top 5 per category__",
        f"Favorites: {profile_top_five_text(snapshot.get('anime_favorites'))}",
        f"Watching: {profile_top_five_text(snapshot.get('anime_watching'))}",
        f"Finished: {profile_top_five_text(snapshot.get('anime_completed'))}",
        f"Planned: {profile_top_five_text(snapshot.get('anime_planned'))}",
        f"On Hold: {profile_top_five_text(snapshot.get('anime_on_hold'))}",
    ])[:1900]
    manga = "\n".join([
        f"**{provider_name} Manga — top 5 per category**",
        f"Favorites: {profile_top_five_text(snapshot.get('manga_favorites'))}",
        f"Reading: {profile_top_five_text(snapshot.get('manga_reading'))}",
        f"Finished: {profile_top_five_text(snapshot.get('manga_completed'))}",
        f"Planned: {profile_top_five_text(snapshot.get('manga_planned'))}",
        f"On Hold: {profile_top_five_text(snapshot.get('manga_on_hold'))}",
        f"Synced: `{snapshot.get('synced_at') or row['updated_at'] or 'unknown'}`",
    ])[:1900]
    return anime, manga


def anime_profile_content_for_member(guild_id, member):
    row = load_anime_profile_row(guild_id, member.id)
    if not row:
        return f"No anime profile found for {member.mention} yet."
    lines = [
        f"**Anime & Manga Profile: {row['username'] or getattr(member, 'display_name', str(member))}**",
    ]
    mal_snapshot = safe_anime_profile_snapshot(row["mal_profile_json"])
    anilist_snapshot = safe_anime_profile_snapshot(row["anilist_profile_json"])
    lines.extend([
        "**MyAnimeList section**",
        (f"Connected: {row['mal_profile_url']}" if row["mal_profile_url"] else "Not connected"),
        "Use **View MAL Details** for Anime and Manga categories." if mal_snapshot else "Use **Sync MyAnimeList** to create this section.",
        "**AniList section**",
        (f"Connected: {row['anilist_profile_url']}" if row["anilist_profile_url"] else "Not connected"),
        "Use **View AniList Details** for Anime and Manga categories." if anilist_snapshot else "Use **Sync AniList** to create this section.",
    ])
    if not mal_snapshot and not anilist_snapshot and any((row["favorites"], row["watching"], row["manga_favorites"], row["manga_reading"])):
        lines.extend([
            "**Legacy / manual profile**",
            f"Anime favorites: {profile_top_five_text(row['favorites'])}",
            f"Watching: {profile_top_five_text(row['watching'])}",
            f"Manga favorites: {profile_top_five_text(row['manga_favorites'])}",
            f"Reading: {profile_top_five_text(row['manga_reading'])}",
        ])
    lines.extend([
        f"Updated: `{row['updated_at'] or 'unknown'}`",
        "Favorites only appear when the provider returns an explicit public favorite list.",
    ])
    return "\n".join(lines)[:1900]


def anime_account_secret_key():
    configured = os.getenv("SDAC_SECRET_KEY", "").strip()
    if configured:
        return configured
    secret_file = Path(os.getenv("SDAC_SECRET_KEY_FILE", BASE_DIR / ".sdac_secret_key"))
    try:
        saved = secret_file.read_text(encoding="utf-8").strip()
    except OSError:
        saved = ""
    if not saved:
        raise ValueError("The server account-encryption key is unavailable. Ask an admin to check SDAC_SECRET_KEY.")
    return saved


def connected_anime_account(discord_user_id, provider):
    provider = str(provider or "").casefold()
    if provider == "mal":
        table = "dashboard_mal_connections"
        columns = "connections.*"
    elif provider == "anilist":
        table = "dashboard_anilist_connections"
        columns = "connections.*"
    else:
        raise ValueError("Choose MyAnimeList or AniList.")
    with database() as connection:
        return connection.execute(f"""
            SELECT {columns}
            FROM dashboard_admin_users AS users
            JOIN {table} AS connections
              ON connections.dashboard_username = users.username
            WHERE users.discord_user_id = ?
              AND users.disabled = 0
            ORDER BY connections.updated_at DESC
            LIMIT 1
        """, (str(discord_user_id),)).fetchone()


def sync_connected_anime_profile(guild_id, discord_user, provider):
    provider = str(provider or "").casefold()
    saved = connected_anime_account(discord_user.id, provider)
    provider_name = "MyAnimeList" if provider == "mal" else "AniList"
    if not saved:
        raise ValueError(
            f"No connected {provider_name} account is linked to your Discord login. "
            f"Connect it at {DASHBOARD_BASE_URL}/account."
        )
    secret_key = anime_account_secret_key()
    now = utc_now_iso()
    if provider == "mal":
        access_token = decrypt_mal_token(saved["access_token_encrypted"], secret_key)
        if mal_token_needs_refresh(saved["expires_at"]):
            refresh_token = decrypt_mal_token(saved["refresh_token_encrypted"], secret_key)
            if not refresh_token:
                raise ValueError("Your MyAnimeList connection cannot be refreshed. Reconnect it on the website.")
            token_payload = refresh_mal_token(refresh_token)
            access_token = str(token_payload.get("access_token") or "")
            new_refresh_token = str(token_payload.get("refresh_token") or refresh_token)
            with database() as connection:
                connection.execute("""
                    UPDATE dashboard_mal_connections
                    SET access_token_encrypted = ?, refresh_token_encrypted = ?,
                        token_type = ?, expires_at = ?, updated_at = ?
                    WHERE dashboard_username = ?
                """, (
                    encrypt_mal_token(access_token, secret_key),
                    encrypt_mal_token(new_refresh_token, secret_key),
                    str(token_payload.get("token_type") or "Bearer")[:40],
                    mal_token_expiry(token_payload),
                    now,
                    saved["dashboard_username"],
                ))
        summary = mal_profile_summary(access_token, {
            "id": saved["mal_user_id"],
            "name": saved["mal_username"],
        })
    elif provider == "anilist":
        if anilist_token_expired(saved["expires_at"]):
            raise ValueError("Your AniList connection expired. Reconnect it on the website, then try again.")
        access_token = decrypt_anilist_token(saved["access_token_encrypted"], secret_key)
        summary = anilist_profile_summary(access_token, {
            "id": saved["anilist_user_id"],
            "name": saved["anilist_username"],
            "siteUrl": f"https://anilist.co/user/{quote(str(saved['anilist_username']), safe='')}/",
        })
    else:
        raise ValueError("Choose MyAnimeList or AniList.")

    existing = load_anime_profile_row(guild_id, discord_user.id)
    mal_url = summary.get("mal_profile_url", "")
    anilist_url = summary.get("anilist_profile_url", "")
    if existing:
        mal_url = mal_url or existing["mal_profile_url"] or ""
        anilist_url = anilist_url or existing["anilist_profile_url"] or ""
    save_anime_profile_sections(
        guild_id=guild_id,
        user_id=discord_user.id,
        username=summary.get("username") or discord_user,
        anime_favorites=summary.get("anime_favorites", ""),
        anime_watching=summary.get("anime_watching", ""),
        manga_favorites=summary.get("manga_favorites", ""),
        manga_reading=summary.get("manga_reading", ""),
        mal_profile_url=mal_url,
        anilist_profile_url=anilist_url,
        anime_preview_images=summary.get("anime_preview_images", []),
        manga_preview_images=summary.get("manga_preview_images", []),
        anime_completed=summary.get("anime_completed", ""),
        anime_planned=summary.get("anime_planned", ""),
        anime_on_hold=summary.get("anime_on_hold", ""),
        manga_completed=summary.get("manga_completed", ""),
        manga_planned=summary.get("manga_planned", ""),
        manga_on_hold=summary.get("manga_on_hold", ""),
    )
    snapshot_column = "mal_profile_json" if provider == "mal" else "anilist_profile_json"
    with database() as connection:
        connection.execute(f"""
            UPDATE anime_profiles
            SET {snapshot_column} = ?, updated_at = ?
            WHERE guild_id = ? AND user_id = ?
        """, (
            json.dumps(anime_profile_snapshot(summary, provider), separators=(",", ":")),
            now,
            str(guild_id),
            str(discord_user.id),
        ))
        connection.execute(f"""
            UPDATE dashboard_{'mal' if provider == 'mal' else 'anilist'}_connections
            SET last_sync_at = ?, last_sync_status = 'Success',
                last_sync_error = '', updated_at = ?
            WHERE dashboard_username = ?
        """, (now, now, saved["dashboard_username"]))
    return provider_name


async def edit_anime_profile_selection(interaction, member, owner_id, is_admin=False):
    try:
        content = await asyncio.wait_for(
            asyncio.to_thread(anime_profile_content_for_member, interaction.guild_id, member),
            timeout=20,
        )
    except Exception as error:
        capture_exception(error)
        print(f"Anime profile lookup failed for {getattr(member, 'id', 'unknown')}: {error}", flush=True)
        content = (
            "Sana-Chan could not load that anime profile right now. Please try again. "
            "If it keeps happening, a server admin can use the **Run Doctor** button below."
        )
    await interaction.edit_original_response(
        content=content,
        view=AnimeProfileView(owner_id, is_admin, member.id),
    )

class AnimeProfileSelfButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="View My Profile", style=discord.ButtonStyle.primary, row=1)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        is_admin = bool(getattr(self.view, "is_admin", False))
        await interaction.response.defer()
        await edit_anime_profile_selection(
            interaction,
            interaction.user,
            self.owner_id,
            is_admin,
        )


class AnimeProfileMemberSelect(discord.ui.UserSelect):
    def __init__(self, owner_id):
        super().__init__(placeholder="Choose a member to view", min_values=1, max_values=1, row=0)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        is_admin = bool(getattr(self.view, "is_admin", False))
        await interaction.response.defer()
        selected_user = self.values[0]
        member = selected_user
        if interaction.guild and not isinstance(member, discord.Member):
            member = interaction.guild.get_member(int(selected_user.id)) or selected_user
        await edit_anime_profile_selection(
            interaction,
            member,
            self.owner_id,
            is_admin,
        )


class AnimeProfileSyncButton(discord.ui.Button):
    def __init__(self, owner_id, provider):
        self.owner_id = int(owner_id)
        self.provider = str(provider).casefold()
        label = "Sync MyAnimeList" if self.provider == "mal" else "Sync AniList"
        super().__init__(label=label, style=discord.ButtonStyle.success, row=2)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        await interaction.response.defer()
        try:
            provider_name = await asyncio.wait_for(
                asyncio.to_thread(
                    sync_connected_anime_profile,
                    interaction.guild_id,
                    interaction.user,
                    self.provider,
                ),
                timeout=90,
            )
            content = anime_profile_content_for_member(interaction.guild_id, interaction.user)
            content = f"**{provider_name} sync complete.**\n{content}"
        except asyncio.TimeoutError:
            content = "The account sync took too long. Please try again in a moment."
        except ValueError as error:
            content = str(error)
        except Exception as error:
            capture_exception(error)
            print(f"Anime account sync failed for {interaction.user.id}: {error}", flush=True)
            content = "Sana-Chan could not sync that account right now. Please try again or ask an admin to run Doctor."
        await interaction.edit_original_response(
            content=content[:1900],
            view=AnimeProfileView(self.owner_id, bool(getattr(self.view, "is_admin", False)), interaction.user.id),
        )


class AnimeProfileDetailsButton(discord.ui.Button):
    def __init__(self, owner_id, target_user_id, provider):
        self.owner_id = int(owner_id)
        self.target_user_id = int(target_user_id)
        self.provider = str(provider).casefold()
        label = "View MAL Details" if self.provider == "mal" else "View AniList Details"
        super().__init__(label=label, style=discord.ButtonStyle.secondary, row=3)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        anime_text, manga_text = await asyncio.to_thread(
            anime_provider_detail_sections,
            interaction.guild_id,
            self.target_user_id,
            self.provider,
        )
        await interaction.response.send_message(anime_text, ephemeral=True)
        if manga_text:
            await interaction.followup.send(manga_text, ephemeral=True)


class AnimeProfileView(discord.ui.View):
    def __init__(self, owner_id, is_admin=False, target_user_id=None):
        super().__init__(timeout=900)
        self.owner_id = int(owner_id)
        self.target_user_id = int(target_user_id or owner_id)
        self.is_admin = bool(is_admin)
        self.add_item(AnimeProfileMemberSelect(owner_id))
        self.add_item(AnimeProfileSelfButton(owner_id))
        self.add_item(AnimeProfileSyncButton(owner_id, "mal"))
        self.add_item(AnimeProfileSyncButton(owner_id, "anilist"))
        self.add_item(AnimeProfileDetailsButton(owner_id, self.target_user_id, "mal"))
        self.add_item(AnimeProfileDetailsButton(owner_id, self.target_user_id, "anilist"))
        if self.is_admin:
            self.add_item(SDACSubmenuButton(True, "setup", "setup_doctor", "Run Doctor", row=4, style=discord.ButtonStyle.primary))
        self.add_item(SDACBackButton(is_admin, row=4))


async def import_mal_xml_attachment_flow(interaction, owner_id, is_admin=False):
    if interaction.user.id != int(owner_id):
        await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
        return
    if not interaction.channel:
        await interaction.response.send_message("Sana-Chan needs a server channel so you can attach the `.xml` export file.", ephemeral=True)
        return
    await interaction.response.send_message(
        "Attach your MyAnimeList `.xml` export file in this channel within 3 minutes. "
        "Sana-Chan will read it, import Anime and Manga sections, then remove the upload message if allowed.",
        ephemeral=True,
    )

    def xml_upload_check(message):
        if message.author.id != int(owner_id):
            return False
        if message.channel.id != interaction.channel.id:
            return False
        return any(str(attachment.filename or "").casefold().endswith(".xml") for attachment in message.attachments)

    try:
        message = await bot.wait_for("message", check=xml_upload_check, timeout=180)
    except asyncio.TimeoutError:
        await interaction.followup.send("No `.xml` file was uploaded before the import timed out. Try Import XML again when the file is ready.", ephemeral=True)
        return

    attachment = next(
        attachment
        for attachment in message.attachments
        if str(attachment.filename or "").casefold().endswith(".xml")
    )
    if int(attachment.size or 0) > 5 * 1024 * 1024:
        await interaction.followup.send("That XML file is too large. Export a smaller MAL list file or trim old entries first.", ephemeral=True)
        return
    try:
        xml_bytes = await attachment.read()
        xml_text = xml_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        await interaction.followup.send("That XML file is not UTF-8 text. Re-export it from MyAnimeList and try again.", ephemeral=True)
        return
    except discord.HTTPException:
        await interaction.followup.send("Sana-Chan could not download that XML attachment from Discord. Try uploading it again.", ephemeral=True)
        return

    try:
        profile = summarize_mal_xml_profile(xml_text)
    except ValueError as error:
        await interaction.followup.send(str(error), ephemeral=True)
        return
    save_anime_profile_sections(
        guild_id=interaction.guild_id,
        user_id=interaction.user.id,
        username=interaction.user,
        anime_favorites=profile["anime_favorites"],
        anime_watching=profile["anime_watching"],
        manga_favorites=profile["manga_favorites"],
        manga_reading=profile["manga_reading"],
        mal_profile_url=profile.get("mal_profile_url", ""),
        anime_preview_images=profile.get("anime_preview_images", []),
        manga_preview_images=profile.get("manga_preview_images", []),
        anime_completed=profile.get("anime_completed", ""),
        anime_planned=profile.get("anime_planned", ""),
        anime_on_hold=profile.get("anime_on_hold", ""),
        manga_completed=profile.get("manga_completed", ""),
        manga_planned=profile.get("manga_planned", ""),
        manga_on_hold=profile.get("manga_on_hold", ""),
    )
    with database() as connection:
        connection.execute("""
            UPDATE anime_profiles
            SET mal_profile_json = ?, updated_at = ?
            WHERE guild_id = ? AND user_id = ?
        """, (
            json.dumps(anime_profile_snapshot(profile, "mal"), separators=(",", ":")),
            utc_now_iso(),
            str(interaction.guild_id),
            str(interaction.user.id),
        ))
    try:
        await message.delete()
    except discord.HTTPException:
        pass
    imported_message = "Imported your MyAnimeList XML file into separate Sana-Chan Anime and Manga profile sections."
    if profile.get("mal_profile_url"):
        imported_message += f" Profile: {profile['mal_profile_url']}"
    await interaction.followup.send(imported_message, ephemeral=True)

class AnimeProfileImportButton(discord.ui.Button):
    def __init__(self, owner_id, is_admin=False):
        super().__init__(label="Import XML File", style=discord.ButtonStyle.secondary, row=0)
        self.owner_id = int(owner_id)
        self.is_admin = bool(is_admin)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        await import_mal_xml_attachment_flow(interaction, self.owner_id, self.is_admin)

class AnimeProfileImportView(discord.ui.View):
    def __init__(self, owner_id, is_admin=False):
        super().__init__(timeout=300)
        self.add_item(discord.ui.Button(
            label="Connect MyAnimeList Account",
            style=discord.ButtonStyle.link,
            url=f"{DASHBOARD_BASE_URL}/account/mal/start",
            row=0,
        ))
        self.add_item(discord.ui.Button(
            label="Connect AniList Account",
            style=discord.ButtonStyle.link,
            url=f"{DASHBOARD_BASE_URL}/account/anilist/start",
            row=1,
        ))
        self.add_item(AnimeProfileImportButton(owner_id, is_admin))
        self.add_item(SDACBackButton(is_admin, row=2))


async def handle_sana_anime_action(interaction, action, is_admin, section_key):
    if action == "anime_import":
        await interaction.response.edit_message(
            content=(
                "**Connect Anime Accounts**\n"
                "Sign into your own **MyAnimeList** or **AniList** account to sync Anime and Manga lists. "
                "The AniList connection also provides a full JSON backup export from the website account page. "
                "You can still use **Import XML File** after exporting at https://myanimelist.net/panel.php?go=export."
            ),
            view=AnimeProfileImportView(interaction.user.id, is_admin),
        )
        return True
    if action == "anime_view":
        await interaction.response.edit_message(
            content=(
                "**View Anime Profile**\n"
                "Choose a server member below, or use the button to view your own saved anime and manga profile."
            ),
            view=AnimeProfileView(interaction.user.id, is_admin),
        )
        return True
    return False


class SDACBackButton(discord.ui.Button):
    def __init__(self, is_admin, row=None):
        super().__init__(label="Back", style=discord.ButtonStyle.secondary, row=row)
        self.is_admin = bool(is_admin)

    async def callback(self, interaction):
        await interaction.response.edit_message(
            content=sdac_hub_content(self.is_admin),
            view=SDACHubView(self.is_admin),
        )



class SubmissionChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id, mode, row=0):
        placeholder = "Choose the /submit channel" if mode == "submit" else "Choose the repost category channel"
        super().__init__(placeholder=placeholder, min_values=1, max_values=1, channel_types=[discord.ChannelType.text], row=row)
        self.owner_id = int(owner_id)
        self.mode = mode

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can use submission setup controls.", ephemeral=True)
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message("Choose a normal text channel Sana-Chan can view.", ephemeral=True)
            return
        if self.mode == "category":
            await interaction.response.send_modal(SubmissionCategoryModal(interaction.user.id, channel.id, channel.mention))
            return

        guild_config = get_guild_config(interaction.guild_id)
        guild_config["submit_channel"] = channel.id
        save_config(config)
        notice_message = await send_submission_channel_notice(interaction.guild_id, channel, guild_config)
        audit_interaction(
            interaction,
            "set_submit_channel_from_sana",
            "channel",
            channel.id,
            f"Submit channel set to {channel.id} from /sana.",
        )
        await interaction.response.edit_message(
            content=submission_admin_panel_content(
                interaction.guild_id,
                interaction.guild,
                f"Submit channel set to {channel.mention}. {notice_message}",
            ),
            view=SubmissionSetupView(True, interaction.user.id),
        )


class SubmissionCategoryModal(discord.ui.Modal, title="Create Submission Category"):
    category_input = discord.ui.TextInput(
        label="Category name",
        placeholder="screenshots, clips, art, memes",
        required=True,
        max_length=80,
    )

    def __init__(self, owner_id, channel_id, channel_mention):
        super().__init__()
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)
        self.channel_mention = channel_mention

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can create submission categories.", ephemeral=True)
            return
        category = clean_category_name(str(self.category_input.value or ""))
        if not category:
            await interaction.response.send_message("Category name cannot be empty.", ephemeral=True)
            return

        guild_config = get_guild_config(interaction.guild_id)
        guild_config.setdefault("categories", {})[category] = self.channel_id
        save_config(config)
        with database() as connection:
            connection.execute("""
                INSERT INTO category_history (
                    guild_id, action, category, channel_id,
                    admin_user_id, admin_username, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                str(interaction.guild_id),
                "set_from_sana",
                category,
                str(self.channel_id),
                str(interaction.user.id),
                str(interaction.user),
                utc_now_iso(),
            ))
            add_admin_audit_log(
                connection,
                interaction.guild_id,
                "set_category_from_sana",
                interaction.user.id,
                interaction.user,
                "category",
                category,
                f"Channel {self.channel_id}.",
            )
        await interaction.response.send_message(
            f"Category `{category}` now reposts to {self.channel_mention}.",
            ephemeral=True,
        )


class SubmissionPauseReasonModal(discord.ui.Modal, title="Pause Submissions"):
    reason_input = discord.ui.TextInput(
        label="Reason shown to users",
        placeholder="Optional, for example: submissions are closed for maintenance",
        required=False,
        max_length=300,
        style=discord.TextStyle.paragraph,
    )

    def __init__(self, owner_id):
        super().__init__()
        self.owner_id = int(owner_id)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        await set_submission_pause_from_sana(interaction, True, str(self.reason_input.value or ""), edit_message=False)


class SubmissionOpenButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Open Submissions", style=discord.ButtonStyle.success, row=3)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        await set_submission_pause_from_sana(interaction, False)


class SubmissionPauseButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Pause Submissions", style=discord.ButtonStyle.danger, row=3)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can pause submissions.", ephemeral=True)
            return
        await interaction.response.send_modal(SubmissionPauseReasonModal(interaction.user.id))


class SubmissionSetupView(discord.ui.View):
    def __init__(self, is_admin, owner_id):
        super().__init__(timeout=600)
        self.add_item(SubmissionChannelSelect(owner_id, "submit", row=0))
        self.add_item(SubmissionChannelSelect(owner_id, "category", row=1))
        self.add_item(ChannelIdButton("Submit ID", owner_id, "submission", row=2, mode="submit"))
        self.add_item(ChannelIdButton("Category ID", owner_id, "submission", row=2, mode="category"))
        self.add_item(SubmissionOpenButton(owner_id))
        self.add_item(SubmissionPauseButton(owner_id))
        self.add_item(SDACBackButton(is_admin))


class SubmissionChannelOnlyView(discord.ui.View):
    def __init__(self, is_admin, owner_id):
        super().__init__(timeout=600)
        self.add_item(SubmissionChannelSelect(owner_id, "submit", row=0))
        self.add_item(ChannelIdButton("Use Channel ID", owner_id, "submission", row=1, mode="submit"))
        self.add_item(SDACBackButton(is_admin, row=4))


class SubmissionCategoryOnlyView(discord.ui.View):
    def __init__(self, is_admin, owner_id):
        super().__init__(timeout=600)
        self.add_item(SubmissionChannelSelect(owner_id, "category", row=0))
        self.add_item(ChannelIdButton("Use Channel ID", owner_id, "submission", row=1, mode="category"))
        self.add_item(SDACBackButton(is_admin, row=4))


# /sana menu buttons that belong to a service a server can switch off
HUB_SERVICES = {
    "submit": "submissions",
    "events": "community_events",
    "quotes": "daily_quotes",
    "guess": "guessing_games",
    "anime": "anime_profiles",
    "games": "guessing_games",
}


class SDACHubButton(discord.ui.Button):
    def __init__(self, is_admin, value, label, row=0, style=discord.ButtonStyle.secondary):
        super().__init__(label=label, style=style, row=row)
        self.is_admin = bool(is_admin)
        self.value = value

    async def callback(self, interaction):
        action = self.value
        service = HUB_SERVICES.get(action)
        if service and interaction.guild_id and not feature_enabled(get_guild_config(interaction.guild_id, create=False), service):
            await interaction.response.send_message(service_off_message(service), ephemeral=True)
            return
        if action == "refresh_home":
            await interaction.response.edit_message(
                content=sdac_hub_content(self.is_admin, "Refreshed just now."),
                view=SDACHubView(self.is_admin),
            )
            return
        if action == "public_help":
            await interaction.response.edit_message(
                content=(
                    "**Main Sana-Chan Commands**\n"
                    "- `/sana` opens this mobile-friendly control panel\n"
                    "- `/submit` starts guided media submission\n"
                    "- `/guess answer` answers an active guessing game\n"
                    "- `/hint` shows the active game hint"
                ),
                view=self.view,
            )
            return
        if action == "admin_help":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Admin Actions**\n"
                    "Use `/sana` buttons for setup, setup tests, diagnostics, backups, and moderation. "
                    "Set `SANA_SIMPLIFIED_COMMANDS=0` or `SDAC_SIMPLIFIED_COMMANDS=0` before startup only if you need the legacy direct slash commands."
                ),
                view=self.view,
            )
            return
        if action in {"setup", "submission_admin", "backup", "moderation", "games"} and not admin_only(interaction):
            await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
            return
        await interaction.response.edit_message(
            content=sdac_submenu_content(action),
            view=SDACSubmenuView(self.is_admin, action),
        )


class SDACSubmenuButton(discord.ui.Button):
    def __init__(self, is_admin, section_key, value, label, row=0, style=discord.ButtonStyle.secondary):
        super().__init__(label=label, style=style, row=row)
        self.is_admin = bool(is_admin)
        self.section_key = section_key
        self.value = value

    async def callback(self, interaction):
        action = self.value
        if await handle_sana_instant_action(interaction, action, self.is_admin, self.section_key):
            return
        if action == "setup_doctor":
            if await run_sana_doctor_action(interaction, self.is_admin, self.section_key):
                return
        if await handle_sana_submission_admin_action(interaction, action, self.is_admin, self.section_key):
            return
        if await handle_sana_events_action(interaction, action, self.is_admin, self.section_key):
            return
        if await handle_sana_anime_action(interaction, action, self.is_admin, self.section_key):
            return
        if action == "setup_wizard":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            guild_config = get_guild_config(interaction.guild_id)
            audit_interaction(
                interaction,
                "open_setup_wizard_from_hub",
                "guild",
                interaction.guild_id,
                "Opened Discord setup wizard from /sana.",
            )
            await interaction.response.edit_message(
                content=setup_wizard_content(guild_config, page=1),
                view=SetupWizardView(interaction.user.id, interaction.guild_id, 1),
            )
            return
        if action == "setup_admin_role":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.send_modal(SetupAdminRoleModal())
            return
        if action == "setup_bot_name":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.send_modal(
                SetupBotNicknameModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "setup_bot_image":
            if not bot_owner_only(interaction):
                await interaction.response.send_message("Only bot owners can change the global bot image.", ephemeral=True)
                return
            await interaction.response.send_modal(
                SetupBotAvatarModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "setup_command_alias":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.send_modal(
                SetupCommandAliasModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "setup_sync_commands":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            guild_config = get_guild_config(interaction.guild_id, create=False)
            synced_global, synced = await sync_public_and_guild_slash_commands(interaction.guild)
            audit_interaction(
                interaction,
                "sync_commands_from_hub",
                "guild",
                interaction.guild_id,
                f"Published {len(synced_global)} global and synced {len(synced)} guild command(s) from /sana.",
            )
            lines = [
                "**Sana-Chan Command Sync**",
                f"Published {len(synced_global)} global command(s) and synced {len(synced)} server command(s).",
            ]
            lines.extend(command_sync_status_lines(interaction.guild, guild_config))
            lines.append("Discord may take a minute to refresh the command picker.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "setup_status":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            guild_config = get_guild_config(interaction.guild_id, create=False)
            await interaction.response.edit_message(
                content=setup_wizard_content(
                    guild_config,
                    page=1,
                    notice="Choose `Open Setup Wizard` in `/sana` to change these settings.",
                ),
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "setup_test":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            guild_config = get_guild_config(interaction.guild_id, create=False)
            lines = await setup_test_lines(interaction.guild, guild_config)
            status, summary = save_setup_test_run(interaction, lines)
            audit_interaction(
                interaction,
                "run_setup_test_from_hub",
                "guild",
                interaction.guild_id,
                f"Ran setup test from /sana: {summary}",
            )
            lines.insert(1, f"Saved result: `{status}`.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "diagnostics":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            lines = await diagnostic_lines(interaction)
            status, summary = save_setup_test_run(interaction, lines)
            audit_interaction(
                interaction,
                "run_diagnostics_from_hub",
                "guild",
                interaction.guild_id,
                f"Ran diagnostics from /sana: {summary}",
            )
            lines.insert(1, f"Saved diagnostic result: `{status}`.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "live_status":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            lines = await live_status_lines(interaction)
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "self_tests":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use that control.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True)
            lines = await self_test_lines(interaction)
            status, summary = save_setup_test_run(interaction, lines)
            audit_interaction(
                interaction,
                "run_self_tests_from_hub",
                "guild",
                interaction.guild_id,
                f"Ran self tests from /sana: {summary}",
            )
            lines.insert(1, f"Saved self-test result: `{status}`.")
            await interaction.edit_original_response(
                content="\n".join(lines)[:1900],
                view=SDACSubmenuView(self.is_admin, self.section_key),
            )
            return
        if action == "games_set_channel":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can set the guessing channel.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Set Guessing Channel**\n"
                    "Choose the default channel where guessing games should start. "
                    "Start Library Game and Bulk Schedule will offer this saved channel first."
                ),
                view=SetGuessingChannelView(self.is_admin, self.section_key, interaction.user.id),
            )
            return
        if action == "games_start_library":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can start library games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Start Library Game**\n"
                    "Choose the channel where players should guess. After that, Sana-Chan "
                    "will ask for an optional library item ID, category filter, and random mode."
                ),
                view=StartLibraryGameWizardView(self.is_admin, self.section_key, interaction.user.id, interaction.guild_id),
            )
            return
        if action == "games_schedule":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can schedule games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Schedule Game**\n"
                    "Choose the channel where the scheduled game should start. After that, Sana-Chan "
                    "will ask for the start time and optional library filters."
                ),
                view=ScheduleGameWizardView(self.is_admin, interaction.user.id, interaction.guild_id),
            )
            return
        if action == "games_bulk_schedule":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can bulk schedule games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Bulk Schedule Games**\n"
                    "Choose the channel where scheduled games should start. After that, Sana-Chan "
                    "will ask how often to post new questions and optional library filters."
                ),
                view=BulkScheduleGameWizardView(self.is_admin, interaction.user.id, interaction.guild_id),
            )
            return
        if action == "games_cancel_scheduled":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can cancel scheduled games.", ephemeral=True)
                return
            pending_count = count_cancellable_scheduled_games(interaction.guild_id)
            await interaction.response.edit_message(
                content=(
                    "**Cancel Scheduled Games**\n"
                    f"This will cancel `{pending_count}` queued or starting scheduled game(s) for this server. "
                    "Current live games will not be closed."
                ),
                view=CancelScheduledGamesView(self.is_admin, self.section_key, interaction.user.id),
            )
            return
        if action == "games_cancel":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can cancel guessing games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Cancel Game**\n"
                    "This will cancel the active guessing game in this channel without revealing the answer."
                ),
                view=CancelActiveGameView(self.is_admin, self.section_key, interaction.user.id, interaction.channel_id),
            )
            return
        if action == "games_timeout":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can change guessing-game timeout.", ephemeral=True)
                return
            await interaction.response.send_modal(GuessTimeoutModal(interaction.user.id))
            return
        await interaction.response.edit_message(
            content=sdac_submenu_content(self.section_key, SDAC_SUBMENU_DETAILS.get(action, "Action selected.")),
            view=SDACSubmenuView(self.is_admin, self.section_key),
        )

class SDACHubView(discord.ui.View):
    def __init__(self, is_admin):
        super().__init__(timeout=600)
        user_rows = {"submit": 0, "events": 0, "quotes": 1, "guess": 1, "anime": 2, "public_help": 2}
        for value, label, _description in SDAC_HUB_USER_OPTIONS:
            style = discord.ButtonStyle.primary if value == "submit" else discord.ButtonStyle.secondary
            self.add_item(SDACHubButton(is_admin, value, label, user_rows.get(value, 0), style))
        if is_admin:
            admin_rows = {"setup": 2, "submission_admin": 2, "backup": 3, "moderation": 3, "games": 4, "admin_help": 4}
            for value, label, _description in SDAC_HUB_ADMIN_OPTIONS:
                style = discord.ButtonStyle.primary if value == "setup" else discord.ButtonStyle.secondary
                self.add_item(SDACHubButton(is_admin, value, label, admin_rows.get(value, 2), style))
        self.add_item(SDACHubButton(is_admin, "refresh_home", "Refresh", row=2, style=discord.ButtonStyle.secondary))
        self.add_item(discord.ui.Button(label="Website", style=discord.ButtonStyle.link, url=DASHBOARD_BASE_URL, row=1))
        self.add_item(discord.ui.Button(label="Open In Browser", style=discord.ButtonStyle.link, url=DASHBOARD_BASE_URL, row=3))
        self.add_item(discord.ui.Button(label="Authenticate", style=discord.ButtonStyle.link, url=f"{DASHBOARD_BASE_URL}/account/login", row=4))
        self.add_item(discord.ui.Button(label="GitHub", style=discord.ButtonStyle.link, url=PROJECT_GITHUB_URL, row=4))
        self.add_item(discord.ui.Button(label="Wiki", style=discord.ButtonStyle.link, url=PROJECT_WIKI_URL, row=4))


class SDACSubmenuView(discord.ui.View):
    def __init__(self, is_admin, section_key):
        super().__init__(timeout=600)
        submenu = SDAC_SUBMENUS[section_key]
        if section_key == "events":
            event_links = [
                ("Create/View Events", f"{DASHBOARD_BASE_URL}/events"),
                ("Create/View Meetups", f"{DASHBOARD_BASE_URL}/meetups"),
            ]
            for index, (label, url) in enumerate(event_links):
                self.add_item(discord.ui.Button(label=label, style=discord.ButtonStyle.link, url=url, row=index))
            if is_admin:
                self.add_item(SDACSubmenuButton(is_admin, section_key, "events_posting_setup", "Discord Posting Setup", row=2, style=discord.ButtonStyle.primary))
            self.add_item(SDACBackButton(is_admin, row=4))
            return

        options = submenu["options"][:25]
        if section_key == "quotes" and not is_admin:
            options = [
                option for option in options
                if option[0] in {"quote_submit", "quote_random"}
            ]
        if len(options) > 8:
            self.add_item(SDACSubmenuSelect(is_admin, section_key, row=0))
            if section_key == "setup":
                visible_setup_actions = {
                    "setup_wizard",
                    "setup_status",
                    "setup_test",
                    "diagnostics",
                    "live_status",
                    "setup_doctor",
                }
                shortcut_options = [option for option in options if option[0] in visible_setup_actions]
            else:
                shortcut_options = options[:6]
            for index, (value, label, _description) in enumerate(shortcut_options):
                style = discord.ButtonStyle.primary if index == 0 or value == "setup_doctor" else discord.ButtonStyle.secondary
                self.add_item(SDACSubmenuButton(is_admin, section_key, value, label, 1 + (index // 2), style))
            self.add_item(SDACBackButton(is_admin, row=4))
            return

        for index, (value, label, _description) in enumerate(options):
            style = discord.ButtonStyle.primary if index == 0 else discord.ButtonStyle.secondary
            self.add_item(SDACSubmenuButton(is_admin, section_key, value, label, index // 2, style))
        self.add_item(SDACBackButton(is_admin, row=4))


class ConfirmCancelActiveGameButton(discord.ui.Button):
    def __init__(self, owner_id, channel_id):
        super().__init__(label="Cancel Game", style=discord.ButtonStyle.danger, row=0)
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can cancel guessing games.", ephemeral=True)
            return
        if int(interaction.channel_id or 0) != self.channel_id:
            await interaction.response.send_message("Open this cancel flow in the channel with the active game.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            game = await cancel_active_game_from_interaction(interaction)
        except RuntimeError as error:
            await interaction.edit_original_response(content=str(error), view=SDACSubmenuView(True, "games"))
            return
        if not game:
            await interaction.edit_original_response(
                content="There is no active guessing game in this channel.",
                view=SDACSubmenuView(True, "games"),
            )
            return
        await interaction.edit_original_response(
            content=f"Cancelled guessing game `{game['id']}` without revealing the answer.",
            view=SDACSubmenuView(True, "games"),
        )


class CancelActiveGameView(discord.ui.View):
    def __init__(self, is_admin, section_key, owner_id, channel_id):
        super().__init__(timeout=300)
        self.add_item(ConfirmCancelActiveGameButton(owner_id, channel_id))
        self.add_item(SDACBackButton(is_admin))

class ConfirmCancelScheduledGamesButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Cancel Scheduled", style=discord.ButtonStyle.danger, row=0)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can cancel scheduled games.", ephemeral=True)
            return
        cancelled = cancel_all_scheduled_games(interaction)
        await interaction.response.edit_message(
            content=(
                "**Cancel Scheduled Games**\n"
                f"Cancelled `{cancelled}` queued or starting scheduled game(s). Current live games were left alone."
            ),
            view=SDACSubmenuView(True, "games"),
        )


class CancelScheduledGamesView(discord.ui.View):
    def __init__(self, is_admin, section_key, owner_id):
        super().__init__(timeout=300)
        self.add_item(ConfirmCancelScheduledGamesButton(owner_id))
        self.add_item(SDACBackButton(is_admin))

class GuessTimeoutModal(discord.ui.Modal):
    def __init__(self, owner_id):
        super().__init__(title="Guess Timeout")
        self.owner_id = int(owner_id)
        self.minutes_input = discord.ui.TextInput(
            label="Wrong-guess cooldown minutes",
            placeholder="1 to 1440",
            default="5",
            required=True,
            max_length=6,
        )
        self.add_item(self.minutes_input)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can change guessing-game timeout.", ephemeral=True)
            return
        try:
            minutes = int(str(self.minutes_input.value or "").strip())
        except ValueError:
            await interaction.response.send_message("Timeout must be a whole number of minutes.", ephemeral=True)
            return
        if minutes < 1 or minutes > 1440:
            await interaction.response.send_message("Timeout must be between 1 and 1440 minutes.", ephemeral=True)
            return
        set_wrong_guess_timeout(interaction, minutes)
        await interaction.response.send_message(
            f"Wrong-guess cooldown set to `{minutes}` minute(s).",
            ephemeral=True,
        )


class ScheduleGameModal(discord.ui.Modal):
    def __init__(self, owner_id, channel_id, channel_mention, scale_hint_timing=True):
        super().__init__(title="Schedule Game")
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)
        self.channel_mention = channel_mention
        self.scale_hint_timing = bool(scale_hint_timing)
        self.start_time_input = discord.ui.TextInput(
            label="Start time",
            placeholder="YYYY-MM-DD HH:MM in server timezone, or ISO time",
            required=True,
            max_length=80,
        )
        self.item_id_input = discord.ui.TextInput(
            label="Library item IDs or range",
            placeholder="0, 301-486, or 301,305,320-350",
            default="0",
            required=False,
            max_length=200,
        )
        self.category_input = discord.ui.TextInput(
            label="Category filter",
            placeholder="Optional, for example animeguess",
            required=False,
            max_length=80,
        )
        self.random_input = discord.ui.TextInput(
            label="Random item?",
            placeholder="yes or no",
            default="yes",
            required=False,
            max_length=8,
        )
        self.close_after_input = discord.ui.TextInput(
            label="Auto-close minutes",
            placeholder="0 disables auto-close",
            default="0",
            required=False,
            max_length=8,
        )
        self.add_item(self.start_time_input)
        self.add_item(self.item_id_input)
        self.add_item(self.category_input)
        self.add_item(self.random_input)
        self.add_item(self.close_after_input)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can schedule games.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("That channel is no longer available.", ephemeral=True)
            return
        try:
            item_ids = parse_library_item_selection(self.item_id_input.value)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        item_id = item_ids[0] if len(item_ids) == 1 else 0
        try:
            close_after_minutes = int(str(self.close_after_input.value or "0").strip() or "0")
        except ValueError:
            await interaction.response.send_message("Auto-close minutes must be a whole number.", ephemeral=True)
            return
        random_value = str(self.random_input.value or "yes").strip().casefold()
        random_item = random_value in {"1", "y", "yes", "true", "random"}
        guild_config = get_guild_config(interaction.guild_id, create=False)
        try:
            starts_at = parse_scheduled_start_time(str(self.start_time_input.value or "").strip(), guild_config)
            scheduled_id, item = schedule_library_game_record(
                interaction,
                channel,
                starts_at,
                item_id=item_id,
                item_ids=item_ids,
                category=str(self.category_input.value or "").strip(),
                random_item=random_item,
                close_after_minutes=close_after_minutes,
                scale_hint_timing=self.scale_hint_timing,
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        local_time = starts_at.astimezone(get_guild_timezone(guild_config)).strftime("%Y-%m-%d %H:%M %Z")
        await interaction.response.send_message(
            "\n".join([
                f"Scheduled game `{scheduled_id}` for {channel.mention}.",
                f"Starts: `{local_time}`",
                f"Selected item now: `{item['id']}` - `{item['title'] or item['answer_display']}`",
                f"Hint timing: `{'auto-scaled' if self.scale_hint_timing else 'normal'}`",
            ])[:1900],
            ephemeral=True,
        )


class ScheduleGameChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id):
        super().__init__(placeholder="Choose the schedule channel", min_values=1, max_values=1, channel_types=[discord.ChannelType.text], row=0)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can schedule games.", ephemeral=True)
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message(
                "I could not access that text channel. Choose a normal server text channel that Sana-Chan can view.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(
            content=(
                "**Schedule Game**\n"
                f"Channel: {channel.mention}\n"
                "Should Sana-Chan auto-scale hint timing to fit before the next scheduled question or auto-close time?"
            ),
            view=ScheduleHintTimingView(interaction.user.id, channel.id, channel.mention, True),
        )


class ScheduleHintTimingButton(discord.ui.Button):
    def __init__(self, owner_id, channel_id, channel_mention, is_admin, scale_hint_timing):
        label = "Auto-scale Hints" if scale_hint_timing else "Normal Hint Timing"
        style = discord.ButtonStyle.primary if scale_hint_timing else discord.ButtonStyle.secondary
        super().__init__(label=label, style=style, row=0)
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)
        self.channel_mention = channel_mention
        self.scale_hint_timing = bool(scale_hint_timing)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can schedule games.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("That channel is no longer available.", ephemeral=True)
            return
        await interaction.response.send_modal(
            ScheduleGameModal(
                interaction.user.id,
                channel.id,
                channel.mention,
                scale_hint_timing=self.scale_hint_timing,
            )
        )


class ScheduleHintTimingView(discord.ui.View):
    def __init__(self, owner_id, channel_id, channel_mention, is_admin):
        super().__init__(timeout=300)
        self.add_item(ScheduleHintTimingButton(owner_id, channel_id, channel_mention, is_admin, True))
        self.add_item(ScheduleHintTimingButton(owner_id, channel_id, channel_mention, is_admin, False))
        self.add_item(SDACBackButton(is_admin))


class UseSavedScheduleChannelButton(discord.ui.Button):
    def __init__(self, owner_id, channel_id):
        super().__init__(label="Use Saved Channel", style=discord.ButtonStyle.primary, row=2)
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can schedule games.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("The saved guessing channel is no longer available. Pick a channel instead.", ephemeral=True)
            return
        await interaction.response.edit_message(
            content=(
                "**Schedule Game**\n"
                f"Channel: {channel.mention}\n"
                "Should Sana-Chan auto-scale hint timing to fit before the next scheduled question or auto-close time?"
            ),
            view=ScheduleHintTimingView(interaction.user.id, channel.id, channel.mention, True),
        )


class ScheduleGameWizardView(discord.ui.View):
    def __init__(self, is_admin, owner_id, guild_id=None):
        super().__init__(timeout=300)
        self.add_item(ScheduleGameChannelSelect(owner_id))
        self.add_item(ChannelIdButton("Use Channel ID", owner_id, "schedule_game", row=1))
        guild_config = get_guild_config(guild_id, create=False) if guild_id else {}
        saved_channel_id = guild_config.get("guessing_channel")
        if saved_channel_id:
            self.add_item(UseSavedScheduleChannelButton(owner_id, int(saved_channel_id)))
        self.add_item(SDACBackButton(is_admin))

def parse_dd_hh_mm_duration(value):
    raw = str(value or "").strip()
    match = re.fullmatch(r"(\d{1,3}):(\d{1,2}):(\d{1,2})", raw)
    if not match:
        raise ValueError("Enter cadence as `DD:HH:MM`, for example `00:00:30`, `00:03:00`, or `07:00:00`.")
    days, hours, minutes = (int(part) for part in match.groups())
    if hours > 23:
        raise ValueError("Hours in `DD:HH:MM` must be between 00 and 23.")
    if minutes > 59:
        raise ValueError("Minutes in `DD:HH:MM` must be between 00 and 59.")
    total_minutes = days * 1440 + hours * 60 + minutes
    if total_minutes < 1 or total_minutes > 525600:
        raise ValueError("The schedule interval must be between `00:00:01` and `365:00:00`.")
    return total_minutes


def format_dd_hh_mm_duration(total_minutes):
    total_minutes = max(0, int(total_minutes or 0))
    days, remainder = divmod(total_minutes, 1440)
    hours, minutes = divmod(remainder, 60)
    return f"{days:02d}:{hours:02d}:{minutes:02d}"

class BulkScheduleGameModal(discord.ui.Modal):
    def __init__(self, owner_id, channel_id, channel_mention, scale_hint_timing=True):
        super().__init__(title="Bulk Schedule")
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)
        self.channel_mention = channel_mention
        self.scale_hint_timing = bool(scale_hint_timing)
        self.start_time_input = discord.ui.TextInput(
            label="Start when?",
            placeholder="now, +30m, +2h, tomorrow 8pm, or 2026-08-03 18:00",
            default="now",
            required=True,
            max_length=80,
        )
        self.interval_duration_input = discord.ui.TextInput(
            label="Repeat every (DD:HH:MM)",
            placeholder="Examples: 00:00:30, 00:03:00, or 07:00:00",
            default="00:00:30",
            required=True,
            max_length=9,
        )
        self.question_count_input = discord.ui.TextInput(
            label="Question count (0 = all selected IDs)",
            placeholder="0 uses all selected IDs; otherwise 1 to 500",
            default="0",
            required=True,
            max_length=6,
        )
        self.item_id_input = discord.ui.TextInput(
            label="Library item IDs or range",
            placeholder="0, 301-486, or 301,305,320-350",
            default="0",
            required=False,
            max_length=200,
        )
        self.category_input = discord.ui.TextInput(
            label="Category filter",
            placeholder="Optional, for example animeguess",
            required=False,
            max_length=80,
        )
        self.add_item(self.start_time_input)
        self.add_item(self.interval_duration_input)
        self.add_item(self.question_count_input)
        self.add_item(self.item_id_input)
        self.add_item(self.category_input)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can bulk schedule games.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("That channel is no longer available.", ephemeral=True)
            return
        guild_config = get_guild_config(interaction.guild_id, create=False)
        try:
            starts_at = parse_scheduled_start_time(str(self.start_time_input.value or "").strip(), guild_config)
            interval_minutes = parse_dd_hh_mm_duration(self.interval_duration_input.value)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        try:
            item_ids = parse_library_item_selection(self.item_id_input.value)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        try:
            question_count = int(str(self.question_count_input.value or "0").strip() or "0")
        except ValueError:
            await interaction.response.send_message("Question count must be a whole number.", ephemeral=True)
            return
        if question_count == 0:
            question_count = len(item_ids) if item_ids else 10
        if question_count < 1 or question_count > 500:
            await interaction.response.send_message("Question count must be between 0 and 500.", ephemeral=True)
            return
        if item_ids and question_count > len(item_ids):
            await interaction.response.send_message(
                f"That selection contains {len(item_ids)} unique item(s). Use 0 to queue all of them, or choose a count no higher than {len(item_ids)}.",
                ephemeral=True,
            )
            return
        close_after_minutes = 0
        await interaction.response.defer(ephemeral=True, thinking=True)
        category = str(self.category_input.value or "").strip()
        created = []
        errors = []
        timezone_info = get_guild_timezone(guild_config)
        first_start_at = starts_at
        for index in range(question_count):
            starts_at = first_start_at + timedelta(minutes=interval_minutes * index)
            item_id = item_ids[index] if item_ids else 0
            try:
                scheduled_id, selected_item = schedule_library_game_record(
                    interaction,
                    channel,
                    starts_at,
                    item_id=item_id,
                    category=category,
                    random_item=True,
                    close_after_minutes=close_after_minutes,
                    scale_hint_timing=self.scale_hint_timing,
                )
                local_time = starts_at.astimezone(timezone_info).strftime("%Y-%m-%d %H:%M %Z")
                created.append(f"#{scheduled_id} `{local_time}` item `{selected_item['id']}`")
            except ValueError as error:
                errors.append(f"Item `{item_id}`: {error}" if item_ids else str(error))
                if not item_ids:
                    break
        lines = [
            "**Bulk Schedule Games**",
            f"Channel: {channel.mention}",
            f"First question: `{first_start_at.astimezone(timezone_info).strftime('%Y-%m-%d %H:%M %Z')}`",
            f"Cadence: every `{format_dd_hh_mm_duration(interval_minutes)}` (`DD:HH:MM`)",
            "When each scheduled question starts, any older active game in that channel is closed first.",
            f"Hint timing: `{'auto-scaled' if self.scale_hint_timing else 'normal'}`",
        ]
        if created:
            lines.extend(["", "Queued:", *created[:15]])
            if len(created) > 15:
                lines.append(f"...and {len(created) - 15} more.")
        if errors:
            lines.extend(["", "Stopped:", *errors[:4]])
        await interaction.edit_original_response(content="\n".join(lines)[:1900])

class BulkScheduleHintTimingButton(discord.ui.Button):
    def __init__(self, owner_id, channel_id, channel_mention, is_admin, scale_hint_timing):
        label = "Auto-scale Hints" if scale_hint_timing else "Normal Hint Timing"
        style = discord.ButtonStyle.primary if scale_hint_timing else discord.ButtonStyle.secondary
        super().__init__(label=label, style=style, row=0)
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)
        self.channel_mention = channel_mention
        self.scale_hint_timing = bool(scale_hint_timing)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can bulk schedule games.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("That channel is no longer available.", ephemeral=True)
            return
        await interaction.response.send_modal(
            BulkScheduleGameModal(
                interaction.user.id,
                channel.id,
                channel.mention,
                scale_hint_timing=self.scale_hint_timing,
            )
        )


class BulkScheduleHintTimingView(discord.ui.View):
    def __init__(self, owner_id, channel_id, channel_mention, is_admin):
        super().__init__(timeout=300)
        self.add_item(BulkScheduleHintTimingButton(owner_id, channel_id, channel_mention, is_admin, True))
        self.add_item(BulkScheduleHintTimingButton(owner_id, channel_id, channel_mention, is_admin, False))
        self.add_item(SDACBackButton(is_admin))


class BulkScheduleGameChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id, is_admin):
        super().__init__(placeholder="Choose the schedule channel", min_values=1, max_values=1, channel_types=[discord.ChannelType.text], row=0)
        self.owner_id = int(owner_id)
        self.is_admin = bool(is_admin)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can bulk schedule games.", ephemeral=True)
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message(
                "I could not access that text channel. Choose a normal server text channel that Sana-Chan can view.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(
            content=(
                "**Bulk Schedule Games**\n"
                f"Channel: {channel.mention}\n"
                "Choose hint timing, then enter the repeating cadence as `DD:HH:MM`. "
                "Each new scheduled question will close any older active game in that channel."
            ),
            view=BulkScheduleHintTimingView(interaction.user.id, channel.id, channel.mention, self.is_admin),
        )



class UseSavedBulkScheduleChannelButton(discord.ui.Button):
    def __init__(self, owner_id, channel_id, is_admin):
        super().__init__(label="Use Saved Channel", style=discord.ButtonStyle.primary, row=2)
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)
        self.is_admin = bool(is_admin)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can bulk schedule games.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("The saved guessing channel is no longer available. Pick a channel instead.", ephemeral=True)
            return
        await interaction.response.edit_message(
            content=(
                "**Bulk Schedule Games**\n"
                f"Channel: {channel.mention}\n"
                "Choose hint timing, then enter the repeating cadence as `DD:HH:MM`. "
                "Each new scheduled question will close any older active game in that channel."
            ),
            view=BulkScheduleHintTimingView(interaction.user.id, channel.id, channel.mention, self.is_admin),
        )


class BulkScheduleGameWizardView(discord.ui.View):
    def __init__(self, is_admin, owner_id, guild_id=None):
        super().__init__(timeout=300)
        self.add_item(BulkScheduleGameChannelSelect(owner_id, is_admin))
        self.add_item(ChannelIdButton("Use Channel ID", owner_id, "bulk_schedule", row=1, is_admin=is_admin))
        guild_config = get_guild_config(guild_id, create=False) if guild_id else {}
        saved_channel_id = guild_config.get("guessing_channel")
        if saved_channel_id:
            self.add_item(UseSavedBulkScheduleChannelButton(owner_id, int(saved_channel_id), is_admin))
        self.add_item(SDACBackButton(is_admin))

class StartLibraryGameModal(discord.ui.Modal):
    def __init__(self, owner_id, channel_id, channel_mention):
        super().__init__(title="Start Library Game")
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)
        self.channel_mention = channel_mention
        self.item_id_input = discord.ui.TextInput(
            label="Library item IDs or range",
            placeholder="0, 301-486, or 301,305,320-350",
            default="0",
            required=False,
            max_length=200,
        )
        self.category_input = discord.ui.TextInput(label="Category filter", placeholder="Optional, for example animeguess", required=False, max_length=80)
        self.random_input = discord.ui.TextInput(label="Random item?", placeholder="yes or no", default="no", required=False, max_length=8)
        self.add_item(self.item_id_input)
        self.add_item(self.category_input)
        self.add_item(self.random_input)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can start library games.", ephemeral=True)
            return
        selection_text = str(self.item_id_input.value or "0").strip() or "0"
        try:
            item_ids = parse_library_item_selection(selection_text)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        item_id = item_ids[0] if len(item_ids) == 1 else 0
        random_value = str(self.random_input.value or "no").strip().casefold()
        random_item = random_value in {"1", "y", "yes", "true", "random"}
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("That channel is no longer available.", ephemeral=True)
            return
        await start_library_game_from_interaction(
            interaction,
            channel,
            item_id=item_id,
            item_ids=item_ids,
            item_selection=selection_text,
            category=str(self.category_input.value or "").strip(),
            random_item=random_item,
        )



async def resolve_selected_text_channel(guild, selected_channel):
    if guild is None or selected_channel is None:
        return None
    try:
        channel_id = int(getattr(selected_channel, "id", 0) or 0)
    except (TypeError, ValueError):
        channel_id = 0
    if channel_id:
        cached_channel = guild.get_channel(channel_id)
        if isinstance(cached_channel, discord.TextChannel):
            return cached_channel
    if isinstance(selected_channel, discord.TextChannel):
        return selected_channel
    if channel_id:
        try:
            fetched_channel = await guild.fetch_channel(channel_id)
        except discord.HTTPException:
            return None
        if isinstance(fetched_channel, discord.TextChannel):
            return fetched_channel
    return None


async def resolve_text_channel_by_id(guild, raw_channel_id):
    if guild is None:
        return None
    raw = str(raw_channel_id or "").strip().replace("<#", "").replace(">", "")
    if not raw.isdigit():
        return None
    channel_id = int(raw)
    cached_channel = guild.get_channel(channel_id)
    if isinstance(cached_channel, discord.TextChannel):
        return cached_channel
    try:
        fetched_channel = await guild.fetch_channel(channel_id)
    except discord.HTTPException:
        return None
    if isinstance(fetched_channel, discord.TextChannel):
        return fetched_channel
    return None


class ChannelIdModal(discord.ui.Modal):
    def __init__(self, owner_id, flow, **kwargs):
        super().__init__(title="Use Channel ID")
        self.owner_id = int(owner_id)
        self.flow = flow
        self.kwargs = kwargs
        self.channel_id_input = discord.ui.TextInput(
            label="Channel ID or mention",
            placeholder="123456789012345678 or #channel",
            required=True,
            max_length=40,
        )
        self.add_item(self.channel_id_input)
        self.category_input = None
        if flow == "submission" and kwargs.get("mode") == "category":
            self.category_input = discord.ui.TextInput(
                label="Category name",
                placeholder="screenshots, clips, art, memes",
                required=True,
                max_length=80,
            )
            self.add_item(self.category_input)

    async def on_submit(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        channel = await resolve_text_channel_by_id(interaction.guild, self.channel_id_input.value)
        if channel is None:
            await interaction.response.send_message(
                "I could not access that channel ID. Make sure it is a text channel in this server and Sana-Chan has View Channel permission.",
                ephemeral=True,
            )
            return

        if self.flow == "community_posting":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can configure community posting.", ephemeral=True)
                return
            post_type = self.kwargs.get("post_type", "")
            await interaction.response.edit_message(
                content=community_posting_setup_content(post_type, channel=channel, step=2, notice="Channel selected by ID. Now choose whether approved posts should be sent there."),
                view=CommunityPostingSetupView(self.owner_id, post_type, channel.id),
            )
            return

        if self.flow == "submission":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can use submission setup controls.", ephemeral=True)
                return
            mode = self.kwargs.get("mode", "submit")
            if mode == "category":
                category = clean_category_name(str(self.category_input.value or "") if self.category_input else "")
                if not category:
                    await interaction.response.send_message("Category name cannot be empty.", ephemeral=True)
                    return
                guild_config = get_guild_config(interaction.guild_id)
                guild_config.setdefault("categories", {})[category] = channel.id
                save_config(config)
                with database() as connection:
                    connection.execute("""
                        INSERT INTO category_history (
                            guild_id, action, category, channel_id,
                            admin_user_id, admin_username, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (
                        str(interaction.guild_id),
                        "set_from_sana_id",
                        category,
                        str(channel.id),
                        str(interaction.user.id),
                        str(interaction.user),
                        utc_now_iso(),
                    ))
                    add_admin_audit_log(
                        connection,
                        interaction.guild_id,
                        "set_category_from_sana_id",
                        interaction.user.id,
                        interaction.user,
                        "category",
                        category,
                        f"Channel {channel.id}.",
                    )
                await interaction.response.edit_message(
                    content=submission_admin_panel_content(interaction.guild_id, interaction.guild, f"Category `{category}` now reposts to {channel.mention}."),
                    view=SubmissionSetupView(True, interaction.user.id),
                )
                return
            guild_config = get_guild_config(interaction.guild_id)
            guild_config["submit_channel"] = channel.id
            save_config(config)
            notice_message = await send_submission_channel_notice(interaction.guild_id, channel, guild_config)
            audit_interaction(interaction, "set_submit_channel_from_sana_id", "channel", channel.id, f"Submit channel set to {channel.id} by ID from /sana.")
            await interaction.response.edit_message(
                content=submission_admin_panel_content(interaction.guild_id, interaction.guild, f"Submit channel set to {channel.mention}. {notice_message}"),
                view=SubmissionSetupView(True, interaction.user.id),
            )
            return

        if self.flow == "guessing_default":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can set the guessing channel.", ephemeral=True)
                return
            guild_config = get_guild_config(interaction.guild_id)
            guild_config["guessing_channel"] = channel.id
            save_config(config)
            audit_interaction(interaction, "set_guessing_channel_from_sana_id", "channel", channel.id, f"Default guessing channel set to {channel.id} by ID from /sana.")
            await interaction.response.edit_message(
                content="**Set Guessing Channel**\n" + f"Saved {channel.mention} as the default guessing-game channel.",
                view=SDACSubmenuView(self.kwargs.get("is_admin", False), self.kwargs.get("section_key", "games")),
            )
            return

        if self.flow == "schedule_game":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can schedule games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content="**Schedule Game**\n" + f"Channel: {channel.mention}\n" + "Should Sana-Chan auto-scale hint timing to fit before the next scheduled question or auto-close time?",
                view=ScheduleHintTimingView(interaction.user.id, channel.id, channel.mention, True),
            )
            return

        if self.flow == "bulk_schedule":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can bulk schedule games.", ephemeral=True)
                return
            await interaction.response.edit_message(
                content=(
                    "**Bulk Schedule Games**\n"
                    f"Channel: {channel.mention}\n"
                    "Choose hint timing, then enter the repeating cadence as `DD:HH:MM`. "
                    "Each new scheduled question will close any older active game in that channel."
                ),
                view=BulkScheduleHintTimingView(interaction.user.id, channel.id, channel.mention, self.kwargs.get("is_admin", False)),
            )
            return

        if self.flow == "start_library":
            if not admin_only(interaction):
                await interaction.response.send_message("Only admins can start library games.", ephemeral=True)
                return
            await interaction.response.send_modal(StartLibraryGameModal(interaction.user.id, channel.id, channel.mention))
            return

        await interaction.response.send_message("Unknown channel-ID flow.", ephemeral=True)


class ChannelIdButton(discord.ui.Button):
    def __init__(self, label, owner_id, flow, row=1, **kwargs):
        super().__init__(label=label, style=discord.ButtonStyle.secondary, row=row)
        self.owner_id = int(owner_id)
        self.flow = flow
        self.kwargs = kwargs

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        await interaction.response.send_modal(ChannelIdModal(self.owner_id, self.flow, **self.kwargs))


class SetGuessingChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id, is_admin, section_key):
        super().__init__(placeholder="Choose the default guessing-game channel", min_values=1, max_values=1, channel_types=[discord.ChannelType.text], row=0)
        self.owner_id = int(owner_id)
        self.is_admin = bool(is_admin)
        self.section_key = section_key

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can set the guessing channel.", ephemeral=True)
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message(
                "I could not access that text channel. Choose a normal server text channel that Sana-Chan can view.",
                ephemeral=True,
            )
            return
        guild_config = get_guild_config(interaction.guild_id)
        guild_config["guessing_channel"] = channel.id
        save_config(config)
        audit_interaction(
            interaction,
            "set_guessing_channel_from_sana",
            "channel",
            channel.id,
            f"Default guessing channel set to {channel.id} from /sana.",
        )
        await interaction.response.edit_message(
            content=(
                "**Set Guessing Channel**\n"
                f"Saved {channel.mention} as the default guessing-game channel."
            ),
            view=SDACSubmenuView(self.is_admin, self.section_key),
        )


class SetGuessingChannelView(discord.ui.View):
    def __init__(self, is_admin, section_key, owner_id):
        super().__init__(timeout=300)
        self.add_item(SetGuessingChannelSelect(owner_id, is_admin, section_key))
        self.add_item(ChannelIdButton("Use Channel ID", owner_id, "guessing_default", row=1, is_admin=is_admin, section_key=section_key))
        self.add_item(SDACBackButton(is_admin, row=4))


class UseSavedGuessingChannelButton(discord.ui.Button):
    def __init__(self, owner_id, channel_id):
        super().__init__(label="Use Saved Channel", style=discord.ButtonStyle.primary, row=2)
        self.owner_id = int(owner_id)
        self.channel_id = int(channel_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can start library games.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("The saved guessing channel is no longer available. Pick a channel instead.", ephemeral=True)
            return
        await interaction.response.send_modal(StartLibraryGameModal(interaction.user.id, channel.id, channel.mention))


class StartLibraryGameChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id):
        super().__init__(placeholder="Choose the guessing-game channel", min_values=1, max_values=1, channel_types=[discord.ChannelType.text], row=0)
        self.owner_id = int(owner_id)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the person who opened this flow can use it.", ephemeral=True)
            return
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can start library games.", ephemeral=True)
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message(
                "I could not access that text channel. Choose a normal server text channel that Sana-Chan can view.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(StartLibraryGameModal(interaction.user.id, channel.id, channel.mention))


class StartLibraryGameWizardView(discord.ui.View):
    def __init__(self, is_admin, section_key, owner_id, guild_id=None):
        super().__init__(timeout=300)
        self.add_item(StartLibraryGameChannelSelect(owner_id))
        self.add_item(ChannelIdButton("Use Channel ID", owner_id, "start_library", row=1))
        guild_config = get_guild_config(guild_id, create=False) if guild_id else {}
        saved_channel_id = guild_config.get("guessing_channel")
        if saved_channel_id:
            self.add_item(UseSavedGuessingChannelButton(owner_id, int(saved_channel_id)))
        self.add_item(SDACBackButton(is_admin))
