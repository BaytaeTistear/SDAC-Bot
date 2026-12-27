# Part of bot.py: command aliases and checks, background error reports, removing submissions
# and the vote and approval buttons.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

def normalize_command_alias(value):
    alias = str(value or "").strip().lower()
    if alias.startswith("/"):
        alias = alias[1:]
    alias = re.sub(r"\s+", "-", alias)
    alias = re.sub(r"[^a-z0-9_-]", "", alias)[:32]
    if alias in {"sana", "sanachan", "sdac"}:
        return ""
    return alias


def command_alias_reserved_names():
    reserved = set(COMMAND_ALIAS_RESERVED)
    reserved.update(command.name for command in tree.get_commands())
    reserved.update(globals().get("PRUNED_SLASH_COMMANDS", []))
    return reserved


def validate_command_alias(value):
    alias = normalize_command_alias(value)
    if not alias:
        return ""
    if alias in command_alias_reserved_names():
        raise ValueError("That command name is reserved. Pick a custom name like `pepo`.")
    if not COMMAND_ALIAS_PATTERN.match(alias):
        raise ValueError("Command names can only use lowercase letters, numbers, hyphens, and underscores.")
    return alias


def command_alias_display(guild_config):
    alias = normalize_command_alias((guild_config or {}).get("command_alias"))
    return f"/{alias}" if alias else "/sana"


def bot_access_disabled_message(guild_config):
    contact = str((guild_config or {}).get("bot_access_contact") or "").strip()
    reason = str((guild_config or {}).get("bot_access_reason") or "").strip()
    lines = ["Sana-Chan access is currently disabled for this server by the Bot Owner."]
    if reason:
        lines.append(f"Reason: {reason[:500]}")
    if contact:
        lines.append(f"Contact: {contact[:500]}")
    return "\n".join(lines)


async def apply_global_command_cooldown(interaction):
    command_name = interaction.command.name if interaction.command else ""
    seconds = LOW_COST_COMMAND_COOLDOWNS.get(command_name, 0)
    if seconds <= 0:
        return True
    message, remaining = command_cooldown_message(
        f"slash:{command_name}",
        interaction.guild_id,
        interaction.user.id,
        seconds,
    )
    if not message:
        return True
    record_rate_limit_event(
        interaction.guild_id,
        interaction.user.id,
        interaction.user,
        f"slash:{command_name}",
        command_name,
        remaining,
        "Global slash command cooldown.",
    )
    try:
        await interaction.response.send_message(message, ephemeral=True)
    except discord.InteractionResponded:
        await interaction.followup.send(message, ephemeral=True)
    return False


async def sdac_global_interaction_check(interaction):
    refresh_config_from_database()
    if not interaction.guild_id:
        return True
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if interaction.type is discord.InteractionType.autocomplete:
        return True  # Only suggestions while typing; the command itself is checked when it's sent.
    command = interaction.command
    # /coins daily belongs to the service that owns /coins.
    command_name = (getattr(command, "root_parent", None) or command).name if command else ""
    if guild_config.get("bot_access_disabled"):
        if command_name in {"commands", "admincommands"}:
            return True
        message = bot_access_disabled_message(guild_config)
        try:
            await interaction.response.send_message(message, ephemeral=True)
        except discord.InteractionResponded:
            await interaction.followup.send(message, ephemeral=True)
        return False
    if command is not None and command_is_off(guild_config, command.qualified_name) and command_name not in ALWAYS_ON:
        await interaction.response.send_message(
            f"`/{command.qualified_name}` is turned off on this server. An admin can turn it on from the Commands page on the website.", ephemeral=True)
        return False
    service = service_for_command(command_name)
    if service and not feature_enabled(guild_config, service):
        message = service_off_message(service)
        try:
            await interaction.response.send_message(message, ephemeral=True)
        except discord.InteractionResponded:
            await interaction.followup.send(message, ephemeral=True)
        return False
    return await apply_global_command_cooldown(interaction)


def service_off_message(service):
    label = SERVICE_LABELS.get(service, service.replace("_", " ").title())
    return f"**{label}** is turned off on this server. A server admin can turn it on from the Services page on the website."


tree.interaction_check = sdac_global_interaction_check


def refresh_known_guilds():
    changed = False
    for guild in bot.guilds:
        guild_config = get_guild_config(guild.id)
        if guild_config.get("guild_name") != guild.name:
            guild_config["guild_name"] = guild.name
            changed = True
    if changed:
        save_config(config)


def write_bot_status(event="heartbeat"):
    payload = {
        "event": event,
        "updated_at": utc_now_iso(),
        "release": os.getenv("SDAC_RELEASE") or "development",
        "release_tag": os.getenv("SDAC_RELEASE_TAG") or "latest-official",
        "instance_id": BOT_INSTANCE_ID,
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
        "base_dir": str(BASE_DIR),
        "bot_user": str(bot.user) if bot.user else "",
        "bot_id": str(bot.user.id) if bot.user else "",
        "guild_count": len(bot.guilds),
        "slash_commands_synced": slash_commands_synced,
        "guilds": [
            {
                "id": str(guild.id),
                "name": guild.name,
                "member_count": guild.member_count,
            }
            for guild in bot.guilds
        ],
    }
    try:
        BOT_STATUS_FILE.write_text(
            json.dumps(payload, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as error:
        print(f"Could not write bot status file: {error}", flush=True)


async def delete_discord_message(channel_id, message_id):
    if not channel_id or not message_id:
        return True, ""
    try:
        channel = bot.get_channel(int(channel_id))
        if channel is None:
            channel = await bot.fetch_channel(int(channel_id))
        message = await channel.fetch_message(int(message_id))
        await message.delete()
        return True, ""
    except discord.NotFound:
        return True, ""
    except discord.Forbidden:
        return False, "The bot does not have permission to delete the Discord message."
    except discord.HTTPException as error:
        return False, f"Discord deletion failed: {error}"


async def delete_guess_game_message(row):
    deleted, message = await delete_discord_message(
        row["channel_id"],
        row["message_id"],
    )
    if not deleted:
        print(f"Could not delete old guessing game message: {message}", flush=True)
    cleanup_files([row["media_path"]])


async def close_active_guess_game(guild_id, channel_id, status):
    with database() as connection:
        row = connection.execute("""
            SELECT *
            FROM guess_games
            WHERE guild_id = ?
              AND channel_id = ?
              AND status = 'active'
            ORDER BY started_at DESC, id DESC
            LIMIT 1
        """, (str(guild_id), str(channel_id))).fetchone()
        if row:
            connection.execute("""
                UPDATE guess_games
                SET status = ?,
                    solved_at = COALESCE(solved_at, ?)
                WHERE id = ?
            """, (status, utc_now_iso(), row["id"]))
            connection.execute("""
                DELETE FROM guess_cooldowns
                WHERE guild_id = ? AND channel_id = ?
            """, (str(guild_id), str(channel_id)))

    if row:
        await delete_guess_game_message(row)
    return row


def guess_leaderboard_lines(connection, guild_id, channel_id, month, limit=10):
    rows = connection.execute("""
        SELECT username, points
        FROM guess_points
        WHERE guild_id = ?
          AND channel_id = ?
          AND month = ?
        ORDER BY points DESC, username ASC
        LIMIT ?
    """, (str(guild_id), str(channel_id), month, limit)).fetchall()

    if not rows:
        return ["No points yet."]

    return [
        f"{index}. {row['username']} - {row['points']} point(s)"
        for index, row in enumerate(rows, start=1)
    ]


async def configured_summary_channel(game, fallback_channel):
    guild_config = get_guild_config(game["guild_id"], create=False)
    channel_id = guild_config.get("game_summary_channel")
    if not channel_id:
        return fallback_channel
    channel = bot.get_channel(int(channel_id))
    if channel is None:
        try:
            channel = await bot.fetch_channel(int(channel_id))
        except discord.HTTPException:
            channel = None
    return channel or fallback_channel


def configured_notification_channel_id(guild_id, event_key):
    if not event_key:
        return None
    with database() as connection:
        row = connection.execute("""
            SELECT channel_id
            FROM admin_notifications
            WHERE guild_id = ?
              AND event_key = ?
              AND enabled = 1
            LIMIT 1
        """, (str(guild_id), event_key)).fetchone()
    return row["channel_id"] if row else None


async def send_error_notification(guild_id, message, event_key="system_errors"):
    guild_config = get_guild_config(guild_id, create=False)
    try:
        channel_id = configured_notification_channel_id(guild_id, event_key)
    except sqlite3.Error:
        channel_id = None
    channel_id = channel_id or guild_config.get("error_channel")
    if not channel_id:
        return False
    channel = bot.get_channel(int(channel_id))
    if channel is None:
        try:
            channel = await bot.fetch_channel(int(channel_id))
        except discord.HTTPException:
            channel = None
    if channel is not None:
        try:
            event_label = NOTIFICATION_EVENT_LABELS.get(event_key, "System Error")
            await channel.send(f"**SDAC {event_label}**\n{message}")
            return True
        except discord.HTTPException:
            pass
    return False


async def send_system_error_notification(message, event_key="system_errors"):
    sent_guilds = set()
    sent = 0
    for guild_id in config.get("guilds", {}):
        if guild_id in sent_guilds:
            continue
        sent_guilds.add(guild_id)
        if await send_error_notification(guild_id, message, event_key):
            sent += 1
    return sent


async def report_background_error(name, error):
    capture_exception(error)
    print(f"{name} failed: {error}", flush=True)
    await send_system_error_notification(
        f"`{name}` failed: `{error}`",
        "system_errors",
    )


def fetch_github_release(tag):
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SDAC-Bot/3.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    api_request = Request(
        f"https://api.github.com/repos/{RELEASE_REPO}/releases/tags/{tag}",
        headers=headers,
    )
    with urlopen(api_request, timeout=12) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return {
        "tag": payload.get("tag_name") or tag,
        "name": payload.get("name") or "",
        "published_at": payload.get("published_at") or "",
        "updated_at": payload.get("updated_at") or "",
        "html_url": payload.get("html_url") or f"https://github.com/{RELEASE_REPO}/releases/tag/{tag}",
    }


async def announce_official_release_if_changed():
    release = await asyncio.to_thread(fetch_github_release, "latest-official")
    tag = str(release.get("tag") or "").strip()
    if not tag:
        return
    release_key = "|".join([
        tag,
        str(release.get("name") or ""),
        str(release.get("published_at") or ""),
        str(release.get("updated_at") or ""),
    ])
    state = config.setdefault("release_announcements", {})
    previous_key = str(state.get("latest_official_key") or "").strip()
    previous_tag = str(state.get("latest_official_tag") or "").strip()
    if previous_key == release_key:
        return
    if not previous_tag and not os.getenv("SDAC_ANNOUNCE_EXISTING_OFFICIAL_RELEASE"):
        state["latest_official_tag"] = tag
        state["latest_official_key"] = release_key
        state["latest_official_name"] = release.get("name") or ""
        state["latest_official_published_at"] = release.get("published_at") or ""
        state["updated_at"] = utc_now_iso()
        state["last_send_count"] = 0
        state["last_skip_reason"] = "initial_release_seen"
        save_config(config)
        return
    message = (
        f"New official SDAC release available: **{release.get('name') or tag}**\n"
        f"Tag: `{tag}`\n"
        f"Published: `{release.get('published_at') or 'unknown'}`\n"
        f"Release: {release.get('html_url')}\n"
        "Update with `sdac-update latest-official` after you are ready to deploy it."
    )
    sent = await send_system_error_notification(message, "release_announcements")
    state["latest_official_name"] = release.get("name") or ""
    state["latest_official_published_at"] = release.get("published_at") or ""
    state["updated_at"] = utc_now_iso()
    state["last_send_count"] = sent
    if sent:
        state["latest_official_tag"] = tag
        state["latest_official_key"] = release_key
        state["last_skip_reason"] = ""
    else:
        state["last_skip_reason"] = "no_release_announcement_routes"
    save_config(config)


async def announce_guess_summary(channel, game, reason):
    guild_config = get_guild_config(game["guild_id"], create=False)
    target_channel = await configured_summary_channel(game, channel)
    if target_channel is None:
        return
    with database() as connection:
        correct_rows = connection.execute("""
            SELECT username
            FROM guess_correct_guesses
            WHERE game_id = ?
            ORDER BY guessed_at ASC
        """, (game["id"],)).fetchall()
        leaderboard = guess_leaderboard_lines(
            connection,
            game["guild_id"],
            game["channel_id"],
            current_month_key(guild_config),
            limit=10,
        )

    correct_names = (
        ", ".join(row["username"] for row in correct_rows)
        if correct_rows
        else "Nobody"
    )
    await target_channel.send(
        f"**Guessing Game Summary ({reason})**\n"
        f"Answer: **{game['answer_display']}**\n"
        f"Correct guessers: {correct_names}\n\n"
        "**Top 10 This Month**\n"
        + "\n".join(leaderboard)
    )


async def remove_submission_record(
    submission_id,
    actor_user_id,
    actor_username,
    reason,
):
    with database() as connection:
        row = connection.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()

    if not row:
        return False, "Submission not found."

    deleted, message = await delete_discord_message(
        row["repost_channel_id"],
        row["repost_message_id"],
    )
    if not deleted:
        return False, message

    deleted, message = await delete_discord_message(
        row["approval_channel_id"],
        row["approval_message_id"],
    )
    if not deleted:
        return False, message

    with database() as connection:
        add_moderation_history(
            connection,
            row,
            "remove",
            actor_user_id,
            actor_username,
            reason,
        )
        add_admin_audit_log(
            connection,
            row["guild_id"],
            "remove_submission",
            actor_user_id,
            actor_username,
            "submission",
            row["id"],
            reason,
        )
        connection.execute(
            "DELETE FROM submissions WHERE id = ?",
            (submission_id,),
        )
        connection.execute(
            "DELETE FROM media_fingerprints WHERE submission_id = ?",
            (submission_id,),
        )
        connection.execute(
            "DELETE FROM submission_reports WHERE submission_id = ?",
            (submission_id,),
        )

    cleanup_files(split_values(row["media_paths"] or row["file_paths"]))
    return True, "Submission removed from Discord and the database."


class VoteView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Vote",
        style=discord.ButtonStyle.secondary,
        custom_id="sdac_star_vote",
    )
    async def star_vote(self, interaction, button):
        repost_message_id = str(interaction.message.id)
        user_id = str(interaction.user.id)

        vote_added = False
        for _attempt in range(5):
            with database() as connection:
                row = connection.execute("""
                    SELECT id, COALESCE(voters, '') AS voters
                    FROM submissions
                    WHERE repost_message_id = ? AND status = 'posted'
                """, (repost_message_id,)).fetchone()

                if not row:
                    await interaction.response.send_message(
                        "This post is not registered in the SDAC database.",
                        ephemeral=True,
                    )
                    return

                voters = get_voters(row["voters"])
                if user_id in voters:
                    await interaction.response.send_message(
                        "You already voted for this post.",
                        ephemeral=True,
                    )
                    return

                voters.add(user_id)
                cursor = connection.execute("""
                    UPDATE submissions
                    SET stars = COALESCE(stars, 0) + 1, voters = ?
                    WHERE id = ?
                      AND status = 'posted'
                      AND COALESCE(voters, '') = ?
                """, (
                    save_voters(voters),
                    row["id"],
                    row["voters"],
                ))
                vote_added = bool(cursor.rowcount)
            if vote_added:
                break

        if not vote_added:
            await interaction.response.send_message(
                "That post changed while your vote was being saved. Please try again.",
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            "Vote added.",
            ephemeral=True,
        )


class ApprovalView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def get_pending_row(self, interaction):
        with database() as connection:
            return connection.execute("""
                SELECT *
                FROM submissions
                WHERE approval_message_id = ? AND status = 'pending'
            """, (str(interaction.message.id),)).fetchone()

    @discord.ui.button(
        label="Approve",
        style=discord.ButtonStyle.success,
        custom_id="sdac_approve_submission",
    )
    async def approve(self, interaction, button):
        if not admin_only(interaction):
            log_admin_action(
                interaction.guild_id,
                "admin_button_denied",
                interaction.user.id,
                interaction.user,
                "button",
                "approve_submission",
                "Non-admin attempted to approve a submission.",
            )
            await interaction.response.send_message(
                "Administrator permission is required.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        row = await self.get_pending_row(interaction)
        if not row:
            await interaction.followup.send(
                "This submission is no longer pending.",
                ephemeral=True,
            )
            return

        target_channel = bot.get_channel(int(row["repost_channel_id"]))
        if target_channel is None:
            try:
                target_channel = await bot.fetch_channel(
                    int(row["repost_channel_id"])
                )
            except discord.HTTPException:
                target_channel = None
        if target_channel is None:
            await interaction.followup.send(
                "The target category channel could not be found.",
                ephemeral=True,
            )
            return

        try:
            repost = await send_submission_message(
                target_channel,
                submission_content(row),
                row,
                VoteView(),
            )
        except (discord.HTTPException, OSError) as error:
            await interaction.followup.send(
                f"Approval failed: `{error}`",
                ephemeral=True,
            )
            return

        approval_claimed = False
        with database() as connection:
            cursor = connection.execute("""
                UPDATE submissions
                SET status = 'posted',
                    repost_message_id = ?,
                    repost_channel_id = ?,
                    approved_at = ?
                WHERE id = ? AND status = 'pending'
            """, (
                str(repost.id),
                str(target_channel.id),
                utc_now_iso(),
                row["id"],
            ))
            approval_claimed = bool(cursor.rowcount)
            if approval_claimed:
                add_moderation_history(
                    connection,
                    row,
                    "approve",
                    interaction.user.id,
                    interaction.user,
                )
                add_admin_audit_log(
                    connection,
                    row["guild_id"],
                    "approve_submission",
                    interaction.user.id,
                    interaction.user,
                    "submission",
                    row["id"],
                    f"Posted to channel {target_channel.id}.",
                )

        if not approval_claimed:
            try:
                await repost.delete()
            except discord.HTTPException:
                pass
            await interaction.followup.send(
                "This submission was handled by another admin.",
                ephemeral=True,
            )
            return

        await interaction.message.edit(
            content=interaction.message.content + "\n\nApproved.",
            view=None,
        )
        await interaction.followup.send(
            f"Submission `{row['id']}` approved.",
            ephemeral=True,
        )

    @discord.ui.button(
        label="Reject",
        style=discord.ButtonStyle.danger,
        custom_id="sdac_reject_submission",
    )
    async def reject(self, interaction, button):
        if not admin_only(interaction):
            log_admin_action(
                interaction.guild_id,
                "admin_button_denied",
                interaction.user.id,
                interaction.user,
                "button",
                "reject_submission",
                "Non-admin attempted to reject a submission.",
            )
            await interaction.response.send_message(
                "Administrator permission is required.",
                ephemeral=True,
            )
            return

        row = await self.get_pending_row(interaction)
        if not row:
            await interaction.response.send_message(
                "This submission is no longer pending.",
                ephemeral=True,
            )
            return

        rejection_claimed = False
        with database() as connection:
            cursor = connection.execute(
                "DELETE FROM submissions WHERE id = ? AND status = 'pending'",
                (row["id"],),
            )
            rejection_claimed = bool(cursor.rowcount)
            if rejection_claimed:
                add_moderation_history(
                    connection,
                    row,
                    "reject",
                    interaction.user.id,
                    interaction.user,
                )
                add_admin_audit_log(
                    connection,
                    row["guild_id"],
                    "reject_submission",
                    interaction.user.id,
                    interaction.user,
                    "submission",
                    row["id"],
                    "Rejected from approval queue.",
                )
                connection.execute(
                    "DELETE FROM media_fingerprints WHERE submission_id = ?",
                    (row["id"],),
                )
                connection.execute(
                    "DELETE FROM submission_reports WHERE submission_id = ?",
                    (row["id"],),
                )

        if not rejection_claimed:
            await interaction.response.send_message(
                "This submission was handled by another admin.",
                ephemeral=True,
            )
            return

        cleanup_files(split_values(row["media_paths"] or row["file_paths"]))
        await interaction.message.edit(
            content=interaction.message.content + "\n\nRejected.",
            attachments=[],
            view=None,
        )
        await interaction.response.send_message(
            f"Submission `{row['id']}` rejected.",
            ephemeral=True,
        )
