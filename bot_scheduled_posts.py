# Part of bot.py: /removesubmission and /submissioninfo, then the scheduled posts and timers
# (weekly top, digests, daily quotes, backups, game hints and the rest).
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

@tree.command(name="removesubmission", description="Remove a submission")
@app_commands.guild_only()
@app_commands.describe(
    submission_id="Dashboard submission ID",
    reason_preset="Standard reason preset",
    reason="Optional custom audit reason",
)
@app_commands.choices(reason_preset=REASON_PRESET_CHOICES)
async def removesubmission(
    interaction,
    submission_id: int,
    reason_preset: Optional[app_commands.Choice[str]] = None,
    reason: str = "",
):
    if not await require_admin(interaction):
        return
    final_reason = (reason or "").strip()
    if reason_preset is not None:
        preset_text = MODERATION_REASON_PRESETS.get(reason_preset.value, "")
        final_reason = (
            f"{preset_text}: {final_reason}"
            if final_reason
            else preset_text
        )
    if not final_reason:
        final_reason = "Removed by Discord admin"
    await interaction.response.defer(ephemeral=True, thinking=True)
    with database() as connection:
        row = connection.execute(
            "SELECT guild_id FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
    if row and row["guild_id"] and row["guild_id"] != str(interaction.guild_id):
        await interaction.followup.send(
            "That submission belongs to another server.",
            ephemeral=True,
        )
        return
    success, message = await remove_submission_record(
        submission_id,
        interaction.user.id,
        interaction.user,
        final_reason,
    )
    await interaction.followup.send(message, ephemeral=True)


@tree.command(name="submissioninfo", description="Show submission details")
@app_commands.guild_only()
async def submissioninfo(interaction, submission_id: int):
    if not await require_admin(interaction):
        return
    with database() as connection:
        row = connection.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
    if not row or (
        row["guild_id"]
        and row["guild_id"] != str(interaction.guild_id)
    ):
        await interaction.response.send_message(
            "Submission not found.",
            ephemeral=True,
        )
        return
    await interaction.response.send_message(
        "\n".join([
            f"**Submission {row['id']}**",
            f"Status: `{row['status']}`",
            f"Category: `{row['category']}`",
            f"User: {row['username']} (`{row['user_id']}`)",
            f"Stars: {row['stars'] or 0}",
            f"Created: {row['created_at'] or row['submitted_at']}",
            f"Text: {row['message_text'] or '(none)'}",
        ]),
        ephemeral=True,
    )


async def post_weekly_top(guild_id, guild_config, now):
    if not feature_enabled(guild_config, "weekly_posts"):
        return
    channel_id = guild_config.get("daily_top_channel")
    if not channel_id:
        return
    channel = bot.get_channel(channel_id)
    if channel is None:
        return

    week_key = weekly_run_key(now)
    with database() as connection:
        already_ran = connection.execute("""
            SELECT 1 FROM daily_runs
            WHERE guild_id = ? AND run_date = ?
        """, (str(guild_id), week_key)).fetchone()
        if already_ran:
            return

        rows = []
        for category in sorted(guild_config.get("categories", {})):
            row = connection.execute("""
                SELECT *
                FROM submissions
                WHERE guild_id = ?
                  AND category = ?
                  AND status = 'posted'
                  AND daily_posted_at IS NULL
                ORDER BY stars DESC, created_at DESC
                LIMIT 1
            """, (str(guild_id), category)).fetchone()
            if row:
                rows.append(row)

    if rows:
        lines = ["**Sana-Chan Weekly Top Posts**"]
        for row in rows:
            link = (
                f"https://discord.com/channels/{guild_id}/"
                f"{row['repost_channel_id']}/{row['repost_message_id']}"
            )
            preview = (row["message_text"] or "").strip()[:100]
            lines.append(
                f"\n**{row['category']}** - {row['username']} - "
                f"{row['stars'] or 0} votes\n{preview}\n{link}"
            )
        await channel.send("\n".join(lines))

    with database() as connection:
        for row in rows:
            connection.execute(
                "UPDATE submissions SET daily_posted_at = ? WHERE id = ?",
                (utc_now_iso(), row["id"]),
            )
        connection.execute("""
            INSERT OR IGNORE INTO daily_runs (guild_id, run_date, created_at)
            VALUES (?, ?, ?)
        """, (str(guild_id), week_key, utc_now_iso()))


async def post_monthly_guess_leaderboards():
    with database() as connection:
        guild_rows = connection.execute("""
            SELECT DISTINCT guild_id
            FROM guess_points
            WHERE guild_id IS NOT NULL AND guild_id != ''
        """).fetchall()

    for guild_row in guild_rows:
        guild_id = guild_row["guild_id"]
        guild_config = get_guild_config(guild_id, create=False)
        if not feature_enabled(guild_config, "guessing_games"):
            continue
        now = guild_now(guild_config)
        if now.day != 1:
            continue

        month = previous_month_key(now)
        with database() as connection:
            preserve_monthly_submission_top(connection, month)
            channel_rows = connection.execute("""
                SELECT DISTINCT guild_id, channel_id
                FROM guess_points
                WHERE guild_id = ?
                  AND month = ?
            """, (guild_id, month)).fetchall()

        for channel_row in channel_rows:
            channel_id = channel_row["channel_id"]
            with database() as connection:
                already_posted = connection.execute("""
                    SELECT 1
                    FROM monthly_guess_runs
                    WHERE guild_id = ?
                      AND channel_id = ?
                      AND month = ?
                """, (guild_id, channel_id, month)).fetchone()
                if already_posted:
                    continue
                leaders = connection.execute("""
                    SELECT username, points
                    FROM guess_points
                    WHERE guild_id = ?
                      AND channel_id = ?
                      AND month = ?
                    ORDER BY points DESC, username ASC
                    LIMIT 3
                """, (guild_id, channel_id, month)).fetchall()

            if not leaders:
                continue

            channel = bot.get_channel(int(channel_id))
            if channel is None:
                try:
                    channel = await bot.fetch_channel(int(channel_id))
                except discord.HTTPException:
                    channel = None
            if channel is None:
                continue

            lines = [f"**Guessing Game Top 3 - {month}**"]
            for index, leader in enumerate(leaders, start=1):
                lines.append(
                    f"{index}. {leader['username']} - {leader['points']} point(s)"
                )
            await channel.send("\n".join(lines))

            with database() as connection:
                connection.execute("""
                    INSERT OR IGNORE INTO monthly_guess_runs (
                        guild_id, channel_id, month, created_at
                    )
                    VALUES (?, ?, ?, ?)
                """, (guild_id, channel_id, month, utc_now_iso()))


async def post_monthly_digests():
    if not config["limits"].get("monthly_digest_enabled", True):
        return
    for guild_id, guild_config in config.get("guilds", {}).items():
        now = guild_now(guild_config)
        if now.day != 1:
            continue
        month = previous_month_key(now)
        target_channel_id = (
            guild_config.get("daily_top_channel")
            or guild_config.get("game_summary_channel")
            or guild_config.get("error_channel")
        )
        if not target_channel_id:
            continue
        with database() as connection:
            already_posted = connection.execute("""
                SELECT 1
                FROM monthly_digest_runs
                WHERE guild_id = ?
                  AND month = ?
                  AND status = 'posted'
                LIMIT 1
            """, (str(guild_id), month)).fetchone()
            if already_posted:
                continue
            preserve_monthly_submission_top(connection, month)
            top_submissions = connection.execute("""
                SELECT username, category, stars
                FROM submissions
                WHERE guild_id = ?
                  AND status = 'posted'
                  AND substr(COALESCE(created_at, submitted_at), 1, 7) = ?
                ORDER BY stars DESC, created_at DESC, id DESC
                LIMIT 3
            """, (str(guild_id), month)).fetchall()
            top_guessers = connection.execute("""
                SELECT username, SUM(points) AS points
                FROM guess_points
                WHERE guild_id = ?
                  AND month = ?
                GROUP BY user_id, username
                ORDER BY points DESC, username ASC
                LIMIT 3
            """, (str(guild_id), month)).fetchall()
            totals = {
                "submissions": connection.execute("""
                    SELECT COUNT(*)
                    FROM submissions
                    WHERE guild_id = ?
                      AND status = 'posted'
                      AND substr(COALESCE(created_at, submitted_at), 1, 7) = ?
                """, (str(guild_id), month)).fetchone()[0],
                "reports": connection.execute("""
                    SELECT COUNT(*)
                    FROM submission_reports
                    WHERE guild_id = ?
                      AND substr(created_at, 1, 7) = ?
                """, (str(guild_id), month)).fetchone()[0],
            }

        channel = bot.get_channel(int(target_channel_id))
        if channel is None:
            try:
                channel = await bot.fetch_channel(int(target_channel_id))
            except discord.HTTPException:
                channel = None
        if channel is None:
            continue

        lines = [
            f"**Sana-Chan Monthly Digest - {month}**",
            f"Submissions: `{totals['submissions']}`",
            f"Reports handled/opened: `{totals['reports']}`",
            "",
            "**Top Submissions**",
        ]
        if top_submissions:
            for index, row in enumerate(top_submissions, start=1):
                lines.append(
                    f"{index}. {row['username']} in {row['category'] or 'Uncategorized'} - {row['stars'] or 0} vote(s)"
                )
        else:
            lines.append("No submissions last month.")
        lines.extend(["", "**Top Guessers**"])
        if top_guessers:
            for index, row in enumerate(top_guessers, start=1):
                lines.append(
                    f"{index}. {row['username']} - {row['points'] or 0} point(s)"
                )
        else:
            lines.append("No guessing points last month.")
        try:
            await channel.send("\n".join(lines)[:1900])
            status = "posted"
            details = {"channel_id": str(target_channel_id), **totals}
        except discord.HTTPException as error:
            status = "failed"
            details = {"error": str(error), **totals}
        with database() as connection:
            connection.execute("""
                INSERT INTO monthly_digest_runs (
                    guild_id, month, status, details_json, posted_at, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                str(guild_id),
                month,
                status,
                json.dumps(details, separators=(",", ":")),
                utc_now_iso() if status == "posted" else "",
                utc_now_iso(),
            ))
        if status == "failed":
            await send_error_notification(
                guild_id,
                f"Monthly digest failed for `{month}`: `{details.get('error')}`",
                "monthly_digest",
            )


def notification_digest_run_key(frequency, now):
    if frequency == "daily":
        return f"admin-digest:daily:{now.date().isoformat()}"
    return f"admin-digest:weekly:{now.strftime('%G-W%V')}"


async def post_notification_digests():
    for guild_id, guild_config in config.get("guilds", {}).items():
        digest = guild_config.get("notification_digest") or {}
        if not digest.get("enabled"):
            continue
        target_channel_id = digest.get("channel_id")
        if not target_channel_id:
            continue
        frequency = str(digest.get("frequency") or "weekly").casefold()
        if frequency not in {"daily", "weekly"}:
            frequency = "weekly"

        now = guild_now(guild_config)
        if now.hour < 9:
            continue
        if frequency == "weekly" and now.weekday() != 0:
            continue
        run_key = notification_digest_run_key(frequency, now)
        since = (
            now - timedelta(days=1)
            if frequency == "daily"
            else now - timedelta(days=7)
        )
        since_iso = since.astimezone(timezone.utc).isoformat()

        with database() as connection:
            already_posted = connection.execute("""
                SELECT 1
                FROM daily_runs
                WHERE guild_id = ? AND run_date = ?
            """, (str(guild_id), run_key)).fetchone()
            if already_posted:
                continue
            totals = {
                "submissions": connection.execute("""
                    SELECT COUNT(*)
                    FROM submissions
                    WHERE guild_id = ?
                      AND COALESCE(created_at, submitted_at, '') >= ?
                """, (str(guild_id), since_iso)).fetchone()[0],
                "reports": connection.execute("""
                    SELECT COUNT(*)
                    FROM submission_reports
                    WHERE guild_id = ?
                      AND COALESCE(created_at, '') >= ?
                """, (str(guild_id), since_iso)).fetchone()[0],
                "active_games": connection.execute("""
                    SELECT COUNT(*)
                    FROM guess_games
                    WHERE guild_id = ?
                      AND status = 'active'
                """, (str(guild_id),)).fetchone()[0],
                "queued_scheduled_games": connection.execute("""
                    SELECT COUNT(*)
                    FROM scheduled_games
                    WHERE guild_id = ?
                      AND status IN ('queued', 'starting', 'running')
                """, (str(guild_id),)).fetchone()[0],
                "failed_scheduled_games": connection.execute("""
                    SELECT COUNT(*)
                    FROM scheduled_games
                    WHERE guild_id = ?
                      AND status = 'failed'
                      AND COALESCE(updated_at, created_at, '') >= ?
                """, (str(guild_id), since_iso)).fetchone()[0],
                "pending_approvals": connection.execute("""
                    SELECT COUNT(*)
                    FROM pending_admin_actions
                    WHERE (guild_id = ? OR guild_id IS NULL OR guild_id = '')
                      AND status = 'pending'
                """, (str(guild_id),)).fetchone()[0],
            }
            backup_row = connection.execute("""
                SELECT status, destination, size_bytes, created_at
                FROM backup_archives
                WHERE guild_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            """, (str(guild_id),)).fetchone()
            top_guessers = connection.execute("""
                SELECT username, SUM(points) AS points
                FROM guess_points
                WHERE guild_id = ?
                  AND month = ?
                GROUP BY user_id, username
                ORDER BY points DESC, username ASC
                LIMIT 3
            """, (str(guild_id), now.strftime("%Y-%m"))).fetchall()

        channel = bot.get_channel(int(target_channel_id))
        if channel is None:
            try:
                channel = await bot.fetch_channel(int(target_channel_id))
            except discord.HTTPException:
                channel = None
        if channel is None:
            continue

        lines = [
            f"**Sana-Chan Admin Digest - {frequency.title()}**",
            f"Server: `{guild_config.get('guild_name') or guild_id}`",
            f"Window starts: `{since.strftime('%Y-%m-%d %H:%M %Z')}`",
            "",
            f"Submissions: `{totals['submissions']}`",
            f"Reports: `{totals['reports']}`",
            f"Active games: `{totals['active_games']}`",
            f"Queued/running scheduled games: `{totals['queued_scheduled_games']}`",
            f"Failed scheduled games: `{totals['failed_scheduled_games']}`",
            f"Pending admin approvals: `{totals['pending_approvals']}`",
        ]
        if backup_row:
            lines.extend([
                "",
                "**Latest Backup Archive**",
                f"Status: `{backup_row['status'] or 'unknown'}`",
                f"Destination: `{backup_row['destination'] or 'local only'}`",
                f"Size: `{format_bytes(int(backup_row['size_bytes'] or 0))}`",
                f"Created: `{backup_row['created_at'] or 'unknown'}`",
            ])
        else:
            lines.extend([
                "",
                "No zip backup archive has been recorded yet. Run `/backupnow`.",
            ])
        if top_guessers:
            lines.extend(["", "**Current Month Top Guessers**"])
            for index, row in enumerate(top_guessers, start=1):
                lines.append(
                    f"{index}. {row['username']} - {row['points'] or 0} point(s)"
                )
        try:
            await channel.send("\n".join(lines)[:1900])
        except discord.HTTPException as error:
            await send_error_notification(
                guild_id,
                f"Admin digest failed: `{error}`",
                "system_errors",
            )
            continue
        with database() as connection:
            connection.execute("""
                INSERT OR IGNORE INTO daily_runs (guild_id, run_date, created_at)
                VALUES (?, ?, ?)
            """, (str(guild_id), run_key, utc_now_iso()))


async def post_daily_guess_summaries():
    with database() as connection:
        games = connection.execute("""
            SELECT *
            FROM guess_games
            WHERE status = 'active'
        """).fetchall()

    for game in games:
        guild_config = get_guild_config(game["guild_id"], create=False)
        if not feature_enabled(guild_config, "guessing_games"):
            continue
        timezone_info = get_guild_timezone(guild_config)
        now = datetime.now(timezone_info)
        today = now.date().isoformat()
        started_at = parse_database_datetime(game["started_at"])
        if started_at.astimezone(timezone_info).date() >= now.date():
            continue

        with database() as connection:
            already_posted = connection.execute("""
                SELECT 1
                FROM daily_guess_runs
                WHERE guild_id = ?
                  AND channel_id = ?
                  AND run_date = ?
            """, (game["guild_id"], game["channel_id"], today)).fetchone()
            if already_posted:
                continue
            connection.execute("""
                UPDATE guess_games
                SET status = 'closed',
                    solved_at = ?
                WHERE id = ? AND status = 'active'
            """, (utc_now_iso(), game["id"]))
            connection.execute("""
                DELETE FROM guess_cooldowns
                WHERE guild_id = ? AND channel_id = ?
            """, (game["guild_id"], game["channel_id"]))
            connection.execute("""
                INSERT OR IGNORE INTO daily_guess_runs (
                    guild_id, channel_id, run_date, created_at
                )
                VALUES (?, ?, ?, ?)
            """, (
                game["guild_id"],
                game["channel_id"],
                today,
                utc_now_iso(),
            ))

        channel = bot.get_channel(int(game["channel_id"]))
        if channel is None:
            try:
                channel = await bot.fetch_channel(int(game["channel_id"]))
            except discord.HTTPException:
                channel = None
        if channel is not None:
            await announce_guess_summary(channel, game, "end of day")


async def post_due_guess_hints():
    now = utc_now_iso()
    with database() as connection:
        games = connection.execute("""
            SELECT *
            FROM guess_games
            WHERE status = 'active'
              AND next_hint_at IS NOT NULL
              AND next_hint_at != ''
              AND next_hint_at <= ?
            ORDER BY next_hint_at ASC, id ASC
            LIMIT 25
        """, (now,)).fetchall()

    for game in games:
        guild_config = get_guild_config(game["guild_id"], create=False)
        if not feature_enabled(guild_config, "guessing_games"):
            continue

        with database() as connection:
            fresh_game = connection.execute("""
                SELECT *
                FROM guess_games
                WHERE id = ?
                  AND status = 'active'
                  AND next_hint_at IS NOT NULL
                  AND next_hint_at != ''
                  AND next_hint_at <= ?
            """, (game["id"], now)).fetchone()
            if not fresh_game:
                continue
            hint_text = reveal_next_hint_for_game(connection, fresh_game)
            if not hint_text:
                connection.execute("""
                    UPDATE guess_games
                    SET next_hint_at = NULL
                    WHERE id = ?
                """, (game["id"],))
                continue

        channel = bot.get_channel(int(game["channel_id"]))
        if channel is None:
            try:
                channel = await bot.fetch_channel(int(game["channel_id"]))
            except discord.HTTPException:
                channel = None
        if channel is not None:
            await channel.send(
                f"**Guessing Game Hint**\n{format_hint_text_for_display(hint_text)}\n\n"
                "Correct guesses still earn points until all generated hints are revealed."
            )


async def post_daily_quote(guild_id, guild_config, now=None):
    channel_id = guild_config.get("quote_channel")
    if not channel_id:
        return False
    now = now or guild_now(guild_config)
    run_date = now.date().isoformat()
    with database() as connection:
        already_posted = connection.execute("""
            SELECT 1
            FROM community_quote_daily_runs
            WHERE guild_id = ? AND run_date = ?
        """, (str(guild_id), run_date)).fetchone()
        if already_posted:
            return False
        quote_row = connection.execute("""
            SELECT q.id, q.quote_text, q.speaker, q.category, q.source_text, q.context_text,
                   COALESCE(SUM(v.vote), 0) AS vote_score
            FROM community_quotes q
            LEFT JOIN community_quote_votes v ON v.quote_id = q.id
            WHERE q.guild_id = ? AND q.status = 'approved'
            GROUP BY q.id, q.quote_text, q.speaker, q.category, q.source_text, q.context_text,
                     q.last_posted_at
            ORDER BY CASE WHEN q.last_posted_at = '' THEN 0 ELSE 1 END,
                     COALESCE(SUM(v.vote), 0) DESC, q.last_posted_at ASC, RANDOM()
            LIMIT 1
        """, (str(guild_id),)).fetchone()
    if not quote_row:
        return False
    channel = bot.get_channel(int(channel_id))
    if channel is None:
        try:
            channel = await bot.fetch_channel(int(channel_id))
        except discord.HTTPException:
            channel = None
    if channel is None:
        raise RuntimeError(f"Daily quote channel {channel_id} is unavailable.")
    quote_message = await channel.send(f"**Daily Quote**\n{quote_display_text(quote_row)}")
    if quote_message is not None:
        for emoji in ("👍", "👎"):
            try:
                await quote_message.add_reaction(emoji)
            except discord.HTTPException:
                break
    posted_at = utc_now_iso()
    with database() as connection:
        connection.execute("""
            INSERT OR IGNORE INTO community_quote_daily_runs (
                guild_id, run_date, quote_id, channel_id, message_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (str(guild_id), run_date, int(quote_row["id"]), str(channel_id), str(getattr(quote_message, "id", "")), posted_at))
        connection.execute("""
            UPDATE community_quotes
            SET last_posted_at = ?, updated_at = ?
            WHERE id = ?
        """, (posted_at, posted_at, int(quote_row["id"])))
    return True


@tasks.loop(seconds=15)
async def settings_refresh_scheduler():
    refresh_config_from_database()


@tasks.loop(seconds=15)
async def automations_scheduler():
    """Pick up Bot Maker and status changes made on the website."""
    try:
        await bot.automations.refresh()
        if slash_commands_synced:
            await bot.automations.sync_changed(sync_guild_slash_commands)
        await bot.automations.apply_presence(config.get("presence"))
    except Exception as error:
        await report_background_error("automations_scheduler", error)


@tasks.loop(seconds=15)
async def essentials_scheduler():
    """Welcome channel messages asked for on the website, temporary bans that
    are over, and achievement progress. One failing doesn't stop the others."""
    for name, job in (
        ("welcome channel", bot.welcomer.publish_waiting),
        ("temporary bans", bot.moderator.end_tempbans),
        ("achievements", bot.achievements.flush),
    ):
        try:
            await job()
        except Exception as error:
            await report_background_error(name, error)


@tasks.loop(seconds=15)
async def plugins_scheduler():
    """The plugins' quick jobs: messages asked for on the website, reminders,
    giveaways and so on (see sana_plugin_bot.py)."""
    await bot.plugins.run_quick(report_background_error)


@tasks.loop(minutes=1)
async def plugins_slow_scheduler():
    """The plugins' jobs that wait for other websites, such as alerts."""
    await bot.plugins.run_slow(report_background_error)


@tasks.loop(minutes=1)
async def daily_quote_scheduler():
    for guild_id, guild_config in config.get("guilds", {}).items():
        try:
            if not guild_config.get("quote_channel") or not feature_enabled(guild_config, "daily_quotes"):
                continue
            now = guild_now(guild_config)
            if guild_config.get("quote_time_local", "09:00") != now.strftime("%H:%M"):
                continue
            if not acquire_scheduler_lease(
                f"daily_quote:{guild_id}:{now.date().isoformat()}",
                duration_seconds=5 * 60,
            ):
                continue
            await post_daily_quote(guild_id, guild_config, now)
        except Exception as error:
            await report_background_error(f"daily_quote_scheduler:{guild_id}", error)


@tasks.loop(minutes=1)
async def webhook_delivery_scheduler():
    try:
        await asyncio.to_thread(process_webhook_outbox, connect_db, 25)
    except Exception as error:
        await report_background_error("webhook_delivery_scheduler", error)


@tasks.loop(minutes=1)
async def community_announcement_repeat_scheduler():
    try:
        now = datetime.now(timezone.utc)
        if not acquire_scheduler_lease(
            f"community_announcement_repeats:{now.strftime('%Y-%m-%dT%H:%M')}",
            duration_seconds=2 * 60,
        ):
            return
        with database() as connection:
            due = connection.execute(
                """
                SELECT r.id,r.guild_id,r.channel_id,r.content,r.attempts,p.status AS post_status
                FROM community_announcement_repeats r
                LEFT JOIN community_posts p ON p.id = r.post_id
                WHERE r.status = 'queued' AND r.scheduled_at <= ?
                ORDER BY r.scheduled_at,r.id LIMIT 25
                """,
                (now.isoformat(),),
            ).fetchall()
            claimed = []
            for row in due:
                if row["post_status"] != "approved":
                    connection.execute(
                        "UPDATE community_announcement_repeats SET status='cancelled',updated_at=? WHERE id=? AND status='queued'",
                        (utc_now_iso(), row["id"]),
                    )
                    continue
                result = connection.execute(
                    "UPDATE community_announcement_repeats SET status='sending',updated_at=? WHERE id=? AND status='queued'",
                    (utc_now_iso(), row["id"]),
                )
                if result.rowcount:
                    claimed.append(row)
        for row in claimed:
            try:
                channel = bot.get_channel(int(row["channel_id"]))
                if channel is None:
                    channel = await bot.fetch_channel(int(row["channel_id"]))
                message = await channel.send(
                    str(row["content"] or "")[:1900],
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                with database() as connection:
                    connection.execute(
                        "UPDATE community_announcement_repeats SET status='sent',sent_message_id=?,last_error='',updated_at=? WHERE id=?",
                        (str(message.id), utc_now_iso(), row["id"]),
                    )
            except Exception as error:
                attempts = int(row["attempts"] or 0)
                retry_at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
                retry_status = "queued" if attempts < 2 else "failed"
                with database() as connection:
                    connection.execute(
                        "UPDATE community_announcement_repeats SET status=?,attempts=attempts+1,scheduled_at=?,last_error=?,updated_at=? WHERE id=?",
                        (retry_status, retry_at, str(error)[:1000], utc_now_iso(), row["id"]),
                    )
                await report_background_error(
                    f"community_announcement_repeat:{row['id']}", error
                )
    except Exception as error:
        await report_background_error("community_announcement_repeat_scheduler", error)


@daily_quote_scheduler.before_loop
async def before_daily_quote_scheduler():
    await bot.wait_until_ready()


@tasks.loop(minutes=1)
async def weekly_top_scheduler():
    try:
        for guild_id, guild_config in config.get("guilds", {}).items():
            now = guild_now(guild_config)
            current_time = now.strftime("%H:%M")
            if now.weekday() != weekly_top_day_index(guild_config):
                continue
            if guild_config.get("daily_top_time_utc", "00:00") == current_time:
                if not acquire_scheduler_lease(
                    f"weekly_top:{guild_id}:{now.date().isoformat()}",
                    duration_seconds=5 * 60,
                ):
                    continue
                await post_weekly_top(guild_id, guild_config, now)
    except Exception as error:
        await report_background_error("weekly_top_scheduler", error)


@weekly_top_scheduler.before_loop
async def before_weekly_top_scheduler():
    await bot.wait_until_ready()


# Backups and restore tests are slow, so they run in worker threads: on the main
# loop they would keep Sana from answering clicks within Discord's 3 seconds.
# One at a time, so a restore test never reads a half-written backup.
backup_work = asyncio.Lock()


@tasks.loop(hours=1)
async def backup_scheduler():
    global last_backup_date
    try:
        backup_date = datetime.now(timezone.utc).date().isoformat()
        if last_backup_date != backup_date:
            async with backup_work:
                _backup_path, created, message = await asyncio.to_thread(create_daily_database_backup)
            if not created and message != "Backup already exists.":
                await send_system_error_notification(
                    f"Daily database backup failed: `{message}`",
                    "backup_failed",
                )
            last_backup_date = backup_date
    except Exception as error:
        await report_background_error("backup_scheduler", error)


@backup_scheduler.before_loop
async def before_backup_scheduler():
    await bot.wait_until_ready()


def restore_test_weekday_index():
    day = normalize_weekday(config["limits"].get("restore_test_weekday"))
    if day is None:
        day = DEFAULT_CONFIG["limits"]["restore_test_weekday"]
    return WEEKDAY_NAMES.index(day)


def restore_test_time_minutes():
    raw_value = str(
        config["limits"].get(
            "restore_test_time_utc",
            DEFAULT_CONFIG["limits"]["restore_test_time_utc"],
        )
    )
    if not re.match(r"^\d{2}:\d{2}$", raw_value):
        raw_value = DEFAULT_CONFIG["limits"]["restore_test_time_utc"]
    hour, minute = [int(part) for part in raw_value.split(":")]
    if hour > 23 or minute > 59:
        hour, minute = [int(part) for part in (
            DEFAULT_CONFIG["limits"]["restore_test_time_utc"].split(":")
        )]
    return hour * 60 + minute


@tasks.loop(minutes=30)
async def restore_test_scheduler():
    try:
        weekly_enabled = config["limits"].get("restore_test_enabled", True)
        drill_enabled = config["limits"].get("restore_drill_enabled", True)
        if not weekly_enabled and not drill_enabled:
            return
        now = datetime.now(timezone.utc)
        if now.weekday() != restore_test_weekday_index():
            return
        if now.hour * 60 + now.minute < restore_test_time_minutes():
            return
        if weekly_enabled:
            run_key = f"restore:{now.strftime('%G-W%V')}"
            if not restore_test_has_run(run_key):
                async with backup_work:
                    passed, backup_path, details = await asyncio.to_thread(run_restore_test, run_key)
                if passed:
                    print(f"Restore test passed: {details}", flush=True)
                else:
                    target = backup_path.name if backup_path else "no backup"
                    await send_system_error_notification(
                        f"Weekly restore test failed for `{target}`: `{details}`",
                        "restore_test_failed",
                    )
        if drill_enabled:
            drill_key = f"restore-drill:{now.strftime('%Y-%m')}"
            if restore_test_has_run(drill_key):
                return
            async with backup_work:
                drill_passed, drill_backup_path, drill_details = await asyncio.to_thread(
                    run_restore_test, drill_key
                )
            if drill_passed:
                print(f"Monthly restore drill passed: {drill_details}", flush=True)
            else:
                drill_target = (
                    drill_backup_path.name
                    if drill_backup_path
                    else "no backup"
                )
                await send_system_error_notification(
                    (
                        f"Monthly restore drill failed for `{drill_target}`: "
                        f"`{drill_details}`"
                    ),
                    "restore_drill_failed",
                )
    except Exception as error:
        await report_background_error("restore_test_scheduler", error)


@restore_test_scheduler.before_loop
async def before_restore_test_scheduler():
    await bot.wait_until_ready()


@tasks.loop(minutes=10)
async def guess_summary_scheduler():
    try:
        await post_daily_guess_summaries()
    except Exception as error:
        await report_background_error("guess_summary_scheduler", error)


@guess_summary_scheduler.before_loop
async def before_guess_summary_scheduler():
    await bot.wait_until_ready()


@tasks.loop(minutes=1)
async def guess_hint_scheduler():
    try:
        await post_due_guess_hints()
    except Exception as error:
        await report_background_error("guess_hint_scheduler", error)


@guess_hint_scheduler.before_loop
async def before_guess_hint_scheduler():
    await bot.wait_until_ready()


async def start_due_scheduled_games():
    now = datetime.now(timezone.utc)
    with database() as connection:
        due_games = connection.execute("""
            SELECT *
            FROM scheduled_games
            WHERE status = 'queued'
              AND starts_at <= ?
            ORDER BY starts_at ASC, id ASC
            LIMIT 5
        """, (now.isoformat(),)).fetchall()
        for row in due_games:
            connection.execute("""
                UPDATE scheduled_games
                SET status = 'starting', updated_at = ?
                WHERE id = ? AND status = 'queued'
            """, (utc_now_iso(), row["id"]))

    for scheduled in due_games:
        try:
            guild = bot.get_guild(int(scheduled["guild_id"]))
            if guild is None:
                raise RuntimeError("Guild is not available to the bot.")
            channel = bot.get_channel(int(scheduled["channel_id"]))
            if channel is None:
                channel = await bot.fetch_channel(int(scheduled["channel_id"]))
            guild_config = get_guild_config(guild.id, create=False)
            game_settings = guild_game_settings(guild_config)
            with database() as connection:
                item = select_library_item_for_game(
                    connection,
                    guild.id,
                    item_id=int(scheduled["library_item_id"] or 0),
                    category=scheduled["category"] or "",
                    random_item=bool(scheduled["random_item"]),
                    reuse_cooldown_days=int(
                        game_settings.get("reuse_cooldown_days") or 0
                    ),
                )
                next_scheduled = connection.execute("""
                    SELECT starts_at
                    FROM scheduled_games
                    WHERE guild_id = ?
                      AND channel_id = ?
                      AND status = 'queued'
                      AND starts_at > ?
                    ORDER BY starts_at ASC, id ASC
                    LIMIT 1
                """, (
                    str(guild.id),
                    str(channel.id),
                    scheduled["starts_at"] or datetime.now(timezone.utc).isoformat(),
                )).fetchone()
                next_scheduled_start_at = next_scheduled["starts_at"] if next_scheduled else None
            if item is None:
                raise RuntimeError("No active matching library item was found.")
            game_id, _replaced = await start_library_game_item(
                guild,
                channel,
                item,
                scheduled["created_by"] or "system",
                scheduled["created_by_name"] or "Sana scheduler",
                source="scheduled",
                scheduled_id=scheduled["id"],
                next_scheduled_start_at=next_scheduled_start_at,
                close_after_minutes=int(scheduled["close_after_minutes"] or 0),
                scale_hint_timing=int(scheduled["scale_hint_timing"] if scheduled["scale_hint_timing"] is not None else 1) != 0,
            )
            new_status = (
                "running"
                if int(scheduled["close_after_minutes"] or 0) > 0
                else "started"
            )
            with database() as connection:
                connection.execute("""
                    UPDATE scheduled_games
                    SET status = ?, game_id = ?, updated_at = ?, last_error = ''
                    WHERE id = ?
                """, (new_status, game_id, utc_now_iso(), scheduled["id"]))
        except Exception as error:
            capture_exception(error)
            with database() as connection:
                connection.execute("""
                    UPDATE scheduled_games
                    SET status = 'failed', updated_at = ?, last_error = ?
                    WHERE id = ?
                """, (utc_now_iso(), str(error)[:1000], scheduled["id"]))
            await send_error_notification(
                scheduled["guild_id"],
                f"Scheduled game `{scheduled['id']}` failed: `{error}`",
                "system_errors",
            )


async def close_due_scheduled_games():
    now = datetime.now(timezone.utc)
    with database() as connection:
        running = connection.execute("""
            SELECT *
            FROM scheduled_games
            WHERE status = 'running'
              AND close_after_minutes > 0
            ORDER BY starts_at ASC, id ASC
            LIMIT 10
        """).fetchall()
    for scheduled in running:
        starts_at = parse_database_datetime(scheduled["starts_at"])
        if starts_at is None:
            continue
        close_at = starts_at + timedelta(
            minutes=int(scheduled["close_after_minutes"] or 0)
        )
        if close_at > now:
            continue
        try:
            channel = bot.get_channel(int(scheduled["channel_id"]))
            if channel is None:
                channel = await bot.fetch_channel(int(scheduled["channel_id"]))
            game = await close_active_guess_game(
                scheduled["guild_id"],
                scheduled["channel_id"],
                "scheduled_closed",
            )
            if game:
                await announce_guess_summary(
                    channel,
                    game,
                    f"scheduled close from scheduled game {scheduled['id']}",
                )
            with database() as connection:
                connection.execute("""
                    UPDATE scheduled_games
                    SET status = 'completed', updated_at = ?
                    WHERE id = ?
                """, (utc_now_iso(), scheduled["id"]))
        except Exception as error:
            capture_exception(error)
            with database() as connection:
                connection.execute("""
                    UPDATE scheduled_games
                    SET last_error = ?, updated_at = ?
                    WHERE id = ?
                """, (str(error)[:1000], utc_now_iso(), scheduled["id"]))


@tasks.loop(minutes=1)
async def scheduled_games_scheduler():
    try:
        now = datetime.now(timezone.utc)
        if not acquire_scheduler_lease(
            f"scheduled_games:{now.strftime('%Y-%m-%dT%H:%M')}",
            duration_seconds=2 * 60,
        ):
            return
        await start_due_scheduled_games()
        await close_due_scheduled_games()
    except Exception as error:
        await report_background_error("scheduled_games_scheduler", error)


@scheduled_games_scheduler.before_loop
async def before_scheduled_games_scheduler():
    await bot.wait_until_ready()


@tasks.loop(hours=1)
async def monthly_leaderboard_scheduler():
    try:
        now = datetime.now(timezone.utc)
        if not acquire_scheduler_lease(
            f"monthly_leaderboards:{now.strftime('%Y-%m-%dT%H')}",
            duration_seconds=70 * 60,
        ):
            return
        await post_monthly_guess_leaderboards()
        await post_monthly_digests()
        await post_notification_digests()
    except Exception as error:
        await report_background_error("monthly_leaderboard_scheduler", error)


@monthly_leaderboard_scheduler.before_loop
async def before_monthly_leaderboard_scheduler():
    await bot.wait_until_ready()


@tasks.loop(minutes=60)
async def cleanup_scheduler():
    try:
        await cleanup_background_data()
    except Exception as error:
        await report_background_error("cleanup_scheduler", error)


@cleanup_scheduler.before_loop
async def before_cleanup_scheduler():
    await bot.wait_until_ready()


@tasks.loop(hours=6)
async def optimization_maintenance_scheduler():
    global last_optimization_maintenance_date
    try:
        now = datetime.now(timezone.utc)
        today = now.date().isoformat()
        if last_optimization_maintenance_date == today or now.hour < 3:
            return
        generated = await asyncio.to_thread(generate_missing_thumbnails, 500)
        database_result = await asyncio.to_thread(run_light_database_maintenance)
        last_optimization_maintenance_date = today
        if generated:
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "scheduled_optimization_maintenance",
                    "system",
                    "system",
                    "maintenance",
                    "",
                    (
                        f"Generated {generated} thumbnail(s). "
                        f"{database_result}"
                    ),
                )
    except Exception as error:
        await report_background_error("optimization_maintenance_scheduler", error)


@optimization_maintenance_scheduler.before_loop
async def before_optimization_maintenance_scheduler():
    await bot.wait_until_ready()


@tasks.loop(hours=6)
async def storage_warning_scheduler():
    global last_storage_warning_date
    try:
        today = datetime.now(timezone.utc).date().isoformat()
        if last_storage_warning_date == today:
            return
        warnings = await asyncio.to_thread(storage_warning_lines)
        if not warnings:
            return
        last_storage_warning_date = today
        await send_system_error_notification(
            "Storage warning:\n" + "\n".join(f"- {line}" for line in warnings),
            "storage_warning",
        )
    except Exception as error:
        await report_background_error("storage_warning_scheduler", error)


@storage_warning_scheduler.before_loop
async def before_storage_warning_scheduler():
    await bot.wait_until_ready()


@tasks.loop(hours=6)
async def permission_drift_scheduler():
    try:
        today = datetime.now(timezone.utc).date().isoformat()
        for guild_id, guild_config in config.get("guilds", {}).items():
            guild = bot.get_guild(int(guild_id)) if str(guild_id).isdigit() else None
            if guild is None:
                continue
            if last_permission_drift_date.get(str(guild_id)) == today:
                continue
            lines = await channel_check_lines(guild, guild_config, problems_only=True)
            if not lines:
                continue
            last_permission_drift_date[str(guild_id)] = today
            await send_error_notification(
                guild_id,
                channel_check_text(guild, "Sana can't fully use these channels:", lines),
                "permission_drift",
            )
    except Exception as error:
        await report_background_error("permission_drift_scheduler", error)


@permission_drift_scheduler.before_loop
async def before_permission_drift_scheduler():
    await bot.wait_until_ready()


@tasks.loop(hours=6)
async def official_release_announcement_scheduler():
    try:
        now = datetime.now(timezone.utc)
        bucket_hour = now.hour - (now.hour % 6)
        if not acquire_scheduler_lease(
            f"official_release:{now.date().isoformat()}:{bucket_hour:02d}",
            duration_seconds=5 * 60 * 60,
        ):
            return
        await run_with_retries(announce_official_release_if_changed, attempts=3)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
        print(f"official_release_announcement_scheduler skipped: {error}", flush=True)
    except Exception as error:
        await report_background_error("official_release_announcement_scheduler", error)


@official_release_announcement_scheduler.before_loop
async def before_official_release_announcement_scheduler():
    await bot.wait_until_ready()


@tasks.loop(minutes=5)
async def bot_status_scheduler():
    try:
        write_bot_status("heartbeat")
    except Exception as error:
        await report_background_error("bot_status_scheduler", error)


@bot_status_scheduler.before_loop
async def before_bot_status_scheduler():
    await bot.wait_until_ready()
