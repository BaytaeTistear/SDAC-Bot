import asyncio
import hashlib
import json
import io
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import traceback
import zipfile
import xml.etree.ElementTree as ET
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ModuleNotFoundError:
    from backports.zoneinfo import ZoneInfo, ZoneInfoNotFoundError

if not hasattr(asyncio, "to_thread"):
    async def _asyncio_to_thread(func, /, *args, **kwargs):
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, lambda: func(*args, **kwargs))

    asyncio.to_thread = _asyncio_to_thread
import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import TOKEN
from community_quotes import (
    find_duplicate_quote,
    normalized_quote_category,
    quote_display_text,
    quote_fingerprint,
)
from community_extensions import (
    process_webhook_outbox,
    record_safety_findings,
    safety_status,
    screen_content,
    scrub_image_metadata,
)
from database_backend import connect_database, using_postgres
from database_migrations import DATABASE_SCHEMA_VERSION, apply_database_migrations
from settings_store import (
    has_unsaved_changes,
    load_settings,
    mark_saved,
    read_settings,
    refresh_in_place,
    save_settings,
    write_settings_copy,
)
from mal_integration import (
    decrypt_mal_token,
    encrypt_mal_token,
    mal_profile_summary,
    mal_token_expiry,
    mal_token_needs_refresh,
    refresh_mal_token,
)
from anilist_integration import (
    anilist_profile_summary,
    anilist_token_expired,
    decrypt_anilist_token,
)
from observability import capture_exception, init_sentry
from reaction_roles import (
    apply_component_role_selection,
    handle_reaction_role_event,
)
from levels import (
    LEADERBOARD_SIZE,
    MAX_LEVEL,
    NAMED_CARD_COLORS,
    card_background,
    card_color_for,
    change_member_xp,
    clean_color,
    describe_xp_change,
    ensure_levels_schema,
    format_minutes,
    level_progress,
    level_settings,
    member_rank,
    member_row,
    progress_bar,
    register_level_listeners,
    render_rank_card,
    set_card_color,
    shown_streak,
    streak_leaderboards,
    xp_leaderboard,
    xp_member_count,
)
from sana_services import SERVICE_LABELS, default_features, service_for_command
from event_log import (
    EVENT_LOG_CONFIG_KEY,
    MEMBERS_INTENT_WARNING,
    ensure_event_log_schema,
    members_intent_status,
    prune_event_log,
    register_event_log_listeners,
    event_label,
    start_with_members_fallback,
)
from sana_bot_health import classify_discord_error, safe_record as record_bot_problem_with, watch_discord_rate_limits
from mod_alerts import (
    SUGGESTED_ALERTS,
    alert_embed,
    alert_groups,
    can_get_alerts,
    get_alert_choices,
    set_alert_choices,
    site_moderator_ids,
)
from sana_automations import register_automation_listeners
from sana_moderator import register_essentials
from sana_plugin_bot import register_plugins
from sana_plugins import ALWAYS_ON, PLUGINS, command_is_off  # noqa: F401  (used by the parts of the bot)
from mod_actions import (
    ACTION_TYPES as MOD_ACTION_TYPES,
    ACTIONS_WITH_LENGTH as MOD_ACTIONS_WITH_LENGTH,
    MAX_LENGTH_TEXT as MOD_ACTION_MAX_LENGTH_TEXT,
    MAX_REASON as MOD_ACTION_MAX_REASON,
    action_label as mod_action_label,
    earlier_actions as earlier_mod_actions,
    record_action as record_mod_action,
    repeat_warning as mod_action_repeat_warning,
)


BASE_DIR = Path(__file__).resolve().parent


def load_bot_part(filename):
    """Run one of bot.py's part files here, as if its code were written at this
    spot. bot.py is split into several files (bot_menus.py, bot_core.py and so
    on) so each one stays a manageable size; the parts share bot.py's names
    exactly as they did before the split."""
    path = BASE_DIR / filename
    code = compile(path.read_text(encoding="utf-8"), str(path), "exec")
    exec(code, globals())
CONFIG_FILE = Path(os.getenv("SDAC_CONFIG_FILE", BASE_DIR / "config.json"))
DB_FILE = Path(os.getenv("SDAC_DB_FILE", BASE_DIR / "sdac.db"))
MEDIA_DIR = Path(os.getenv("SDAC_MEDIA_DIR", BASE_DIR / "media"))
BACKUP_DIR = Path(os.getenv("SDAC_BACKUP_DIR", BASE_DIR / "backups"))
BOT_STATUS_FILE = Path(os.getenv("SDAC_BOT_STATUS_FILE", BASE_DIR / "bot_status.json"))
ORIGINAL_REPO = os.getenv("SDAC_UPSTREAM_GITHUB_REPO", "BaytaeTistear/SDAC-Bot")
RELEASE_REPO = os.getenv("SDAC_GITHUB_REPO", ORIGINAL_REPO)
BOT_INSTANCE_ID = (
    os.getenv("SDAC_INSTANCE_ID")
    or f"{socket.gethostname()}:{hashlib.sha1(str(BASE_DIR).encode('utf-8')).hexdigest()[:8]}"
)
BACKUP_KEEP_COUNT = 30
SCHEMA_VERSION = DATABASE_SCHEMA_VERSION
ENABLE_ANIME_COMMANDS = os.getenv("SANA_ENABLE_ANIME_COMMANDS", os.getenv("SDAC_ENABLE_ANIME_COMMANDS", "1")).strip().casefold() not in {"0", "false", "no", "off"}
SIMPLIFIED_SLASH_COMMANDS = os.getenv("SANA_SIMPLIFIED_COMMANDS", os.getenv("SDAC_SIMPLIFIED_COMMANDS", "1")).strip().casefold() not in {"0", "false", "no", "off"}
CORE_SLASH_COMMANDS = {"sana", "submit", "mysubmissions", "guess", "hint", "createevent", "createmeetup", "eventlog", "modalerts", "modlog", "rank", "leaderboard", "xp", "rankcolor", "mod", "achievements", "repairpermissions"} | {name.split()[0] for item in PLUGINS.values() for name in item.commands}
GUILD_FAST_SLASH_COMMANDS = ("createevent", "createmeetup")
GUILD_FAST_COMMAND_OBJECTS = {}
PROJECT_GITHUB_URL = f"https://github.com/{ORIGINAL_REPO}"
PROJECT_WIKI_URL = f"{PROJECT_GITHUB_URL}/wiki"
DASHBOARD_BASE_URL = (
    os.getenv("SANA_PUBLIC_URL")
    or os.getenv("SDAC_PUBLIC_URL")
    or os.getenv("SANA_DASHBOARD_URL")
    or os.getenv("SDAC_DASHBOARD_URL")
    or "https://sanachan.bot.nu"
).rstrip("/")
if DASHBOARD_BASE_URL == "https://freethefuishies.us.to":
    DASHBOARD_BASE_URL = "https://sanachan.bot.nu"
COMMAND_ALIAS_PATTERN = re.compile(r"^[a-z0-9_-]{1,32}$")
COMMAND_ALIAS_RESERVED = CORE_SLASH_COMMANDS | {"commands", "admincommands", "setup"}

ALLOWED_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".mp4", ".mov", ".webm", ".mkv",
    ".mp3", ".wav", ".ogg", ".flac", ".m4a",
}

USER_COOLDOWN_SECONDS = 30
CATEGORY_COOLDOWN_SECONDS = 5
PUBLIC_CACHE_SECONDS = 45
WEEKDAY_NAMES = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
WEEKDAY_CHOICES = [
    app_commands.Choice(name=name.title(), value=name)
    for name in WEEKDAY_NAMES
]

init_sentry("sdac-bot")

from bot_constants import (  # noqa: F401  (moved out of this file; still used here)
    DEFAULT_CONFIG,
    ANIME_ACTIVITY_CATALOG,
    SETUP_PRESETS,
    REQUIRED_TABLES,
    NOTIFICATION_EVENT_LABELS,
    ADMIN_COMMAND_HELP,
    BACKUP_PROVIDER_GUIDES,
    SDAC_SUBMENUS,
    SDAC_SUBMENU_DETAILS,
    BACKUP_EXPORT_TABLES,
)


# Every service a server can switch on or off (see sana_services.py).
DEFAULT_FEATURES = default_features()

DEFAULT_GUILD_EXTERNAL_BACKUP = {
    "enabled": False,
    "provider": "rclone",
    "remote": "",
    "public_base_url": "",
    "include_media": True,
    "include_database_export": True,
    "zip_backups": True,
    "delete_local_media_after_success": False,
    "last_success_at": "",
    "last_status": "",
    "last_details": "",
    "last_archive_path": "",
}

DEFAULT_GUILD_CONFIG = {
    "guild_name": "",
    "brand_name": "",
    "brand_accent": "#7c9cff",
    "brand_logo_url": "",
    "bot_nickname": "",
    "bot_access_disabled": False,
    "bot_access_contact": "",
    "bot_access_reason": "",
    "command_alias": "",
    "setup_preset": "",
    "admin_role_ids": [],
    "submit_channel": None,
    "submit_channel_notice_channel": None,
    "submit_channel_notice_message": None,
    "daily_top_channel": None,
    "daily_top_time_utc": "00:00",
    "weekly_top_day": "sunday",
    "guessing_channel": None,
    "game_summary_channel": None,
    "error_channel": None,
    "event_log_channel": None,
    "quote_channel": None,
    "quote_time_local": "09:00",
    "timezone": "UTC",
    "approval_enabled": False,
    "approval_channel": None,
    "emergency_paused": False,
    "emergency_reason": "",
    "limits": {
        "max_file_bytes": 0,
        "max_total_bytes": 0,
        "monthly_submission_limit": 0,
        "active_game_limit": 0,
        "storage_limit_bytes": 0,
    },
    "moderation": {
        "blocked_words": [],
        "allowed_media_types": ["image", "video", "audio"],
        "require_approval_for_new_users": False,
        "new_user_days": 7,
        "spoiler_requires_approval": False,
        "duplicate_requires_approval": True,
        "spam_burst_count": 5,
        "spam_burst_window_minutes": 10,
        "spam_review_threshold": 40,
    },
    "game_settings": {
        "reuse_cooldown_days": 30,
        "default_auto_hint_minutes": 0,
        "default_difficulty": "normal",
    },
    "public_stats_enabled": True,
    "external_backup": DEFAULT_GUILD_EXTERNAL_BACKUP,
    "notification_digest": {
        "enabled": False,
        "frequency": "weekly",
        "channel_id": None,
    },
    "categories": {},
    "features": DEFAULT_FEATURES,
}

ANIME_ACTIVITY_RETIREMENT_NOTE = "Experimental anime activity idea; it may be changed or deleted in a future release."


BOT_INVITE_PERMISSIONS = "9074528087232"
# Numbers Sana's invite links used before (274878221376 before 4.5.6,
# 277025778880 before 4.6.1, which had no Manage Roles, and 277294214336 in
# 4.6.1, which had no Change Nickname, and 277361323200 before 4.9.0, which had
# no Create or Manage Expressions). .env files copied from an old example still
# hold them, so they are treated as "not set".
OLD_BOT_INVITE_PERMISSIONS = {"274878221376", "277025778880", "277294214336", "277361323200"}


def bot_invite_permissions():
    value = os.getenv("SDAC_BOT_PERMISSIONS", "").strip()
    if not value or value in OLD_BOT_INVITE_PERMISSIONS:
        return BOT_INVITE_PERMISSIONS
    return value


def anime_activity_catalog_lines(include_note=True):
    lines = []
    if include_note:
        lines.append(ANIME_ACTIVITY_RETIREMENT_NOTE)
    for group in ANIME_ACTIVITY_CATALOG:
        lines.append(f"**{group['category']}**")
        for item in group["items"]:
            key = anime_activity_key(item["name"])
            lines.append(f"- `{key}` - {item['name']}: {item['summary']} Note: {ANIME_ACTIVITY_RETIREMENT_NOTE}")
    return lines


def anime_activity_catalog_count():
    return sum(len(group["items"]) for group in ANIME_ACTIVITY_CATALOG)


def anime_activity_key(name):
    key = re.sub(r"[^a-z0-9]+", "-", str(name or "").casefold()).strip("-")
    aliases = {
        "guess-the-anime-from-a-screenshot": "screenshot-guess",
        "guess-the-character-from-a-cropped-image": "character-guess",
        "guess-the-opening-or-ending": "op-ed-guess",
        "guess-the-anime-from-a-quote": "quote-guess",
        "guess-the-studio": "studio-guess",
        "guess-the-episode-or-arc": "episode-arc-guess",
        "anime-of-the-week-month-voting": "anime-vote",
        "seasonal-watchlist-polls": "seasonal-watchlist",
        "best-character-tournament-brackets": "character-bracket",
        "opening-song-tournament": "opening-tournament",
        "screenshot-theme-contests": "screenshot-contest",
        "watch-party-rsvp-and-reminders": "watch-party",
        "user-anime-favorites-list": "favorites-profile",
        "currently-watching-status": "watching-status",
        "server-anime-leaderboard": "anime-leaderboard",
        "anime-badges": "anime-badges",
        "spoiler-tagged-submission-categories": "spoiler-categories",
        "anime-spoiler-warning-presets": "spoiler-warning",
        "nsfw-ecchi-category-controls": "sensitive-category-controls",
        "per-anime-channels-or-categories": "anime-channels",
        "anime-challenge-library": "challenge-library",
        "daily-anime-challenge": "daily-challenge",
        "correct-guess-streaks": "guess-streaks",
        "team-based-guessing-games": "team-guessing",
        "who-said-it-quote-mode": "who-said-it",
        "wrong-answers-only-poll-mode": "wrong-answers",
        "auto-generated-hint-ladder": "hint-ladder",
    }
    return aliases.get(key, key)


def anime_activity_templates():
    templates = []
    for group in ANIME_ACTIVITY_CATALOG:
        for item in group["items"]:
            key = anime_activity_key(item["name"])
            templates.append({
                "key": key,
                "category": group["category"],
                "name": item["name"],
                "summary": item["summary"],
                "warning": ANIME_ACTIVITY_RETIREMENT_NOTE,
            })
    return templates


def find_anime_activity(value):
    wanted = re.sub(r"\s+", "-", str(value or "").strip().casefold())
    if not wanted:
        return None
    for template in anime_activity_templates():
        candidates = {
            template["key"].casefold(),
            template["name"].casefold(),
            re.sub(r"\s+", "-", template["name"].casefold()),
        }
        if wanted in candidates:
            return template
    return None
FEATURE_LABELS = dict(SERVICE_LABELS)

FEATURE_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in FEATURE_LABELS.items()
]

LIMIT_LABELS = {
    "max_file_mb": "Max File MB",
    "max_total_mb": "Max Submission Total MB",
    "monthly_submissions": "Monthly Submissions",
    "active_games": "Active Games",
    "storage_mb": "Storage MB",
}

LIMIT_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in LIMIT_LABELS.items()
]




NOTIFICATION_EVENT_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in NOTIFICATION_EVENT_LABELS.items()
]

USER_COMMAND_HELP = [
    ("/sana", "Open the guided Sana-Chan control center."),
    ("/commands", "Show the public Sana-Chan command list."),
    ("/submit", "Start a guided media submission."),
    ("/categories", "Show configured categories and basic server setup."),
    ("/guess guess", "Guess the active game answer in the current channel."),
    ("/hint", "Show this channel's revealed game hint."),
]

USER_COMMAND_GROUPS = {
    "All User Commands": USER_COMMAND_HELP,
    "Submissions": [
        ("/submit", "Start a guided media submission."),
        ("/categories", "Show configured categories and basic server setup."),
    ],
    "Guessing Games": [
        ("/guess guess", "Guess the active game answer in the current channel."),
        ("/hint", "Show this channel's revealed game hint."),
    ],
}

if ENABLE_ANIME_COMMANDS:
    USER_COMMAND_HELP[2:2] = [
        ("/animeactivities", "Show experimental anime activity ideas."),
        ("/animeprofile", "Save your experimental anime favorites/watching profile."),
        ("/animeprofileview", "View an experimental anime profile."),
        ("/animeleaderboard", "Show the experimental anime community leaderboard."),
    ]
    USER_COMMAND_GROUPS["Anime Activities"] = [
        ("/animeactivities", "Show experimental anime game and community activity ideas."),
        ("/animeevent activity #channel details", "Post an experimental anime activity prompt."),
        ("/animechallenge mode prompt answer hint", "Create an experimental anime guessing library item."),
    ]


ADMIN_COMMAND_GROUPS = {
    "All Admin Commands": ADMIN_COMMAND_HELP,
    "Setup": [
        ("/setup", "Open the guided Discord setup wizard."),
        ("/setupstatus", "Show setup progress."),
        ("/setupchecklist", "Show the admin setup and production checklist."),
        ("/setuptest", "Run setup checks."),
        ("/diagnose", "Run setup and runtime diagnostics."),
        ("/repository", "Show the configured user/fork repo and original repo."),
        ("/settings", "Show Sana-Chan bot settings."),
        ("/setfeature feature enabled", "Enable or disable a feature."),
    ],
    "Channels": [
        ("/setsubmit #channel", "Set the submission channel."),
        ("/clearsubmit", "Clear the submission channel."),
        ("/setcategory category #channel", "Create or update a repost category."),
        ("/editcategory oldname newname #channel", "Rename or move a category."),
        ("/deletecategory category", "Delete a category."),
        ("/setweeklychannel #channel", "Set weekly top channel."),
        ("/clearweeklychannel", "Clear weekly top channel."),
        ("/setgamesummarychannel #channel", "Set game summary channel."),
        ("/seterrorchannel #channel", "Set error notification channel."),
    ],
    "Permissions": [
        ("/checkpermissions", "Check bot permissions in configured channels."),
        ("/repairpermissions", "Check every channel and see how to fix access."),
        ("/setadminrole @role", "Allow a role to manage Sana-Chan."),
        ("/removeadminrole @role", "Remove a Sana-Chan admin role."),
    ],
    "Games": [
        ("/startgame #channel answer media text category hint auto_hint_minutes", "Start a guessing game."),
        ("/startlibrarygame #channel item_id category random_item", "Start a saved library game."),
        ("/schedulegame #channel start_time ...", "Schedule a saved library game."),
        ("/scheduledgames", "List queued and running scheduled games."),
        ("/cancelscheduledgame id", "Cancel a queued scheduled game."),
        ("/activegame", "Show active game details including the answer."),
        ("/correct", "Reveal and close the active game."),
        ("/cancelgame", "Cancel the active game."),
        ("/sethint hint", "Reveal a manual hint."),
        ("/revealhint", "Reveal the next generated hint."),
        ("/setgamesettings ...", "Set default guessing-game controls."),
    ],
    "Moderation": [
        ("/setmoderation ...", "Set moderation controls."),
        ("/removesubmission id reason_preset reason", "Remove a submission with an audit reason."),
        ("/submissioninfo id", "Show submission details."),
        ("/reasonpresets", "Show standard admin action reasons."),
        ("/sanapause paused reason", "Pause or resume Sana-Chan activity."),
    ],
    "Backups": [
        ("/backupguide provider", "Show setup steps for a backup provider."),
        ("/backupsetup provider remote ...", "Configure backups from Discord."),
        ("/backupnow upload", "Create a zip backup and optionally upload it."),
        ("/backupstatus", "Show backup settings and prerequisites."),
        ("/setserverbackup ...", "Set per-server external backup target."),
        ("/serverbackupstatus", "Show this server's backup settings."),
        ("/supportbundle", "Create a small diagnostic bundle."),
    ],
    "Notifications": [
        ("/setnotification event #channel enabled", "Route admin alerts."),
        ("/setdigest enabled frequency #channel", "Configure admin notification digest."),
        ("/setweeklyday day", "Set weekly top posting day."),
        ("/setweeklytime hour minute", "Set weekly top posting time."),
        ("/settimezone timezone", "Set this server's timezone."),
        ("/setbranding name accent logo_url", "Set dashboard branding."),
    ],
}


BACKUP_PROVIDER_CHOICES = [
    app_commands.Choice(name=guide["label"], value=key)
    for key, guide in BACKUP_PROVIDER_GUIDES.items()
]

MODERATION_REASON_PRESETS = {
    "spam": "Spam or automated abuse",
    "wrong_category": "Wrong category",
    "duplicate": "Duplicate submission",
    "unsafe_media": "Unsafe or disallowed media",
    "user_request": "Removed by user request",
    "copyright": "Copyright or ownership concern",
    "other": "Other admin decision",
}

REASON_PRESET_CHOICES = [
    app_commands.Choice(name=label, value=key)
    for key, label in MODERATION_REASON_PRESETS.items()
]


load_bot_part("bot_menus.py")


load_bot_part("bot_core.py")




intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.polls = True
# Server Members is a privileged intent. If the Developer Portal has not allowed
# it, main() logs MEMBERS_INTENT_WARNING and reconnects without it.
intents.members = True
intents.moderation = True
intents.invites = True
# Also privileged, and only needed for the "Role while streaming" option.
intents.presences = os.getenv("SANA_PRESENCE_INTENT", "").strip() == "1"

bot = commands.Bot(command_prefix="!sdac ", intents=intents, max_messages=5000)
tree = bot.tree
bot.event_logger = register_event_log_listeners(bot, {
    "database": lambda: database(),
    "get_guild_config": lambda guild_id, create=False: get_guild_config(guild_id, create=create),
    "capture_exception": lambda error: capture_exception(error),
})
bot.level_tracker = register_level_listeners(bot, {
    "database": lambda: database(),
    "get_guild_config": lambda guild_id, create=False: get_guild_config(guild_id, create=create),
    "guild_now": lambda guild_config: guild_now(guild_config),
    "capture_exception": lambda error: capture_exception(error),
    "dashboard_url": DASHBOARD_BASE_URL,
})
hub_deps = {
    "database": lambda: database(),
    "get_guild_config": lambda guild_id: get_guild_config(guild_id, create=False),
    "feature_enabled": lambda guild_config, feature: feature_enabled(guild_config, feature),
    "is_submission_message": lambda message: is_configured_submission_channel(message),
    "record_problem": lambda guild_id, channel_id, action, details: record_bot_problem(
        "error", guild_id=guild_id, channel_id=channel_id, action=action, details=details,
    ),
    "level_tracker": lambda: bot.level_tracker,
    "guild_now": lambda guild_config: guild_now(guild_config),
    "dashboard_url": DASHBOARD_BASE_URL,
}
bot.automations = register_automation_listeners(bot, hub_deps)
register_essentials(bot, tree, hub_deps)
register_plugins(bot, tree, hub_deps)
members_intent_warning_sent = False


@bot.event
async def on_raw_poll_vote_add(payload):
    await record_community_rsvp_poll_vote(payload, added=True)


@bot.event
async def on_raw_poll_vote_remove(payload):
    await record_community_rsvp_poll_vote(payload, added=False)


def optional_tree_command(enabled, *args, **kwargs):
    if enabled:
        return tree.command(*args, **kwargs)

    def decorator(func):
        return func

    return decorator
user_cooldowns = {}
category_cooldowns = {}
command_cooldowns = {}
LOW_COST_COMMAND_COOLDOWNS = {
    "admincommands": 5,
    "backupstatus": 30,
    "categories": 10,
    "commands": 5,
    "leaderboard": 10,
    "privacy": 10,
    "rank": 5,
    "repository": 30,
    "season": 5,
    "serverbackupstatus": 30,
    "setupstatus": 20,
}
if ENABLE_ANIME_COMMANDS:
    LOW_COST_COMMAND_COOLDOWNS.update({
        "animeactivities": 10,
        "animeleaderboard": 15,
        "animeprofile": 5,
    })
active_submission_sessions = set()
slash_commands_synced = False
persistent_views_registered = False
last_backup_date = None
last_storage_warning_date = None
last_permission_drift_date = {}
last_optimization_maintenance_date = None


load_bot_part("bot_command_helpers.py")


load_bot_part("bot_setup_wizard.py")


load_bot_part("bot_admin_commands.py")


load_bot_part("bot_community_commands.py")


load_bot_part("bot_level_commands.py")


load_bot_part("bot_server_commands.py")


load_bot_part("bot_submit_commands.py")


load_bot_part("bot_game_commands.py")


load_bot_part("bot_scheduled_posts.py")




def prune_simplified_slash_commands():
    if not SIMPLIFIED_SLASH_COMMANDS:
        return []
    removed = []
    for command in list(tree.get_commands()):
        if command.name in CORE_SLASH_COMMANDS:
            continue
        tree.remove_command(command.name)
        removed.append(command.name)
    return sorted(removed)


async def sdac_alias_callback(interaction):
    is_admin = admin_only(interaction)
    await interaction.response.send_message(
        sdac_hub_content(is_admin),
        view=SDACHubView(is_admin),
        ephemeral=True,
    )


def build_sdac_alias_command(alias):
    return app_commands.Command(
        name=alias,
        description="Open this server's Sana-Chan control center",
        callback=sdac_alias_callback,
    )


async def sync_guild_slash_commands(guild):
    discord_guild = discord.Object(id=guild.id)
    guild_config = get_guild_config(guild.id, create=False)
    alias = validate_command_alias(guild_config.get("command_alias"))
    for command in list(tree.get_commands(guild=discord_guild)):
        tree.remove_command(command.name, guild=discord_guild)
    # Bot Maker commands go first, so Sana's own win if a name is ever the same.
    custom_signature = bot.automations.slash_signature(guild.id)
    for command in bot.automations.build_commands(guild.id):
        tree.add_command(command, guild=discord_guild, override=True)
    if alias:
        tree.add_command(build_sdac_alias_command(alias), guild=discord_guild, override=True)
    for command_name in GUILD_FAST_SLASH_COMMANDS:
        command = GUILD_FAST_COMMAND_OBJECTS.get(command_name) or tree.get_command(command_name)
        if command is not None:
            GUILD_FAST_COMMAND_OBJECTS[command_name] = command
            tree.add_command(command, guild=discord_guild, override=True)
    synced_guild = await tree.sync(guild=discord_guild)
    bot.automations.mark_synced(guild.id, custom_signature)
    guild_command_names = ", ".join(sorted(command.name for command in synced_guild))
    print(
        f"Synced {len(synced_guild)} slash commands to "
        f"{guild.name} ({guild.id}): {guild_command_names}",
        flush=True,
    )
    return synced_guild


async def sync_public_and_guild_slash_commands(guild):
    synced_guild = await sync_guild_slash_commands(guild)
    for command_name in GUILD_FAST_SLASH_COMMANDS:
        tree.remove_command(command_name)
    synced_global = await tree.sync()
    global_command_names = ", ".join(sorted(command.name for command in synced_global))
    print(
        f"Published {len(synced_global)} global slash commands: {global_command_names}",
        flush=True,
    )
    return synced_global, synced_guild


async def sync_slash_commands():
    global slash_commands_synced
    if slash_commands_synced:
        print("Slash commands already synced for this process.", flush=True)
        return

    local_names = ", ".join(sorted(command.name for command in tree.get_commands()))
    print(f"Local slash commands registered: {local_names}", flush=True)

    for guild in bot.guilds:
        await sync_guild_slash_commands(guild)
    for command_name in GUILD_FAST_SLASH_COMMANDS:
        tree.remove_command(command_name)
    synced_global = await tree.sync()
    command_names = ", ".join(sorted(command.name for command in synced_global))
    print(
        f"Synced {len(synced_global)} global slash commands: {command_names}",
        flush=True,
    )

    slash_commands_synced = True
    write_bot_status("slash_sync")


async def warn_if_members_intent_missing():
    global members_intent_warning_sent
    if members_intent_status(bot) or members_intent_warning_sent:
        return
    members_intent_warning_sent = True
    print(MEMBERS_INTENT_WARNING, flush=True)
    try:
        await send_system_error_notification(MEMBERS_INTENT_WARNING, "system_errors")
    except Exception as error:
        print(f"Could not send members intent warning: {error}", flush=True)


@bot.event
async def on_ready():
    global persistent_views_registered
    print(f"on_ready fired for {bot.user}. Starting slash command sync.", flush=True)
    if not persistent_views_registered:
        bot.add_view(VoteView())
        bot.add_view(ApprovalView())
        persistent_views_registered = True
    migrate_legacy_config()
    refresh_known_guilds()
    # A new connection starts with no status, so it has to be set again.
    bot.automations.presence = None
    try:
        await bot.automations.refresh()
    except Exception as error:
        capture_exception(error)
        print(f"Could not load Bot Maker commands: {error}", flush=True)
    try:
        await sync_slash_commands()
    except Exception as error:
        print(f"Slash command sync failed: {error}", flush=True)
        for guild in bot.guilds:
            await send_error_notification(
                guild.id,
                f"Slash command sync failed: `{error}`",
                "system_errors",
            )
    if not settings_refresh_scheduler.is_running():
        settings_refresh_scheduler.start()
    if not weekly_top_scheduler.is_running():
        weekly_top_scheduler.start()
    if not daily_quote_scheduler.is_running():
        daily_quote_scheduler.start()
    if not webhook_delivery_scheduler.is_running():
        webhook_delivery_scheduler.start()
    if not backup_scheduler.is_running():
        backup_scheduler.start()
    if not restore_test_scheduler.is_running():
        restore_test_scheduler.start()
    if not guess_summary_scheduler.is_running():
        guess_summary_scheduler.start()
    if not guess_hint_scheduler.is_running():
        guess_hint_scheduler.start()
    if not scheduled_games_scheduler.is_running():
        scheduled_games_scheduler.start()
    if not community_announcement_repeat_scheduler.is_running():
        community_announcement_repeat_scheduler.start()
    if not monthly_leaderboard_scheduler.is_running():
        monthly_leaderboard_scheduler.start()
    if not cleanup_scheduler.is_running():
        cleanup_scheduler.start()
    if not optimization_maintenance_scheduler.is_running():
        optimization_maintenance_scheduler.start()
    if not storage_warning_scheduler.is_running():
        storage_warning_scheduler.start()
    if not permission_drift_scheduler.is_running():
        permission_drift_scheduler.start()
    if not official_release_announcement_scheduler.is_running():
        official_release_announcement_scheduler.start()
    if not bot_status_scheduler.is_running():
        bot_status_scheduler.start()
    if not automations_scheduler.is_running():
        automations_scheduler.start()
    if not essentials_scheduler.is_running():
        essentials_scheduler.start()
    if not plugins_scheduler.is_running():
        plugins_scheduler.start()
    if not plugins_slow_scheduler.is_running():
        plugins_slow_scheduler.start()
    if not levels_scheduler.is_running():
        levels_scheduler.start()
    if not levels_voice_xp.is_running():
        levels_voice_xp.start()
    await warn_if_members_intent_missing()
    write_bot_status("ready")
    print(f"Logged in as {bot.user}", flush=True)
    print(f"Using database: {DB_FILE}", flush=True)
    print(f"Settings: stored in the database (read-only copy at {CONFIG_FILE})", flush=True)


@bot.event
async def on_message(message):
    if message.author.bot or message.guild is None:
        return
    if not is_configured_submission_channel(message):
        return
    if message_is_active_submission_payload(message):
        return

    content = (message.content or "").strip().casefold()
    if content == "/submit" or content.startswith("/submit "):
        return

    deleted, delete_error = await delete_source_message(message)
    if not deleted:
        await send_error_notification(
            message.guild.id,
            (
                "Sana could not clean a non-submission message in "
                f"{message.channel.mention}: `{delete_error}`"
            ),
            "submit_channel_cleanup_failed",
        )


def store_quote_reaction_vote(message_id, user_id, vote, remove=False):
    """Record a 👍/👎 on a daily quote (runs in a worker thread)."""
    with database() as connection:
        quote = connection.execute(
            """SELECT q.id, q.submitter_user_id FROM community_quote_daily_runs r JOIN community_quotes q ON q.id = r.quote_id WHERE r.message_id = ? LIMIT 1""",
            (str(message_id),),
        ).fetchone()
        if not quote or str(quote["submitter_user_id"] or "") == str(user_id):
            return
        if remove:
            connection.execute("DELETE FROM community_quote_votes WHERE quote_id = ? AND user_id = ? AND vote = ?", (int(quote["id"]), str(user_id), vote))
            return
        now = utc_now_iso()
        existing = connection.execute("SELECT vote FROM community_quote_votes WHERE quote_id = ? AND user_id = ?", (int(quote["id"]), str(user_id))).fetchone()
        if existing:
            connection.execute("UPDATE community_quote_votes SET vote = ?, updated_at = ? WHERE quote_id = ? AND user_id = ?", (vote, now, int(quote["id"]), str(user_id)))
        else:
            connection.execute("INSERT INTO community_quote_votes (quote_id,user_id,vote,created_at,updated_at) VALUES (?,?,?,?,?)", (int(quote["id"]), str(user_id), vote, now, now))


async def update_quote_reaction_vote(payload, remove=False):
    if bot.user and payload.user_id == bot.user.id:
        return
    vote = {"👍": 1, "👎": -1}.get(str(payload.emoji))
    if vote is None:
        return
    await asyncio.to_thread(store_quote_reaction_vote, payload.message_id, payload.user_id, vote, remove)


def reaction_roles_enabled(guild_id):
    if not guild_id:
        return False
    return feature_enabled(get_guild_config(guild_id, create=False), "reaction_roles")


@bot.event
async def on_raw_reaction_add(payload):
    await update_quote_reaction_vote(payload)
    if reaction_roles_enabled(payload.guild_id):
        await handle_reaction_role_event(payload, bot, database)


@bot.event
async def on_interaction(interaction):
    """Handle dashboard-created role buttons and dropdowns without per-message views."""
    if interaction.type != discord.InteractionType.component:
        return
    data = interaction.data or {}
    custom_id = str(data.get("custom_id", ""))
    if custom_id.startswith("sana_rr:"):
        if not reaction_roles_enabled(interaction.guild_id):
            await interaction.response.send_message(service_off_message("reaction_roles"), ephemeral=True)
            return
        if custom_id == "sana_rr:dropdown":
            role_ids = data.get("values", [])
        else:
            role_ids = [custom_id.partition(":")[2]]
        await apply_component_role_selection(interaction, role_ids, database)


@bot.event
async def on_raw_reaction_remove(payload):
    await update_quote_reaction_vote(payload, remove=True)
    if reaction_roles_enabled(payload.guild_id):
        await handle_reaction_role_event(payload, bot, database, remove=True)


@bot.event
async def on_error(event_method, *args, **kwargs):
    capture_exception(Exception(f"Unhandled bot event error: {event_method}"))
    formatted = traceback.format_exc().strip()
    message = formatted[-1500:] if formatted else "Unknown bot event error."
    print(f"Unhandled event error in {event_method}: {message}", flush=True)
    await send_system_error_notification(
        f"Unhandled event error in `{event_method}`:\n```{message}```",
        "system_errors",
    )


@tree.error
async def on_app_command_error(interaction, error):
    capture_exception(error)
    command_name = getattr(getattr(interaction, "command", None), "name", "unknown")
    details = traceback.format_exception_only(type(error), error)[-1].strip()[:900]
    original = getattr(error, "original", error)
    record_bot_problem(
        "permission" if isinstance(original, discord.Forbidden) else "error",
        guild_id=interaction.guild_id,
        channel_id=getattr(interaction, "channel_id", ""),
        action=f"/{command_name}",
        details=details,
    )
    user_message = (
        "Sana-Chan hit an internal error while running this command. "
        "The issue was logged for the bot owner. Try again after the bot is updated or restarted."
    )
    try:
        if interaction.response.is_done():
            await interaction.followup.send(user_message, ephemeral=True)
        else:
            await interaction.response.send_message(user_message, ephemeral=True)
    except Exception as response_error:
        print(f"Could not send command error response: {response_error}", flush=True)
    await send_system_error_notification(
        f"Slash command `{command_name}` failed for `{interaction.user}` in `{interaction.guild_id}`:\n```{details}```",
        "system_errors",
    )


@bot.event
async def on_guild_join(guild):
    guild_config = get_guild_config(guild.id)
    guild_config["guild_name"] = guild.name
    save_config(config)
    log_admin_action(
        guild.id,
        "bot_joined_guild",
        "system",
        "system",
        "guild",
        guild.id,
        "Bot joined server and initialized default config.",
    )
    try:
        await sync_guild_slash_commands(guild)
    except Exception as error:
        capture_exception(error)
        print(f"Guild command sync failed for {guild.id}: {error}", flush=True)

    welcome = (
        "**SDAC is connected.**\n"
        "An administrator can run `/sana` to walk through channels, roles, "
        "features, timezone, branding, command launcher, and the setup test from Discord. "
        "`/sana` always stays available, and setup can add a server command like `/pepo`."
    )
    candidate_channels = []
    if guild.system_channel is not None:
        candidate_channels.append(guild.system_channel)
    candidate_channels.extend(guild.text_channels)
    seen_channels = set()
    for channel in candidate_channels:
        if channel.id in seen_channels:
            continue
        seen_channels.add(channel.id)
        bot_member = guild.me
        if bot_member is None and bot.user is not None:
            bot_member = guild.get_member(bot.user.id)
        if bot_member is None:
            break
        permissions = channel.permissions_for(bot_member)
        if permissions.view_channel and permissions.send_messages:
            try:
                await channel.send(welcome)
                break
            except discord.HTTPException:
                continue
    write_bot_status("guild_join")


PRUNED_SLASH_COMMANDS = prune_simplified_slash_commands()
if PRUNED_SLASH_COMMANDS:
    print(
        "Simplified slash command mode hidden: " + ", ".join(PRUNED_SLASH_COMMANDS),
        flush=True,
    )

def main():
    startup_health_check()
    discord.utils.setup_logging()
    try:
        asyncio.run(start_with_members_fallback(
            bot,
            TOKEN,
            warn=lambda message: print(message, flush=True),
        ))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()


