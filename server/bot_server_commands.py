# Part of bot.py: /eventlog, /modalerts, approval, limits, moderation, game settings, backups, digests
# and support bundles.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

@tree.command(name="eventlog", description="Post Sana's server event log to a channel, or turn it off")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(channel="Channel for event log posts. Leave empty to turn channel posting off.")
async def eventlog(interaction, channel: discord.TextChannel = None):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    if channel is None:
        guild_config[EVENT_LOG_CONFIG_KEY] = None
        save_config(config)
        audit_interaction(
            interaction,
            "clear_event_log_channel",
            "channel",
            "",
            "Event log channel turned off.",
        )
        await interaction.response.send_message(
            "Event log channel posting is off. Events are still saved for the dashboard's Event Log page.",
            ephemeral=True,
        )
        return
    bot_member = interaction.guild.me
    permissions = channel.permissions_for(bot_member) if bot_member else None
    missing = [
        label
        for flag, label in (
            ("view_channel", "View Channel"),
            ("send_messages", "Send Messages"),
            ("embed_links", "Embed Links"),
        )
        if permissions is None or not getattr(permissions, flag)
    ]
    if missing:
        await interaction.response.send_message(
            f"Sana needs {', '.join(missing)} in {channel.mention} to post the event log there.",
            ephemeral=True,
        )
        return
    guild_config[EVENT_LOG_CONFIG_KEY] = channel.id
    save_config(config)
    audit_interaction(
        interaction,
        "set_event_log_channel",
        "channel",
        channel.id,
        f"Event log channel set to {channel.id}.",
    )
    notes = []
    if not members_intent_status(bot):
        notes.append("Server Members intent is off, so joins, leaves, kicks, nickname, role and timeout changes are not recorded.")
    if not interaction.guild.me.guild_permissions.view_audit_log:
        notes.append("Give Sana View Audit Log so the log can show who made each change.")
    await interaction.response.send_message(
        "\n".join([f"Sana will post the server event log in {channel.mention}."] + notes),
        ephemeral=True,
    )


def mod_alert_summary(chosen):
    if not chosen:
        return "Alerts are **off**. Pick the events you want a DM for."
    names = ", ".join(event_label(event_type) for event_type in chosen)
    return f"Sana will DM you about: **{names}**."


class ModAlertsView(discord.ui.View):
    """Ephemeral picker for one moderator's alert choices in one server."""

    def __init__(self, guild_id, user_id, chosen):
        super().__init__(timeout=600)
        self.guild_id = str(guild_id)
        self.user_id = str(user_id)
        self.chosen = list(chosen)
        self.build()

    def build(self):
        self.clear_items()
        options = []
        for _group, title, events in alert_groups():
            for event_type, label, hint in events:
                options.append(discord.SelectOption(
                    label=label, value=event_type,
                    description=f"{title}: {hint}"[:100],
                    default=event_type in self.chosen,
                ))
        select = discord.ui.Select(
            placeholder="Choose the events you want a DM for",
            min_values=0, max_values=len(options), options=options,
        )
        select.callback = self.picked
        self.add_item(select)
        for label, style, handler in (
            ("Just moderation", discord.ButtonStyle.primary, self.just_moderation),
            ("Send me a test", discord.ButtonStyle.secondary, self.send_test),
            ("Turn all off", discord.ButtonStyle.danger, self.turn_off),
        ):
            button = discord.ui.Button(label=label, style=style)
            button.callback = handler
            self.add_item(button)

    async def interaction_check(self, interaction):
        return str(interaction.user.id) == self.user_id

    def save(self, event_types):
        with database() as connection:
            self.chosen = set_alert_choices(connection, self.guild_id, self.user_id, event_types)
        self.build()

    async def picked(self, interaction):
        self.save((interaction.data or {}).get("values", []))
        await interaction.response.edit_message(content=mod_alert_summary(self.chosen), view=self)

    async def just_moderation(self, interaction):
        self.save(SUGGESTED_ALERTS)
        await interaction.response.edit_message(content=mod_alert_summary(self.chosen), view=self)

    async def turn_off(self, interaction):
        self.save([])
        await interaction.response.edit_message(content=mod_alert_summary(self.chosen), view=self)

    async def send_test(self, interaction):
        sample = {
            "event_type": "member_timeout",
            "target_name": "Example member",
            "actor_name": "A moderator",
            "reason": "This is a test alert. Real ones look just like this.",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            await interaction.user.send(embed=alert_embed(discord, interaction.guild, sample))
        except discord.HTTPException:
            await interaction.response.send_message(
                "Sana couldn't DM you. In Discord, open this server's Privacy Settings and turn on Direct Messages, then try again.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message("Test alert sent. Check your DMs.", ephemeral=True)


@tree.command(name="modalerts", description="Choose which moderation events Sana DMs you about")
@app_commands.guild_only()
@app_commands.default_permissions(moderate_members=True)
async def modalerts(interaction):
    if not feature_enabled(get_guild_config(interaction.guild_id), "event_log"):
        await interaction.response.send_message(service_off_message("event_log"), ephemeral=True)
        return
    with database() as connection:
        site_moderators = site_moderator_ids(connection, interaction.guild_id)
        chosen = get_alert_choices(connection, interaction.guild_id, interaction.user.id)
    if not can_get_alerts(interaction.user, site_moderators):
        await interaction.response.send_message(
            "Moderator alerts are for this server's moderators.", ephemeral=True,
        )
        return
    await interaction.response.send_message(
        mod_alert_summary(chosen) + "\nYou can also change these on the website's Event Log page.",
        view=ModAlertsView(interaction.guild_id, interaction.user.id, chosen),
        ephemeral=True,
    )


def save_mod_action(guild_id, target, action_type, reason, length_text, moderator, confirmed_repeat=False):
    with database() as connection:
        return record_mod_action(
            connection, guild_id, target.id, action_type,
            target_name=str(getattr(target, "display_name", "") or target),
            reason=reason, length_text=length_text,
            moderator_id=moderator.id,
            moderator_name=str(getattr(moderator, "display_name", "") or moderator),
            source="discord", confirmed_repeat=confirmed_repeat,
        )


def mod_action_saved_embed(row, target):
    embed = discord.Embed(
        title=f"{mod_action_label(row['action_type'])} logged",
        description=f"For {target.mention}" + (f" · {row['length_text']}" if row["length_text"] else ""),
        color=discord.Color.green(),
    )
    if row["reason"]:
        embed.add_field(name="Reason", value=row["reason"][:1024], inline=False)
    embed.set_footer(text="See every logged action on the website's Mod Actions page")
    return embed


class ConfirmRepeatActionView(discord.ui.View):
    """Shown when the member already has this kind of action logged: the
    moderator saves it anyway or cancels."""

    def __init__(self, moderator_id, target, action_type, reason, length_text):
        super().__init__(timeout=300)
        self.moderator_id = moderator_id
        self.target = target
        self.action_type = action_type
        self.reason = reason
        self.length_text = length_text

    async def interaction_check(self, interaction):
        return interaction.user.id == self.moderator_id

    @discord.ui.button(label="Yes, log it anyway", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        row = save_mod_action(
            interaction.guild_id, self.target, self.action_type, self.reason,
            self.length_text, interaction.user, confirmed_repeat=True,
        )
        audit_interaction(
            interaction, "log_mod_action", "member", self.target.id,
            f"Logged a repeat {self.action_type} after the warning.",
        )
        self.stop()
        await interaction.response.edit_message(embed=mod_action_saved_embed(row, self.target), view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        self.stop()
        await interaction.response.edit_message(
            embed=discord.Embed(description="Cancelled. Nothing was logged.", color=discord.Color.light_grey()),
            view=None,
        )


class ModActionModal(discord.ui.Modal):
    """The /modlog form: reason, and a length for timeouts and bans."""

    def __init__(self, target, action_type):
        super().__init__(title=f"Log a {mod_action_label(action_type).lower()}"[:45])
        self.target = target
        self.action_type = action_type
        self.reason = discord.ui.TextInput(
            label="Reason",
            style=discord.TextStyle.paragraph,
            placeholder="What happened, and why you took this action",
            max_length=MOD_ACTION_MAX_REASON,
        )
        self.add_item(self.reason)
        self.length = None
        if action_type in MOD_ACTIONS_WITH_LENGTH:
            self.length = discord.ui.TextInput(
                label="Length",
                placeholder="For example: 1 hour, 7 days, permanent",
                required=False,
                max_length=MOD_ACTION_MAX_LENGTH_TEXT,
            )
            self.add_item(self.length)

    async def on_submit(self, interaction):
        reason = str(self.reason.value or "")
        length_text = str(self.length.value or "") if self.length else ""
        with database() as connection:
            earlier = earlier_mod_actions(connection, interaction.guild_id, self.target.id, self.action_type)
        if earlier:
            heading, lines = mod_action_repeat_warning(
                self.action_type, getattr(self.target, "display_name", "") or str(self.target), earlier,
            )
            embed = discord.Embed(
                title="Already done before",
                description=f"**{heading}**\n" + "\n".join(f"• {line}" for line in lines)
                + "\n\nAre you sure you want to log another one?",
                color=discord.Color.orange(),
            )
            await interaction.response.send_message(
                embed=embed,
                view=ConfirmRepeatActionView(interaction.user.id, self.target, self.action_type, reason, length_text),
                ephemeral=True,
            )
            return
        row = save_mod_action(interaction.guild_id, self.target, self.action_type, reason, length_text, interaction.user)
        audit_interaction(interaction, "log_mod_action", "member", self.target.id, f"Logged a {self.action_type}.")
        await interaction.response.send_message(embed=mod_action_saved_embed(row, self.target), ephemeral=True)


@tree.command(name="modlog", description="Log a moderation action you took (warns you if it was already done)")
@app_commands.guild_only()
@app_commands.default_permissions(moderate_members=True)
@app_commands.describe(member="Who the action was taken on", action="What you did")
@app_commands.choices(action=[
    app_commands.Choice(name=label, value=key) for key, label, _verb in MOD_ACTION_TYPES
])
async def modlog(interaction, member: discord.User, action: app_commands.Choice[str]):
    if not feature_enabled(get_guild_config(interaction.guild_id), "mod_actions"):
        await interaction.response.send_message(service_off_message("mod_actions"), ephemeral=True)
        return
    with database() as connection:
        site_moderators = site_moderator_ids(connection, interaction.guild_id)
    if not can_get_alerts(interaction.user, site_moderators):
        await interaction.response.send_message("The mod action log is for this server's moderators.", ephemeral=True)
        return
    if member.bot:
        await interaction.response.send_message("Pick a person, not a bot.", ephemeral=True)
        return
    await interaction.response.send_modal(ModActionModal(member, action.value))


@tree.command(name="setapproval", description="Configure approval-before-repost")
@app_commands.guild_only()
@app_commands.describe(
    enabled="Whether submissions require admin approval",
    channel="Channel where pending submissions are reviewed",
)
async def setapproval(
    interaction,
    enabled: bool,
    channel: Optional[discord.TextChannel] = None,
):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    if enabled and channel is None and not guild_config["approval_channel"]:
        await interaction.response.send_message(
            "Choose an approval channel when enabling approval.",
            ephemeral=True,
        )
        return
    guild_config["approval_enabled"] = enabled
    if channel is not None:
        guild_config["approval_channel"] = channel.id
    save_config(config)
    audit_interaction(
        interaction,
        "set_approval",
        "approval",
        "enabled" if enabled else "disabled",
        (
            f"Approval channel {channel.id}."
            if channel is not None
            else "Approval channel unchanged."
        ),
    )
    await interaction.response.send_message(
        f"Approval is now {'enabled' if enabled else 'disabled'}.",
        ephemeral=True,
    )


@tree.command(name="setlimit", description="Set a per-server SDAC safety limit")
@app_commands.guild_only()
@app_commands.choices(limit=LIMIT_CHOICES)
@app_commands.describe(
    limit="Limit to update",
    value="Use 0 to inherit the global/default limit",
)
async def setlimit(interaction, limit: app_commands.Choice[str], value: int):
    if not await require_admin(interaction):
        return
    if value < 0:
        await interaction.response.send_message(
            "Limits cannot be negative.",
            ephemeral=True,
        )
        return
    guild_config = get_guild_config(interaction.guild_id)
    limits = guild_config.setdefault("limits", {})
    if limit.value == "max_file_mb":
        limits["max_file_bytes"] = value * 1024 * 1024
    elif limit.value == "max_total_mb":
        limits["max_total_bytes"] = value * 1024 * 1024
    elif limit.value == "monthly_submissions":
        limits["monthly_submission_limit"] = value
    elif limit.value == "active_games":
        limits["active_game_limit"] = value
    elif limit.value == "storage_mb":
        limits["storage_limit_bytes"] = value * 1024 * 1024
    save_config(config)
    audit_interaction(
        interaction,
        "set_guild_limit",
        "limit",
        limit.value,
        f"Set {limit.value} to {value}.",
    )
    await interaction.response.send_message(
        f"{limit.name} set to `{value}` for this server.",
        ephemeral=True,
    )


@tree.command(name="setmoderation", description="Set content moderation controls")
@app_commands.guild_only()
@app_commands.describe(
    blocked_words="Comma-separated blocked words. Use blank to clear.",
    allowed_media_types="Comma-separated: image, video, audio. Use blank for all.",
    require_approval_for_new_users="Require approval for new Discord accounts",
    new_user_days="Account age threshold for new-user approval",
    spoiler_requires_approval="Require approval for SPOILER_ files",
)
async def setmoderation(
    interaction,
    blocked_words: str = "",
    allowed_media_types: str = "image,video,audio",
    require_approval_for_new_users: bool = False,
    new_user_days: int = 7,
    spoiler_requires_approval: bool = False,
):
    if not await require_admin(interaction):
        return
    media_types = [
        item.strip().casefold()
        for item in allowed_media_types.split(",")
        if item.strip()
    ]
    invalid_types = sorted(set(media_types) - {"image", "video", "audio"})
    if invalid_types:
        await interaction.response.send_message(
            "Allowed media types can only include image, video, and audio.",
            ephemeral=True,
        )
        return
    if new_user_days < 0 or new_user_days > 365:
        await interaction.response.send_message(
            "New-user days must be between 0 and 365.",
            ephemeral=True,
        )
        return
    words = [
        item.strip()
        for item in blocked_words.split(",")
        if item.strip()
    ][:100]
    guild_config = get_guild_config(interaction.guild_id)
    moderation = guild_config.setdefault("moderation", {})
    moderation.update({
        "blocked_words": words,
        "allowed_media_types": media_types or ["image", "video", "audio"],
        "require_approval_for_new_users": bool(require_approval_for_new_users),
        "new_user_days": int(new_user_days),
        "spoiler_requires_approval": bool(spoiler_requires_approval),
    })
    save_config(config)
    audit_interaction(
        interaction,
        "set_moderation",
        "guild",
        interaction.guild_id,
        f"{len(words)} blocked words; media={','.join(media_types) or 'all'}.",
    )
    await interaction.response.send_message(
        "Moderation settings saved for this server.",
        ephemeral=True,
    )


@tree.command(name="setgamesettings", description="Set default guessing-game controls")
@app_commands.guild_only()
@app_commands.describe(
    reuse_cooldown_days="Do not reuse the same answer this many days",
    default_auto_hint_minutes="Default auto-hint minutes when a game uses 0",
    default_difficulty="Difficulty label stored with future library items",
)
async def setgamesettings(
    interaction,
    reuse_cooldown_days: int = 30,
    default_auto_hint_minutes: int = 0,
    default_difficulty: str = "normal",
):
    if not await require_admin(interaction):
        return
    if reuse_cooldown_days < 0 or reuse_cooldown_days > 3650:
        await interaction.response.send_message(
            "Reuse cooldown must be between 0 and 3650 days.",
            ephemeral=True,
        )
        return
    if default_auto_hint_minutes < 0 or default_auto_hint_minutes > 1440:
        await interaction.response.send_message(
            "Default auto-hint minutes must be between 0 and 1440.",
            ephemeral=True,
        )
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["game_settings"] = {
        "reuse_cooldown_days": int(reuse_cooldown_days),
        "default_auto_hint_minutes": int(default_auto_hint_minutes),
        "default_difficulty": (default_difficulty or "normal").strip()[:40],
    }
    save_config(config)
    audit_interaction(
        interaction,
        "set_game_settings",
        "guild",
        interaction.guild_id,
        (
            f"reuse={reuse_cooldown_days}; "
            f"auto_hint={default_auto_hint_minutes}; "
            f"difficulty={default_difficulty}"
        ),
    )
    await interaction.response.send_message(
        "Guessing-game defaults saved.",
        ephemeral=True,
    )


@tree.command(name="setserverbackup", description="Set this server's external backup target")
@app_commands.guild_only()
@app_commands.describe(
    enabled="Whether per-server offsite backups are enabled",
    remote="rclone destination, like drive:sdac/server-name. Blank keeps current.",
    public_base_url="Optional public media URL prefix. Use clear to remove.",
    include_media="Include this server's media folder in the backup job",
    include_database_export="Include this server's database rows as JSON",
    zip_backups="Create a local zip archive when backups run",
    delete_local_media_after_success="Advanced: delete local guild media after a successful copy",
)
async def setserverbackup(
    interaction,
    enabled: bool,
    remote: str = "",
    public_base_url: str = "",
    include_media: bool = True,
    include_database_export: bool = True,
    zip_backups: bool = True,
    delete_local_media_after_success: bool = False,
):
    if not await require_admin(interaction):
        return

    guild_config = get_guild_config(interaction.guild_id)
    backup = guild_config.setdefault(
        "external_backup",
        json.loads(json.dumps(DEFAULT_GUILD_EXTERNAL_BACKUP)),
    )

    remote_value = (remote or "").strip()
    public_base_value = (public_base_url or "").strip()
    if remote_value.casefold() in {"clear", "none", "-"}:
        backup["remote"] = ""
    elif remote_value:
        if any(character in remote_value for character in "\r\n"):
            await interaction.response.send_message(
                "The backup remote cannot contain line breaks.",
                ephemeral=True,
            )
            return
        backup["remote"] = remote_value[:300]

    if public_base_value.casefold() in {"clear", "none", "-"}:
        backup["public_base_url"] = ""
    elif public_base_value:
        if not public_base_value.startswith(("https://", "http://")):
            await interaction.response.send_message(
                "Public media base URL must start with http:// or https://.",
                ephemeral=True,
            )
            return
        backup["public_base_url"] = public_base_value.rstrip("/")[:300]

    if enabled and not backup.get("remote"):
        await interaction.response.send_message(
            "Set a backup remote before enabling per-server backups.",
            ephemeral=True,
        )
        return
    if delete_local_media_after_success and not include_media:
        await interaction.response.send_message(
            "Local media can only be deleted after a media backup is included.",
            ephemeral=True,
        )
        return

    backup["enabled"] = bool(enabled)
    backup["provider"] = "rclone"
    backup["include_media"] = bool(include_media)
    backup["include_database_export"] = bool(include_database_export)
    backup["zip_backups"] = bool(zip_backups)
    backup["delete_local_media_after_success"] = bool(
        delete_local_media_after_success
    )
    save_config(config)

    audit_interaction(
        interaction,
        "set_server_backup",
        "guild",
        interaction.guild_id,
        (
            f"enabled={enabled}; remote={backup.get('remote') or 'unset'}; "
            f"include_media={include_media}; "
            f"zip_backups={zip_backups}; "
            f"delete_local={delete_local_media_after_success}"
        ),
    )

    command = (
        "SDAC_GUILD_ID="
        f"{interaction.guild_id} bash scripts/backup_guild_offsite.sh"
    )
    warnings = []
    if backup.get("delete_local_media_after_success"):
        warnings.append(
            "Advanced cleanup is enabled: local media for this guild is removed "
            "only after rclone reports a successful copy."
        )
    if backup.get("public_base_url"):
        warnings.append(
            "Dashboard media links can use this guild's public media URL."
        )
    await interaction.response.send_message(
        "\n".join([
            f"Per-server backup is now {'enabled' if enabled else 'disabled'}.",
            f"Remote: `{backup.get('remote') or 'Not set'}`",
            f"Zip archives: `{backup.get('zip_backups')}`",
            f"Run on the host with: `{command}`",
            *warnings,
        ]),
        ephemeral=True,
    )


@tree.command(name="serverbackupstatus", description="Show this server's backup settings")
@app_commands.guild_only()
async def serverbackupstatus(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    backup = {
        **DEFAULT_GUILD_EXTERNAL_BACKUP,
        **(guild_config.get("external_backup") or {}),
    }
    command = (
        "SDAC_GUILD_ID="
        f"{interaction.guild_id} bash scripts/backup_guild_offsite.sh"
    )
    await interaction.response.send_message(
        "\n".join([
            f"Enabled: `{backup.get('enabled')}`",
            f"Provider: `{backup.get('provider') or 'rclone'}`",
            f"Remote: `{backup.get('remote') or 'Not set'}`",
            f"Public media URL: `{backup.get('public_base_url') or 'Not set'}`",
            f"Include media: `{backup.get('include_media')}`",
            f"Include DB export: `{backup.get('include_database_export')}`",
            f"Zip archives: `{backup.get('zip_backups', True)}`",
            (
                "Delete local media after success: "
                f"`{backup.get('delete_local_media_after_success')}`"
            ),
            f"Last archive: `{backup.get('last_archive_path') or 'Never'}`",
            f"Last success: `{backup.get('last_success_at') or 'Never'}`",
            f"Last status: `{backup.get('last_status') or 'Unknown'}`",
            f"Details: `{backup.get('last_details') or ''}`",
            f"Host command: `{command}`",
        ]),
        ephemeral=True,
    )


@tree.command(name="backupguide", description="Show backup provider setup steps")
@app_commands.guild_only()
@app_commands.choices(provider=BACKUP_PROVIDER_CHOICES)
async def backupguide(interaction, provider: app_commands.Choice[str]):
    if not await require_admin(interaction):
        return
    guide = BACKUP_PROVIDER_GUIDES[provider.value]
    await interaction.response.send_message(
        "\n".join([
            f"**Backup Setup: {guide['label']}**",
            "Prerequisites on Ubuntu:",
            "`sudo bash scripts/install_backup_prereqs.sh`",
            "",
            "Configure rclone on the server:",
            "`rclone config`",
            "",
            guide["steps"],
            f"Example remote: `{guide['remote_hint']}`",
            "",
            "Then save it in Discord:",
            f"`/backupsetup provider:{guide['label']} remote:{guide['remote_hint']}`",
            "",
            "Create and upload a zip backup any time with `/backupnow upload:true`.",
        ]),
        ephemeral=True,
    )


@tree.command(name="backupsetup", description="Configure this server's backups from Discord")
@app_commands.guild_only()
@app_commands.choices(provider=BACKUP_PROVIDER_CHOICES)
@app_commands.describe(
    remote="rclone destination, for example drive:sdac/server-name",
    public_base_url="Optional public media URL prefix. Use clear to remove.",
    include_media="Include this server's media folder in backups",
    include_database_export="Include this server's database rows as JSON",
    zip_backups="Create local zip archives for backups",
    delete_local_media_after_success="Advanced: delete local guild media after a successful copy",
)
async def backupsetup(
    interaction,
    provider: app_commands.Choice[str],
    remote: str,
    public_base_url: str = "",
    include_media: bool = True,
    include_database_export: bool = True,
    zip_backups: bool = True,
    delete_local_media_after_success: bool = False,
):
    if not await require_admin(interaction):
        return
    remote_value = (remote or "").strip()
    if not remote_value or any(character in remote_value for character in "\r\n"):
        await interaction.response.send_message(
            "Remote is required and cannot contain line breaks.",
            ephemeral=True,
        )
        return
    public_base_value = (public_base_url or "").strip()
    if public_base_value.casefold() in {"clear", "none", "-"}:
        public_base_value = ""
    if public_base_value and not public_base_value.startswith(("https://", "http://")):
        await interaction.response.send_message(
            "Public media base URL must start with http:// or https://.",
            ephemeral=True,
        )
        return
    if delete_local_media_after_success and not include_media:
        await interaction.response.send_message(
            "Local media can only be deleted after media is included in backups.",
            ephemeral=True,
        )
        return

    guild_config = get_guild_config(interaction.guild_id)
    backup = guild_config.setdefault(
        "external_backup",
        json.loads(json.dumps(DEFAULT_GUILD_EXTERNAL_BACKUP)),
    )
    backup.update({
        "enabled": True,
        "provider": provider.value,
        "remote": remote_value[:300],
        "public_base_url": public_base_value.rstrip("/")[:300],
        "include_media": bool(include_media),
        "include_database_export": bool(include_database_export),
        "zip_backups": bool(zip_backups),
        "delete_local_media_after_success": bool(
            delete_local_media_after_success
        ),
    })
    save_config(config)
    audit_interaction(
        interaction,
        "backup_setup",
        "guild",
        interaction.guild_id,
        f"provider={provider.value}; remote={remote_value}; zip={zip_backups}.",
    )
    await interaction.response.send_message(
        "\n".join([
            "Backup settings saved.",
            f"Provider: `{BACKUP_PROVIDER_GUIDES[provider.value]['label']}`",
            f"Remote: `{remote_value}`",
            f"Zip archives: `{zip_backups}`",
            "Use `/backupnow upload:true` to create and upload a zip backup.",
        ]),
        ephemeral=True,
    )


@tree.command(name="backupnow", description="Create a zip backup and optionally upload it")
@app_commands.guild_only()
@app_commands.describe(upload="Upload the zip to the configured rclone remote")
async def backupnow(interaction, upload: bool = True):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    backup = {
        **DEFAULT_GUILD_EXTERNAL_BACKUP,
        **(guild_config.get("external_backup") or {}),
    }
    if not backup.get("zip_backups", True):
        await interaction.response.send_message(
            "Zip backups are disabled. Enable them with `/backupsetup`.",
            ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        archive_info = await asyncio.to_thread(
            create_guild_backup_archive,
            interaction.guild_id,
            interaction.user.id,
            interaction.user,
        )
        guild_config = get_guild_config(interaction.guild_id)
        guild_config.setdefault("external_backup", {})["last_archive_path"] = str(
            archive_info["path"]
        )
        save_config(config)
    except Exception as error:
        capture_exception(error)
        await interaction.followup.send(
            f"Backup zip creation failed: `{error}`",
            ephemeral=True,
        )
        return

    upload_message = "Upload skipped."
    if upload:
        ok, upload_message = await upload_archive_with_rclone(
            archive_info,
            backup.get("remote") or "",
        )
        if ok:
            guild_config = get_guild_config(interaction.guild_id)
            backup_config = guild_config.setdefault("external_backup", {})
            backup_config["last_status"] = "success"
            backup_config["last_success_at"] = utc_now_iso()
            backup_config["last_details"] = upload_message
            save_config(config)

    await interaction.followup.send(
        "\n".join([
            "Backup zip created.",
            f"Archive: `{archive_info['path'].name}`",
            f"Size: `{format_bytes(archive_info['size'])}`",
            f"SHA-256: `{archive_info['sha256']}`",
            f"Media files: `{archive_info['manifest']['media_files']}`",
            upload_message,
        ])[:1900],
        ephemeral=True,
    )


@tree.command(name="backupstatus", description="Show this server's backup status")
@app_commands.guild_only()
async def backupstatus(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    backup = {
        **DEFAULT_GUILD_EXTERNAL_BACKUP,
        **(guild_config.get("external_backup") or {}),
    }
    prereqs = [
        "OK: Python zipfile is built in.",
        (
            "OK: rclone found."
            if shutil.which("rclone")
            else "WARN: rclone not found. Run `sudo bash scripts/install_backup_prereqs.sh`."
        ),
    ]
    await interaction.response.send_message(
        "\n".join([
            "**Sana-Chan Backup Status**",
            f"Enabled: `{backup.get('enabled')}`",
            f"Provider: `{backup.get('provider') or 'rclone'}`",
            f"Remote: `{backup.get('remote') or 'Not set'}`",
            f"Zip archives: `{backup.get('zip_backups', True)}`",
            f"Include media: `{backup.get('include_media')}`",
            f"Include DB export: `{backup.get('include_database_export')}`",
            f"Last archive: `{backup.get('last_archive_path') or 'Never'}`",
            f"Last success: `{backup.get('last_success_at') or 'Never'}`",
            f"Last status: `{backup.get('last_status') or 'Unknown'}`",
            *prereqs,
        ]),
        ephemeral=True,
    )


@tree.command(name="setdigest", description="Configure the admin notification digest")
@app_commands.guild_only()
@app_commands.describe(
    enabled="Whether digest posts are enabled",
    frequency="daily or weekly",
    channel="Channel where the digest should post",
)
async def setdigest(
    interaction,
    enabled: bool,
    frequency: str = "weekly",
    channel: Optional[discord.TextChannel] = None,
):
    if not await require_admin(interaction):
        return
    frequency = (frequency or "weekly").strip().casefold()
    if frequency not in {"daily", "weekly"}:
        await interaction.response.send_message(
            "Digest frequency must be `daily` or `weekly`.",
            ephemeral=True,
        )
        return
    guild_config = get_guild_config(interaction.guild_id)
    digest = guild_config.setdefault("notification_digest", {})
    if enabled and channel is None and not digest.get("channel_id"):
        await interaction.response.send_message(
            "Choose a digest channel the first time you enable admin digests.",
            ephemeral=True,
        )
        return
    digest["enabled"] = bool(enabled)
    digest["frequency"] = frequency
    if channel is not None:
        digest["channel_id"] = channel.id
    save_config(config)
    audit_interaction(
        interaction,
        "set_notification_digest",
        "guild",
        interaction.guild_id,
        f"enabled={enabled}; frequency={frequency}; channel={digest.get('channel_id')}",
    )
    await interaction.response.send_message(
        "\n".join([
            f"Notification digest is now {'enabled' if enabled else 'disabled'}.",
            f"Frequency: `{frequency}`",
            f"Channel: {channel.mention if channel else channel_display(digest.get('channel_id'))}",
        ]),
        ephemeral=True,
    )


@tree.command(name="reasonpresets", description="Show standard SDAC admin action reasons")
@app_commands.guild_only()
async def reasonpresets(interaction):
    if not await require_admin(interaction):
        return
    await interaction.response.send_message(
        "\n".join(
            ["**Sana-Chan Reason Presets**"]
            + [
                f"- `{key}` - {label}"
                for key, label in MODERATION_REASON_PRESETS.items()
            ]
        ),
        ephemeral=True,
    )


@tree.command(name="supportbundle", description="Create a small SDAC diagnostic bundle")
@app_commands.guild_only()
async def supportbundle(interaction):
    if not await require_admin(interaction):
        return
    payload = support_bundle_payload(interaction.guild_id)
    summary = (
        f"backend={payload['database_backend']}; "
        f"schema={payload['schema_version']}; "
        f"submissions={payload['submissions']}; "
        f"active_games={payload['active_games']}"
    )
    with database() as connection:
        cursor = connection.execute("""
            INSERT INTO support_bundles (
                guild_id, actor_user_id, actor_username, summary,
                details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            str(interaction.guild_id),
            str(interaction.user.id),
            str(interaction.user),
            summary,
            json.dumps(payload, indent=2),
            utc_now_iso(),
        ))
        bundle_id = cursor.lastrowid
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "create_support_bundle",
            interaction.user.id,
            interaction.user,
            "support_bundle",
            bundle_id,
            summary,
        )
    await interaction.response.send_message(
        f"Support bundle `{bundle_id}` created.\n`{summary}`",
        ephemeral=True,
    )
