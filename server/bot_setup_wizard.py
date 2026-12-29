# Part of bot.py: setup status, diagnostics and the guided setup wizard's forms and menus.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

def setup_status_rows(guild_config):
    categories = guild_config.get("categories") or {}
    admin_roles = [
        role_id
        for role_id in guild_config.get("admin_role_ids", [])
        if str(role_id).strip()
    ]
    rows = [
        {
            "label": "Admin role",
            "ok": bool(admin_roles),
            "value": (
                ", ".join(f"<@&{role_id}>" for role_id in admin_roles)
                if admin_roles
                else "Not set"
            ),
            "required": True,
        },
        {
            "label": "Submit channel",
            "ok": bool(guild_config.get("submit_channel")),
            "value": channel_display(guild_config.get("submit_channel")),
            "required": True,
        },
        {
            "label": "Submission categories",
            "ok": bool(categories),
            "value": (
                ", ".join(
                    f"`{name}` -> {channel_display(channel_id)}"
                    for name, channel_id in sorted(categories.items())
                )
                if categories
                else "Not set"
            ),
            "required": True,
        },
        {
            "label": "Branding",
            "ok": bool(guild_config.get("brand_name")),
            "value": (
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or "Default SDAC"
            ),
            "required": False,
        },
        {
            "label": "Bot name",
            "ok": bool(guild_config.get("bot_nickname")),
            "value": guild_config.get("bot_nickname") or "Default bot username (optional)",
            "required": False,
        },
        {
            "label": "Bot image",
            "ok": bool(config.get("bot_avatar_updated_at")),
            "value": (
                f"Updated {config.get('bot_avatar_updated_at')}"
                if config.get("bot_avatar_updated_at")
                else "Default Discord bot image (optional)"
            ),
            "required": False,
        },
        {
            "label": "Approval queue",
            "ok": (
                not guild_config.get("approval_enabled")
                or bool(guild_config.get("approval_channel"))
            ),
            "value": (
                f"Enabled in {channel_display(guild_config.get('approval_channel'))}"
                if guild_config.get("approval_enabled")
                else "Disabled"
            ),
            "required": False,
        },
        {
            "label": "Weekly top posts",
            "ok": bool(guild_config.get("daily_top_channel")),
            "value": (
                f"{channel_display(guild_config.get('daily_top_channel'))} "
                f"on {guild_config.get('weekly_top_day', 'sunday').title()} "
                f"at {guild_config.get('daily_top_time_utc', '00:00')}"
            ),
            "required": False,
        },
        {
            "label": "Timezone",
            "ok": bool(guild_config.get("timezone")),
            "value": guild_config.get("timezone", "UTC"),
            "required": False,
        },
        {
            "label": "Game summary channel",
            "ok": bool(guild_config.get("game_summary_channel")),
            "value": channel_display(guild_config.get("game_summary_channel")),
            "required": False,
        },
        {
            "label": "Error channel",
            "ok": bool(guild_config.get("error_channel")),
            "value": channel_display(guild_config.get("error_channel")),
            "required": False,
        },
        {
            "label": "Command launcher",
            "ok": True,
            "value": command_alias_display(guild_config),
            "required": False,
        },
        {
            "label": "Command sync",
            "ok": slash_commands_synced,
            "value": "Synced" if slash_commands_synced else "Not synced in this process",
            "required": False,
        },
    ]
    return rows


def setup_wizard_content(guild_config, page=1, notice=""):
    rows = setup_status_rows(guild_config)
    required_rows = [row for row in rows if row["required"]]
    complete_required = sum(1 for row in required_rows if row["ok"])
    page_titles = {
        1: "Basics",
        2: "Channels And Schedule",
        3: "Features And Finish",
    }
    lines = [
        "**Sana-Chan Setup Wizard**",
        f"Page {page} of 3: {page_titles.get(page, 'Setup')}",
        f"Required progress: `{complete_required}/{len(required_rows)}`",
    ]
    if notice:
        lines.extend(["", notice])

    lines.append("")
    lines.append("**Required Setup**")
    for row in required_rows:
        status = "[OK]" if row["ok"] else "[MISSING]"
        lines.append(f"{status} {row['label']}: {row['value']}")

    lines.append("")
    lines.append("**Recommended Setup**")
    for row in rows:
        if row["required"]:
            continue
        status = "[OK]" if row["ok"] else "[OPTIONAL]"
        lines.append(f"{status} {row['label']}: {row['value']}")

    lines.append("")
    if page == 1:
        lines.append(
            "Use the controls below to set an admin role, submit channel, "
            "categories, and approval queue."
        )
    elif page == 2:
        lines.append(
            "Use the controls below to set weekly posts, game summaries, "
            "error notifications, timezone, and weekly schedule."
        )
    else:
        lines.append(
            "Use the controls below to choose enabled features, optionally set the bot name "
            "and image, set an optional server command launcher, sync Discord commands, "
            "and run a setup test."
        )
    return "\n".join(lines)[:1900]


def setup_modal_allowed(interaction, owner_id, guild_id):
    return (
        interaction.guild is not None
        and str(interaction.guild_id) == str(guild_id)
        and interaction.user.id == owner_id
        and admin_only(interaction)
    )


def command_sync_status_lines(guild, guild_config):
    alias = normalize_command_alias((guild_config or {}).get("command_alias"))
    alias_display = f"/{alias}" if alias else "None"
    global_names = sorted(command.name for command in tree.get_commands())
    guild_commands = []
    if guild is not None:
        discord_guild = discord.Object(id=guild.id)
        guild_commands = sorted(command.name for command in tree.get_commands(guild=discord_guild))
    guild_command_set = set(guild_commands)
    intentional_guild_commands = (set(GUILD_FAST_SLASH_COMMANDS) & set(global_names)) if guild is not None else set()
    expected_guild = ({alias} if alias else set()) | intentional_guild_commands
    unexpected_guild = sorted(guild_command_set - expected_guild)
    unexpected_duplicates = sorted((set(global_names) & guild_command_set) - intentional_guild_commands)
    lines = [
        f"Global commands active: `{', '.join('/' + name for name in global_names) or 'none'}`",
        f"Server alias: `{alias_display}`",
        f"Guild-specific commands: `{', '.join('/' + name for name in guild_commands) or 'none'}`",
    ]
    if unexpected_duplicates:
        lines.append("Duplicate guild command copies: `found - sync commands to clear them`")
    elif unexpected_guild:
        lines.append("Duplicate guild command copies: `clear pending - unexpected guild commands remain`")
    else:
        lines.append("Duplicate guild command copies: `cleared`")
        if intentional_guild_commands:
            lines.append("Server-fast event commands: `" + ", ".join("/" + name for name in sorted(intentional_guild_commands)) + "`")
    lines.append("Slash command sync state: `synced`" if slash_commands_synced else "Slash command sync state: `not synced in this process`")
    return lines


def command_visibility_audit_lines(guild=None, guild_config=None):
    global_names = sorted(command.name for command in tree.get_commands())
    visible_expected = sorted(CORE_SLASH_COMMANDS)
    missing = sorted(set(visible_expected) - set(global_names))
    extra = sorted(set(global_names) - set(visible_expected)) if SIMPLIFIED_SLASH_COMMANDS else []
    lines = ["**Command Visibility Audit**"]
    lines.append(f"Expected public globals: `{', '.join('/' + name for name in visible_expected)}`")
    lines.append(f"Currently registered globals: `{', '.join('/' + name for name in global_names) or 'none'}`")
    if missing:
        lines.append("[MISSING] Missing public globals: " + ", ".join(f"`/{name}`" for name in missing))
    else:
        lines.append("[OK] Required public globals are registered.")
    if extra:
        lines.append("[WARN] Extra global commands visible in simplified mode: " + ", ".join(f"`/{name}`" for name in extra))
    else:
        lines.append("[OK] Advanced commands are behind `/sana` in simplified mode.")
    if guild is not None:
        lines.extend(command_sync_status_lines(guild, guild_config or {}))
    return lines


async def setup_test_lines(guild, guild_config):
    rows = setup_status_rows(guild_config)
    required_rows = [row for row in rows if row["required"]]
    missing_required = [row["label"] for row in required_rows if not row["ok"]]
    lines = ["**Sana-Chan Setup Test**"]
    if missing_required:
        lines.append("[MISSING] Required setup: " + ", ".join(missing_required))
    else:
        lines.append("[OK] Required setup is complete.")

    try:
        with database() as connection:
            table_names = {
                row["name"]
                for row in connection.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                """).fetchall()
            }
            missing_tables = sorted(REQUIRED_TABLES - table_names)
        if missing_tables:
            lines.append("[MISSING] Database tables: " + ", ".join(missing_tables))
        else:
            lines.append(f"[OK] Database schema v{SCHEMA_VERSION} is ready.")
    except sqlite3.Error as error:
        lines.append(f"[MISSING] Database check failed: {error}")

    for directory in (MEDIA_DIR, BACKUP_DIR):
        try:
            ensure_directory_writable(directory)
            lines.append(f"[OK] Writable: `{directory.name}/`")
        except OSError as error:
            lines.append(f"[MISSING] `{directory.name}/` is not writable: {error}")

    channel_ids = configured_channel_ids(guild_config)
    if not channel_ids:
        lines.append("[MISSING] No configured channels were found.")
    seen = set()
    for channel_id in channel_ids:
        channel_key = str(channel_id)
        if channel_key in seen:
            continue
        seen.add(channel_key)
        guild_channel = await resolve_guild_channel(guild, channel_id)
        if guild_channel is None:
            lines.append(f"[MISSING] `{channel_id}` was not found or visible.")
            continue
        summary = bot_permission_summary(guild, guild_channel)
        status = "[MISSING]" if summary.startswith("Missing required") else "[OK]"
        lines.append(f"{status} {guild_channel.mention}: {summary}")

    lines.extend(command_visibility_audit_lines(guild, guild_config)[1:])
    public_url = os.getenv("SDAC_PUBLIC_URL") or os.getenv("SDAC_DOMAIN") or ""
    if public_url:
        lines.append(f"[OK] Public URL/domain configured: `{public_url}`")
    else:
        lines.append("[OPTIONAL] Set `SDAC_PUBLIC_URL` or `SDAC_DOMAIN` for links.")
    return lines


def save_setup_test_run(interaction, lines):
    missing_count = sum(1 for line in lines if line.startswith("[MISSING]"))
    status = "passed" if missing_count == 0 else "needs_attention"
    summary = f"{status.replace('_', ' ').title()}; {missing_count} issue(s)."
    with database() as connection:
        connection.execute("""
            INSERT INTO setup_test_runs (
                guild_id, actor_user_id, actor_username, status,
                summary, details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            str(interaction.guild_id),
            str(interaction.user.id),
            str(interaction.user),
            status,
            summary,
            json.dumps({"lines": lines}, separators=(",", ":")),
            utc_now_iso(),
        ))
    return status, summary


async def diagnostic_lines(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    lines = await setup_test_lines(interaction.guild, guild_config)
    with database() as connection:
        active_games = connection.execute(
            "SELECT COUNT(*) FROM guess_games WHERE guild_id = ? AND status = 'active'",
            (str(interaction.guild_id),),
        ).fetchone()[0]
        scheduled_games = connection.execute(
            "SELECT COUNT(*) FROM scheduled_games WHERE guild_id = ? AND status IN ('queued', 'starting', 'running')",
            (str(interaction.guild_id),),
        ).fetchone()[0]
        import_jobs = connection.execute(
            "SELECT COUNT(*) FROM background_jobs WHERE guild_id = ? AND job_type = 'guess_library_bulk_import' AND status IN ('queued', 'running', 'retry')",
            (str(interaction.guild_id),),
        ).fetchone()[0]
    try:
        with database() as connection:
            connection.execute("""
                SELECT username, favorites, watching, manga_favorites, manga_reading,
                       mal_profile_url, anilist_profile_url, anime_preview_images,
                       manga_preview_images, anime_completed, anime_planned,
                       anime_on_hold, manga_completed, manga_planned,
                       manga_on_hold, mal_profile_json, anilist_profile_json,
                       updated_at
                FROM anime_profiles
                WHERE guild_id = ?
                LIMIT 1
            """, (str(interaction.guild_id),)).fetchone()
        anime_profile_storage = "[OK] Anime profile storage and account columns are readable."
    except Exception as error:
        capture_exception(error)
        anime_profile_storage = f"[MISSING] Anime profile storage check failed (`{type(error).__name__}`). Restart after updating, then retry."
    oauth_ready = bool(
        (os.getenv("SANA_DISCORD_CLIENT_ID") or os.getenv("SDAC_DISCORD_CLIENT_ID") or os.getenv("DISCORD_CLIENT_ID"))
        and (os.getenv("SANA_DISCORD_CLIENT_SECRET") or os.getenv("SDAC_DISCORD_CLIENT_SECRET") or os.getenv("DISCORD_CLIENT_SECRET"))
    )
    lines.extend([
        "",
        "**Runtime Diagnostics**",
        f"[OK] Bot user: `{bot.user}`",
        f"[OK] Connected guilds: `{len(bot.guilds)}`",
        f"[OK] Database path: `{DB_FILE}`",
        f"[OK] Config path: `{CONFIG_FILE}`",
        f"[OK] Release: `{os.getenv('SDAC_RELEASE') or 'development'}`",
        f"[OK] Dashboard URL: `{DASHBOARD_BASE_URL}`",
        f"[OK] Active games in this server: `{active_games}`",
        f"[OK] Scheduled games queued/running: `{scheduled_games}`",
        f"[OK] Active import jobs: `{import_jobs}`",
        anime_profile_storage,
        ("[OK] Discord OAuth env is configured." if oauth_ready else "[MISSING] Discord OAuth env is missing client ID or secret."),
        ("[OK] Discord token is loaded." if bool(TOKEN) else "[MISSING] Discord token is missing."),
        ("[OK] Public URL/domain configured." if (os.getenv("SDAC_PUBLIC_URL") or os.getenv("SDAC_DOMAIN") or os.getenv("SANA_PUBLIC_URL") or os.getenv("SANA_DOMAIN")) else "[OPTIONAL] Public URL/domain is not configured."),
    ])
    return lines


def command_visibility_self_test_lines():
    command_names = {command.name for command in tree.get_commands()}
    required = {"sana", "submit", "guess", "hint"}
    extra_visible = sorted(command_names - required) if SIMPLIFIED_SLASH_COMMANDS else []
    lines = []
    missing = sorted(required - command_names)
    lines.append("[OK] Main slash commands are visible." if not missing else "[MISSING] Missing slash command(s): `" + "`, `".join(missing) + "`.")
    lines.append("[OK] Advanced commands are hidden behind `/sana`." if not extra_visible else "[WARN] Extra visible command(s): `" + "`, `".join(extra_visible[:8]) + "`.")
    return lines


async def self_test_lines(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    lines = ["**Sana-Chan Self Tests**"]
    lines.extend(command_visibility_self_test_lines())
    lines.append("[OK] Admin permissions accepted." if admin_only(interaction) else "[MISSING] Admin permissions were not accepted.")
    lines.append("[OK] Submission channel configured." if guild_config.get("submit_channel_id") else "[WARN] Submission channel is not set.")
    lines.append("[OK] Guessing channel configured." if guild_config.get("guessing_channel") else "[WARN] Guessing channel is not set.")
    lines.append("[OK] Public dashboard URL is HTTPS." if DASHBOARD_BASE_URL.startswith("https://") else "[WARN] Dashboard URL should be HTTPS before launch.")
    with database() as connection:
        schema = connection.execute("SELECT version FROM schema_version WHERE id = 1").fetchone()
        queued = connection.execute("SELECT COUNT(*) FROM scheduled_games WHERE guild_id = ? AND status IN ('queued', 'starting')", (str(interaction.guild_id),)).fetchone()[0]
        running_imports = connection.execute("SELECT COUNT(*) FROM background_jobs WHERE guild_id = ? AND status IN ('queued', 'running', 'retry')", (str(interaction.guild_id),)).fetchone()[0]
    lines.append(f"[OK] Database schema: `{schema['version'] if schema else 'unknown'}`.")
    lines.append(f"[OK] Queued scheduled games: `{queued}`.")
    lines.append(f"[OK] Active background jobs: `{running_imports}`.")
    lines.append(f"[OK] Dashboard live status: {DASHBOARD_BASE_URL}/admin/live-status")
    return lines


async def live_status_lines(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    bot_seen = BOT_STATUS_FILE.exists()
    db_size = DB_FILE.stat().st_size if DB_FILE.exists() else 0
    backup_count = len(list(BACKUP_DIR.glob("*.db"))) if BACKUP_DIR.exists() else 0
    with database() as connection:
        active_games = connection.execute("SELECT COUNT(*) FROM guess_games WHERE guild_id = ? AND status = 'active'", (str(interaction.guild_id),)).fetchone()[0]
        scheduled_rows = connection.execute("""
            SELECT id, channel_id, starts_at, status, category, library_item_id, close_after_minutes, scale_hint_timing, created_by_name
            FROM scheduled_games
            WHERE guild_id = ? AND status IN ('queued', 'starting', 'running')
            ORDER BY starts_at ASC, id ASC
            LIMIT 5
        """, (str(interaction.guild_id),)).fetchall()
        failed_imports = connection.execute("SELECT COUNT(*) FROM background_jobs WHERE guild_id = ? AND job_type = 'guess_library_bulk_import' AND status = 'failed'", (str(interaction.guild_id),)).fetchone()[0]
    lines = [
        "**Sana-Chan Live Status**",
        f"Version: `{os.getenv('SDAC_RELEASE') or 'development'}`",
        f"Dashboard: {DASHBOARD_BASE_URL}",
        f"Bot heartbeat file: `{'seen' if bot_seen else 'missing'}`",
        f"Database: `{format_bytes(db_size)}` at `{DB_FILE}`",
        f"Backups found: `{backup_count}`",
        f"Active games: `{active_games}`",
        f"Failed imports needing cleanup/retry: `{failed_imports}`",
        f"OAuth: `{'configured' if (os.getenv('SANA_DISCORD_CLIENT_ID') or os.getenv('SDAC_DISCORD_CLIENT_ID')) and (os.getenv('SANA_DISCORD_CLIENT_SECRET') or os.getenv('SDAC_DISCORD_CLIENT_SECRET')) else 'needs env'}`",
    ]
    if scheduled_rows:
        lines.append("**Next Scheduled Games**")
        timezone_info = get_guild_timezone(guild_config)
        for row in scheduled_rows:
            starts_at = parse_database_datetime(row["starts_at"])
            starts_text = starts_at.astimezone(timezone_info).strftime("%Y-%m-%d %H:%M %Z") if starts_at else (row["starts_at"] or "unknown")
            lines.append(f"- `#{row['id']}` {channel_display(row['channel_id'])} `{row['status']}` at `{starts_text}` category `{row['category'] or 'any'}` item `{row['library_item_id'] or 'auto'}`")
    else:
        lines.append("No queued or running scheduled games.")
    return lines

def doctor_summary_lines(lines):
    missing = [line for line in lines if str(line).startswith("[MISSING]")]
    warnings = [line for line in lines if str(line).startswith("[WARN]") or str(line).startswith("[OPTIONAL]")]
    ok_count = sum(1 for line in lines if str(line).startswith("[OK]"))
    summary = [
        "**Sana-Chan Doctor**",
        f"Ready checks: `{ok_count}`",
        f"Blockers: `{len(missing)}`",
        f"Warnings: `{len(warnings)}`",
    ]
    if missing:
        summary.append("**Fix First**")
        summary.extend(missing[:6])
    else:
        summary.append("[OK] No blocking setup issues found in the Discord doctor.")
    if warnings:
        summary.append("**Polish Next**")
        summary.extend(warnings[:4])
    summary.extend([
        "**Dashboard Follow-Ups**",
        f"Go Live Checklist: {DASHBOARD_BASE_URL}/admin/go-live-checklist",
        f"Install Doctor: {DASHBOARD_BASE_URL}/admin/install-doctor",
        f"Release Checklist: {DASHBOARD_BASE_URL}/admin/release-checklist",
    ])
    return summary


async def run_sana_doctor_action(interaction, is_admin, section_key):
    if not admin_only(interaction):
        await interaction.response.send_message("Only admins can use the Doctor.", ephemeral=True)
        return True
    await interaction.response.defer(ephemeral=True)
    lines = await diagnostic_lines(interaction)
    status, summary = save_setup_test_run(interaction, lines)
    audit_interaction(
        interaction,
        "run_doctor_from_hub",
        "guild",
        interaction.guild_id,
        f"Ran /sana doctor: {summary}",
    )
    content_lines = doctor_summary_lines(lines)
    content_lines.insert(1, f"Saved doctor result: `{status}`.")
    await interaction.edit_original_response(
        content="\n".join(content_lines)[:1900],
        view=SDACSubmenuView(is_admin, section_key),
    )
    return True

class SetupCategoryModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id, channel_id, channel_mention):
        super().__init__(title="Add Setup Category")
        self.owner_id = owner_id
        self.guild_id = str(guild_id)
        self.channel_id = int(channel_id)
        self.channel_mention = channel_mention
        self.category_input = discord.ui.TextInput(
            label="Category name",
            placeholder="screenshots, clips, memes",
            max_length=50,
        )
        self.add_item(self.category_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use this modal.",
                ephemeral=True,
            )
            return

        category = clean_category_name(str(self.category_input.value))
        if not category:
            await interaction.response.send_message(
                "Category name cannot be empty.",
                ephemeral=True,
            )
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
                "setup:set",
                category,
                str(self.channel_id),
                str(interaction.user.id),
                str(interaction.user),
                utc_now_iso(),
            ))
            add_admin_audit_log(
                connection,
                interaction.guild_id,
                "setup_set_category",
                interaction.user.id,
                interaction.user,
                "category",
                category,
                f"Channel {self.channel_id}.",
            )
        await interaction.response.send_message(
            setup_wizard_content(
                guild_config,
                page=1,
                notice=(
                    f"Category `{category}` now posts to "
                    f"{self.channel_mention}."
                ),
            ),
            view=SetupWizardView(interaction.user.id, interaction.guild_id, 1),
            ephemeral=True,
        )


class SetupScheduleModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id):
        super().__init__(title="Weekly Schedule")
        self.owner_id = owner_id
        self.guild_id = str(guild_id)
        self.weekday_input = discord.ui.TextInput(
            label="Weekly day",
            placeholder="sunday",
            default="sunday",
            max_length=20,
        )
        self.time_input = discord.ui.TextInput(
            label="Weekly time",
            placeholder="00:00",
            default="00:00",
            max_length=5,
        )
        self.add_item(self.weekday_input)
        self.add_item(self.time_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use this modal.",
                ephemeral=True,
            )
            return

        day = normalize_weekday(str(self.weekday_input.value))
        if day is None:
            await interaction.response.send_message(
                "Choose a valid weekday, like `sunday` or `monday`.",
                ephemeral=True,
            )
            return
        raw_time = str(self.time_input.value or "").strip()
        if not re.match(r"^\d{2}:\d{2}$", raw_time):
            await interaction.response.send_message(
                "Time must be in `HH:MM` format.",
                ephemeral=True,
            )
            return
        hour, minute = [int(part) for part in raw_time.split(":")]
        if hour > 23 or minute > 59:
            await interaction.response.send_message(
                "Time must be between `00:00` and `23:59`.",
                ephemeral=True,
            )
            return

        guild_config = get_guild_config(interaction.guild_id)
        guild_config["weekly_top_day"] = day
        guild_config["daily_top_time_utc"] = raw_time
        save_config(config)
        audit_interaction(
            interaction,
            "setup_set_weekly_schedule",
            "schedule",
            raw_time,
            f"Weekly top set to {day} {raw_time}.",
        )
        await interaction.response.send_message(
            setup_wizard_content(
                guild_config,
                page=2,
                notice=f"Weekly schedule set to `{day.title()}` at `{raw_time}`.",
            ),
            view=SetupWizardView(interaction.user.id, interaction.guild_id, 2),
            ephemeral=True,
        )


class SetupTimezoneModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id):
        super().__init__(title="Server Timezone")
        self.owner_id = owner_id
        self.guild_id = str(guild_id)
        self.timezone_input = discord.ui.TextInput(
            label="IANA timezone",
            placeholder="America/New_York",
            default="UTC",
            max_length=80,
        )
        self.add_item(self.timezone_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use this modal.",
                ephemeral=True,
            )
            return

        timezone_name = str(self.timezone_input.value or "").strip()
        try:
            selected_timezone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError:
            await interaction.response.send_message(
                "That timezone was not found. Use an IANA name like "
                "`America/Los_Angeles`, `America/New_York`, or `UTC`.",
                ephemeral=True,
            )
            return

        guild_config = get_guild_config(interaction.guild_id)
        guild_config["timezone"] = timezone_name
        save_config(config)
        current_time = datetime.now(selected_timezone).strftime("%Y-%m-%d %H:%M")
        audit_interaction(
            interaction,
            "setup_set_timezone",
            "timezone",
            timezone_name,
            f"Current configured local time was {current_time}.",
        )
        await interaction.response.send_message(
            setup_wizard_content(
                guild_config,
                page=2,
                notice=(
                    f"Timezone set to `{timezone_name}`. Current time there "
                    f"is `{current_time}`."
                ),
            ),
            view=SetupWizardView(interaction.user.id, interaction.guild_id, 2),
            ephemeral=True,
        )


class SetupBrandingModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id):
        super().__init__(title="Server Branding")
        self.owner_id = owner_id
        self.guild_id = str(guild_id)
        guild_config = get_guild_config(guild_id, create=False)
        self.name_input = discord.ui.TextInput(
            label="Display name",
            placeholder="SDAC, Free The Fishies, etc.",
            default=(
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or ""
            )[:80],
            max_length=80,
            required=False,
        )
        self.accent_input = discord.ui.TextInput(
            label="Accent color",
            placeholder="#7c9cff",
            default=(guild_config.get("brand_accent") or "#7c9cff")[:16],
            max_length=16,
            required=False,
        )
        self.logo_input = discord.ui.TextInput(
            label="Logo URL",
            placeholder="https://example.com/logo.png",
            default=(guild_config.get("brand_logo_url") or "")[:200],
            max_length=200,
            required=False,
        )
        self.add_item(self.name_input)
        self.add_item(self.accent_input)
        self.add_item(self.logo_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use this modal.",
                ephemeral=True,
            )
            return

        accent = str(self.accent_input.value or "").strip() or "#7c9cff"
        if not re.match(r"^#[0-9A-Fa-f]{6}$", accent):
            await interaction.response.send_message(
                "Accent color must be a hex color like `#7c9cff`.",
                ephemeral=True,
            )
            return

        guild_config = get_guild_config(interaction.guild_id)
        guild_config["brand_name"] = str(self.name_input.value or "").strip()[:80]
        guild_config["brand_accent"] = accent
        guild_config["brand_logo_url"] = str(self.logo_input.value or "").strip()[:200]
        save_config(config)
        audit_interaction(
            interaction,
            "setup_set_branding",
            "guild",
            interaction.guild_id,
            "Updated server branding from Discord setup wizard.",
        )
        await interaction.response.send_message(
            setup_wizard_content(
                guild_config,
                page=3,
                notice="Server branding saved.",
            ),
            view=SetupWizardView(interaction.user.id, interaction.guild_id, 3),
            ephemeral=True,
        )


def normalize_bot_nickname(value):
    nickname = str(value or "").strip()
    if len(nickname) > 32:
        raise ValueError("Bot nickname must be 32 characters or fewer.")
    if any(character in nickname for character in "\r\n"):
        raise ValueError("Bot nickname cannot contain line breaks.")
    return nickname


async def apply_bot_nickname(guild, nickname):
    if guild is None:
        raise ValueError("This action must be used in a Discord server.")
    bot_member = guild.me
    if bot_member is None:
        raise ValueError("The bot member could not be found in this server.")
    await bot_member.edit(nick=nickname or None, reason="SDAC setup bot nickname update")


class SetupBotNicknameModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id):
        super().__init__(title="Bot Name")
        self.owner_id = owner_id
        self.guild_id = str(guild_id)
        guild_config = get_guild_config(guild_id, create=False)
        self.nickname_input = discord.ui.TextInput(
            label="Bot nickname in this server",
            placeholder="Sana-Chan Bot, Media Helper, etc. Blank resets.",
            default=(guild_config.get("bot_nickname") or "")[:32],
            max_length=32,
            required=False,
        )
        self.add_item(self.nickname_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use this modal.",
                ephemeral=True,
            )
            return
        try:
            nickname = normalize_bot_nickname(self.nickname_input.value)
            await apply_bot_nickname(interaction.guild, nickname)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        except discord.Forbidden:
            await interaction.response.send_message(
                "I could not change my nickname. Give the bot Manage Nicknames and make sure its role is high enough.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as error:
            await interaction.response.send_message(
                f"Discord rejected the nickname update: `{error}`",
                ephemeral=True,
            )
            return

        guild_config = get_guild_config(interaction.guild_id)
        guild_config["bot_nickname"] = nickname
        save_config(config)
        audit_interaction(
            interaction,
            "setup_set_bot_nickname",
            "guild",
            interaction.guild_id,
            f"Set bot nickname to {nickname or 'default bot username'}.",
        )
        notice = (
            f"Bot nickname set to `{nickname}`."
            if nickname
            else "Bot nickname reset to the global bot username."
        )
        await interaction.response.send_message(
            setup_wizard_content(guild_config, page=3, notice=notice),
            view=SetupWizardView(interaction.user.id, interaction.guild_id, 3),
            ephemeral=True,
        )


BOT_AVATAR_MIME_TYPES = {
    "image/png": "png",
    "image/jpeg": "jpeg",
    "image/gif": "gif",
    "image/webp": "webp",
}
BOT_AVATAR_MAX_BYTES = 8 * 1024 * 1024


def normalize_bot_avatar_url(value):
    avatar_url = str(value or "").strip()
    if not avatar_url:
        raise ValueError("Enter an HTTPS image URL for the bot image.")
    if any(character in avatar_url for character in "\r\n"):
        raise ValueError("Bot image URL cannot contain line breaks.")
    if not avatar_url.lower().startswith("https://"):
        raise ValueError("Bot image URL must start with https://.")
    if len(avatar_url) > 500:
        raise ValueError("Bot image URL must be 500 characters or fewer.")
    return avatar_url


def validate_bot_avatar_bytes(data, content_type):
    if not data:
        raise ValueError("Bot image file is empty.")
    if len(data) > BOT_AVATAR_MAX_BYTES:
        raise ValueError("Bot image must be 8 MB or smaller.")
    mime_type = str(content_type or "").split(";", 1)[0].strip().lower()
    if mime_type not in BOT_AVATAR_MIME_TYPES:
        raise ValueError("Bot image must be PNG, JPEG, GIF, or WebP.")
    return mime_type


def fetch_bot_avatar_url(avatar_url):
    avatar_url = normalize_bot_avatar_url(avatar_url)
    request = Request(avatar_url, headers={"User-Agent": "SDAC-Bot/4.1"})
    with urlopen(request, timeout=12) as response:
        content_type = response.headers.get("Content-Type", "")
        data = response.read(BOT_AVATAR_MAX_BYTES + 1)
    return data, validate_bot_avatar_bytes(data, content_type), avatar_url


async def apply_bot_avatar_from_url(avatar_url):
    data, _content_type, normalized_url = await asyncio.to_thread(fetch_bot_avatar_url, avatar_url)
    if bot.user is None:
        raise ValueError("The bot user is not ready yet.")
    await bot.user.edit(avatar=data)
    return normalized_url


class SetupBotAvatarModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id):
        super().__init__(title="Bot Image")
        self.owner_id = owner_id
        self.guild_id = str(guild_id)
        self.avatar_url_input = discord.ui.TextInput(
            label="HTTPS image URL",
            placeholder="https://example.com/sana-avatar.png",
            max_length=500,
            required=True,
        )
        self.add_item(self.avatar_url_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use this modal.",
                ephemeral=True,
            )
            return
        if not bot_owner_only(interaction):
            await interaction.response.send_message(
                "Only bot owners can change the global bot image.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            normalized_url = await apply_bot_avatar_from_url(self.avatar_url_input.value)
        except ValueError as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        except (HTTPError, URLError, TimeoutError) as error:
            await interaction.followup.send(
                f"I could not download that image URL: `{error}`",
                ephemeral=True,
            )
            return
        except discord.HTTPException as error:
            await interaction.followup.send(
                f"Discord rejected the bot image update: `{error}`",
                ephemeral=True,
            )
            return

        updated_at = datetime.now(timezone.utc).isoformat()
        config["bot_avatar_updated_at"] = updated_at
        config["bot_avatar_source"] = normalized_url
        save_config(config)
        audit_interaction(
            interaction,
            "setup_set_bot_avatar",
            "bot",
            "@me",
            "Updated the global Discord bot avatar from /sana.",
        )
        guild_config = get_guild_config(interaction.guild_id)
        await interaction.followup.send(
            setup_wizard_content(
                guild_config,
                page=3,
                notice="Global bot image updated. Discord may take a moment to refresh it everywhere.",
            ),
            view=SetupWizardView(interaction.user.id, interaction.guild_id, 3),
            ephemeral=True,
        )


class SetupCommandAliasModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id):
        super().__init__(title="Command Launcher")
        self.owner_id = owner_id
        self.guild_id = str(guild_id)
        guild_config = get_guild_config(guild_id, create=False)
        self.alias_input = discord.ui.TextInput(
            label="Slash command name",
            placeholder="sdac, pepo, etc.",
            default=command_alias_display(guild_config).lstrip("/"),
            max_length=32,
            required=False,
        )
        self.add_item(self.alias_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use this modal.",
                ephemeral=True,
            )
            return

        try:
            alias = validate_command_alias(self.alias_input.value)
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return

        guild_config = get_guild_config(interaction.guild_id)
        guild_config["command_alias"] = alias
        save_config(config)
        audit_interaction(
            interaction,
            "setup_set_command_alias",
            "guild",
            interaction.guild_id,
            f"Set command launcher to {command_alias_display(guild_config)}.",
        )
        try:
            await sync_guild_slash_commands(interaction.guild)
            notice = (
                f"Command launcher saved as `{command_alias_display(guild_config)}`. "
                "Discord may take a minute to show the updated server command."
            )
        except Exception as error:
            capture_exception(error)
            notice = (
                f"Command launcher saved as `{command_alias_display(guild_config)}`, "
                f"but Discord sync failed: `{error}`"
            )
        await interaction.response.send_message(
            setup_wizard_content(guild_config, page=3, notice=notice),
            view=SetupWizardView(interaction.user.id, interaction.guild_id, 3),
            ephemeral=True,
        )



def find_guild_role_by_query(guild, query):
    if guild is None:
        return None, "This must be used inside a Discord server."
    query = str(query or "").strip()
    if not query:
        return None, "Enter a role mention, role ID, or exact role name."
    mention_match = re.fullmatch(r"<@&(\d+)>", query)
    role_id = mention_match.group(1) if mention_match else query
    if role_id.isdigit():
        role = guild.get_role(int(role_id))
        if role:
            return role, ""
        return None, f"No role with ID `{role_id}` was found in this server."
    lowered = query.casefold()
    exact_matches = [role for role in guild.roles if role.name.casefold() == lowered]
    if len(exact_matches) == 1:
        return exact_matches[0], ""
    if len(exact_matches) > 1:
        return None, "Multiple roles have that exact name. Paste the role ID instead."
    partial_matches = [role for role in guild.roles if lowered in role.name.casefold()]
    if len(partial_matches) == 1:
        return partial_matches[0], ""
    if len(partial_matches) > 1:
        sample = ", ".join(role.name for role in partial_matches[:8])
        return None, f"Multiple roles matched: {sample}. Paste the role ID for the one you want."
    return None, f"No role named `{query}` was found in this server."


async def save_setup_admin_role(interaction, role, refresh_view=None):
    if role is None:
        await interaction.response.send_message("Choose a valid server role.", ephemeral=True)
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
        "setup_set_admin_role",
        "role",
        role.id,
        f"Added Sana-Chan admin role {role.name}.",
    )
    notice = f"{role.mention} can now manage Sana-Chan."
    if refresh_view is not None:
        await refresh_view.refresh(interaction, notice)
    else:
        await interaction.response.send_message(notice, ephemeral=True)


class SetupAdminRoleModal(discord.ui.Modal, title="Set Admin Role"):
    role_input = discord.ui.TextInput(
        label="Role mention, exact name, or ID",
        placeholder="@Moderators, Moderators, or 123456789012345678",
        required=True,
        max_length=120,
    )

    async def on_submit(self, interaction):
        if not admin_only(interaction):
            await interaction.response.send_message("Only admins can use this setup control.", ephemeral=True)
            return
        role, error = find_guild_role_by_query(interaction.guild, str(self.role_input.value or ""))
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return
        await save_setup_admin_role(interaction, role)


class SetupRoleSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(
            placeholder="Step 1: choose a Sana-Chan admin role",
            min_values=1,
            max_values=1,
            row=0,
        )

    async def callback(self, interaction):
        if not await self.view.ensure_allowed(interaction):
            return
        role = self.values[0]
        await save_setup_admin_role(
            interaction,
            role,
            refresh_view=self.view,
        )


class SetupChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, setup_action, placeholder, row):
        super().__init__(
            placeholder=placeholder,
            min_values=1,
            max_values=1,
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            row=row,
        )
        self.setup_action = setup_action

    async def callback(self, interaction):
        if not await self.view.ensure_allowed(interaction):
            return
        channel = await resolve_selected_text_channel(interaction.guild, self.values[0])
        if channel is None:
            await interaction.response.send_message(
                "I could not access that text channel. Choose a normal server text channel that Sana-Chan can view.",
                ephemeral=True,
            )
            return
        guild_config = get_guild_config(interaction.guild_id)

        if self.setup_action == "category":
            await interaction.response.send_modal(
                SetupCategoryModal(
                    interaction.user.id,
                    interaction.guild_id,
                    channel.id,
                    channel.mention,
                )
            )
            return

        await interaction.response.defer()
        updates = {
            "submit": ("submit_channel", "setup_set_submit_channel"),
            "approval": ("approval_channel", "setup_set_approval_channel"),
            "weekly": ("daily_top_channel", "setup_set_weekly_channel"),
            "summary": ("game_summary_channel", "setup_set_game_summary_channel"),
            "error": ("error_channel", "setup_set_error_channel"),
        }
        config_key, audit_action = updates[self.setup_action]
        guild_config[config_key] = channel.id
        if self.setup_action == "approval":
            guild_config["approval_enabled"] = True
        save_config(config)
        notice_message = ""
        if self.setup_action == "submit":
            notice_message = await send_submission_channel_notice(
                interaction.guild_id,
                channel,
                guild_config,
            )
        audit_interaction(
            interaction,
            audit_action,
            "channel",
            channel.id,
            "Set by Discord setup wizard.",
        )
        refresh_message = f"{channel.mention} saved for `{config_key}`."
        if notice_message:
            refresh_message += f"\n{notice_message}"
        refreshed_config = get_guild_config(interaction.guild_id, create=False)
        await interaction.edit_original_response(
            content=setup_wizard_content(refreshed_config, self.view.page, refresh_message),
            view=SetupWizardView(self.view.owner_id, self.view.guild_id, self.view.page),
        )


class SetupFeatureGroupSelect(discord.ui.Select):
    """Picks a group of features. Discord allows 25 choices in one menu, and
    Sana has more features than that, so each group has a menu of its own."""

    def __init__(self, guild_config, chosen=""):
        super().__init__(
            placeholder="Turn features on or off: choose a group",
            options=[
                discord.SelectOption(
                    label=group["label"],
                    value=group["key"],
                    description=f"{sum(item['enabled'] for item in group['services'])} of {len(group['services'])} on",
                    default=group["key"] == chosen,
                )
                for group in service_rows(guild_config.get("features"))
            ][:25],
            row=0,
        )

    async def callback(self, interaction):
        if not await self.view.ensure_allowed(interaction):
            return
        await show_setup_features(interaction, self.view.owner_id, self.view.guild_id, self.values[0])


class SetupFeatureSelect(discord.ui.Select):
    def __init__(self, group):
        services = group["services"][:25]
        super().__init__(
            placeholder=f"{group['label']}: none are on",
            min_values=0,
            max_values=len(services),
            options=[
                discord.SelectOption(
                    label=item["label"][:100],
                    value=item["key"],
                    description=item["description"][:100],
                    default=item["enabled"],
                )
                for item in services
            ],
            row=1,
        )
        self.group_key = group["key"]
        self.shown = [item["key"] for item in services]

    async def callback(self, interaction):
        if not await self.view.ensure_allowed(interaction):
            return
        guild_config = get_guild_config(interaction.guild_id)
        features = guild_config.setdefault("features", {})
        # Only what this menu shows: features in other groups stay as they are.
        for feature_key in self.shown:
            features[feature_key] = feature_key in self.values
        save_config(config)
        audit_interaction(
            interaction,
            "setup_set_features",
            "features",
            self.group_key,
            "Updated feature toggles from Discord setup wizard.",
        )
        await show_setup_features(interaction, self.view.owner_id, self.view.guild_id, self.group_key, "Saved.")


async def show_setup_features(interaction, owner_id, guild_id, group_key, notice=""):
    guild_config = get_guild_config(guild_id, create=False)
    group = next(group for group in service_rows(guild_config.get("features")) if group["key"] == group_key)
    lines = ["**Sana-Chan Setup Wizard**", f"Features: {group['label']}"]
    if notice:
        lines.append(notice)
    lines.append("")
    lines.extend(f"{'[ON]' if item['enabled'] else '[OFF]'} {item['label']}" for item in group["services"])
    lines.extend(["", "In the second menu, tick what should be on. Some features also need settings on the website before they do anything."])
    await interaction.response.edit_message(
        content="\n".join(lines)[:1900],
        view=SetupFeaturesView(owner_id, guild_id, group),
    )


class SetupPresetSelect(discord.ui.Select):
    def __init__(self, guild_config):
        options = []
        selected_preset = guild_config.get("setup_preset") or ""
        for preset_key, preset in SETUP_PRESETS.items():
            options.append(discord.SelectOption(
                label=preset["label"],
                value=preset_key,
                description=preset["description"],
                default=selected_preset == preset_key,
            ))
        super().__init__(
            placeholder="Apply a setup preset",
            min_values=1,
            max_values=1,
            options=options,
            row=1,
        )

    async def callback(self, interaction):
        if not await self.view.ensure_allowed(interaction):
            return
        preset_key = self.values[0]
        preset = SETUP_PRESETS.get(preset_key)
        if not preset:
            await interaction.response.send_message(
                "Unknown setup preset.",
                ephemeral=True,
            )
            return
        guild_config = get_guild_config(interaction.guild_id)
        guild_config["setup_preset"] = preset_key
        guild_config["approval_enabled"] = bool(preset["approval_enabled"])
        features = guild_config.setdefault("features", {})
        # Only what the preset is about: plugins set up elsewhere stay as they are.
        features.update(preset["features"])
        save_config(config)
        audit_interaction(
            interaction,
            "setup_apply_preset",
            "preset",
            preset_key,
            f"Applied setup preset {preset['label']}.",
        )
        await self.view.refresh(
            interaction,
            f"`{preset['label']}` preset applied. Review channels before finishing.",
        )



class SetupChannelIdModal(discord.ui.Modal, title="Setup Channel IDs"):
    def __init__(self, owner_id, guild_id, page, actions):
        super().__init__()
        self.owner_id = int(owner_id)
        self.guild_id = str(guild_id)
        self.page = int(page or 1)
        self.actions = list(actions)
        labels = {
            "submit": "Submission channel ID",
            "category": "Category repost channel ID",
            "approval": "Approval channel ID",
            "weekly": "Weekly top channel ID",
            "summary": "Game summary channel ID",
            "error": "Error notification channel ID",
        }
        for action in self.actions:
            self.add_item(discord.ui.TextInput(
                label=labels[action],
                placeholder="Optional channel ID or mention",
                required=False,
                max_length=40,
            ))
        self.category_name_input = None
        if "category" in self.actions:
            self.category_name_input = discord.ui.TextInput(
                label="Category name if category ID is used",
                placeholder="screenshots, clips, art, memes",
                required=False,
                max_length=80,
            )
            self.add_item(self.category_name_input)

    async def on_submit(self, interaction):
        if not setup_modal_allowed(interaction, self.owner_id, self.guild_id):
            await interaction.response.send_message("Only the admin who opened this setup wizard can use this modal.", ephemeral=True)
            return
        values = []
        for action, child in zip(self.actions, self.children):
            raw_value = str(getattr(child, "value", "") or "").strip()
            if raw_value:
                values.append((action, raw_value))
        if not values:
            await interaction.response.send_message("Enter at least one channel ID.", ephemeral=True)
            return
        guild_config = get_guild_config(interaction.guild_id)
        notices = []
        for action, raw_value in values:
            channel = await resolve_text_channel_by_id(interaction.guild, raw_value)
            if channel is None:
                notices.append(f"`{raw_value}` was not found or is not visible to Sana-Chan.")
                continue
            if action == "category":
                category = clean_category_name(str(self.category_name_input.value or "") if self.category_name_input else "")
                if not category:
                    notices.append("Category channel ID was ignored because no category name was entered.")
                    continue
                guild_config.setdefault("categories", {})[category] = channel.id
                notices.append(f"Category `{category}` now posts to {channel.mention}.")
                audit_interaction(interaction, "setup_set_category_by_id", "category", category, f"Channel {channel.id}.")
                continue
            updates = {
                "submit": ("submit_channel", "setup_set_submit_channel"),
                "approval": ("approval_channel", "setup_set_approval_channel"),
                "weekly": ("daily_top_channel", "setup_set_weekly_channel"),
                "summary": ("game_summary_channel", "setup_set_game_summary_channel"),
                "error": ("error_channel", "setup_set_error_channel"),
            }
            config_key, audit_action = updates[action]
            guild_config[config_key] = channel.id
            if action == "approval":
                guild_config["approval_enabled"] = True
            notices.append(f"{channel.mention} saved for `{config_key}`.")
            audit_interaction(interaction, audit_action, "channel", channel.id, "Set by channel ID in Discord setup wizard.")
        save_config(config)
        if any(action == "submit" for action, _raw in values):
            submit_channel_id = guild_config.get("submit_channel")
            submit_channel = interaction.guild.get_channel(int(submit_channel_id)) if submit_channel_id else None
            if submit_channel:
                notice_message = await send_submission_channel_notice(interaction.guild_id, submit_channel, guild_config)
                if notice_message:
                    notices.append(notice_message)
        await interaction.response.send_message(
            setup_wizard_content(guild_config, self.page, "\n".join(notices)),
            view=SetupWizardView(self.owner_id, self.guild_id, self.page),
            ephemeral=True,
        )


class SetupButton(discord.ui.Button):
    def __init__(self, label, setup_action, style=discord.ButtonStyle.secondary, row=4):
        super().__init__(label=label, style=style, row=row)
        self.setup_action = setup_action

    async def callback(self, interaction):
        if not await self.view.ensure_allowed(interaction):
            return
        await self.view.handle_button(interaction, self.setup_action)


class SetupWizardView(discord.ui.View):
    def __init__(self, owner_id, guild_id, page=1):
        super().__init__(timeout=900)
        self.owner_id = int(owner_id)
        self.guild_id = str(guild_id)
        self.page = max(1, min(3, int(page or 1)))
        guild_config = get_guild_config(guild_id, create=False)

        if self.page == 1:
            self.add_item(SetupRoleSelect())
            self.add_item(SetupChannelSelect(
                "submit",
                "Step 2: choose the submission channel",
                1,
            ))
            self.add_item(SetupChannelSelect(
                "category",
                "Step 3: choose a category repost channel",
                2,
            ))
            self.add_item(SetupChannelSelect(
                "approval",
                "Optional: choose approval channel and enable approval",
                3,
            ))
            self.add_item(SetupButton("Channel IDs", "channel_ids", row=4))
            self.add_item(SetupButton("Disable Approval", "disable_approval", row=4))
            self.add_item(SetupButton("Next", "next", discord.ButtonStyle.primary, 4))
        elif self.page == 2:
            self.add_item(SetupChannelSelect(
                "weekly",
                "Optional: choose weekly top channel",
                0,
            ))
            self.add_item(SetupChannelSelect(
                "summary",
                "Optional: choose guessing game summary channel",
                1,
            ))
            self.add_item(SetupChannelSelect(
                "error",
                "Optional: choose error notification channel",
                2,
            ))
            self.add_item(SetupButton("Weekly Schedule", "weekly_schedule", row=3))
            self.add_item(SetupButton("Timezone", "timezone", row=3))
            self.add_item(SetupButton("Channel IDs", "channel_ids", row=3))
            self.add_item(SetupButton("Back", "back", row=4))
            self.add_item(SetupButton("Next", "next", discord.ButtonStyle.primary, 4))
        else:
            self.add_item(SetupFeatureGroupSelect(guild_config))
            self.add_item(SetupPresetSelect(guild_config))
            self.add_item(SetupButton("Branding", "branding", row=2))
            self.add_item(SetupButton("Bot Name", "bot_name", row=2))
            self.add_item(SetupButton("Bot Image", "bot_image", row=2))
            self.add_item(SetupButton("Command Name", "command_alias", row=3))
            self.add_item(SetupButton("Sync Commands", "sync_commands", row=3))
            self.add_item(SetupButton("Permission Check", "permission_check", row=3))
            self.add_item(SetupButton("Full Setup Test", "setup_test", row=3))
            self.add_item(SetupButton("Refresh", "refresh", row=3))
            self.add_item(SetupButton("Back", "back", row=4))
            self.add_item(SetupButton("Finish", "finish", discord.ButtonStyle.success, 4))

    async def ensure_allowed(self, interaction):
        if not interaction.guild or str(interaction.guild_id) != self.guild_id:
            await interaction.response.send_message(
                "This setup wizard belongs to another server.",
                ephemeral=True,
            )
            return False
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the admin who opened this setup wizard can use these controls.",
                ephemeral=True,
            )
            return False
        if not admin_only(interaction):
            await interaction.response.send_message(
                "Only admins can use this setup wizard.",
                ephemeral=True,
            )
            return False
        return True

    async def refresh(self, interaction, notice=""):
        guild_config = get_guild_config(interaction.guild_id, create=False)
        await interaction.response.edit_message(
            content=setup_wizard_content(guild_config, self.page, notice),
            view=SetupWizardView(self.owner_id, self.guild_id, self.page),
        )

    async def handle_button(self, interaction, action):
        if action == "next":
            page = min(3, self.page + 1)
            guild_config = get_guild_config(interaction.guild_id, create=False)
            await interaction.response.edit_message(
                content=setup_wizard_content(guild_config, page),
                view=SetupWizardView(self.owner_id, self.guild_id, page),
            )
            return
        if action == "back":
            page = max(1, self.page - 1)
            guild_config = get_guild_config(interaction.guild_id, create=False)
            await interaction.response.edit_message(
                content=setup_wizard_content(guild_config, page),
                view=SetupWizardView(self.owner_id, self.guild_id, page),
            )
            return
        if action == "refresh":
            await self.refresh(interaction, "Setup status refreshed.")
            return
        if action == "channel_ids":
            actions = ["submit", "category", "approval"] if self.page == 1 else ["weekly", "summary", "error"]
            await interaction.response.send_modal(
                SetupChannelIdModal(interaction.user.id, interaction.guild_id, self.page, actions)
            )
            return
        if action == "disable_approval":
            guild_config = get_guild_config(interaction.guild_id)
            guild_config["approval_enabled"] = False
            save_config(config)
            audit_interaction(
                interaction,
                "setup_disable_approval",
                "approval",
                "disabled",
                "Disabled from Discord setup wizard.",
            )
            await self.refresh(interaction, "Approval queue disabled.")
            return
        if action == "weekly_schedule":
            await interaction.response.send_modal(
                SetupScheduleModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "timezone":
            await interaction.response.send_modal(
                SetupTimezoneModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "branding":
            await interaction.response.send_modal(
                SetupBrandingModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "bot_name":
            await interaction.response.send_modal(
                SetupBotNicknameModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "bot_image":
            if not bot_owner_only(interaction):
                await interaction.response.send_message("Only bot owners can change the global bot image.", ephemeral=True)
                return
            await interaction.response.send_modal(
                SetupBotAvatarModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "command_alias":
            await interaction.response.send_modal(
                SetupCommandAliasModal(interaction.user.id, interaction.guild_id)
            )
            return
        if action == "sync_commands":
            await self.send_command_sync(interaction)
            return
        if action == "permission_check":
            await self.send_permission_check(interaction)
            return
        if action == "setup_test":
            await self.send_setup_test(interaction)
            return
        if action == "finish":
            guild_config = get_guild_config(interaction.guild_id, create=False)
            await interaction.response.edit_message(
                content=(
                    setup_wizard_content(
                        guild_config,
                        self.page,
                        "Setup wizard closed. Run `/sana` any time to reopen it.",
                    )
                ),
                view=None,
            )

    async def send_command_sync(self, interaction):
        await interaction.response.defer(ephemeral=True)
        guild_config = get_guild_config(interaction.guild_id, create=False)
        synced_global, synced = await sync_public_and_guild_slash_commands(interaction.guild)
        audit_interaction(
            interaction,
            "setup_sync_commands",
            "guild",
            interaction.guild_id,
            f"Published {len(synced_global)} global and synced {len(synced)} guild command(s) from setup wizard.",
        )
        lines = [
            "**Sana-Chan Command Sync**",
            f"Published {len(synced_global)} global command(s) and synced {len(synced)} server command(s).",
        ]
        lines.extend(command_sync_status_lines(interaction.guild, guild_config))
        lines.append("Discord may take a minute to refresh the command picker.")
        await interaction.edit_original_response(
            content="\n".join(lines)[:1900],
            view=SetupWizardView(self.owner_id, self.guild_id, self.page),
        )

    async def send_permission_check(self, interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild_config = get_guild_config(interaction.guild_id, create=False)
        text = await permission_check_message(interaction.guild, guild_config)
        audit_interaction(
            interaction,
            "setup_check_permissions",
            "guild",
            interaction.guild_id,
            f"Checked {len(configured_channel_ids(guild_config))} channel(s).",
        )
        await interaction.followup.send(text, ephemeral=True)

    async def send_setup_test(self, interaction):
        guild_config = get_guild_config(interaction.guild_id, create=False)
        lines = await setup_test_lines(interaction.guild, guild_config)
        status, summary = save_setup_test_run(interaction, lines)
        audit_interaction(
            interaction,
            "setup_full_test",
            "guild",
            interaction.guild_id,
            f"Ran full setup test from Discord setup wizard: {summary}",
        )
        lines.insert(1, f"Saved result: `{status}`.")
        await interaction.response.send_message(
            "\n".join(lines)[:1900],
            ephemeral=True,
        )


class SetupFeaturesView(SetupWizardView):
    """One group of features, opened from page 3 of the wizard."""

    def __init__(self, owner_id, guild_id, group):
        super().__init__(owner_id, guild_id, 3)
        self.clear_items()
        self.add_item(SetupFeatureGroupSelect(get_guild_config(guild_id, create=False), group["key"]))
        self.add_item(SetupFeatureSelect(group))
        self.add_item(SetupButton("Back To Setup", "refresh", row=2))
