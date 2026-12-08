# Part of bot.py: /rank, /rankcolor, /xp, /leaderboard and the level timers.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

def levels_page_url(guild_id):
    return f"{DASHBOARD_BASE_URL}/levels/{guild_id}"


def load_rank_card(guild_id, user_id, today):
    with database() as connection:
        ensure_levels_schema(connection)
        row = member_row(connection, guild_id, user_id)
        if not row:
            return None
        row["rank"] = member_rank(connection, guild_id, row["xp"]) if int(row["xp"]) > 0 else 0
        row["streak"] = shown_streak(row, today)
        return row


def load_card_background(guild_id):
    with database() as connection:
        ensure_levels_schema(connection)
        return card_background(connection, guild_id)


@tree.command(name="rank", description="Show your level, XP and activity streak (or another member's)")
@app_commands.guild_only()
@app_commands.describe(member="Whose rank to show. Leave empty for your own.")
async def rank(interaction, member: discord.Member = None):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    member = member or interaction.user
    if getattr(member, "bot", False):
        await interaction.response.send_message("Bots don't earn XP.", ephemeral=True)
        return
    today = guild_now(guild_config).date().isoformat()
    row = await asyncio.to_thread(load_rank_card, interaction.guild_id, member.id, today)
    if not row or int(row["xp"]) <= 0:
        who = "You haven't" if member.id == interaction.user.id else f"{member.display_name} hasn't"
        await interaction.response.send_message(f"{who} earned any XP here yet. Chat in the server to start levelling up!", ephemeral=True)
        return
    level, into, needed = level_progress(row["xp"])
    show_streak = feature_enabled(guild_config, "activity_streaks")
    settings = level_settings(guild_config)
    color = card_color_for(settings, row)
    if settings["rank_card"] == "image":
        await interaction.response.defer()
        picture = await rank_card_picture(member, row, level, into, needed, show_streak, settings)
        if picture is not None:
            await interaction.followup.send(file=discord.File(io.BytesIO(picture), filename="rank.png"))
            return
        await interaction.followup.send(embed=rank_embed(member, row, level, into, needed, show_streak, color, settings))
        return
    await interaction.response.send_message(embed=rank_embed(member, row, level, into, needed, show_streak, color, settings))


async def rank_card_picture(member, row, level, into, needed, show_streak, settings=None):
    """The /rank picture, or None if it could not be drawn (the text card is used then)."""
    settings = settings or level_settings({})
    avatar_bytes = None
    try:
        avatar = getattr(member, "display_avatar", None)
        if avatar is not None:
            avatar_bytes = await avatar.replace(size=256, format="png").read()
    except Exception:
        avatar_bytes = None
    try:
        background = await asyncio.to_thread(load_card_background, member.guild.id)
    except Exception as error:
        print(f"Levels: could not load the rank card background: {error}", flush=True)
        background = None
    try:
        return await asyncio.to_thread(
            render_rank_card, member.display_name, level, into, needed, int(row["rank"]), int(row["xp"]),
            row["streak"] if show_streak else None, avatar_bytes, card_color_for(settings, row), background,
            int(row.get("voice_minutes") or 0) if settings["voice_xp"] else None,
        )
    except Exception as error:
        print(f"Levels: could not draw a rank card: {error}", flush=True)
        return None


def rank_embed(member, row, level, into, needed, show_streak, color=None, settings=None):
    settings = settings or level_settings({})
    embed = discord.Embed(title=f"{member.display_name}'s rank", color=int((clean_color(color) or "#7c9cff")[1:], 16))
    embed.add_field(name="Rank", value=f"#{row['rank']:,}")
    embed.add_field(name="Level", value=str(level))
    embed.add_field(name="Total XP", value=f"{int(row['xp']):,}")
    embed.add_field(name=f"Progress to level {level + 1}", value=f"{progress_bar(into, needed)} {into:,} / {needed:,} XP", inline=False)
    embed.add_field(name="Messages", value=f"{int(row['message_count']):,}")
    if settings["voice_xp"]:
        embed.add_field(name="Time in voice chat", value=format_minutes(row.get("voice_minutes")))
    if show_streak:
        embed.add_field(name="Activity streak", value=f"{row['streak']} day{'s' if row['streak'] != 1 else ''} (best {row['best_streak']})")
    if getattr(member, "display_avatar", None):
        embed.set_thumbnail(url=member.display_avatar.url)
    return embed


def save_card_color(guild_id, user_id, username, color):
    with database() as connection:
        ensure_levels_schema(connection)
        set_card_color(connection, guild_id, user_id, username, color, utc_now_iso())


@tree.command(name="rankcolor", description="Choose the colour of your /rank card")
@app_commands.guild_only()
@app_commands.describe(color="A colour like #ff66aa or a name like pink, or reset for the server's colour")
async def rankcolor(interaction, color: app_commands.Range[str, 1, 20]):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    settings = level_settings(guild_config)
    if not settings["member_card_colors"]:
        await interaction.response.send_message("This server's admins chose one colour for everyone's rank card.", ephemeral=True)
        return
    text = color.strip().casefold()
    if text in {"reset", "default", "none", "off"}:
        chosen = ""
    else:
        chosen = clean_color(text)
        if not chosen:
            await interaction.response.send_message(
                "That isn't a colour Sana knows. Use a code like `#ff66aa`, or one of: " + ", ".join(NAMED_CARD_COLORS) + ".",
                ephemeral=True,
            )
            return
    await asyncio.to_thread(save_card_color, interaction.guild_id, interaction.user.id,
                            interaction.user.display_name[:100], chosen)
    if not chosen:
        await interaction.response.send_message("Your rank card uses the server's colour again.", ephemeral=True)
        return
    embed = discord.Embed(description=f"Your rank card colour is now **{chosen}**. Try `/rank` to see it.", color=int(chosen[1:], 16))
    await interaction.response.send_message(embed=embed, ephemeral=True)


XP_CHANGE_CHOICES = [
    app_commands.Choice(name="Add XP", value="add"),
    app_commands.Choice(name="Remove XP", value="remove"),
    app_commands.Choice(name="Set XP to", value="set_xp"),
    app_commands.Choice(name="Set level to", value="set_level"),
]


def save_xp_change(guild_id, user_id, username, mode, amount, actor_id="", actor_name=""):
    with database() as connection:
        ensure_levels_schema(connection)
        return change_member_xp(connection, guild_id, user_id, username, mode, amount, utc_now_iso(),
                                actor_id=actor_id, actor_name=actor_name, source="discord")


@tree.command(name="xp", description="Add or remove a member's XP, or set their XP or level (admins)")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.choices(change=XP_CHANGE_CHOICES)
@app_commands.describe(member="Whose XP to change", change="What to do", amount="How much XP, or the level for 'Set level to'")
async def xp_command(interaction, member: discord.Member, change: app_commands.Choice[str], amount: app_commands.Range[int, 0, 100_000_000]):
    if not interaction.user.guild_permissions.manage_guild:
        await interaction.response.send_message("You need the Manage Server permission to change XP.", ephemeral=True)
        return
    if getattr(member, "bot", False):
        await interaction.response.send_message("Bots don't earn XP.", ephemeral=True)
        return
    if change.value == "set_level" and amount > MAX_LEVEL:
        await interaction.response.send_message(f"The level must be between 0 and {MAX_LEVEL}.", ephemeral=True)
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    await interaction.response.defer(ephemeral=True)
    try:
        result = await asyncio.to_thread(
            save_xp_change, interaction.guild_id, member.id, member.display_name[:100], change.value, amount,
            str(interaction.user.id), str(interaction.user)[:100],
        )
    except ValueError as error:
        await interaction.followup.send(str(error), ephemeral=True)
        return
    settings = level_settings(guild_config)
    roles_changed = 0
    if result["level"] != result["old_level"]:
        roles_changed = await bot.level_tracker.apply_role_rewards(
            member, result["level"], settings, take_higher=result["level"] < result["old_level"],
        )
    summary = (
        f"{describe_xp_change(change.value, amount).capitalize()} for {member.mention}: "
        f"now level **{result['level']}** with **{result['xp']:,}** XP (was level {result['old_level']}, {result['old_xp']:,} XP)."
    )
    if roles_changed:
        summary += f" {roles_changed} level role{'s' if roles_changed != 1 else ''} updated."
    reply = summary + "\nMade a mistake? Undo it on the website's Levels & Activity page."
    await interaction.followup.send(reply, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
    await asyncio.to_thread(
        record_xp_change_audit, interaction.guild_id, interaction.user, member, summary,
    )


def record_xp_change_audit(guild_id, actor, member, summary):
    try:
        with database() as connection:
            add_admin_audit_log(
                connection, str(guild_id), "discord_change_xp", str(actor.id), str(actor), "member", str(member.id),
                re.sub(r"<@!?\d+>", member.display_name, summary).replace("**", ""),
            )
    except Exception as error:
        print(f"Levels: could not record an XP change in the audit log: {error}", flush=True)


LEADERBOARD_BOARDS = [
    app_commands.Choice(name="XP and levels", value="xp"),
    app_commands.Choice(name="Current activity streaks", value="streaks"),
    app_commands.Choice(name="Best activity streaks", value="best_streaks"),
]


def load_leaderboard(guild_id, board, today):
    with database() as connection:
        ensure_levels_schema(connection)
        if board == "xp":
            return xp_leaderboard(connection, guild_id, LEADERBOARD_SIZE), xp_member_count(connection, guild_id)
        current, best = streak_leaderboards(connection, guild_id, today, LEADERBOARD_SIZE)
        return (current if board == "streaks" else best), 0


@tree.command(name="leaderboard", description="Show the server's top 10 by XP or activity streak")
@app_commands.guild_only()
@app_commands.choices(board=LEADERBOARD_BOARDS)
@app_commands.describe(board="Which top 10 to show (XP if left empty)")
async def leaderboard(interaction, board: app_commands.Choice[str] = None):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    board_key = board.value if board else "xp"
    if board_key == "xp" and not feature_enabled(guild_config, "levels"):
        if feature_enabled(guild_config, "activity_streaks"):
            board_key = "streaks"
        else:
            await interaction.response.send_message(service_off_message("levels"), ephemeral=True)
            return
    if board_key != "xp" and not feature_enabled(guild_config, "activity_streaks"):
        await interaction.response.send_message(service_off_message("activity_streaks"), ephemeral=True)
        return
    today = guild_now(guild_config).date().isoformat()
    rows, total = await asyncio.to_thread(load_leaderboard, interaction.guild_id, board_key, today)
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = []
    for position, row in enumerate(rows, start=1):
        place = medals.get(position, f"`#{position}`")
        if board_key == "xp":
            lines.append(f"{place} <@{row['user_id']}>: level **{row['level']}**, {int(row['xp']):,} XP")
        else:
            days = int(row["streak"])
            lines.append(f"{place} <@{row['user_id']}>: **{days}** day{'s' if days != 1 else ''}")
    titles = {"xp": "Top 10 by XP", "streaks": "Top 10 current activity streaks", "best_streaks": "Top 10 best activity streaks"}
    embed = discord.Embed(
        title=titles[board_key],
        description="\n".join(lines) or "Nobody is on this board yet. Chat in the server to get on it!",
        color=0x7C9CFF,
        url=levels_page_url(interaction.guild_id),
    )
    if total > LEADERBOARD_SIZE:
        embed.set_footer(text=f"{total:,} members have XP. See the full leaderboard on the website.")
    await interaction.response.send_message(embed=embed, allowed_mentions=discord.AllowedMentions.none())


@tasks.loop(minutes=5)
async def levels_scheduler():
    try:
        await bot.level_tracker.run_scheduled()
    except Exception as error:
        await report_background_error("levels_scheduler", error)


@levels_scheduler.before_loop
async def before_levels_scheduler():
    await bot.wait_until_ready()


@tasks.loop(minutes=1)
async def levels_voice_xp():
    try:
        await bot.level_tracker.run_voice_minute()
    except Exception as error:
        await report_background_error("levels_voice_xp", error)


@levels_voice_xp.before_loop
async def before_levels_voice_xp():
    await bot.wait_until_ready()
