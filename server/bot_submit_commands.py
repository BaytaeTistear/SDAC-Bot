# Part of bot.py: submitting media: checks, previews, saving and reposting, /mysubmissions and /submit.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

def submission_cooldown_message(guild_id, user_id, category):
    now = time.time()
    user_key = f"{guild_id}:{user_id}"
    category_key = f"{guild_id}:{category}"
    user_seconds = configured_limit(
        "submission_user_cooldown_seconds",
        USER_COOLDOWN_SECONDS,
    )
    category_seconds = configured_limit(
        "submission_category_cooldown_seconds",
        CATEGORY_COOLDOWN_SECONDS,
    )
    last_user = user_cooldowns.get(user_key, 0)
    if user_seconds and now - last_user < user_seconds:
        remaining = max(1, int(user_seconds - (now - last_user)))
        return f"Wait {remaining}s before submitting again.", remaining, "user"

    last_category = category_cooldowns.get(category_key, 0)
    if category_seconds and now - last_category < category_seconds:
        remaining = max(
            1,
            int(category_seconds - (now - last_category)),
        )
        return (
            f"Category `{category}` is cooling down for {remaining}s.",
            remaining,
            "category",
        )
    return None, 0, ""


def validate_submission_message(message, guild_config=None, category=""):
    text = message.content.strip()
    attachments = list(message.attachments)
    guild_config = guild_config or {}
    moderation_error = moderation_rejection(guild_config, message, category)
    if moderation_error:
        return moderation_error

    if not attachments:
        return "A submission must include at least one image, audio, or video file."
    max_text_length = configured_limit("max_text_length", 1500)
    if len(text) > max_text_length:
        return f"Text is limited to {max_text_length} characters."
    if len(attachments) > 5:
        return "A submission can contain at most 5 media files."

    bad_files = [
        attachment.filename
        for attachment in attachments
        if not is_allowed_file(attachment.filename)
    ]
    if bad_files:
        return "Unsupported file type: " + ", ".join(bad_files)

    oversized = [
        attachment.filename
        for attachment in attachments
        if attachment.size > guild_max_file_bytes(guild_config)
    ]
    if oversized:
        return "Files exceed the per-file limit: " + ", ".join(oversized)

    total_size = sum(attachment.size for attachment in attachments)
    if total_size > guild_max_total_bytes(guild_config):
        return "The combined upload exceeds the total submission limit."
    return None


def submission_preview(category, message):
    text = message.content.strip() or "(no text)"
    file_lines = [
        f"- `{attachment.filename}` ({attachment.size / 1024 / 1024:.2f} MB)"
        for attachment in message.attachments
    ]
    files = "\n".join(file_lines) if file_lines else "(no media)"
    return (
        "**Step 3 of 3: Confirm your submission**\n"
        f"Category: `{category}`\n\n"
        f"Text:\n{text}\n\n"
        f"Media:\n{files}\n\n"
        "Choose **Confirm** to submit or **Cancel** to discard it."
    )


def submission_preview_embeds(message):
    embeds = []
    for attachment in message.attachments:
        if get_media_type(attachment.filename) != "image":
            continue
        embed = discord.Embed(title=attachment.filename)
        embed.set_image(url=attachment.url)
        embeds.append(embed)
    return embeds


async def delete_source_message(message):
    try:
        await message.delete()
        return True, ""
    except discord.NotFound:
        return True, ""
    except discord.Forbidden:
        record_bot_problem(
            "permission",
            guild_id=getattr(message.guild, "id", ""),
            channel_id=getattr(message.channel, "id", ""),
            action="delete submitted message",
            details="Needs Manage Messages in the submit channel.",
        )
        return (
            False,
            "The bot needs the **Manage Messages** permission in the submit channel.",
        )
    except discord.HTTPException:
        try:
            fresh_message = await message.channel.fetch_message(message.id)
            await fresh_message.delete()
            return True, ""
        except discord.NotFound:
            return True, ""
        except discord.Forbidden:
            return (
                False,
                "The bot needs the **Manage Messages** permission in the submit channel.",
            )
        except discord.HTTPException as error:
            return False, f"The source message could not be deleted: {error}"


async def create_submission(source_message, category):
    guild_config = get_guild_config(source_message.guild.id, create=False)
    validation_error = validate_submission_message(
        source_message,
        guild_config,
        category,
    )
    if validation_error:
        return False, validation_error
    categories_config = guild_config.get("categories", {})
    target_channel_id = categories_config.get(category)
    target_channel = bot.get_channel(target_channel_id)
    if target_channel is None and target_channel_id:
        try:
            target_channel = await bot.fetch_channel(int(target_channel_id))
        except (TypeError, ValueError, discord.HTTPException):
            target_channel = None
    if target_channel is None:
        return False, "The category channel could not be found."

    approval_channel = None
    moderation_approval, moderation_reason = submission_needs_moderation_approval(
        guild_config,
        source_message,
    )
    if (
        (guild_config["approval_enabled"] or moderation_approval)
        and feature_enabled(
            guild_config,
            "approval_queue",
        )
    ):
        approval_channel_id = guild_config.get("approval_channel")
        approval_channel = (
            bot.get_channel(approval_channel_id)
            if approval_channel_id
            else None
        )
        if approval_channel is None:
            return False, "Approval is enabled, but its channel is unavailable."

    cooldown_message, retry_after, bucket = submission_cooldown_message(
        source_message.guild.id,
        source_message.author.id,
        category,
    )
    if cooldown_message:
        record_rate_limit_event(
            source_message.guild.id,
            source_message.author.id,
            source_message.author,
            f"submission_{bucket}",
            "create_submission",
            retry_after,
            f"Category {category}.",
        )
        return False, cooldown_message

    text = source_message.content.strip()
    attachments = list(source_message.attachments)
    total_size = sum(int(attachment.size or 0) for attachment in attachments)
    with database() as connection:
        monthly_limit = guild_monthly_submission_limit(guild_config)
        if monthly_limit:
            current_count = current_month_submission_count(
                connection,
                source_message.guild.id,
                guild_config,
            )
            if current_count >= monthly_limit:
                return (
                    False,
                    "This server has reached its monthly submission limit.",
                )
        storage_limit = guild_storage_limit(guild_config)
        if (
            storage_limit
            and guild_media_size(source_message.guild.id) + total_size
            > storage_limit
        ):
            return (
                False,
                "This server has reached its configured media storage limit.",
            )

    user_folder = (
        MEDIA_DIR
        / str(source_message.guild.id)
        / category
        / str(source_message.author.id)
    )
    user_folder.mkdir(parents=True, exist_ok=True)

    saved_paths = []
    media_names = []
    media_types = []
    media_sizes = []
    media_metadata = []
    media_hashes = []
    created_message = None
    submission_id = None

    try:
        for attachment_index, attachment in enumerate(attachments):
            safe_name = Path(attachment.filename).name.replace("\\", "_")
            filename = (
                f"{time.time_ns()}_{source_message.id}_"
                f"{attachment_index}_{safe_name}"
            )
            path = user_folder / filename
            await attachment.save(path)
            maybe_compress_image(path, attachment.filename)
            scrub_image_metadata(path)
            try:
                stored_size = path.stat().st_size
            except OSError:
                stored_size = int(attachment.size or 0)
            saved_paths.append(str(path))
            media_names.append(attachment.filename)
            media_types.append(get_media_type(attachment.filename))
            media_sizes.append(str(int(stored_size or 0)))
            metadata = attachment_metadata(attachment, path)
            media_hash = file_sha256(path)
            if media_hash:
                metadata["sha256"] = media_hash
            media_hashes.append(media_hash)
            media_metadata.append(metadata)

        status = "pending" if approval_channel else "posted"
        spam_score = 0
        spam_reasons = []
        with database() as connection:
            spam_score, spam_reasons = submission_spam_signal(
                connection,
                source_message.guild.id,
                source_message.author.id,
                guild_config,
                media_hashes,
                source_message,
            )
            spam_threshold = configured_moderation_int(
                guild_config,
                "spam_review_threshold",
                40,
            )
            if spam_score >= spam_threshold:
                moderation_approval = True
                moderation_reason = "; ".join(spam_reasons[:3])
                if approval_channel is None and feature_enabled(
                    guild_config,
                    "approval_queue",
                ):
                    approval_channel_id = guild_config.get("approval_channel")
                    approval_channel = (
                        bot.get_channel(approval_channel_id)
                        if approval_channel_id
                        else None
                    )
                status = "pending" if approval_channel else "posted"
            cursor = connection.execute("""
                INSERT INTO submissions (
                    guild_id, original_message_id, repost_channel_id,
                    user_id, username, category, message_text,
                    file_paths, media_paths, media_names, media_types,
                    media_sizes, media_metadata_json, media_hashes,
                    spam_score, spam_reasons_json,
                    stars, voters, status, submitted_at, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?, ?, ?)
            """, (
                str(source_message.guild.id),
                str(source_message.id),
                str(target_channel.id),
                str(source_message.author.id),
                str(source_message.author),
                category,
                text,
                ";".join(saved_paths),
                ";".join(saved_paths),
                ";".join(media_names),
                ";".join(media_types),
                ";".join(media_sizes),
                json.dumps(media_metadata, separators=(",", ":")),
                ";".join(media_hashes),
                int(spam_score),
                json.dumps(spam_reasons, separators=(",", ":")),
                status,
                utc_now_iso(),
                utc_now_iso(),
            ))
            submission_id = cursor.lastrowid
            register_media_fingerprints(
                connection,
                source_message.guild.id,
                submission_id,
                saved_paths,
                media_names,
                media_hashes,
                media_sizes,
            )
            row = connection.execute(
                "SELECT * FROM submissions WHERE id = ?",
                (submission_id,),
            ).fetchone()

        if approval_channel:
            created_message = await send_submission_message(
                approval_channel,
                (
                    f"Pending submission `{submission_id}`\n\n"
                    + submission_content(row)
                ),
                row,
                ApprovalView(),
            )
            with database() as connection:
                connection.execute("""
                    UPDATE submissions
                    SET approval_message_id = ?, approval_channel_id = ?
                    WHERE id = ?
                """, (
                    str(created_message.id),
                    str(approval_channel.id),
                    submission_id,
                ))
            response_text = (
                f"Submission `{submission_id}` is awaiting approval."
            )
            if moderation_reason:
                response_text += f" Reason: {moderation_reason}"
        else:
            created_message = await send_submission_message(
                target_channel,
                submission_content(row),
                row,
                VoteView(),
            )
            with database() as connection:
                connection.execute("""
                    UPDATE submissions
                    SET repost_message_id = ?, approved_at = ?
                    WHERE id = ?
                """, (
                    str(created_message.id),
                    utc_now_iso(),
                    submission_id,
                ))
            response_text = (
                f"Submitted to `{category}` as `{submission_id}`."
            )

        now = time.time()
        user_cooldowns[
            f"{source_message.guild.id}:{source_message.author.id}"
        ] = now
        category_cooldowns[
            f"{source_message.guild.id}:{category}"
        ] = now
        deleted, delete_error = await delete_source_message(source_message)
        if not deleted:
            response_text += (
                "\n\nWarning: the submission was posted, but the bot could not "
                f"delete the original message. {delete_error}"
            )
            await send_error_notification(
                source_message.guild.id,
                (
                    f"Submission `{submission_id}` was posted, but source "
                    f"message cleanup failed: `{delete_error}`"
                ),
                "repost_delete_failed",
            )
        return True, response_text
    except Exception as error:
        capture_exception(error)
        if created_message is not None:
            try:
                await created_message.delete()
            except discord.HTTPException:
                pass
        if submission_id is not None:
            with database() as connection:
                connection.execute(
                    "DELETE FROM submissions WHERE id = ?",
                    (submission_id,),
                )
                connection.execute(
                    "DELETE FROM media_fingerprints WHERE submission_id = ?",
                    (submission_id,),
                )
        cleanup_files(saved_paths)
        return False, f"Submission failed: `{error}`"


class SubmissionConfirmView(discord.ui.View):
    def __init__(self, source_message, category, session_key):
        super().__init__(timeout=300)
        self.source_message = source_message
        self.category = category
        self.session_key = session_key
        self.finished = False
        self.preview_message = None

    async def interaction_check(self, interaction):
        if interaction.user.id == self.source_message.author.id:
            return True
        await interaction.response.send_message(
            "Only the person who started this submission can use these buttons.",
            ephemeral=True,
        )
        return False

    async def finish(self, content):
        active_submission_sessions.discard(self.session_key)
        self.stop()
        if self.preview_message is not None:
            try:
                await self.preview_message.edit(
                    content=content,
                    embeds=[],
                    view=None,
                )
            except discord.HTTPException:
                pass

    @discord.ui.button(
        label="Confirm",
        style=discord.ButtonStyle.success,
    )
    async def confirm(self, interaction, button):
        if self.finished:
            await interaction.response.send_message(
                "This submission has already been handled.",
                ephemeral=True,
            )
            return
        self.finished = True
        await interaction.response.defer()
        success, message = await create_submission(
            self.source_message,
            self.category,
        )
        if not success:
            self.finished = False
            await interaction.followup.send(message, ephemeral=True)
            return
        await self.finish(f"**Submission complete**\n{message}")

    @discord.ui.button(
        label="Cancel",
        style=discord.ButtonStyle.danger,
    )
    async def cancel(self, interaction, button):
        if self.finished:
            await interaction.response.send_message(
                "This submission has already been handled.",
                ephemeral=True,
            )
            return
        self.finished = True
        await interaction.response.defer()
        deleted, delete_error = await delete_source_message(
            self.source_message
        )
        if deleted:
            await self.finish("Submission cancelled.")
        else:
            await self.finish(
                f"Submission cancelled, but {delete_error}"
            )

    async def on_timeout(self):
        if self.finished:
            return
        self.finished = True
        deleted, delete_error = await delete_source_message(
            self.source_message
        )
        message = "Submission timed out. Run `/submit` to start again."
        if not deleted:
            message += f"\n{delete_error}"
        await self.finish(message)


class SubmissionCategorySelect(discord.ui.Select):
    def __init__(self, categories):
        options = [
            discord.SelectOption(
                label=category[:100],
                value=category,
                description="Submit to this category",
            )
            for category in categories[:25]
        ]
        super().__init__(
            placeholder="Choose a submission category",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction):
        view = self.view
        if view is None:
            await interaction.response.send_message(
                "This submission menu is no longer available.",
                ephemeral=True,
            )
            return
        await view.start_content_step(interaction, self.values[0])


class SubmissionCategoryView(discord.ui.View):
    def __init__(self, author_id, guild_config):
        super().__init__(timeout=300)
        self.author_id = author_id
        self.guild_config = guild_config
        self.message = None
        categories = sorted(guild_config.get("categories", {}).keys())
        self.add_item(SubmissionCategorySelect(categories))

    async def interaction_check(self, interaction):
        if interaction.user.id == self.author_id:
            return True
        await interaction.response.send_message(
            "Only the person who started this submission can use this menu.",
            ephemeral=True,
        )
        return False

    async def start_content_step(self, interaction, category):
        category = clean_category_name(category)
        if category not in self.guild_config.get("categories", {}):
            await interaction.response.send_message(
                f"Invalid category `{category}`.",
                ephemeral=True,
            )
            return

        session_key = f"{interaction.guild_id}:{interaction.user.id}"
        if session_key in active_submission_sessions:
            await interaction.response.send_message(
                "You already have an active submission. Finish or cancel it first.",
                ephemeral=True,
            )
            return

        cooldown_message, retry_after, bucket = submission_cooldown_message(
            interaction.guild_id,
            interaction.user.id,
            category,
        )
        if cooldown_message:
            record_rate_limit_event(
                interaction.guild_id,
                interaction.user.id,
                interaction.user,
                f"submission_{bucket}",
                "submit",
                retry_after,
                f"Category {category}.",
            )
            await interaction.response.send_message(
                cooldown_message,
                ephemeral=True,
            )
            return

        active_submission_sessions.add(session_key)
        self.stop()
        for item in self.children:
            item.disabled = True

        guidance = "\n".join(
            f"- {line}"
            for line in submission_guidance_lines(
                interaction.guild_id,
                self.guild_config,
            )
        )
        await interaction.response.edit_message(
            content=(
                f"**Step 2 of 3: Add media/text for `{category}`**\n"
                "Send one normal message in this channel with at least one "
                "image, audio, or video attachment. Text is optional. You can "
                "attach up to 5 files.\n\n"
                f"{guidance}\n\n"
                "You have 5 minutes."
            ),
            view=None,
        )

        def message_check(message):
            return (
                message.guild
                and message.guild.id == interaction.guild_id
                and message.channel.id == interaction.channel_id
                and message.author.id == interaction.user.id
                and not message.author.bot
            )

        loop = asyncio.get_running_loop()
        deadline = loop.time() + 300
        try:
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise asyncio.TimeoutError
                source_message = await bot.wait_for(
                    "message",
                    timeout=remaining,
                    check=message_check,
                )
                validation_error = validate_submission_message(
                    source_message,
                    self.guild_config,
                    category,
                )
                if not validation_error:
                    break
                await delete_source_message(source_message)
                await interaction.edit_original_response(
                    content=(
                        f"**Step 2 of 3: Try again for `{category}`**\n"
                        f"{validation_error}\n\n"
                        "Media is required. Send another normal message with "
                        "at least one image, audio, or video attachment. Text "
                        "can be included with the media.\n\n"
                        f"{guidance}"
                    )
                )
        except asyncio.TimeoutError:
            active_submission_sessions.discard(session_key)
            await interaction.edit_original_response(
                content="Submission timed out. Run `/submit` to start again.",
                view=None,
            )
            return

        view = SubmissionConfirmView(source_message, category, session_key)
        preview_message = await interaction.edit_original_response(
            content=submission_preview(category, source_message),
            embeds=submission_preview_embeds(source_message),
            view=view,
        )
        view.preview_message = preview_message

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(
                    content="Submission timed out. Run `/submit` to start again.",
                    view=None,
                )
            except discord.HTTPException:
                pass


@tree.command(name="mysubmissions", description="Show your Sana-Chan submission status")
@app_commands.guild_only()
async def mysubmissions(interaction):
    user_id = str(interaction.user.id)
    guild_id = str(interaction.guild_id)
    counts = {}
    recent = []
    with database() as connection:
        for table, owner_column, label in (
            ("submissions", "user_id", "Media"),
            ("community_quotes", "submitter_user_id", "Quote"),
            ("community_posts", "submitter_user_id", "Community"),
        ):
            rows = connection.execute(
                f"SELECT status, COUNT(*) AS count FROM {table} WHERE guild_id = ? AND {owner_column} = ? GROUP BY status",
                (guild_id, user_id),
            ).fetchall()
            counts[label] = {str(row["status"] or "pending"): int(row["count"] or 0) for row in rows}
        recent_rows = connection.execute(
            """
            SELECT entity_type, id, status, created_at FROM (
                SELECT 'Media' AS entity_type, id, status, COALESCE(created_at, submitted_at, '') AS created_at FROM submissions WHERE guild_id = ? AND user_id = ?
                UNION ALL SELECT 'Quote', id, status, created_at FROM community_quotes WHERE guild_id = ? AND submitter_user_id = ?
                UNION ALL SELECT CASE WHEN post_type='event' THEN 'Event' ELSE 'Meetup' END, id, status, created_at FROM community_posts WHERE guild_id = ? AND submitter_user_id = ?
            ) recent_items ORDER BY created_at DESC LIMIT 5
            """,
            (guild_id, user_id, guild_id, user_id, guild_id, user_id),
        ).fetchall()
        recent = list(recent_rows)
    lines = ["**Your Sana-Chan Submissions**"]
    for label, values in counts.items():
        total = sum(values.values())
        breakdown = ", ".join(f"{status}: {count}" for status, count in sorted(values.items())) or "none"
        lines.append(f"**{label}** — {total} total ({breakdown})")
    if recent:
        lines.append("\n**Recent**")
        lines.extend(f"• {row['entity_type']} `#{row['id']}` — {str(row['status'] or 'pending').title()}" for row in recent)
    public_url = (os.getenv("SDAC_PUBLIC_URL") or os.getenv("SDAC_DOMAIN") or "").strip().rstrip("/")
    if public_url:
        lines.append(f"\nEdit pending items and see details: {public_url}/my-submissions")
    await interaction.response.send_message("\n".join(lines)[:1900], ephemeral=True)


@tree.command(name="submit", description="Start a guided Sana-Chan submission")
@app_commands.guild_only()
async def submit(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    paused = emergency_pause_message(guild_config)
    if paused:
        await interaction.response.send_message(paused, ephemeral=True)
        return
    if not feature_enabled(guild_config, "submissions"):
        await interaction.response.send_message(
            "Submissions are currently disabled for this server.",
            ephemeral=True,
        )
        return
    with database() as connection:
        restriction = active_user_restriction(
            connection,
            interaction.guild_id,
            interaction.user.id,
            "submissions",
        )
    if restriction:
        await interaction.response.send_message(
            user_lockout_message(restriction, "submissions"),
            ephemeral=True,
        )
        return
    submit_channel_id = guild_config.get("submit_channel")
    if not submit_channel_id:
        await interaction.response.send_message(
            "The submit channel is not configured.",
            ephemeral=True,
        )
        return
    if interaction.channel_id != submit_channel_id:
        channel = bot.get_channel(submit_channel_id)
        await interaction.response.send_message(
            f"Please submit in {channel.mention if channel else 'the configured channel'}.",
            ephemeral=True,
        )
        return

    categories = sorted(guild_config.get("categories", {}).keys())
    if not categories:
        await interaction.response.send_message(
            "No submission categories are configured yet.",
            ephemeral=True,
        )
        return

    session_key = f"{interaction.guild_id}:{interaction.user.id}"
    if session_key in active_submission_sessions:
        await interaction.response.send_message(
            "You already have an active submission. Finish or cancel it first.",
            ephemeral=True,
        )
        return

    view = SubmissionCategoryView(interaction.user.id, guild_config)
    extra = ""
    if len(categories) > 25:
        extra = "\n\nOnly the first 25 categories are shown because Discord limits select menus."
    await interaction.response.send_message(
        "**Step 1 of 3: Select a category**\n"
        "Choose where this submission should be posted. After that, I will "
        "ask you to send the media/text message in this channel."
        f"{extra}",
        view=view,
        ephemeral=True,
    )
    try:
        view.message = await interaction.original_response()
    except discord.HTTPException:
        view.message = None
