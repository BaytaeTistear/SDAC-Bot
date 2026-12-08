# Part of bot.py: guessing games: scheduling, starting, hints, guesses and closing games.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

def schedule_library_game_record(
    interaction,
    channel,
    starts_at,
    item_id=0,
    item_ids=None,
    category="",
    random_item=True,
    close_after_minutes=0,
    scale_hint_timing=True,
):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        raise ValueError("Guessing games are currently disabled for this server.")
    if starts_at <= datetime.now(timezone.utc):
        raise ValueError("Scheduled game time must be in the future.")
    if close_after_minutes < 0 or close_after_minutes > 10080:
        raise ValueError("Auto-close minutes must be between 0 and 10080.")
    game_settings = guild_game_settings(guild_config)
    with database() as connection:
        item = select_library_item_for_game(
            connection,
            interaction.guild_id,
            item_id=item_id,
            item_ids=item_ids,
            category=category,
            random_item=random_item,
            reuse_cooldown_days=int(game_settings.get("reuse_cooldown_days") or 0),
        )
        if item is None:
            raise ValueError("No active game-library item matched that schedule request.")
        cursor = connection.execute("""
            INSERT INTO scheduled_games (
                guild_id, channel_id, library_item_id, category, random_item,
                starts_at, close_after_minutes, scale_hint_timing, status, created_by,
                created_by_name, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)
        """, (
            str(interaction.guild_id),
            str(channel.id),
            int(item["id"] if item_ids else (item_id or 0)),
            (category or "").strip(),
            1 if random_item else 0,
            starts_at.isoformat(),
            int(close_after_minutes or 0),
            1 if scale_hint_timing else 0,
            str(interaction.user.id),
            str(interaction.user),
            utc_now_iso(),
            utc_now_iso(),
        ))
        scheduled_id = cursor.lastrowid
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "schedule_guess_game",
            interaction.user.id,
            interaction.user,
            "scheduled_game",
            scheduled_id,
            f"Channel {channel.id}; starts {starts_at.isoformat()}; item {item['id']}.",
        )
    return scheduled_id, item

@tree.command(name="schedulegame", description="Schedule a saved library guessing game")
@app_commands.guild_only()
@app_commands.describe(
    channel="Channel where the scheduled game should start",
    start_time="YYYY-MM-DD HH:MM in server timezone, or ISO time",
    item_id="Library item ID. Use 0 to choose by category/reuse rules.",
    category="Optional library category filter when item_id is 0",
    random_item="Pick a random matching library item",
    close_after_minutes="Automatically close the game after this many minutes",
    scale_hint_timing="Shorten automatic hint timing to fit before the next schedule or auto-close time",
)
async def schedulegame(
    interaction,
    channel: discord.TextChannel,
    start_time: str,
    item_id: int = 0,
    category: str = "",
    random_item: bool = True,
    close_after_minutes: int = 0,
    scale_hint_timing: bool = True,
):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    try:
        starts_at = parse_scheduled_start_time(start_time, guild_config)
        scheduled_id, item = schedule_library_game_record(
            interaction,
            channel,
            starts_at,
            item_id=item_id,
            category=category,
            random_item=random_item,
            close_after_minutes=close_after_minutes,
            scale_hint_timing=scale_hint_timing,
        )
    except ValueError as error:
        await interaction.response.send_message(str(error), ephemeral=True)
        return
    local_time = starts_at.astimezone(get_guild_timezone(guild_config))
    await interaction.response.send_message(
        "\n".join([
            f"Scheduled game `{scheduled_id}` for {channel.mention}.",
            f"Starts: `{local_time.strftime('%Y-%m-%d %H:%M %Z')}`",
            f"Selected item now: `{item['id']}` - `{item['title'] or item['answer_display']}`",
            (
                f"Auto-close: `{close_after_minutes}` minute(s)"
                if close_after_minutes
                else "Auto-close: `disabled`"
            ),
            f"Hint timing: `{'auto-scaled' if scale_hint_timing else 'normal'}`",
        ]),
        ephemeral=True,
    )


def count_cancellable_scheduled_games(guild_id):
    with database() as connection:
        return int(connection.execute("""
            SELECT COUNT(*)
            FROM scheduled_games
            WHERE guild_id = ?
              AND status IN ('queued', 'starting')
        """, (str(guild_id),)).fetchone()[0] or 0)


def cancel_all_scheduled_games(interaction):
    with database() as connection:
        rows = connection.execute("""
            SELECT id
            FROM scheduled_games
            WHERE guild_id = ?
              AND status IN ('queued', 'starting')
            ORDER BY starts_at ASC, id ASC
        """, (str(interaction.guild_id),)).fetchall()
        ids = [int(row["id"]) for row in rows]
        if ids:
            connection.executemany("""
                UPDATE scheduled_games
                SET status = 'cancelled', updated_at = ?
                WHERE id = ?
            """, [(utc_now_iso(), scheduled_id) for scheduled_id in ids])
            add_admin_audit_log(
                connection,
                interaction.guild_id,
                "cancel_all_scheduled_games",
                interaction.user.id,
                interaction.user,
                "scheduled_game",
                "all",
                f"Cancelled {len(ids)} queued/starting scheduled game(s): {', '.join(str(scheduled_id) for scheduled_id in ids[:20])}.",
            )
    return len(ids)

@tree.command(name="scheduledgames", description="List queued and running scheduled games")
@app_commands.guild_only()
async def scheduledgames(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    timezone_info = get_guild_timezone(guild_config)
    with database() as connection:
        rows = connection.execute("""
            SELECT *
            FROM scheduled_games
            WHERE guild_id = ?
              AND status IN ('queued', 'starting', 'running')
            ORDER BY starts_at ASC, id ASC
            LIMIT 15
        """, (str(interaction.guild_id),)).fetchall()
    lines = ["**Scheduled Games**"]
    if not rows:
        lines.append("No queued or running scheduled games.")
    for row in rows:
        starts_at = parse_database_datetime(row["starts_at"])
        if starts_at:
            starts_text = starts_at.astimezone(timezone_info).strftime(
                "%Y-%m-%d %H:%M"
            )
        else:
            starts_text = row["starts_at"] or "unknown"
        cadence = "auto-close off"
        try:
            close_after = int(row["close_after_minutes"] or 0)
        except (TypeError, ValueError):
            close_after = 0
        if close_after > 0:
            cadence = f"auto-close `{close_after}m`"
        scale_label = "scaled hints" if int(row["scale_hint_timing"] if row["scale_hint_timing"] is not None else 1) else "normal hints"
        creator = row["created_by_name"] or "unknown"
        lines.append(
            (
                f"- `{row['id']}` {channel_display(row['channel_id'])} "
                f"`{row['status']}` at `{starts_text}` "
                f"item `{row['library_item_id'] or 'auto'}` category `{row['category'] or 'any'}`; "
                f"{scale_label}; {cadence}; by `{creator}`"
            )
        )
    await interaction.response.send_message("\n".join(lines)[:1900], ephemeral=True)


@tree.command(name="cancelscheduledgame", description="Cancel a queued scheduled game")
@app_commands.guild_only()
@app_commands.describe(scheduled_id="Scheduled game ID from /scheduledgames")
async def cancelscheduledgame(interaction, scheduled_id: int):
    if not await require_admin(interaction):
        return
    with database() as connection:
        row = connection.execute("""
            SELECT *
            FROM scheduled_games
            WHERE id = ? AND guild_id = ?
        """, (scheduled_id, str(interaction.guild_id))).fetchone()
        if not row:
            await interaction.response.send_message(
                "Scheduled game not found.",
                ephemeral=True,
            )
            return
        if row["status"] not in {"queued", "starting"}:
            await interaction.response.send_message(
                f"Scheduled game `{scheduled_id}` is `{row['status']}` and cannot be cancelled here.",
                ephemeral=True,
            )
            return
        connection.execute("""
            UPDATE scheduled_games
            SET status = 'cancelled', updated_at = ?
            WHERE id = ?
        """, (utc_now_iso(), scheduled_id))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "cancel_scheduled_game",
            interaction.user.id,
            interaction.user,
            "scheduled_game",
            scheduled_id,
            "Cancelled scheduled game from Discord.",
        )
    await interaction.response.send_message(
        f"Cancelled scheduled game `{scheduled_id}`.",
        ephemeral=True,
    )


@tree.command(name="startgame", description="Start a guessing game in a channel")
@app_commands.guild_only()
@app_commands.describe(
    channel="Channel where users will guess",
    answer="Correct answer for the media. Use | to add aliases.",
    media="Image, video, or audio to guess",
    text="Optional prompt text",
    category="Optional hidden category for generated hints",
    hint="Optional custom hint to include with generated hints",
    auto_hint_minutes="Minutes between automatic hints. Use 0 to disable.",
)
async def startgame(
    interaction,
    channel: discord.TextChannel,
    answer: str,
    media: discord.Attachment,
    text: str = "",
    category: str = "",
    hint: str = "",
    auto_hint_minutes: int = 0,
):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    paused = emergency_pause_message(guild_config)
    if paused:
        await interaction.response.send_message(paused, ephemeral=True)
        return
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return

    answer = answer.strip()
    answer_aliases = parse_answer_aliases(answer)
    if not answer_aliases:
        await interaction.response.send_message(
            "The answer cannot be empty.",
            ephemeral=True,
        )
        return
    answer_display = answer_aliases[0]["display"]
    normalized_answer = answer_aliases[0]["normalized"]
    category = category.strip()
    hint = hint.strip()
    try:
        auto_hint_minutes = int(auto_hint_minutes or 0)
    except (TypeError, ValueError):
        auto_hint_minutes = 0
    game_settings = guild_game_settings(guild_config)
    if auto_hint_minutes == 0:
        try:
            auto_hint_minutes = int(
                game_settings.get("default_auto_hint_minutes") or 0
            )
        except (TypeError, ValueError):
            auto_hint_minutes = 0
    if auto_hint_minutes < 0 or auto_hint_minutes > 1440:
        await interaction.response.send_message(
            "Automatic hint minutes must be between 0 and 1440.",
            ephemeral=True,
        )
        return
    if len(text) > config["limits"]["max_text_length"]:
        await interaction.response.send_message(
            f"Text is limited to {config['limits']['max_text_length']} characters.",
            ephemeral=True,
        )
        return
    if len(hint) > 500:
        await interaction.response.send_message(
            "Hints are limited to 500 characters.",
            ephemeral=True,
        )
        return
    if not is_allowed_file(media.filename):
        await interaction.response.send_message(
            "The game media must be an image, video, or audio file.",
            ephemeral=True,
        )
        return
    if media.size > guild_max_file_bytes(guild_config):
        await interaction.response.send_message(
            "The game media exceeds the per-file size limit.",
            ephemeral=True,
        )
        return
    storage_limit = guild_storage_limit(guild_config)
    if storage_limit and guild_media_size(interaction.guild_id) + int(media.size or 0) > storage_limit:
        await interaction.response.send_message(
            "This server has reached its configured media storage limit.",
            ephemeral=True,
        )
        return

    with database() as connection:
        limit = guild_active_game_limit(guild_config)
        active_same_channel = connection.execute("""
            SELECT 1
            FROM guess_games
            WHERE guild_id = ? AND channel_id = ? AND status = 'active'
            LIMIT 1
        """, (str(interaction.guild_id), str(channel.id))).fetchone()
        if limit and active_game_count(connection, interaction.guild_id) >= limit and not active_same_channel:
            await interaction.response.send_message(
                "This server has reached its active game limit.",
                ephemeral=True,
            )
            return
        recent_answer = answer_recently_used(
            connection,
            interaction.guild_id,
            normalized_answer,
            game_settings.get("reuse_cooldown_days", 30),
        )
        if recent_answer:
            await interaction.response.send_message(
                (
                    "That answer was used recently "
                    f"({recent_answer['created_at']}). Pick another answer "
                    "or lower the reuse cooldown with `/setgamesettings`."
                ),
                ephemeral=True,
            )
            return

    bot_member = interaction.guild.me
    if bot_member is None and bot.user is not None:
        bot_member = interaction.guild.get_member(bot.user.id)
    if bot_member is None:
        await interaction.response.send_message(
            "The bot could not verify its permissions in that channel.",
            ephemeral=True,
        )
        return

    permissions = channel.permissions_for(bot_member)
    if not (
        permissions.view_channel
        and permissions.send_messages
        and permissions.attach_files
    ):
        await interaction.response.send_message(
            "The bot needs View Channel, Send Messages, and Attach Files "
            f"in {channel.mention}.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)
    replaced_game = await close_active_guess_game(
        interaction.guild_id,
        channel.id,
        "replaced",
    )
    game_folder = (
        MEDIA_DIR
        / str(interaction.guild_id)
        / "guess_games"
        / str(channel.id)
    )
    game_folder.mkdir(parents=True, exist_ok=True)
    safe_name = Path(media.filename).name.replace("\\", "_")
    media_path = game_folder / f"{int(time.time())}_{interaction.id}_{safe_name}"
    discord_file = None
    game_message = None
    game_id = None

    try:
        await media.save(media_path)
        maybe_compress_image(media_path, media.filename)
        scrub_image_metadata(media_path)
        media_metadata = attachment_metadata(media, media_path)
        discord_file = discord.File(media_path, filename=media.filename)
        game_lines = ["**Guessing Game Started**"]
        prompt_text = text.strip()
        if prompt_text:
            game_lines.append(prompt_text)
        if auto_hint_minutes > 0:
            game_lines.append(
                f"Automatic hints are enabled every {auto_hint_minutes} minute(s)."
            )
        game_lines.append("Use `/guess <guess>` in this channel.")
        generated_hints = build_game_hints(answer_display, category, hint)
        game_message = await channel.send(
            content="\n\n".join(game_lines),
            file=discord_file,
        )

        with database() as connection:
            cursor = connection.execute("""
                INSERT INTO guess_games (
                    guild_id, channel_id, message_id, starter_user_id,
                    starter_username, answer, answer_display, prompt_text,
                    media_path, media_name, media_type, media_size,
                    media_metadata_json, answer_aliases_json, hints_json,
                    hint_level, next_hint_at, auto_hint_minutes,
                    hint_category, library_item_id, status, started_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 'active', ?)
            """, (
                str(interaction.guild_id),
                str(channel.id),
                str(game_message.id),
                str(interaction.user.id),
                str(interaction.user),
                normalized_answer,
                answer_display,
                prompt_text,
                str(media_path),
                media.filename,
                get_media_type(media.filename),
                int(media.size or 0),
                json.dumps(media_metadata, separators=(",", ":")),
                json.dumps(answer_aliases, separators=(",", ":")),
                json.dumps(generated_hints, separators=(",", ":")),
                next_hint_time(auto_hint_minutes),
                auto_hint_minutes,
                category,
                None,
                utc_now_iso(),
            ))
            game_id = cursor.lastrowid
            record_guess_answer_history(
                connection,
                interaction.guild_id,
                channel.id,
                game_id,
                None,
                normalized_answer,
                answer_display,
                category,
                "manual",
                interaction.user,
            )
            add_admin_audit_log(
                connection,
                interaction.guild_id,
                "start_guess_game",
                interaction.user.id,
                interaction.user,
                "game",
                game_id,
                (
                    f"Channel {channel.id}; media {media.filename}; "
                    f"aliases={len(answer_aliases)}; "
                    f"auto_hint_minutes={auto_hint_minutes}; "
                    f"replaced={bool(replaced_game)}."
                ),
            )

        await interaction.followup.send(
            (
                f"Guessing game `{game_id}` started in {channel.mention}."
                + (" Previous active game was removed." if replaced_game else "")
            ),
            ephemeral=True,
        )
    except Exception as error:
        capture_exception(error)
        if game_message is not None:
            try:
                await game_message.delete()
            except discord.HTTPException:
                pass
        if game_id is not None:
            with database() as connection:
                connection.execute(
                    "DELETE FROM guess_games WHERE id = ?",
                    (game_id,),
                )
        cleanup_files([str(media_path)])
        await interaction.followup.send(
            f"Game start failed: `{error}`",
            ephemeral=True,
        )
    finally:
        if discord_file is not None:
            discord_file.close()



async def start_library_game_from_interaction(
    interaction,
    channel,
    item_id=0,
    item_ids=None,
    item_selection="",
    category="",
    random_item=False,
):
    if not interaction.guild:
        await interaction.response.send_message("This action must be used inside a server.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    guild_config = get_guild_config(interaction.guild_id, create=False)
    paused = emergency_pause_message(guild_config)
    if paused:
        await interaction.followup.send(paused, ephemeral=True)
        return
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.followup.send("Guessing games are currently disabled for this server.", ephemeral=True)
        return

    try:
        item_id = int(item_id or 0)
    except (TypeError, ValueError):
        item_id = 0
    selected_item_ids = list(item_ids or [])
    category_filter = (category or "").strip()
    game_settings = guild_game_settings(guild_config)
    try:
        reuse_cooldown_days = int(game_settings.get("reuse_cooldown_days") or 0)
    except (TypeError, ValueError):
        reuse_cooldown_days = 0

    with database() as connection:
        item = select_library_item_for_game(
            connection,
            interaction.guild_id,
            item_id=item_id,
            item_ids=selected_item_ids,
            category=category_filter,
            random_item=bool(random_item),
            reuse_cooldown_days=reuse_cooldown_days,
        )

    if not item:
        filter_parts = []
        if selected_item_ids:
            filter_parts.append(
                f" in item selection `{item_selection or ','.join(str(value) for value in selected_item_ids)}`"
            )
        if category_filter:
            filter_parts.append(f" in category `{category_filter}`")
        filter_text = "".join(filter_parts)
        inactive_item = None
        other_server_item = None
        if item_id > 0:
            with database() as connection:
                inactive_item = connection.execute("""
                    SELECT id, status, media_path
                    FROM guess_library_items
                    WHERE id = ?
                      AND guild_id = ?
                    LIMIT 1
                """, (item_id, str(interaction.guild_id))).fetchone()
                if inactive_item is None:
                    other_server_item = connection.execute("""
                        SELECT id, guild_id, status, media_path
                        FROM guess_library_items
                        WHERE id = ?
                        LIMIT 1
                    """, (item_id,)).fetchone()
        if item_id > 0 and inactive_item is not None:
            inactive_status = inactive_item["status"] or "draft"
            if not str(inactive_item["media_path"] or "").strip():
                message = (
                    f"Game Library item `{item_id}` exists for this server, "
                    "but it needs media attached before it can start."
                )
            else:
                message = (
                    f"Game Library item `{item_id}` exists for this server, "
                    f"but it is `{inactive_status}`. Enable/activate it in the Game Library first."
                )
        elif item_id > 0 and other_server_item is not None:
            message = (
                f"Game Library item `{item_id}` belongs to a different server "
                f"(`{other_server_item['guild_id']}`). Open that server in the dashboard, "
                "or add this item to the current server before starting it here."
            )
        else:
            message = (
                "No active Game Library item with media was found "
                f"for this server{filter_text}. Open the Game Library, filter to this server, "
                "and make sure at least one item is active with media attached."
                if item_id <= 0
                else f"Game Library item `{item_id}` was not found for this server. Check the server filter, item status, and media attachment in the dashboard."
            )
        await interaction.followup.send(message, ephemeral=True)
        return

    try:        game_id, replaced_game = await start_library_game_item(
            interaction.guild,
            channel,
            item,
            interaction.user.id,
            interaction.user,
            source="library",
        )
    except Exception as error:
        capture_exception(error)
        await interaction.followup.send(f"Library game start failed: `{error}`", ephemeral=True)
        return

    await interaction.followup.send(
        (
            f"Guessing game `{game_id}` started in {channel.mention} "
            f"from library item `{item['id']}`."
            + (" Previous active game was removed." if replaced_game else "")
        ),
        ephemeral=True,
    )

@tree.command(
    name="startlibrarygame",
    description="Start a saved guessing game from the website library",
)
@app_commands.guild_only()
@app_commands.describe(
    channel="Channel where users will guess",
    item_id="Library item ID from the dashboard. Use 0 for next unused item.",
    category="Optional library category filter when item_id is 0",
    random_item="Pick a random matching library item",
)
async def startlibrarygame(
    interaction,
    channel: discord.TextChannel,
    item_id: int = 0,
    category: str = "",
    random_item: bool = False,
):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    paused = emergency_pause_message(guild_config)
    if paused:
        await interaction.response.send_message(paused, ephemeral=True)
        return
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return

    bot_member = interaction.guild.me
    if bot_member is None and bot.user is not None:
        bot_member = interaction.guild.get_member(bot.user.id)
    if bot_member is None:
        await interaction.response.send_message(
            "The bot could not verify its permissions in that channel.",
            ephemeral=True,
        )
        return

    permissions = channel.permissions_for(bot_member)
    if not (
        permissions.view_channel
        and permissions.send_messages
        and permissions.attach_files
    ):
        await interaction.response.send_message(
            "The bot needs View Channel, Send Messages, and Attach Files "
            f"in {channel.mention}.",
            ephemeral=True,
        )
        return

    category_filter = (category or "").strip()
    game_settings = guild_game_settings(guild_config)
    try:
        reuse_cooldown_days = int(game_settings.get("reuse_cooldown_days") or 0)
    except (TypeError, ValueError):
        reuse_cooldown_days = 0

    with database() as connection:
        limit = guild_active_game_limit(guild_config)
        active_same_channel = connection.execute("""
            SELECT 1
            FROM guess_games
            WHERE guild_id = ? AND channel_id = ? AND status = 'active'
            LIMIT 1
        """, (str(interaction.guild_id), str(channel.id))).fetchone()
        if limit and active_game_count(connection, interaction.guild_id) >= limit and not active_same_channel:
            await interaction.response.send_message(
                "This server has reached its active game limit.",
                ephemeral=True,
            )
            return
        if item_id > 0:
            item = connection.execute("""
                SELECT *
                FROM guess_library_items
                WHERE id = ?
                  AND guild_id = ?
                  AND status = 'active'
                LIMIT 1
            """, (item_id, str(interaction.guild_id))).fetchone()
            inactive_item = None
            other_server_item = None
            if item is None:
                inactive_item = connection.execute("""
                    SELECT id, status, media_path
                    FROM guess_library_items
                    WHERE id = ?
                      AND guild_id = ?
                    LIMIT 1
                """, (item_id, str(interaction.guild_id))).fetchone()
                if inactive_item is None:
                    other_server_item = connection.execute("""
                        SELECT id, guild_id, status, media_path
                        FROM guess_library_items
                        WHERE id = ?
                        LIMIT 1
                    """, (item_id,)).fetchone()
        else:
            where = [
                "guild_id = ?",
                "status = 'active'",
                "media_path IS NOT NULL",
                "media_path != ''",
            ]
            parameters = [str(interaction.guild_id)]
            if category_filter:
                where.append("LOWER(category) = LOWER(?)")
                parameters.append(category_filter)
            if reuse_cooldown_days > 0:
                where.append("(last_used_at IS NULL OR last_used_at = '' OR last_used_at < ?)")
                parameters.append(
                    (
                        datetime.now(timezone.utc)
                        - timedelta(days=reuse_cooldown_days)
                    ).isoformat()
                )
            order_sql = (
                "RANDOM()"
                if random_item
                else """
                    CASE WHEN last_used_at IS NULL OR last_used_at = '' THEN 0 ELSE 1 END,
                    last_used_at ASC,
                    id ASC
                """
            )
            item = connection.execute(f"""
                SELECT *
                FROM guess_library_items
                WHERE {" AND ".join(where)}
                ORDER BY {order_sql}
                LIMIT 1
            """, parameters).fetchone()

    if not item:
        filter_text = f" in category `{category_filter}`" if category_filter else ""
        if item_id > 0 and inactive_item is not None:
            inactive_status = inactive_item["status"] or "draft"
            if not str(inactive_item["media_path"] or "").strip():
                message = (
                    f"Game Library item `{item_id}` exists for this server, "
                    "but it needs media attached before it can start."
                )
            else:
                message = (
                    f"Game Library item `{item_id}` exists for this server, "
                    f"but it is `{inactive_status}`. Enable/activate it in the Game Library first."
                )
        elif item_id > 0 and other_server_item is not None:
            message = (
                f"Game Library item `{item_id}` belongs to a different server "
                f"(`{other_server_item['guild_id']}`). Open that server in the dashboard, "
                "or add this item to the current server before starting it here."
            )
        else:
            message = (
                "No active website game-library item with media was found "
                f"for this server{filter_text}. Open the Game Library, filter to this server, "
                "and make sure at least one item is active with media attached."
                if item_id <= 0
                else f"Game Library item `{item_id}` was not found for this server. Check the server filter, item status, and media attachment in the dashboard."
            )
        await interaction.response.send_message(message, ephemeral=True)
        return

    try:
        answer_aliases = json.loads(item["answer_aliases_json"] or "[]")
    except (TypeError, json.JSONDecodeError):
        answer_aliases = []
    if not answer_aliases:
        answer_aliases = parse_answer_aliases(
            item["answer_display"] or item["answer"]
        )
    if not answer_aliases:
        await interaction.response.send_message(
            f"Library item `{item['id']}` does not have a usable answer.",
            ephemeral=True,
        )
        return

    answer_display = item["answer_display"] or answer_aliases[0]["display"]
    normalized_answer = item["answer"] or answer_aliases[0]["normalized"]
    with database() as connection:
        recent_answer = answer_recently_used(
            connection,
            interaction.guild_id,
            normalized_answer,
            reuse_cooldown_days,
        )
    if recent_answer:
        await interaction.response.send_message(
            (
                "That library answer was used recently "
                f"({recent_answer['created_at']}). Pick another item "
                "or lower the reuse cooldown with `/setgamesettings`."
            ),
            ephemeral=True,
        )
        return
    media_name = item["media_name"] or Path(item["media_path"] or "").name
    if not media_name or not is_allowed_file(media_name):
        await interaction.response.send_message(
            f"Library item `{item['id']}` does not have valid game media.",
            ephemeral=True,
        )
        return

    source_path = Path(item["media_path"] or "")
    if not source_path.is_absolute():
        source_path = BASE_DIR / source_path
    try:
        source_path = source_path.resolve()
        source_path.relative_to(MEDIA_DIR.resolve())
    except (OSError, ValueError):
        await interaction.response.send_message(
            f"Library item `{item['id']}` points to media outside the media folder.",
            ephemeral=True,
        )
        return
    if not source_path.is_file():
        await interaction.response.send_message(
            f"Library item `{item['id']}` is missing its media file.",
            ephemeral=True,
        )
        return

    media_size = source_path.stat().st_size
    if media_size > guild_max_file_bytes(guild_config):
        await interaction.response.send_message(
            f"Library item `{item['id']}` exceeds the per-file size limit.",
            ephemeral=True,
        )
        return
    storage_limit = guild_storage_limit(guild_config)
    if storage_limit and guild_media_size(interaction.guild_id) + media_size > storage_limit:
        await interaction.response.send_message(
            "This server has reached its configured media storage limit.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)
    replaced_game = await close_active_guess_game(
        interaction.guild_id,
        channel.id,
        "replaced",
    )
    game_folder = (
        MEDIA_DIR
        / str(interaction.guild_id)
        / "guess_games"
        / str(channel.id)
    )
    game_folder.mkdir(parents=True, exist_ok=True)
    safe_name = Path(media_name).name.replace("\\", "_")
    media_path = game_folder / f"{int(time.time())}_{interaction.id}_{safe_name}"
    discord_file = None
    game_message = None
    game_id = None

    try:
        shutil.copy2(source_path, media_path)
        maybe_compress_image(media_path, media_name)
        try:
            stored_metadata = json.loads(item["media_metadata_json"] or "{}")
        except (TypeError, json.JSONDecodeError):
            stored_metadata = {}
        media_metadata = stored_media_metadata(
            media_name,
            media_path,
            stored_metadata.get("content_type", ""),
        )
        discord_file = discord.File(media_path, filename=media_name)
        game_lines = ["**Guessing Game Started**"]
        prompt_text = (item["prompt_text"] or "").strip()
        if prompt_text:
            game_lines.append(prompt_text)
        auto_hint_minutes = int(item["auto_hint_minutes"] or 0)
        if auto_hint_minutes == 0:
            try:
                auto_hint_minutes = int(
                    game_settings.get("default_auto_hint_minutes") or 0
                )
            except (TypeError, ValueError):
                auto_hint_minutes = 0
        generated_hints = build_game_hints(
            answer_display,
            item["category"] or "",
            item["hint_text"] or "",
        )
        if auto_hint_minutes > 0:
            game_lines.append(
                f"Automatic hints are enabled every {auto_hint_minutes} minute(s)."
            )

        game_lines.append("Use `/guess <guess>` in this channel.")
        game_message = await channel.send(
            content="\n\n".join(game_lines),
            file=discord_file,
        )

        with database() as connection:
            cursor = connection.execute("""
                INSERT INTO guess_games (
                    guild_id, channel_id, message_id, starter_user_id,
                    starter_username, answer, answer_display, prompt_text,
                    media_path, media_name, media_type, media_size,
                    media_metadata_json, answer_aliases_json, hints_json,
                    hint_level, next_hint_at, auto_hint_minutes,
                    hint_category, library_item_id, status, started_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 'active', ?)
            """, (
                str(interaction.guild_id),
                str(channel.id),
                str(game_message.id),
                str(interaction.user.id),
                str(interaction.user),
                normalized_answer,
                answer_display,
                prompt_text,
                str(media_path),
                media_name,
                get_media_type(media_name),
                int(media_metadata.get("size") or media_size),
                json.dumps(media_metadata, separators=(",", ":")),
                json.dumps(answer_aliases, separators=(",", ":")),
                json.dumps(generated_hints, separators=(",", ":")),
                next_hint_time(auto_hint_minutes),
                auto_hint_minutes,
                item["category"] or "",
                item["id"],
                utc_now_iso(),
            ))
            game_id = cursor.lastrowid
            record_guess_answer_history(
                connection,
                interaction.guild_id,
                channel.id,
                game_id,
                item["id"],
                normalized_answer,
                answer_display,
                item["category"] or "",
                "library",
                interaction.user,
            )
            connection.execute("""
                UPDATE guess_library_items
                SET times_used = COALESCE(times_used, 0) + 1,
                    last_used_at = ?,
                    updated_at = ?
                WHERE id = ?
            """, (utc_now_iso(), utc_now_iso(), item["id"]))
            add_admin_audit_log(
                connection,
                interaction.guild_id,
                "start_library_guess_game",
                interaction.user.id,
                interaction.user,
                "game",
                game_id,
                (
                    f"Channel {channel.id}; library item {item['id']}; "
                    f"media {media_name}; aliases={len(answer_aliases)}; "
                    f"auto_hint_minutes={auto_hint_minutes}; "
                    f"replaced={bool(replaced_game)}."
                ),
            )

        await interaction.followup.send(
            (
                f"Guessing game `{game_id}` started in {channel.mention} "
                f"from library item `{item['id']}`."
                + (" Previous active game was removed." if replaced_game else "")
            ),
            ephemeral=True,
        )
    except Exception as error:
        capture_exception(error)
        if game_message is not None:
            try:
                await game_message.delete()
            except discord.HTTPException:
                pass
        if game_id is not None:
            with database() as connection:
                connection.execute(
                    "DELETE FROM guess_games WHERE id = ?",
                    (game_id,),
                )
        cleanup_files([str(media_path)])
        await interaction.followup.send(
            f"Library game start failed: `{error}`",
            ephemeral=True,
        )
    finally:
        if discord_file is not None:
            discord_file.close()


@tree.command(name="activegame", description="Show this channel's active guessing game")
@app_commands.guild_only()
async def activegame(interaction):
    if not await require_admin(interaction):
        return

    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return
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
        await interaction.response.send_message(
            "There is no active guessing game in this channel.",
            ephemeral=True,
        )
        return

    started_at = parse_database_datetime(game["started_at"])
    started_display = started_at.astimezone(timezone_info).strftime(
        "%Y-%m-%d %H:%M"
    )
    correct_names = [row["username"] for row in correct_rows]
    correct_display = ", ".join(correct_names[:20]) if correct_names else "Nobody"
    if len(correct_names) > 20:
        correct_display += f" and {len(correct_names) - 20} more"
    try:
        aliases = json.loads(game["answer_aliases_json"] or "[]")
    except (TypeError, json.JSONDecodeError):
        aliases = []
    alias_display = ", ".join(
        alias.get("display", "")
        for alias in aliases[1:]
        if alias.get("display")
    ) or "(none)"
    try:
        hints = json.loads(game["hints_json"] or "[]")
    except (TypeError, json.JSONDecodeError):
        hints = []
    hint_level = int(game["hint_level"] or 0)

    await interaction.response.send_message(
        "\n".join([
            f"**Active Guessing Game {game['id']}**",
            f"Channel: {channel_display(game['channel_id'])}",
            f"Started by: {game['starter_username']}",
            f"Started: `{started_display}` `{guild_config.get('timezone', 'UTC')}`",
            f"Answer: `{game['answer_display']}`",
            f"Aliases: {alias_display}",
            f"Prompt: {game['prompt_text'] or '(none)'}",
            f"Hint category: {game['hint_category'] or '(none)'}",
            f"Hint: {format_hint_text_for_display(game['hint_text']) or '(none)'}",
            f"Hints revealed: `{hint_level}` of `{len(hints)}`",
            f"Next auto hint: `{game['next_hint_at'] or 'disabled'}`",
            f"Media: `{game['media_name']}` ({game['media_type']})",
            f"Library item: `{game['library_item_id'] or 'none'}`",
            f"Correct guessers: {correct_display}",
        ]),
        ephemeral=True,
    )


async def cancel_active_game_from_interaction(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        raise RuntimeError("Guessing games are currently disabled for this server.")
    game = await close_active_guess_game(
        interaction.guild_id,
        interaction.channel_id,
        "cancelled",
    )
    if game:
        audit_interaction(
            interaction,
            "cancel_guess_game",
            "game",
            game["id"],
            f"Cancelled in channel {interaction.channel_id}.",
        )
        if interaction.channel is not None:
            await interaction.channel.send("The current guessing game was cancelled.")
    return game

@tree.command(name="cancelgame", description="Cancel this channel's active guessing game")
@app_commands.guild_only()
async def cancelgame(interaction):
    if not await require_admin(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        game = await cancel_active_game_from_interaction(interaction)
    except RuntimeError as error:
        await interaction.followup.send(str(error), ephemeral=True)
        return

    if not game:
        await interaction.followup.send(
            "There is no active guessing game in this channel.",
            ephemeral=True,
        )
        return

    await interaction.followup.send(
        f"Cancelled guessing game `{game['id']}` without revealing the answer.",
        ephemeral=True,
    )


@tree.command(name="sethint", description="Reveal a hint for this channel's game")
@app_commands.guild_only()
@app_commands.describe(hint="Hint to reveal for the active game")
async def sethint(interaction, hint: str):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return
    hint = hint.strip()
    if not hint:
        await interaction.response.send_message(
            "Hint cannot be empty.",
            ephemeral=True,
        )
        return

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
        if not game:
            await interaction.response.send_message(
                "There is no active guessing game in this channel.",
                ephemeral=True,
            )
            return
        new_hint_text = append_hint_text(game["hint_text"], hint)
        connection.execute("""
            UPDATE guess_games
            SET hint_text = ?,
                hint_revealed_at = COALESCE(hint_revealed_at, ?)
            WHERE id = ?
        """, (new_hint_text, utc_now_iso(), game["id"]))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "set_guess_hint",
            interaction.user.id,
            interaction.user,
            "game",
            game["id"],
            "Hint revealed for active guessing game.",
        )

    await interaction.response.send_message(
        "Hint revealed.",
        ephemeral=True,
    )
    await interaction.channel.send(
        f"**Guessing Game Hint**\n{format_hint_text_for_display(hint)}\n\n"
        "Correct guesses still earn points until all generated hints are revealed."
    )


@tree.command(name="revealhint", description="Reveal the next generated hint")
@app_commands.guild_only()
async def revealhint(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return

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
        if not game:
            await interaction.response.send_message(
                "There is no active guessing game in this channel.",
                ephemeral=True,
            )
            return
        hint_text = reveal_next_hint_for_game(connection, game)
        if not hint_text:
            await interaction.response.send_message(
                "There are no generated hints left for this game.",
                ephemeral=True,
            )
            return
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "reveal_guess_hint",
            interaction.user.id,
            interaction.user,
            "game",
            game["id"],
            "Generated hint revealed for active guessing game.",
        )

    await interaction.response.send_message("Generated hint revealed.", ephemeral=True)
    await interaction.channel.send(
        f"**Guessing Game Hint**\n{format_hint_text_for_display(hint_text)}\n\n"
        "Correct guesses still earn points until all generated hints are revealed."
    )


@tree.command(name="hint", description="Show this channel's game hint")
@app_commands.guild_only()
async def hint(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return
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
        await interaction.response.send_message(
            "There is no active guessing game in this channel.",
            ephemeral=True,
        )
        return
    if not game["hint_revealed_at"] or not game["hint_text"]:
        await interaction.response.send_message(
            "No hint has been revealed yet.",
            ephemeral=True,
        )
        return
    await interaction.response.send_message(
        f"**Hint:** {format_hint_text_for_display(game['hint_text'])}",
        ephemeral=True,
    )


def record_guess_attempt(guild_id, channel_id, user_id, username, normalized_guess, now, month, wrong_guess_seconds):
    """Check and store one /guess. Runs in a worker thread so the bot keeps
    answering Discord while it waits for the database, and never holds the
    database locked while talking to Discord. Returns {"reply": text} when
    the guess ends early, otherwise the points and new achievements."""
    with database() as connection:
        game = connection.execute("""
            SELECT *
            FROM guess_games
            WHERE guild_id = ?
              AND channel_id = ?
              AND status = 'active'
            ORDER BY started_at DESC, id DESC
            LIMIT 1
        """, (str(guild_id), str(channel_id))).fetchone()

        if not game:
            return {"reply": "There is no active guessing game in this channel."}

        cooldown = connection.execute("""
            SELECT timeout_until
            FROM guess_cooldowns
            WHERE guild_id = ?
              AND channel_id = ?
              AND user_id = ?
        """, (
            str(guild_id),
            str(channel_id),
            str(user_id),
        )).fetchone()

        if cooldown and cooldown["timeout_until"]:
            timeout_until = datetime.fromisoformat(cooldown["timeout_until"])
            if timeout_until > now:
                remaining = int((timeout_until - now).total_seconds()) + 1
                return {"reply": f"Wrong guess cooldown: try again in {remaining}s."}

        if not answer_alias_matches(game, normalized_guess):
            seconds = wrong_guess_seconds
            timeout_until = now + timedelta(seconds=seconds)
            connection.execute("""
                INSERT INTO guess_cooldowns (
                    guild_id, channel_id, user_id, timeout_until
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT (guild_id, channel_id, user_id)
                DO UPDATE SET timeout_until = excluded.timeout_until
            """, (
                str(guild_id),
                str(channel_id),
                str(user_id),
                timeout_until.isoformat(),
            ))
            connection.execute("""
                INSERT INTO rate_limit_events (
                    guild_id, user_id, username, bucket, action,
                    retry_after_seconds, details, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(guild_id),
                str(user_id),
                username,
                "wrong_guess",
                "guess",
                int(seconds),
                f"Game {game['id']}.",
                utc_now_iso(),
            ))
            return {"reply": f"Incorrect. You can guess again in {seconds}s."}

        existing_correct = connection.execute("""
            SELECT 1
            FROM guess_correct_guesses
            WHERE game_id = ? AND user_id = ?
        """, (game["id"], str(user_id))).fetchone()
        if existing_correct:
            return {"reply": "You already guessed this one correctly."}
        prior_correct_count = connection.execute("""
            SELECT COUNT(*)
            FROM guess_correct_guesses
            WHERE game_id = ?
        """, (game["id"],)).fetchone()[0]
        points_awarded = guess_points_for_correct_answer(game, prior_correct_count)

        connection.execute("""
            INSERT INTO guess_correct_guesses (
                game_id, guild_id, channel_id, user_id, username, guessed_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            game["id"],
            str(guild_id),
            str(channel_id),
            str(user_id),
            username,
            utc_now_iso(),
        ))
        connection.execute("""
            UPDATE guess_games
            SET winner_user_id = COALESCE(winner_user_id, ?),
                winner_username = COALESCE(winner_username, ?)
            WHERE id = ? AND status = 'active'
        """, (
            str(user_id),
            username,
            game["id"],
        ))
        if points_awarded:
            connection.execute("""
                INSERT INTO guess_points (
                    guild_id, channel_id, user_id, username,
                    month, points, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (guild_id, channel_id, user_id, month)
                DO UPDATE SET
                    points = points + excluded.points,
                    username = excluded.username,
                    updated_at = excluded.updated_at
            """, (
                str(guild_id),
                str(channel_id),
                str(user_id),
                username,
                month,
                points_awarded,
                utc_now_iso(),
            ))
        connection.execute("""
            DELETE FROM guess_cooldowns
            WHERE guild_id = ?
              AND channel_id = ?
              AND user_id = ?
        """, (
            str(guild_id),
            str(channel_id),
            str(user_id),
        ))
        achievement_labels = record_guess_success_achievements(
            connection,
            guild_id,
            user_id,
            username,
            game["id"],
            month,
        )
    return {"points": points_awarded, "achievements": achievement_labels}


@tree.command(name="guess", description="Guess the answer for this channel's game")
@app_commands.guild_only()
@app_commands.describe(guess="Your guess")
async def guess(interaction, guess: str):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    paused = emergency_pause_message(guild_config)
    if paused:
        await interaction.response.send_message(paused, ephemeral=True)
        return
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return
    with database() as connection:
        restriction = active_user_restriction(
            connection,
            interaction.guild_id,
            interaction.user.id,
            "games",
        )
    if restriction:
        await interaction.response.send_message(
            user_lockout_message(restriction, "games"),
            ephemeral=True,
        )
        return
    normalized_guess = normalize_guess(guess)
    if not normalized_guess:
        await interaction.response.send_message(
            "Your guess cannot be empty.",
            ephemeral=True,
        )
        return

    message, retry_after = command_cooldown_message(
        "guess_command",
        interaction.guild_id,
        interaction.user.id,
        configured_limit("guess_command_cooldown_seconds", 2),
    )
    if message:
        record_rate_limit_event(
            interaction.guild_id,
            interaction.user.id,
            interaction.user,
            "guess_command",
            "guess",
            retry_after,
            "Slash command cooldown.",
        )
        await interaction.response.send_message(message, ephemeral=True)
        return

    now = datetime.now(timezone.utc)
    channel = interaction.channel
    achievement_labels = []
    month = current_month_key(guild_config)
    result = await asyncio.to_thread(
        record_guess_attempt,
        interaction.guild_id,
        interaction.channel_id,
        interaction.user.id,
        str(interaction.user),
        normalized_guess,
        now,
        month,
        config["limits"].get("wrong_guess_timeout_seconds", 600),
    )
    if "reply" in result:
        await interaction.response.send_message(result["reply"], ephemeral=True)
        return
    points_awarded = result["points"]
    achievement_labels = result["achievements"]

    if points_awarded:
        point_word = "point" if points_awarded == 1 else "points"
        response_text = f"Correct. You gained {points_awarded} {point_word} for `{month}`."
    else:
        response_text = (
            "Correct. All generated hints were already revealed, so no "
            "leaderboard point was added."
        )
    if achievement_labels:
        response_text += "\nNew achievement(s): " + ", ".join(
            f"`{label}`" for label in achievement_labels
        )
    await interaction.response.send_message(response_text, ephemeral=True)
    if channel is not None:
        await channel.send(
            f"{interaction.user.mention} guessed correctly."
        )


@tree.command(name="correct", description="Reveal and close this channel's guessing game")
@app_commands.guild_only()
async def correct(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    if not feature_enabled(guild_config, "guessing_games"):
        await interaction.response.send_message(
            "Guessing games are currently disabled for this server.",
            ephemeral=True,
        )
        return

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

    if not game:
        await interaction.response.send_message(
            "There is no active guessing game in this channel.",
            ephemeral=True,
        )
        return

    with database() as connection:
        connection.execute("""
            UPDATE guess_games
            SET status = 'closed',
                solved_at = ?
            WHERE id = ? AND status = 'active'
        """, (utc_now_iso(), game["id"]))
        connection.execute("""
            DELETE FROM guess_cooldowns
            WHERE guild_id = ? AND channel_id = ?
        """, (str(interaction.guild_id), str(interaction.channel_id)))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "correct_guess_game",
            interaction.user.id,
            interaction.user,
            "game",
            game["id"],
            f"Closed and revealed in channel {interaction.channel_id}.",
        )

    await interaction.response.send_message(
        "Closing the current guessing game.",
        ephemeral=True,
    )
    await announce_guess_summary(interaction.channel, game, "manual close")
