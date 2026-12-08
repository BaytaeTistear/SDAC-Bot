# Part of bot.py: /sana, /commands, setup and settings commands, channel and category commands
# and the other admin commands.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

@tree.command(name="sana", description="Open the guided Sana-Chan control center")
@app_commands.guild_only()
async def sana(interaction):
    is_admin = admin_only(interaction)
    await interaction.response.send_message(
        sdac_hub_content(is_admin),
        view=SDACHubView(is_admin),
        ephemeral=True,
    )

@tree.command(name="commands", description="Show Sana-Chan user commands")
@app_commands.guild_only()
async def commands_list(interaction):
    await send_command_help_menu(
        interaction,
        "Sana-Chan User Commands",
        USER_COMMAND_GROUPS,
        "These commands are available to regular users. Use the menu to switch sections.",
    )


@optional_tree_command(ENABLE_ANIME_COMMANDS, name="animeactivities", description="Show experimental anime activity ideas")
@app_commands.guild_only()
async def animeactivities(interaction):
    lines = [f"**Anime Activities ({anime_activity_catalog_count()} ideas)**"]
    lines.extend(anime_activity_catalog_lines(include_note=True))
    lines.extend([
        "",
        "**Implemented experimental entry points**",
        "- `/animeevent activity channel details` posts one activity prompt.",
        "- `/animechallenge mode prompt answer hint` creates a Game Library item for guessing modes.",
        "- `/animeprofile` and `/animeprofileview` store or show member anime and manga profile notes. XML imports are handled through `/sana`.",
        "- `/animeleaderboard` combines submission votes and guessing points.",
    ])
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
    await interaction.response.send_message(chunks[0], ephemeral=True)
    for chunk in chunks[1:]:
        await interaction.followup.send(chunk, ephemeral=True)


@optional_tree_command(ENABLE_ANIME_COMMANDS, name="animeevent", description="Post an experimental anime activity prompt")
@app_commands.guild_only()
@app_commands.describe(
    activity="Activity key from /animeactivities, such as screenshot-guess or watch-party",
    channel="Channel where the activity prompt should be posted",
    details="Optional server-specific details, rules, date, or prize notes",
)
async def animeevent(
    interaction,
    activity: str,
    channel: discord.TextChannel,
    details: Optional[str] = "",
):
    if not await require_admin(interaction):
        return
    template = find_anime_activity(activity)
    if template is None:
        await interaction.response.send_message(
            "Unknown anime activity. Run `/animeactivities` and use one of the listed keys.",
            ephemeral=True,
        )
        return
    message = (
        f"**{template['name']}**\n"
        f"{template['summary']}\n\n"
        f"**Activity key:** `{template['key']}`\n"
        f"**Experimental note:** {ANIME_ACTIVITY_RETIREMENT_NOTE}"
    )
    if details:
        message += f"\n\n**Server details:** {details[:700]}"
    try:
        posted = await channel.send(message[:1900])
    except discord.HTTPException as error:
        await interaction.response.send_message(
            f"Could not post the anime activity: `{error}`",
            ephemeral=True,
        )
        return
    audit_interaction(
        interaction,
        "post_anime_activity",
        "channel",
        channel.id,
        f"{template['key']} posted to {channel.id}; message {posted.id}.",
    )
    await interaction.response.send_message(
        f"Posted `{template['name']}` to {channel.mention}.",
        ephemeral=True,
    )


JIKAN_API_BASE = "https://api.jikan.moe/v4"


def jikan_get_json(path, params=None):
    query = ""
    if params:
        query = "?" + "&".join(
            f"{quote(str(key), safe='')}={quote(str(value), safe='')}"
            for key, value in params.items()
            if value is not None and value != ""
        )
    request = Request(
        f"{JIKAN_API_BASE}{path}{query}",
        headers={"User-Agent": "Sana-Chan MyAnimeList import"},
    )
    try:
        with urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code == 404:
            raise ValueError("That MyAnimeList profile was not found or is not public.") from error
        if error.code == 429:
            raise ValueError("MyAnimeList import is rate limited right now. Try again in a minute.") from error
        raise ValueError(f"MyAnimeList import failed with HTTP {error.code}.") from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise ValueError("MyAnimeList import could not reach the public anime list service.") from error


def jikan_get_json_optional(path, params=None):
    try:
        return jikan_get_json(path, params), ""
    except ValueError as error:
        return {}, str(error)


def jikan_payload_has_data(payload):
    data = (payload or {}).get("data")
    if isinstance(data, list):
        return bool(data)
    if isinstance(data, dict):
        return any(bool(value) for value in data.values())
    return False

def title_from_jikan_entry(entry, media_key="anime"):
    media = entry.get(media_key) if isinstance(entry, dict) else None
    if isinstance(media, dict):
        return str(media.get("title") or media.get("title_english") or media.get("name") or "").strip()
    if isinstance(entry, dict):
        return str(entry.get("title") or entry.get("name") or "").strip()
    return ""


def anime_title_from_jikan_entry(entry):
    return title_from_jikan_entry(entry, "anime")


def jikan_title_list(payload, limit=5, media_key="anime"):
    titles = []
    for entry in (payload or {}).get("data", []):
        title = title_from_jikan_entry(entry, media_key)
        if title and title not in titles:
            titles.append(title)
        if len(titles) >= limit:
            break
    return titles


def summarize_mal_profile(
    username,
    watching_payload,
    completed_payload,
    favorites_payload,
    manga_reading_payload=None,
    manga_completed_payload=None,
    planned_payload=None,
    on_hold_payload=None,
    manga_planned_payload=None,
    manga_on_hold_payload=None,
):
    watching = jikan_title_list(watching_payload, limit=5, media_key="anime")
    completed = jikan_title_list(completed_payload, limit=5, media_key="anime")
    favorite_data = (favorites_payload or {}).get("data") or {}
    favorite_anime_entries = favorite_data.get("anime", []) if isinstance(favorite_data, dict) else []
    favorite_manga_entries = favorite_data.get("manga", []) if isinstance(favorite_data, dict) else []
    favorites = jikan_title_list({"data": favorite_anime_entries}, limit=5, media_key="anime")
    manga_reading = jikan_title_list(manga_reading_payload, limit=5, media_key="manga")
    manga_completed = jikan_title_list(manga_completed_payload, limit=5, media_key="manga")
    manga_favorites = jikan_title_list({"data": favorite_manga_entries}, limit=5, media_key="manga")
    planned = jikan_title_list(planned_payload, limit=5, media_key="anime")
    on_hold = jikan_title_list(on_hold_payload, limit=5, media_key="anime")
    manga_planned = jikan_title_list(manga_planned_payload, limit=5, media_key="manga")
    manga_on_hold = jikan_title_list(manga_on_hold_payload, limit=5, media_key="manga")
    return {
        "username": username,
        "anime_favorites": join_profile_titles(favorites, ""),
        "anime_watching": join_profile_titles(watching, ""),
        "anime_completed": join_profile_titles(completed, ""),
        "anime_planned": join_profile_titles(planned, ""),
        "anime_on_hold": join_profile_titles(on_hold, ""),
        "manga_favorites": join_profile_titles(manga_favorites, ""),
        "manga_reading": join_profile_titles(manga_reading, ""),
        "manga_completed": join_profile_titles(manga_completed, ""),
        "manga_planned": join_profile_titles(manga_planned, ""),
        "manga_on_hold": join_profile_titles(manga_on_hold, ""),
    }


def xml_child_text(parent, names):
    for name in names:
        child = parent.find(name)
        if child is not None and child.text:
            value = clean_profile_text(child.text, 200)
            if value:
                return value
    return ""


def mal_profile_url_from_username(username):
    username = re.sub(r"[^A-Za-z0-9_-]", "", str(username or "").strip())[:40]
    if not username:
        return ""
    return f"https://myanimelist.net/profile/{username}"


def xml_image_url(parent):
    value = xml_child_text(parent, [
        "series_image",
        "anime_image",
        "manga_image",
        "image_url",
        "main_picture",
        "picture",
    ])
    if value.startswith(("http://", "https://")):
        return value
    return ""


def append_unique_preview(previews, url, limit=3):
    url = clean_profile_text(url, 500)
    if url and url.startswith(("http://", "https://")) and url not in previews:
        previews.append(url)
    return previews[:limit]

def summarize_mal_xml_profile(xml_text):
    xml_text = str(xml_text or "").strip()
    if not xml_text:
        raise ValueError("Upload a MyAnimeList XML export file first.")
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as error:
        raise ValueError("That does not look like valid MyAnimeList XML export data.") from error
    mal_username = xml_child_text(root, ["myinfo/user_name", "myinfo/username", "user_name", "username"])
    anime_watching = []
    anime_completed = []
    anime_planned = []
    anime_on_hold = []
    manga_reading = []
    manga_completed = []
    manga_planned = []
    manga_on_hold = []
    anime_preview_images = []
    manga_preview_images = []
    for entry in root.findall(".//anime"):
        title = xml_child_text(entry, ["series_title", "anime_title", "title"])
        status = xml_child_text(entry, ["my_status", "status"]).casefold()
        anime_preview_images = append_unique_preview(anime_preview_images, xml_image_url(entry))
        if not title:
            continue
        if status == "watching":
            anime_watching.append(title)
        elif status == "completed":
            anime_completed.append(title)
        elif status == "plan to watch":
            anime_planned.append(title)
        elif status == "on-hold":
            anime_on_hold.append(title)
    for entry in root.findall(".//manga"):
        title = xml_child_text(entry, ["manga_title", "series_title", "title"])
        status = xml_child_text(entry, ["my_status", "status"]).casefold()
        manga_preview_images = append_unique_preview(manga_preview_images, xml_image_url(entry))
        if not title:
            continue
        if status == "reading":
            manga_reading.append(title)
        elif status == "completed":
            manga_completed.append(title)
        elif status == "plan to read":
            manga_planned.append(title)
        elif status == "on-hold":
            manga_on_hold.append(title)
    if not any((anime_watching, anime_completed, anime_planned, anime_on_hold, manga_reading, manga_completed, manga_planned, manga_on_hold)):
        raise ValueError("No anime or manga entries were found in that XML file.")
    return {
        "username": mal_username or "MAL XML export",
        "mal_profile_url": mal_profile_url_from_username(mal_username),
        "anime_favorites": "",
        "anime_watching": join_profile_titles(anime_watching[:5], ""),
        "anime_completed": join_profile_titles(anime_completed[:5], ""),
        "anime_planned": join_profile_titles(anime_planned[:5], ""),
        "anime_on_hold": join_profile_titles(anime_on_hold[:5], ""),
        "manga_favorites": "",
        "manga_reading": join_profile_titles(manga_reading[:5], ""),
        "manga_completed": join_profile_titles(manga_completed[:5], ""),
        "manga_planned": join_profile_titles(manga_planned[:5], ""),
        "manga_on_hold": join_profile_titles(manga_on_hold[:5], ""),
        "anime_preview_images": anime_preview_images[:3],
        "manga_preview_images": manga_preview_images[:3],
    }

async def fetch_mal_profile_summary(username):
    clean_username = re.sub(r"[^A-Za-z0-9_-]", "", (username or "").strip())[:40]
    if not clean_username:
        raise ValueError("Enter a valid MyAnimeList username.")
    encoded = quote(clean_username, safe="")
    results = await asyncio.gather(
        asyncio.to_thread(
            jikan_get_json_optional,
            f"/users/{encoded}/animelist",
            {"status": "watching", "limit": 10, "order_by": "updated_at", "sort": "desc"},
        ),
        asyncio.to_thread(
            jikan_get_json_optional,
            f"/users/{encoded}/animelist",
            {"status": "completed", "limit": 10, "order_by": "score", "sort": "desc"},
        ),
        asyncio.to_thread(jikan_get_json_optional, f"/users/{encoded}/favorites", None),
        asyncio.to_thread(
            jikan_get_json_optional,
            f"/users/{encoded}/mangalist",
            {"status": "reading", "limit": 10, "order_by": "updated_at", "sort": "desc"},
        ),
        asyncio.to_thread(
            jikan_get_json_optional,
            f"/users/{encoded}/mangalist",
            {"status": "completed", "limit": 10, "order_by": "score", "sort": "desc"},
        ),
        asyncio.to_thread(jikan_get_json_optional, f"/users/{encoded}/animelist", {"status": "plan_to_watch", "limit": 10}),
        asyncio.to_thread(jikan_get_json_optional, f"/users/{encoded}/animelist", {"status": "on_hold", "limit": 10}),
        asyncio.to_thread(jikan_get_json_optional, f"/users/{encoded}/mangalist", {"status": "plan_to_read", "limit": 10}),
        asyncio.to_thread(jikan_get_json_optional, f"/users/{encoded}/mangalist", {"status": "on_hold", "limit": 10}),
    )
    payloads = [payload for payload, _error in results]
    errors = [error for _payload, error in results if error]
    if errors and all("not found or is not public" in error for error in errors):
        raise ValueError("That MyAnimeList profile was not found or is not public.")
    (watching_payload, completed_payload, favorites_payload, manga_reading_payload,
     manga_completed_payload, planned_payload, on_hold_payload,
     manga_planned_payload, manga_on_hold_payload) = payloads
    return summarize_mal_profile(
        clean_username,
        watching_payload,
        completed_payload,
        favorites_payload,
        manga_reading_payload,
        manga_completed_payload,
        planned_payload,
        on_hold_payload,
        manga_planned_payload,
        manga_on_hold_payload,
    )


@optional_tree_command(ENABLE_ANIME_COMMANDS, name="animeprofile", description="Save your experimental anime and manga profile")
@app_commands.guild_only()
@app_commands.describe(
    favorites="Favorite anime, characters, genres, or studios",
    watching="What you are currently watching or planning to watch",
    manga_favorites="Favorite manga, authors, artists, or genres",
    manga_reading="What manga you are currently reading or planning to read",
)
async def animeprofile(
    interaction,
    favorites: str,
    watching: Optional[str] = "",
    manga_favorites: Optional[str] = "",
    manga_reading: Optional[str] = "",
):
    save_anime_profile_sections(
        interaction.guild_id,
        interaction.user.id,
        interaction.user,
        favorites,
        watching or "",
        manga_favorites or "",
        manga_reading or "",
    )
    await interaction.response.send_message(
        "Anime and manga profile saved.\n"
        f"Experimental note: {ANIME_ACTIVITY_RETIREMENT_NOTE}",
        ephemeral=True,
    )

@optional_tree_command(ENABLE_ANIME_COMMANDS, name="animeprofileview", description="View an experimental anime profile")
@app_commands.guild_only()
@app_commands.describe(member="Member to view. Defaults to you.")
async def animeprofileview(
    interaction,
    member: Optional[discord.Member] = None,
):
    member = member or interaction.user
    content = anime_profile_content_for_member(interaction.guild_id, member)
    is_admin = bool(getattr(getattr(interaction.user, "guild_permissions", None), "administrator", False))
    await interaction.response.send_message(
        content,
        view=AnimeProfileView(interaction.user.id, is_admin, member.id),
        ephemeral=content.startswith("No anime profile found"),
    )


@optional_tree_command(ENABLE_ANIME_COMMANDS, name="animeleaderboard", description="Show the experimental anime community leaderboard")
@app_commands.guild_only()
@app_commands.describe(month="Optional month in YYYY-MM format. Defaults to current month.")
async def animeleaderboard(interaction, month: Optional[str] = ""):
    month = (month or current_month_key()).strip()
    if not re.match(r"^\d{4}-\d{2}$", month):
        month = current_month_key()
    scores = {}
    with database() as connection:
        submission_rows = connection.execute("""
            SELECT user_id, COALESCE(MAX(NULLIF(username, '')), user_id) AS username,
                   COALESCE(SUM(stars), 0) AS votes
            FROM submissions
            WHERE guild_id = ?
              AND status = 'posted'
              AND substr(COALESCE(created_at, submitted_at), 1, 7) = ?
            GROUP BY user_id
        """, (str(interaction.guild_id), month)).fetchall()
        guess_rows = connection.execute("""
            SELECT user_id, COALESCE(MAX(NULLIF(username, '')), user_id) AS username,
                   COALESCE(SUM(points), 0) AS points
            FROM guess_points
            WHERE guild_id = ?
              AND month = ?
            GROUP BY user_id
        """, (str(interaction.guild_id), month)).fetchall()
    for row in submission_rows:
        entry = scores.setdefault(row["user_id"], {"username": row["username"], "votes": 0, "points": 0})
        entry["votes"] += int(row["votes"] or 0)
    for row in guess_rows:
        entry = scores.setdefault(row["user_id"], {"username": row["username"], "votes": 0, "points": 0})
        entry["points"] += int(row["points"] or 0)
    ranked = sorted(
        scores.values(),
        key=lambda item: (item["votes"] + item["points"], item["points"], item["votes"], item["username"]),
        reverse=True,
    )[:10]
    lines = [
        f"**Experimental Anime Leaderboard - {month}**",
        f"Experimental note: {ANIME_ACTIVITY_RETIREMENT_NOTE}",
    ]
    if ranked:
        for index, row in enumerate(ranked, start=1):
            total = row["votes"] + row["points"]
            lines.append(
                f"{index}. {row['username']} - {total} total ({row['points']} guess, {row['votes']} vote)"
            )
    else:
        lines.append("No anime activity score yet.")
    await interaction.response.send_message("\n".join(lines)[:1900])


@optional_tree_command(ENABLE_ANIME_COMMANDS, name="animechallenge", description="Create an experimental anime Game Library challenge")
@app_commands.guild_only()
@app_commands.describe(
    mode="Activity key or mode, such as quote-guess, studio-guess, who-said-it, or hint-ladder",
    prompt="Prompt shown to players",
    answer="Correct answer. Use | to add aliases.",
    hint="Optional hint text",
    media="Optional image, video, or audio for this challenge",
)
async def animechallenge(
    interaction,
    mode: str,
    prompt: str,
    answer: str,
    hint: Optional[str] = "",
    media: Optional[discord.Attachment] = None,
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
    template = find_anime_activity(mode) or {
        "key": anime_activity_key(mode),
        "name": mode[:80],
        "category": "Anime Challenge",
        "summary": "Custom anime challenge.",
    }
    answer_aliases = parse_answer_aliases(answer)
    if not answer_aliases:
        await interaction.response.send_message(
            "The answer cannot be empty.",
            ephemeral=True,
        )
        return
    answer_display = answer_aliases[0]["display"][:200]
    normalized_answer = answer_aliases[0]["normalized"][:200]
    if len(prompt) > config["limits"]["max_text_length"]:
        await interaction.response.send_message(
            f"Prompt is limited to {config['limits']['max_text_length']} characters.",
            ephemeral=True,
        )
        return
    if len(hint or "") > 500:
        await interaction.response.send_message(
            "Hints are limited to 500 characters.",
            ephemeral=True,
        )
        return
    if media is not None:
        if not is_allowed_file(media.filename):
            await interaction.response.send_message(
                "Challenge media must be an image, video, or audio file.",
                ephemeral=True,
            )
            return
        if media.size > guild_max_file_bytes(guild_config):
            await interaction.response.send_message(
                "Challenge media exceeds the per-file size limit.",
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

    await interaction.response.defer(ephemeral=True, thinking=True)
    media_path = ""
    media_name = ""
    media_type = "unknown"
    media_size = 0
    media_metadata = {}
    try:
        if media is not None:
            library_folder = MEDIA_DIR / str(interaction.guild_id) / "guess_library"
            library_folder.mkdir(parents=True, exist_ok=True)
            safe_name = Path(media.filename).name.replace("\\", "_")
            media_file_path = library_folder / f"{int(time.time())}_{interaction.id}_{safe_name}"
            await media.save(media_file_path)
            maybe_compress_image(media_file_path, media.filename)
            scrub_image_metadata(media_file_path)
            media_metadata = attachment_metadata(media, media_file_path)
            media_path = str(media_file_path)
            media_name = media.filename
            media_type = get_media_type(media.filename)
            media_size = int(media_metadata.get("size") or media.size or 0)
        status = "active" if media_path else "draft"
        now = utc_now_iso()
        with database() as connection:
            cursor = connection.execute("""
                INSERT INTO guess_library_items (
                    guild_id, title, answer, answer_display, answer_aliases_json,
                    prompt_text, category, hint_text, auto_hint_minutes,
                    media_path, media_name, media_type, media_size,
                    media_metadata_json, status, times_used, tags_json,
                    pack_name, enabled, notes, created_by, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?,
                        ?, 0, ?, 'Experimental Anime Activities', 1, ?, ?, ?, ?)
            """, (
                str(interaction.guild_id),
                template["name"][:120],
                normalized_answer,
                answer_display,
                json.dumps(answer_aliases, separators=(",", ":")),
                prompt.strip()[:1000],
                template["key"][:120],
                (hint or "").strip()[:500],
                media_path,
                media_name,
                media_type,
                media_size,
                json.dumps(media_metadata, separators=(",", ":")),
                status,
                json.dumps(["anime", template["key"]], separators=(",", ":")),
                ANIME_ACTIVITY_RETIREMENT_NOTE,
                str(interaction.user.id),
                now,
                now,
            ))
            item_id = cursor.lastrowid
        audit_interaction(
            interaction,
            "create_anime_challenge",
            "guess_library_item",
            item_id,
            f"{template['key']} created from Discord; media={bool(media_path)}.",
        )
        await interaction.followup.send(
            f"Created experimental anime challenge item `{item_id}` for `{template['key']}` as `{status}`.\n"
            f"Experimental note: {ANIME_ACTIVITY_RETIREMENT_NOTE}",
            ephemeral=True,
        )
    except Exception:
        if media_path:
            try:
                Path(media_path).unlink()
            except OSError:
                pass
        raise


@tree.command(name="admincommands", description="Show Sana-Chan admin commands")
@app_commands.guild_only()
async def admincommands(interaction):
    if not await require_admin(interaction):
        return
    await send_command_help_menu(
        interaction,
        "Sana-Chan Admin Commands",
        ADMIN_COMMAND_GROUPS,
        "These commands require SDAC admin access. Use the menu to switch sections.",
    )


@tree.command(name="setup", description="Open the guided Sana-Chan setup wizard")
@app_commands.guild_only()
async def setup(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    audit_interaction(
        interaction,
        "open_setup_wizard",
        "guild",
        interaction.guild_id,
        "Opened Discord setup wizard.",
    )
    await interaction.response.send_message(
        setup_wizard_content(guild_config, page=1),
        view=SetupWizardView(interaction.user.id, interaction.guild_id, 1),
        ephemeral=True,
    )


@tree.command(name="setupstatus", description="Show Sana-Chan setup progress")
@app_commands.guild_only()
async def setupstatus(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    await interaction.response.send_message(
        setup_wizard_content(
            guild_config,
            page=1,
            notice="Run `/setup` to change these settings with the wizard.",
        ),
        ephemeral=True,
    )


@tree.command(name="setupchecklist", description="Show Sana-Chan setup and production checklist")
@app_commands.guild_only()
async def setupchecklist(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    lines = await setup_test_lines(interaction.guild, guild_config)
    backup = {
        **DEFAULT_GUILD_EXTERNAL_BACKUP,
        **(guild_config.get("external_backup") or {}),
    }
    digest = guild_config.get("notification_digest") or {}
    lines.extend([
        "",
        "**Production Extras**",
        (
            "OK: Per-server backup remote configured."
            if backup.get("enabled") and backup.get("remote")
            else "WARN: No per-server backup remote configured. Run `/backupguide` and `/backupsetup`."
        ),
        (
            "OK: Backup zip archives are enabled."
            if backup.get("zip_backups", True)
            else "WARN: Backup zip archives are disabled."
        ),
        (
            "OK: Admin notification digest configured."
            if digest.get("enabled") and digest.get("channel_id")
            else "WARN: Admin notification digest is not configured. Run `/setdigest`."
        ),
        f"Release: `{os.getenv('SDAC_RELEASE') or 'development'}`",
        f"Update channel: `{os.getenv('SDAC_RELEASE_TAG') or 'latest-official'}`",
    ])
    status, summary = save_setup_test_run(interaction, lines)
    audit_interaction(
        interaction,
        "run_setup_checklist",
        "guild",
        interaction.guild_id,
        f"Ran setup checklist: {summary}",
    )
    lines.insert(1, f"Saved checklist result: `{status}`.")
    await interaction.response.send_message(
        "\n".join(lines)[:1900],
        ephemeral=True,
    )


@tree.command(name="setuptest", description="Run a full SDAC setup test")
@app_commands.guild_only()
async def setuptest(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    lines = await setup_test_lines(interaction.guild, guild_config)
    status, summary = save_setup_test_run(interaction, lines)
    audit_interaction(
        interaction,
        "run_setup_test",
        "guild",
        interaction.guild_id,
        f"Ran full setup test from slash command: {summary}",
    )
    lines.insert(1, f"Saved result: `{status}`.")
    await interaction.response.send_message(
        "\n".join(lines)[:1900],
        ephemeral=True,
    )


@tree.command(name="diagnose", description="Run SDAC setup and runtime diagnostics")
@app_commands.guild_only()
async def diagnose(interaction):
    if not await require_admin(interaction):
        return
    lines = await diagnostic_lines(interaction)
    status, summary = save_setup_test_run(interaction, lines)
    audit_interaction(
        interaction,
        "run_diagnostics",
        "guild",
        interaction.guild_id,
        f"Ran diagnostics: {summary}",
    )
    lines.insert(1, f"Saved diagnostic result: `{status}`.")
    await interaction.response.send_message(
        "\n".join(lines)[:1900],
        ephemeral=True,
    )


@tree.command(name="repository", description="Show the SDAC GitHub repositories")
@app_commands.guild_only()
async def repository(interaction):
    if not await require_admin(interaction):
        return
    configured_repo = RELEASE_REPO
    original_repo = ORIGINAL_REPO
    lines = [
        "**Sana-Chan Repositories**",
        f"User/fork repository: https://github.com/{configured_repo}",
        f"Original repository: https://github.com/{original_repo}",
        f"Current update channel: `{os.getenv('SDAC_RELEASE_TAG') or 'latest-official'}`",
        f"Current release: `{os.getenv('SDAC_RELEASE') or 'development'}`",
    ]
    if configured_repo == original_repo:
        lines.append("This install is using the original repository directly.")
    else:
        lines.append("This install is configured to update from a fork.")
    audit_interaction(
        interaction,
        "show_repository",
        "guild",
        interaction.guild_id,
        f"Displayed repositories: user={configured_repo}; original={original_repo}.",
    )
    await interaction.response.send_message(
        "\n".join(lines)[:1900],
        ephemeral=True,
    )


@tree.command(name="setbranding", description="Set this server's SDAC branding")
@app_commands.guild_only()
@app_commands.describe(
    name="Display name for this server on the dashboard",
    accent="#RRGGBB accent color",
    logo_url="Optional logo URL",
)
async def setbranding(
    interaction,
    name: str,
    accent: str = "#7c9cff",
    logo_url: str = "",
):
    if not await require_admin(interaction):
        return
    accent = (accent or "#7c9cff").strip()
    if not re.match(r"^#[0-9A-Fa-f]{6}$", accent):
        await interaction.response.send_message(
            "Accent color must be a hex color like `#7c9cff`.",
            ephemeral=True,
        )
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["brand_name"] = (name or "").strip()[:80]
    guild_config["brand_accent"] = accent
    guild_config["brand_logo_url"] = (logo_url or "").strip()[:200]
    save_config(config)
    audit_interaction(
        interaction,
        "set_branding",
        "guild",
        interaction.guild_id,
        "Updated per-server branding.",
    )
    await interaction.response.send_message(
        f"Branding saved as `{guild_config['brand_name']}` with `{accent}`.",
        ephemeral=True,
    )


@tree.command(name="setnotification", description="Route SDAC admin alerts to a channel")
@app_commands.guild_only()
@app_commands.describe(
    event="Alert type to route",
    channel="Channel that should receive this alert type",
    enabled="Disable to pause this alert route",
)
@app_commands.choices(event=NOTIFICATION_EVENT_CHOICES)
async def setnotification(
    interaction,
    event: app_commands.Choice[str],
    channel: Optional[discord.TextChannel] = None,
    enabled: bool = True,
):
    if not await require_admin(interaction):
        return
    if enabled and channel is None:
        await interaction.response.send_message(
            "Choose a channel when enabling a notification route.",
            ephemeral=True,
        )
        return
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
            event.value,
            str(channel.id) if channel else "",
            1 if enabled else 0,
            now,
            now,
        ))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "set_notification_route",
            interaction.user.id,
            interaction.user,
            "notification",
            event.value,
            (
                f"{event.value} -> {channel.id if channel else 'disabled'}; "
                f"enabled={enabled}."
            ),
        )
    if enabled:
        message = (
            f"`{event.name}` notifications will go to {channel.mention}."
        )
    else:
        message = f"`{event.name}` notifications are disabled."
    await interaction.response.send_message(message, ephemeral=True)


@tree.command(name="setsubmit", description="Set the SDAC submission channel")
@app_commands.guild_only()
@app_commands.describe(channel="Channel where users can submit")
async def setsubmit(interaction, channel: discord.TextChannel):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["submit_channel"] = channel.id
    save_config(config)
    notice_message = await send_submission_channel_notice(
        interaction.guild_id,
        channel,
        guild_config,
    )
    audit_interaction(
        interaction,
        "set_submit_channel",
        "channel",
        channel.id,
        f"Submit channel set to {channel.id}.",
    )
    await interaction.response.send_message(
        f"Submit channel set to {channel.mention}.\n{notice_message}",
        ephemeral=True,
    )


@tree.command(name="clearsubmit", description="Clear the SDAC submission channel")
@app_commands.guild_only()
async def clearsubmit(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["submit_channel"] = None
    await delete_submission_channel_notice(guild_config)
    save_config(config)
    audit_interaction(
        interaction,
        "clear_submit_channel",
        "channel",
        "",
        "Submit channel cleared.",
    )
    await interaction.response.send_message(
        "Submit channel cleared.",
        ephemeral=True,
    )


@tree.command(name="setcategory", description="Create or update an SDAC category")
@app_commands.guild_only()
@app_commands.describe(category="Category name", channel="Category repost channel")
async def setcategory(
    interaction,
    category: str,
    channel: discord.TextChannel,
):
    if not await require_admin(interaction):
        return
    category = clean_category_name(category)
    if not category:
        await interaction.response.send_message(
            "Category name cannot be empty.",
            ephemeral=True,
        )
        return

    guild_config = get_guild_config(interaction.guild_id)
    guild_config["categories"][category] = channel.id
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
            "set",
            category,
            str(channel.id),
            str(interaction.user.id),
            str(interaction.user),
            utc_now_iso(),
        ))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "set_category",
            interaction.user.id,
            interaction.user,
            "category",
            category,
            f"Channel {channel.id}.",
        )

    await interaction.response.send_message(
        f"Category `{category}` set to {channel.mention}.",
        ephemeral=True,
    )


@tree.command(name="editcategory", description="Rename or move an SDAC category")
@app_commands.guild_only()
@app_commands.autocomplete(category=category_autocomplete)
@app_commands.describe(
    category="Existing category",
    new_name="New category name",
    channel="Optional new repost channel",
)
async def editcategory(
    interaction,
    category: str,
    new_name: str,
    channel: Optional[discord.TextChannel] = None,
):
    if not await require_admin(interaction):
        return

    category = clean_category_name(category)
    new_name = clean_category_name(new_name)
    guild_config = get_guild_config(interaction.guild_id)
    categories = guild_config["categories"]
    if category not in categories:
        await interaction.response.send_message(
            f"Category `{category}` does not exist.",
            ephemeral=True,
        )
        return
    if not new_name:
        await interaction.response.send_message(
            "New category name cannot be empty.",
            ephemeral=True,
        )
        return
    if new_name != category and new_name in categories:
        await interaction.response.send_message(
            f"Category `{new_name}` already exists.",
            ephemeral=True,
        )
        return

    channel_id = channel.id if channel else categories[category]
    categories.pop(category)
    categories[new_name] = channel_id
    save_config(config)

    with database() as connection:
        connection.execute("""
            UPDATE submissions
            SET category = ?
            WHERE guild_id = ? AND category = ?
        """, (new_name, str(interaction.guild_id), category))
        connection.execute("""
            INSERT INTO category_history (
                guild_id, action, category, channel_id,
                admin_user_id, admin_username, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            str(interaction.guild_id),
            f"edit:{category}",
            new_name,
            str(channel_id),
            str(interaction.user.id),
            str(interaction.user),
            utc_now_iso(),
        ))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "edit_category",
            interaction.user.id,
            interaction.user,
            "category",
            new_name,
            f"Renamed from {category}; channel {channel_id}.",
        )

    await interaction.response.send_message(
        f"Category `{category}` changed to `{new_name}`.",
        ephemeral=True,
    )


@tree.command(name="deletecategory", description="Delete an SDAC category")
@app_commands.guild_only()
@app_commands.autocomplete(category=category_autocomplete)
async def deletecategory(interaction, category: str):
    if not await require_admin(interaction):
        return
    category = clean_category_name(category)
    guild_config = get_guild_config(interaction.guild_id)
    if category not in guild_config["categories"]:
        await interaction.response.send_message(
            f"Category `{category}` does not exist.",
            ephemeral=True,
        )
        return

    old_channel_id = guild_config["categories"].pop(category)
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
            "delete",
            category,
            str(old_channel_id),
            str(interaction.user.id),
            str(interaction.user),
            utc_now_iso(),
        ))
        add_admin_audit_log(
            connection,
            interaction.guild_id,
            "delete_category",
            interaction.user.id,
            interaction.user,
            "category",
            category,
            f"Removed channel {old_channel_id}.",
        )

    await interaction.response.send_message(
        f"Deleted category `{category}`. Existing submissions remain.",
        ephemeral=True,
    )


@tree.command(name="categories", description="List SDAC configuration")
@app_commands.guild_only()
async def categories(interaction):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    submit_channel_id = guild_config.get("submit_channel")
    submit_channel = (
        bot.get_channel(submit_channel_id) if submit_channel_id else None
    )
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
        for category, channel_id in sorted(
            guild_config["categories"].items()
        ):
            channel = bot.get_channel(channel_id)
            destination = (
                channel.mention
                if channel
                else f"Unknown channel `{channel_id}`"
            )
            lines.append(f"- `{category}` -> {destination}")
    await interaction.response.send_message(
        "\n".join(lines),
        ephemeral=True,
    )


@tree.command(name="settings", description="Show Sana-Chan bot settings")
@app_commands.guild_only()
async def settings(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id, create=False)
    await interaction.response.send_message(
        "\n".join(settings_lines(guild_config)),
        ephemeral=True,
    )


@tree.command(name="setfeature", description="Enable or disable an SDAC feature")
@app_commands.guild_only()
@app_commands.choices(feature=FEATURE_CHOICES)
@app_commands.describe(
    feature="Feature to change for this Discord server",
    enabled="Whether the feature should be enabled",
)
async def setfeature(
    interaction,
    feature: app_commands.Choice[str],
    enabled: bool,
):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config.setdefault("features", {})[feature.value] = enabled
    save_config(config)
    audit_interaction(
        interaction,
        "set_feature",
        "feature",
        feature.value,
        f"{feature.name} set to {'enabled' if enabled else 'disabled'}.",
    )
    await interaction.response.send_message(
        f"{feature.name} is now {'enabled' if enabled else 'disabled'}.",
        ephemeral=True,
    )


@tree.command(name="sanapause", description="Pause or resume Sana-Chan activity in this server")
@app_commands.guild_only()
@app_commands.describe(
    paused="True pauses submissions, games, and guesses. False resumes them.",
    reason="Optional reason shown to users while paused",
)
async def sanapause(
    interaction,
    paused: bool = True,
    reason: str = "",
):
    if not await require_admin(interaction):
        return
    reason = (reason or "").strip()[:300]
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["emergency_paused"] = bool(paused)
    guild_config["emergency_reason"] = reason if paused else ""
    save_config(config)
    audit_interaction(
        interaction,
        "sdac_panic_pause" if paused else "sdac_panic_resume",
        "guild",
        interaction.guild_id,
        reason or ("Paused Sana-Chan." if paused else "Resumed Sana-Chan."),
    )
    await interaction.response.send_message(
        (
            f"SDAC is now paused for this server. Reason: {reason or 'No reason provided.'}"
            if paused
            else "Sana-Chan is resumed for this server."
        ),
        ephemeral=True,
    )


@tree.command(name="sanareset", description="Restart the Sana-Chan bot process from Discord")
@app_commands.guild_only()
@app_commands.describe(
    confirm="Type RESET to confirm the bot process restart",
    reason="Optional reason recorded in the audit log and bot status",
)
async def sanareset(
    interaction,
    confirm: str,
    reason: str = "",
):
    if not await require_admin(interaction):
        return
    if str(confirm or "").strip() != "RESET":
        await interaction.response.send_message(
            "Type `RESET` in the confirm field to restart the bot process.",
            ephemeral=True,
        )
        return
    reason = (reason or "Discord reset requested.").strip()[:300]
    audit_interaction(
        interaction,
        "sdac_bot_reset",
        "bot",
        BOT_INSTANCE_ID,
        reason,
    )
    write_bot_status("discord_reset_requested")
    await interaction.response.send_message(
        "Sana-Chan bot reset requested. The service should come back automatically if systemd restart is enabled.",
        ephemeral=True,
    )

    async def delayed_exit():
        await asyncio.sleep(2)
        os._exit(0)

    asyncio.create_task(delayed_exit())


@tree.command(name="checkpermissions", description="Check SDAC bot channel permissions")
@app_commands.guild_only()
@app_commands.describe(channel="Optional channel to check")
async def checkpermissions(
    interaction,
    channel: Optional[discord.TextChannel] = None,
):
    if not await require_admin(interaction):
        return

    guild_config = get_guild_config(interaction.guild_id, create=False)
    channel_ids = configured_channel_ids(guild_config)
    if channel is not None:
        channel_ids.insert(0, channel.id)
    if not channel_ids and isinstance(interaction.channel, discord.TextChannel):
        channel_ids.append(interaction.channel.id)

    lines = ["**Sana-Chan Permission Check**"]
    if not channel_ids:
        lines.append("No configured text channels were found.")

    seen = set()
    for channel_id in channel_ids:
        if str(channel_id) in seen:
            continue
        seen.add(str(channel_id))
        guild_channel = await resolve_guild_channel(
            interaction.guild,
            channel_id,
        )
        if guild_channel is None:
            lines.append(
                f"- `{channel_id}`: channel was not found or is not visible."
            )
            continue
        summary = bot_permission_summary(interaction.guild, guild_channel)
        lines.append(f"- {guild_channel.mention}: {summary}")

    audit_interaction(
        interaction,
        "check_permissions",
        "guild",
        interaction.guild_id,
        f"Checked {len(seen)} channel(s).",
    )
    await interaction.response.send_message(
        "\n".join(lines)[:1900],
        ephemeral=True,
    )


@tree.command(name="repairpermissions", description="Show missing SDAC bot permissions and repair link")
@app_commands.guild_only()
async def repairpermissions(interaction):
    if not await require_admin(interaction):
        return

    guild_config = get_guild_config(interaction.guild_id, create=False)
    channel_ids = configured_channel_ids(guild_config)
    if not channel_ids and isinstance(interaction.channel, discord.TextChannel):
        channel_ids.append(interaction.channel.id)

    required_permission_integer = bot_invite_permissions()
    lines = [
        "**Sana-Chan Permission Repair Preview**",
        "This command does not change permissions by itself. It previews what SDAC needs.",
        "Invite scopes: `bot applications.commands`",
        f"Permissions integer: `{required_permission_integer}`",
        "",
        "**Channel Checks**",
    ]
    missing_count = 0
    if not channel_ids:
        lines.append("No configured channels are set yet. Run `/setup` first.")

    seen = set()
    for channel_id in channel_ids:
        if str(channel_id) in seen:
            continue
        seen.add(str(channel_id))
        guild_channel = await resolve_guild_channel(
            interaction.guild,
            channel_id,
        )
        if guild_channel is None:
            missing_count += 1
            lines.append(
                f"- `{channel_id}`: I cannot see this channel. Check View Channel."
            )
            continue
        summary = bot_permission_summary(interaction.guild, guild_channel)
        if summary != "OK":
            missing_count += 1
        lines.append(f"- {guild_channel.mention}: {summary}")

    invite_url = bot_invite_url()
    lines.append("")
    if missing_count:
        lines.append(
            "Recommended fix: edit the channel/role overwrite for the bot, "
            "then rerun `/repairpermissions`. If guild-level permissions are "
            "missing, re-authorize the bot with the link below."
        )
    else:
        lines.append("No missing SDAC channel permissions were found.")
    if invite_url:
        lines.append(f"Re-authorize link: {invite_url}")

    audit_interaction(
        interaction,
        "repair_permissions",
        "guild",
        interaction.guild_id,
        f"Checked {len(seen)} channel(s); {missing_count} issue(s).",
    )
    await interaction.response.send_message(
        "\n".join(lines)[:1900],
        ephemeral=True,
    )


@tree.command(name="setweeklychannel", description="Set weekly top channel")
@app_commands.guild_only()
async def setweeklychannel(
    interaction,
    channel: discord.TextChannel,
):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["daily_top_channel"] = channel.id
    save_config(config)
    audit_interaction(
        interaction,
        "set_weekly_channel",
        "channel",
        channel.id,
        f"Weekly top channel set to {channel.id}.",
    )
    await interaction.response.send_message(
        f"Weekly top channel set to {channel.mention}.",
        ephemeral=True,
    )


@tree.command(name="clearweeklychannel", description="Clear weekly top channel")
@app_commands.guild_only()
async def clearweeklychannel(interaction):
    if not await require_admin(interaction):
        return
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["daily_top_channel"] = None
    save_config(config)
    audit_interaction(
        interaction,
        "clear_weekly_channel",
        "channel",
        "",
        "Weekly top channel cleared.",
    )
    await interaction.response.send_message(
        "Weekly top channel cleared.",
        ephemeral=True,
    )


@tree.command(name="setweeklytime", description="Set weekly top posting time")
@app_commands.guild_only()
@app_commands.describe(
    hour="Hour from 0 to 23 in the configured timezone",
    minute="Minute from 0 to 59 in the configured timezone",
)
async def setweeklytime(interaction, hour: app_commands.Range[int, 0, 23], minute: app_commands.Range[int, 0, 59] = 0):
    if not await require_admin(interaction):
        return
    value = f"{hour:02d}:{minute:02d}"
    guild_config = get_guild_config(interaction.guild_id)
    guild_config["daily_top_time_utc"] = value
    save_config(config)
    timezone_name = guild_config.get("timezone", DEFAULT_GUILD_CONFIG["timezone"])
    audit_interaction(
        interaction,
        "set_weekly_time",
        "schedule",
        value,
        f"Weekly top time set in {timezone_name}.",
    )
    await interaction.response.send_message(
        f"Weekly top time set to `{value}` in `{timezone_name}`.",
        ephemeral=True,
    )


@tree.command(name="setweeklyday", description="Set weekly top posting day")
@app_commands.guild_only()
@app_commands.choices(day=WEEKDAY_CHOICES)
@app_commands.describe(day="Day of the week for weekly top posts")
async def setweeklyday(interaction, day: str):
    if not await require_admin(interaction):
        return
    day = normalize_weekday(day)
    if day is None:
        await interaction.response.send_message(
            "Choose a valid weekday.",
            ephemeral=True,
        )
        return

    guild_config = get_guild_config(interaction.guild_id)
    guild_config["weekly_top_day"] = day
    save_config(config)
    audit_interaction(
        interaction,
        "set_weekly_day",
        "schedule",
        day,
        f"Weekly top day set to {day}.",
    )
    await interaction.response.send_message(
        f"Weekly top day set to `{day.title()}`.",
        ephemeral=True,
    )


@tree.command(name="settimezone", description="Set the SDAC server timezone")
@app_commands.guild_only()
@app_commands.describe(
    timezone_name="IANA timezone name, for example America/New_York",
)
async def settimezone(interaction, timezone_name: str):
    if not await require_admin(interaction):
        return

    timezone_name = timezone_name.strip()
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
        "set_timezone",
        "timezone",
        timezone_name,
        f"Current configured local time was {current_time}.",
    )
    await interaction.response.send_message(
        f"Timezone set to `{timezone_name}`. Current server time there is "
        f"`{current_time}`.",
        ephemeral=True,
    )


def set_wrong_guess_timeout(interaction, minutes):
    seconds = int(minutes) * 60
    config.setdefault("limits", {})["wrong_guess_timeout_seconds"] = seconds
    save_config(config)
    audit_interaction(
        interaction,
        "set_guess_timeout",
        "limit",
        "wrong_guess_timeout_seconds",
        f"Set to {minutes} minute(s).",
    )

@tree.command(name="setguesstimeout", description="Set wrong-guess cooldown")
@app_commands.guild_only()
@app_commands.describe(minutes="Cooldown minutes after a wrong guess")
async def setguesstimeout(
    interaction,
    minutes: app_commands.Range[int, 1, 1440],
):
    if not await require_admin(interaction):
        return
    set_wrong_guess_timeout(interaction, minutes)
    await interaction.response.send_message(
        f"Wrong-guess cooldown set to `{minutes}` minute(s).",
        ephemeral=True,
    )
