import base64
import csv
import gzip
import html
import hashlib
import smtplib
import ssl
from email.message import EmailMessage
import io
import math
import os
import copy
import json
import re
import shlex
import shutil
import socket
import sqlite3
import secrets
import subprocess
import tempfile
import tarfile
import threading
import time
import zipfile
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, quote, quote_plus
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from werkzeug.security import check_password_hash, generate_password_hash
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from flask import (
    Flask,
    abort,
    g,
    jsonify,
    has_request_context,
    redirect,
    render_template_string,
    request,
    Response,
    send_from_directory,
    session,
    url_for,
)

from config import TOKEN
from community_quotes import (
    QUOTE_CATEGORIES,
    find_duplicate_quote,
    normalized_quote_category,
    quote_display_text,
    quote_fingerprint,
)
from community_extensions import (
    process_webhook_outbox,
    quote_vote_totals,
    record_revision,
    record_safety_findings,
    safety_status,
    screen_content,
    scrub_image_metadata,
)
from professional_services import (
    create_inbox_notification,
    enqueue_webhook,
    openapi_document,
    privacy_export,
    record_service_metric,
)
from mal_integration import (
    decrypt_mal_token,
    encrypt_mal_token,
    exchange_mal_code,
    mal_authorization_url,
    mal_configured,
    mal_current_user,
    mal_profile_summary,
    mal_redirect_uri,
    mal_token_expiry,
    mal_token_needs_refresh,
    new_pkce_verifier,
    refresh_mal_token,
)
from reaction_roles import canonical_reaction_role_emoji, ensure_reaction_role_schema
from sana_services import SERVICE_LABELS, default_features
from dashboard_password_reset import create_password_reset_blueprint
from settings_store import (
    SettingsDict,
    import_settings_file_once,
    load_settings,
    read_settings,
    replace_settings_from_file,
    save_settings,
    write_settings_copy,
)
from anilist_integration import (
    anilist_authorization_url,
    anilist_configured,
    anilist_current_user,
    anilist_export_payload,
    anilist_profile_summary,
    anilist_redirect_uri,
    anilist_token_expired,
    anilist_token_expiry,
    decrypt_anilist_token,
    encrypt_anilist_token,
    exchange_anilist_code,
)
from database_backend import connect_database, using_postgres
from database_migrations import DATABASE_SCHEMA_VERSION, apply_database_migrations
from dashboard_account_templates import (
    ACCOUNT_LOGIN_HTML,
    ACCOUNT_REGISTER_HTML,
    LOGIN_HTML,
)
from dashboard_admin_roles import (
    PRIMARY_OWNER_SOURCE,
    ROLE_LABELS,
    ROLE_LEVELS,
    SERVER_ROLES,
    highest_role,
    normalize_role,
    normalize_server_role,
    role_at_least,
    server_role_choices,
    summary_role,
)
from dashboard_shell_assets import (
    COLOR_MODE_HEAD_HTML,
    COLOR_MODE_TOGGLE_HTML,
    DASHBOARD_REDESIGN_STYLE,
    PWA_HEAD_HTML,
    PWA_INSTALL_HTML,
    SIDEBAR_STYLE,
)
from dashboard_sidebar import (
    admin_sidebar_html as build_admin_sidebar_html,
    admin_sidebar_links as build_admin_sidebar_links,
    admin_sidebar_sections as build_admin_sidebar_sections,
    public_sidebar_sections as build_public_sidebar_sections,
    should_render_admin_sidebar as build_should_render_admin_sidebar,
    should_render_public_sidebar as build_should_render_public_sidebar,
    sidebar_sections as build_sidebar_sections,
)
from observability import init_sentry


app = Flask(__name__)
init_sentry("sdac-dashboard")

ADMIN_KEY = os.getenv("SDAC_ADMIN_KEY", "").strip()
TURNSTILE_SITE_KEY = os.getenv("SDAC_TURNSTILE_SITE_KEY", "").strip()
TURNSTILE_SECRET_KEY = os.getenv("SDAC_TURNSTILE_SECRET_KEY", "").strip()
DISCORD_OAUTH_CLIENT_ID = (
    os.getenv("SANA_DISCORD_CLIENT_ID")
    or os.getenv("SDAC_DISCORD_CLIENT_ID")
    or os.getenv("DISCORD_CLIENT_ID")
    or os.getenv("SANA_BOT_CLIENT_ID")
    or os.getenv("SDAC_BOT_CLIENT_ID")
    or ""
)
DISCORD_OAUTH_CLIENT_SECRET = (
    os.getenv("SANA_DISCORD_CLIENT_SECRET")
    or os.getenv("SDAC_DISCORD_CLIENT_SECRET")
    or os.getenv("DISCORD_CLIENT_SECRET")
    or ""
)
DISCORD_OAUTH_REDIRECT_URI = os.getenv("SANA_OAUTH_REDIRECT_URI", os.getenv("SDAC_OAUTH_REDIRECT_URI", ""))
DISCORD_ADMINISTRATOR_PERMISSION = 0x8
APP_LOGIN_TICKET_MAX_AGE_SECONDS = 5 * 60
DEFAULT_PUBLIC_DASHBOARD_URL = "https://sanachan.bot.nu"
DEFAULT_FRIENDLY_DASHBOARD_URL = "https://sanachan.bot.nu"
KNOWN_PUBLIC_DASHBOARD_URLS = {
    DEFAULT_PUBLIC_DASHBOARD_URL,
    DEFAULT_FRIENDLY_DASHBOARD_URL,
    "http://freethefishies.us.to",
    "https://freethefishies.us.to",
}
KNOWN_PUBLIC_DASHBOARD_DOMAINS = {
    "freethefishies.us.to",
    "sanachan.bot.nu",
}
APP_LOGIN_DEEP_LINK_SCHEME = (
    os.getenv("SANA_APP_DEEP_LINK_SCHEME")
    or os.getenv("SDAC_APP_DEEP_LINK_SCHEME")
    or "sanachan"
).strip() or "sanachan"
BASE_DIR = Path(__file__).resolve().parent


BOT_INVITE_PERMISSIONS = "277361323200"
# Numbers Sana's invite links used before (274878221376 before 4.5.6,
# 277025778880 before 4.6.1, which had no Manage Roles, and 277294214336 in
# 4.6.1, which had no Change Nickname). .env files copied from an old example
# still hold them, so they are treated as "not set".
OLD_BOT_INVITE_PERMISSIONS = {"274878221376", "277025778880", "277294214336"}


def bot_invite_permissions():
    value = os.getenv("SDAC_BOT_PERMISSIONS", "").strip()
    if not value or value in OLD_BOT_INVITE_PERMISSIONS:
        return BOT_INVITE_PERMISSIONS
    return value


def load_dashboard_secret_key(base_dir=BASE_DIR):
    configured_secret = os.getenv("SDAC_SECRET_KEY", "").strip()
    if configured_secret:
        return configured_secret
    secret_file = Path(os.getenv("SDAC_SECRET_KEY_FILE", base_dir / ".sdac_secret_key"))
    try:
        if secret_file.exists():
            saved_secret = secret_file.read_text(encoding="utf-8").strip()
            if saved_secret:
                return saved_secret
        generated_secret = secrets.token_urlsafe(48)
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        secret_file.write_text(generated_secret + "\n", encoding="utf-8")
        return generated_secret
    except OSError:
        return secrets.token_urlsafe(48)


def env_int(name, default):
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return int(default)


DASHBOARD_MAX_CONTENT_LENGTH_BYTES = env_int(
    "SDAC_DASHBOARD_MAX_CONTENT_BYTES",
    env_int("SDAC_DASHBOARD_MAX_CONTENT_MB", 250) * 1024 * 1024,
)


app.secret_key = load_dashboard_secret_key()
app.config.update(
    PERMANENT_SESSION_LIFETIME=timedelta(days=int(os.getenv("SDAC_SESSION_DAYS", "30"))),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=DASHBOARD_MAX_CONTENT_LENGTH_BYTES,
)


@app.errorhandler(413)
def request_entity_too_large(error):
    size_mb = max(1, DASHBOARD_MAX_CONTENT_LENGTH_BYTES // (1024 * 1024))
    return Response(
        f"Upload is too large. The dashboard accepts requests up to {size_mb} MB. "
        "If this is below your server policy, update SDAC_DASHBOARD_MAX_CONTENT_MB "
        "and the nginx SDAC_CLIENT_MAX_BODY_SIZE setting, then restart/reload services.",
        status=413,
        mimetype="text/plain",
    )
DB_FILE = Path(os.getenv("SDAC_DB_FILE", BASE_DIR / "sdac.db"))
CONFIG_FILE = Path(os.getenv("SDAC_CONFIG_FILE", BASE_DIR / "config.json"))
MEDIA_DIR = Path(os.getenv("SDAC_MEDIA_DIR", BASE_DIR / "media")).resolve()
MEDIA_QUARANTINE_DIR = Path(
    os.getenv("SDAC_MEDIA_QUARANTINE_DIR", BASE_DIR / "media_quarantine")
).resolve()
BACKUP_DIR = Path(os.getenv("SDAC_BACKUP_DIR", BASE_DIR / "backups"))
IMPORT_JOB_DIR = Path(os.getenv("SDAC_IMPORT_JOB_DIR", BASE_DIR / "import_jobs"))
BOT_STATUS_FILE = Path(os.getenv("SDAC_BOT_STATUS_FILE", BASE_DIR / "bot_status.json"))
BACKUP_KEEP_COUNT = 30
CONFIG_BACKUP_KEEP_COUNT = 30
SCHEMA_VERSION = DATABASE_SCHEMA_VERSION
PAGE_SIZE = 20
CACHE_TTL_SECONDS = 45
PUBLIC_PAGE_CACHE = {}
TTL_CACHE = {}
LOGIN_ATTEMPTS = {}
NOTIFICATION_THROTTLES = {}
LOGIN_WINDOW_SECONDS = 300
LOGIN_MAX_ATTEMPTS = 5
APP_STARTED_AT = datetime.now(timezone.utc)
WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
ALLOWED_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".mp4", ".mov", ".webm", ".mkv",
    ".mp3", ".wav", ".ogg", ".flac", ".m4a",
}
DEFAULT_LIMITS = {
    "max_file_bytes": 25 * 1024 * 1024,
    "max_total_bytes": 50 * 1024 * 1024,
    "max_text_length": 1500,
    "wrong_guess_timeout_seconds": 600,
    "submission_user_cooldown_seconds": 30,
    "submission_category_cooldown_seconds": 5,
    "guess_command_cooldown_seconds": 2,
    "admin_action_cooldown_seconds": 1,
    "rate_limit_retention_days": 30,
    "orphan_media_cleanup_enabled": True,
    "audit_retention_days": 365,
    "pending_submission_retention_hours": 48,
    "media_warning_bytes": 5 * 1024 * 1024 * 1024,
    "database_warning_bytes": 512 * 1024 * 1024,
    "restore_test_enabled": True,
    "restore_test_weekday": "sunday",
    "restore_test_time_utc": "03:30",
    "restore_drill_enabled": True,
    "monthly_digest_enabled": True,
    "two_admin_approval_enabled": False,
    "monthly_submission_limit_per_guild": 0,
    "active_game_limit_per_guild": 0,
    "guild_storage_limit_bytes": 0,
    "offsite_backup_warning_hours": 72,
    "local_original_retention_days": 30,
    "thumbnail_max_dimension": 640,
    "image_compression_enabled": True,
    "image_compression_quality": 85,
    "thumbnail_pregeneration_enabled": True,
    "database_maintenance_enabled": True,
    "archive_full_history_after_months": 18,
    "spam_review_threshold": 40,
    "spam_burst_count": 5,
    "spam_burst_window_minutes": 10,
}

DEFAULT_OFFSITE_BACKUP = {
    "provider": "",
    "remote": "",
    "last_success_at": "",
    "last_status": "",
    "last_details": "",
}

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

ANIME_ACTIVITY_RETIREMENT_NOTE = "Experimental anime activity idea; it may be changed or deleted in a future release."

ANIME_ACTIVITY_CATALOG = [
    {
        "category": "Guessing Games",
        "items": [
            {"name": "Guess the anime from a screenshot", "summary": "Players identify the show from an uploaded scene or still frame."},
            {"name": "Guess the character from a cropped image", "summary": "Admins post a cropped face, outfit, silhouette, or prop and players guess the character."},
            {"name": "Guess the opening or ending", "summary": "Players identify an OP or ED from a short audio/video clip or clue."},
            {"name": "Guess the anime from a quote", "summary": "Players identify the anime, character, or both from a quote prompt."},
            {"name": "Guess the studio", "summary": "Players guess the animation studio from a title, screenshot, or production clue."},
            {"name": "Guess the episode or arc", "summary": "Players identify the episode, season, or story arc from an image or clue."},
        ],
    },
    {
        "category": "Community Events",
        "items": [
            {"name": "Anime of the week/month voting", "summary": "Run recurring polls where the server picks a featured anime."},
            {"name": "Seasonal watchlist polls", "summary": "Let members vote on currently airing shows to watch or follow together."},
            {"name": "Best character tournament brackets", "summary": "Bracket-style polls for favorite characters, ships, villains, or mascots."},
            {"name": "Opening song tournament", "summary": "Poll bracket for OPs, EDs, insert songs, or soundtrack tracks."},
            {"name": "Screenshot theme contests", "summary": "Theme-based submissions like best fight scene, coziest scene, or funniest face."},
            {"name": "Watch party RSVP and reminders", "summary": "Collect signups and remind members about anime watch parties."},
        ],
    },
    {
        "category": "Collection and Profiles",
        "items": [
            {"name": "User anime favorites list", "summary": "Members keep favorite shows, characters, genres, or studios on their profile."},
            {"name": "Currently watching status", "summary": "Members can share what they are watching and optionally an episode progress note."},
            {"name": "Server anime leaderboard", "summary": "Rank submissions, correct guesses, poll wins, and event participation."},
            {"name": "Anime badges", "summary": "Award badges such as OP Expert, Screenshot Sage, Seasonal Voter, or Tournament Winner."},
        ],
    },
    {
        "category": "Moderation and Utility",
        "items": [
            {"name": "Spoiler-tagged submission categories", "summary": "Mark categories as spoiler-sensitive so submissions are labeled or hidden appropriately."},
            {"name": "Anime spoiler warning presets", "summary": "Preset spoiler warnings by show, season, episode, or arc."},
            {"name": "NSFW/ecchi category controls", "summary": "Extra category controls for servers that separate mature or sensitive anime content."},
            {"name": "Per-anime channels or categories", "summary": "Organize submissions and reposts by anime title or franchise."},
        ],
    },
    {
        "category": "Advanced Ideas",
        "items": [
            {"name": "Anime challenge library", "summary": "Admins manage shows, aliases, screenshots, quotes, songs, studios, and characters for multiple game modes."},
            {"name": "Daily anime challenge", "summary": "Automatically post one anime prompt per day with scoring and streak support."},
            {"name": "Correct-guess streaks", "summary": "Track consecutive anime game wins or daily challenge participation."},
            {"name": "Team-based guessing games", "summary": "Split members into teams for anime guessing events and score by team."},
            {"name": "Who said it quote mode", "summary": "Players guess the speaker, show, or both from a quote."},
            {"name": "Wrong answers only poll mode", "summary": "A light event mode where members vote on the funniest intentionally wrong answer."},
            {"name": "Auto-generated hint ladder", "summary": "Reveal hints such as year, genre, studio, character initials, or source material over time."},
        ],
    },
]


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
            templates.append({
                "key": anime_activity_key(item["name"]),
                "category": group["category"],
                "name": item["name"],
                "summary": item["summary"],
                "warning": ANIME_ACTIVITY_RETIREMENT_NOTE,
            })
    return templates


def anime_activity_seed_rows():
    rows = []
    for template in anime_activity_templates():
        answer = f"Replace with answer for {template['name']}"[:200]
        rows.append({
            "title": template["name"][:120],
            "answer": answer,
            "answer_display": answer,
            "answer_aliases": parse_answer_aliases(answer),
            "prompt_text": template["summary"][:1000],
            "category": template["key"][:80],
            "tags": ["anime", template["key"], template["category"]],
            "pack_name": "Experimental Anime Activities",
            "hint_text": f"Activity mode: {template['name']}"[:500],
            "notes": (
                f"{ANIME_ACTIVITY_RETIREMENT_NOTE} Seeded from the Anime "
                "Activities dashboard; attach media and replace the answer "
                "before activating."
            )[:1000],
        })
    return rows


GUESS_BULK_IMPORT_EXAMPLE_ROWS = [
    {
        "title": "Screenshot - Skyline Anime",
        "answer": "Example Anime Title",
        "aliases": "Example Title|Skyline Show",
        "category": "screenshot-guess",
        "hint": "Look at the skyline and color palette.",
        "prompt_text": "Guess the anime from this screenshot after you attach media to the draft.",
        "auto_hint_minutes": "10",
        "pack": "Anime Starter Pack",
        "tags": "anime,screenshot,easy",
        "notes": "Place skyline.png in media.zip and set media_filename to skyline.png.",
        "media_filename": "skyline.png",
        "enabled": "1",
        "status": "draft",
    },
    {
        "title": "Quote - Rival Speech",
        "answer": "Example Character",
        "aliases": "Character Alias|Rival Name",
        "category": "quote-guess",
        "hint": "The speaker is known for challenging the main character.",
        "prompt_text": 'Who said this quote: "I will surpass you before the final bell."',
        "auto_hint_minutes": "5",
        "pack": "Anime Starter Pack",
        "tags": "anime,quote,medium",
        "notes": "Text-only rows can leave media_filename blank.",
        "media_filename": "",
        "enabled": "1",
        "status": "draft",
    },
    {
        "title": "Studio Clue",
        "answer": "Example Studio",
        "aliases": "Studio Alias|Animation House",
        "category": "studio-guess",
        "hint": "Think about the studio's signature action cuts.",
        "prompt_text": "Guess the animation studio from the clue or media.",
        "auto_hint_minutes": "0",
        "pack": "Anime Starter Pack",
        "tags": "anime,studio,hard",
        "notes": "Place studio-clue.webp in media.zip or attach media later.",
        "media_filename": "studio-clue.webp",
        "enabled": "1",
        "status": "disabled",
    },
]


GUESS_BULK_IMPORT_EXAMPLE_COLUMNS = [
    "title",
    "answer",
    "aliases",
    "category",
    "hint",
    "prompt_text",
    "auto_hint_minutes",
    "pack",
    "tags",
    "notes",
    "media_filename",
    "enabled",
    "status",
]
FEATURE_LABELS = dict(SERVICE_LABELS)


STAFF_HOME_MODES = {
    "moderator": {
        "title": "Moderator Home",
        "eyebrow": "Daily review",
        "summary": "Review submissions, reports, quarantine items, and recent decisions without the server operations noise.",
        "required_role": "moderator",
    },
    "owner": {
        "title": "Server Owner Home",
        "eyebrow": "Server setup",
        "summary": "Configure one server's channels, categories, features, staff access, branding, backups, and health.",
        "required_role": "owner",
    },
    "bot_owner": {
        "title": "Full Access Home",
        "eyebrow": "Global operations",
        "summary": "Manage the whole SDAC site: users, every server, services, releases, backups, database health, jobs, and global controls.",
        "required_role": "bot_owner",
    },
}

MODERATION_REMOVAL_REASONS = [
    ("policy", "Server policy"),
    ("duplicate", "Duplicate submission"),
    ("wrong_category", "Wrong category"),
    ("broken_media", "Broken or missing media"),
    ("off_topic", "Off topic"),
    ("spam", "Spam or flood"),
    ("low_quality", "Low quality"),
    ("repost", "Repost"),
    ("spoiler", "Unmarked spoiler"),
    ("nsfw", "NSFW or sensitive"),
    ("privacy", "Privacy concern"),
    ("missing_context", "Missing context"),
    ("copyright", "Copyright concern"),
    ("bad_file", "Bad file"),
    ("custom", "Custom note"),
]

LOCKOUT_SCOPE_LABELS = {
    "games": "Games only",
    "submissions": "Submissions only",
    "both": "Games and submissions",
}

OWNER_BAN_CODE_TTL_SECONDS = 600
DEFAULT_DASHBOARD_THEME = {
    "primary": "#c0265a",
    "secondary": "#f58fae",
    "accent": "#a01f4b",
    "background": "#030713",
    "surface": "#080f20",
    "sidebar": "#050a17",
    "text": "#f8fbff",
    "muted": "#a6b0ca",
    "background_image": "",
}
# Colours older versions used as defaults (and saved into config.json). A
# saved colour equal to one of these still counts as "not set", so servers
# that never picked a colour follow the current look instead of the old one.
LEGACY_DASHBOARD_THEME_DEFAULTS = {
    "primary": {"#8b5cf6"},
    "secondary": {"#18d9ff"},
    "accent": {"#b45cff"},
}
DEFAULT_DASHBOARD_LAYOUT = {
    "content_width": "1220",
    "sidebar_width": "260",
    "card_radius": "8",
    "panel_padding": "16",
    "grid_min_width": "190",
    "background_opacity": "18",
    "background_position": "center",
    "density": "comfortable",
    "menu_button_alignment": "sidebar_edge",
    "item_order": "menu_button,home_button,submissions,users,games,storage,release,health",
    "item_properties": {},
}
LAYOUT_EDITOR_ITEMS = [
    ("menu_button", "Menu Button", "Menu", "primary"),
    ("home_button", "Home Button", "Home", "secondary"),
    ("submissions", "Submissions", "128", "primary"),
    ("users", "Users", "42", "secondary"),
    ("games", "Active Games", "6", "accent"),
    ("storage", "Storage", "8.4 GB", "surface"),
    ("release", "Release", "3.1.0", "primary"),
    ("health", "Health", "Good", "secondary"),
]
THEME_UPLOAD_DIR = MEDIA_DIR / "dashboard_theme"

ADMIN_ROLE_CHOICES = {
    key: value
    for key, value in ROLE_LABELS.items()
    if key in {"user", "trusted", "moderator", "admin", "owner", "bot_owner"}
}

ADMIN_ENDPOINT_GUILD_ROLE_REQUIREMENTS = {
    "admin_moderation": "moderator",
    "admin_removal_reasons": "moderator",
    "admin_community_submissions": "moderator",
    "audit_log": "moderator",
    "admin_users": "moderator",
    "admin_polls": "moderator",
    "admin_staff_home": "moderator",
    "admin_overview": "moderator",
    "index": "moderator",
    "set_submission_status": "moderator",
    "delete_submission": "moderator",
    "admin_settings": "admin",
    "admin_game_library": "moderator",
    "admin_seasons": "admin",
    "admin_analytics": "admin",
    "admin_monthly_report": "admin",
    "admin_media_cleanup": "admin",
    "admin_maintenance": "admin",
    "admin_optimization": "admin",
    "admin_jobs": "admin",
    "admin_privacy": "admin",
    "admin_onboarding": "admin",
    "admin_release_checklist": "admin",
    "admin_setup_checklist": "owner",
    "admin_category_manager": "owner",
    "admin_permission_health": "owner",
    "admin_config_history": "owner",
    "admin_theme": "owner",
    "admin_layout": "owner",
    "admin_owner_portal": "owner",
    "admin_server_health_cards": "moderator",
    "site_editor.manage": "moderator",
    "site_editor.preview": "moderator",
}

NOTIFICATION_EVENT_LABELS = {
    "system_errors": "System Errors",
    "backup_failed": "Backup Failed",
    "restore_test_failed": "Restore Test Failed",
    "storage_warning": "Storage Warning",
    "repost_delete_failed": "Discord Repost Delete Failed",
    "heartbeat_stale": "Bot Heartbeat Stale",
    "permission_drift": "Permission Drift",
    "restore_drill_failed": "Restore Drill Failed",
    "monthly_digest": "Monthly Digest",
    "release_announcements": "Release Announcements",
    "community_event_submitted": "Submitted Events",
    "community_meetup_submitted": "Submitted Meetups",
    "community_quote_submitted": "Submitted Quotes",
    "community_event_approved": "Approved Events",
    "community_meetup_approved": "Approved Meetups",
}

PERFORMANCE_PRESETS = {
    "small": {
        "label": "Small Server",
        "description": "Balanced defaults for low traffic and small communities.",
        "limits": {
            "thumbnail_max_dimension": 640,
            "image_compression_enabled": True,
            "image_compression_quality": 86,
            "rate_limit_retention_days": 30,
            "audit_retention_days": 365,
            "local_original_retention_days": 30,
            "pending_submission_retention_hours": 48,
            "archive_full_history_after_months": 18,
            "thumbnail_pregeneration_enabled": True,
            "database_maintenance_enabled": True,
        },
    },
    "medium": {
        "label": "Medium Server",
        "description": "More retention with compression and scheduled maintenance kept on.",
        "limits": {
            "thumbnail_max_dimension": 720,
            "image_compression_enabled": True,
            "image_compression_quality": 88,
            "rate_limit_retention_days": 45,
            "audit_retention_days": 540,
            "local_original_retention_days": 45,
            "pending_submission_retention_hours": 72,
            "archive_full_history_after_months": 24,
            "thumbnail_pregeneration_enabled": True,
            "database_maintenance_enabled": True,
        },
    },
    "large": {
        "label": "Large Server",
        "description": "Keeps more history while relying on thumbnails and indexes for browsing.",
        "limits": {
            "thumbnail_max_dimension": 800,
            "image_compression_enabled": True,
            "image_compression_quality": 88,
            "rate_limit_retention_days": 60,
            "audit_retention_days": 730,
            "local_original_retention_days": 60,
            "pending_submission_retention_hours": 72,
            "archive_full_history_after_months": 30,
            "thumbnail_pregeneration_enabled": True,
            "database_maintenance_enabled": True,
        },
    },
    "low_storage": {
        "label": "Low Storage",
        "description": "Prioritizes smaller uploads, shorter local retention, and aggressive cleanup.",
        "limits": {
            "thumbnail_max_dimension": 512,
            "image_compression_enabled": True,
            "image_compression_quality": 78,
            "rate_limit_retention_days": 14,
            "audit_retention_days": 180,
            "local_original_retention_days": 7,
            "pending_submission_retention_hours": 24,
            "archive_full_history_after_months": 12,
            "thumbnail_pregeneration_enabled": True,
            "database_maintenance_enabled": True,
        },
    },
    "low_cpu": {
        "label": "Low CPU",
        "description": "Reduces image work and keeps cleanup conservative for weak hosts.",
        "limits": {
            "thumbnail_max_dimension": 480,
            "image_compression_enabled": False,
            "image_compression_quality": 85,
            "rate_limit_retention_days": 21,
            "audit_retention_days": 365,
            "local_original_retention_days": 30,
            "pending_submission_retention_hours": 48,
            "archive_full_history_after_months": 18,
            "thumbnail_pregeneration_enabled": False,
            "database_maintenance_enabled": True,
        },
    },
}

NOTIFICATION_PRESETS = {
    "quiet": {
        "label": "Quiet",
        "enable": {"system_errors"},
        "disable": set(NOTIFICATION_EVENT_LABELS) - {"system_errors"},
    },
    "critical_only": {
        "label": "Critical Only",
        "enable": {
            "system_errors",
            "backup_failed",
            "restore_test_failed",
            "heartbeat_stale",
        },
        "disable": set(NOTIFICATION_EVENT_LABELS)
        - {"system_errors", "backup_failed", "restore_test_failed", "heartbeat_stale"},
    },
    "normal": {
        "label": "Normal",
        "enable": {
            "system_errors",
            "backup_failed",
            "restore_test_failed",
            "storage_warning",
            "heartbeat_stale",
            "permission_drift",
            "release_announcements",
        },
        "disable": {"monthly_digest"},
    },
    "verbose": {
        "label": "Verbose",
        "enable": set(NOTIFICATION_EVENT_LABELS),
        "disable": set(),
    },
}

DEFAULT_GUILD_FIELDS = {
    "guild_name": "",
    "brand_name": "",
    "brand_accent": "#7c9cff",
    "brand_logo_url": "",
    "bot_nickname": "",
    "bot_access_disabled": False,
    "bot_access_contact": "",
    "bot_access_reason": "",
    "setup_preset": "",
    "admin_role_ids": [],
    "submit_channel": None,
    "daily_top_channel": None,
    "daily_top_time_utc": "00:00",
    "weekly_top_day": "sunday",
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

SETUP_TEMPLATE_ROWS = [
    {
        "key": "simple",
        "label": "Submission-only server",
        "description": "Submissions, public gallery, weekly posts, and light game support.",
        "command": "/setup -> Apply Simple Gallery preset",
    },
    {
        "key": "game",
        "label": "Game-only server",
        "description": "Guessing games and cross-server leaderboards with submissions disabled.",
        "command": "/setup -> Apply Game Night preset",
    },
    {
        "key": "full",
        "label": "Full community server",
        "description": "Submissions, approvals, games, reports, analytics, and public stats.",
        "command": "/setup -> Apply Full Community preset",
    },
    {
        "key": "low_storage",
        "label": "Low-storage server",
        "description": "Compression, backups, pruning, and smaller storage limits for cheap hosts.",
        "command": "/setlimit storage_mb 1024 + /setserverbackup",
    },
    {
        "key": "private",
        "label": "Private/admin-only server",
        "description": "Approval-focused setup with public gallery and cross-server visibility disabled.",
        "command": "/setup -> Apply Private Review preset",
    },
]

ORIGINAL_REPO = os.getenv("SDAC_UPSTREAM_GITHUB_REPO", "BaytaeTistear/SDAC-Bot")
RELEASE_REPO = os.getenv("SDAC_GITHUB_REPO", ORIGINAL_REPO)
DASHBOARD_INSTANCE_ID = (
    os.getenv("SDAC_INSTANCE_ID")
    or f"{socket.gethostname()}:{hashlib.sha1(str(BASE_DIR).encode('utf-8')).hexdigest()[:8]}"
)
UPDATE_ENV_FILE = Path(os.getenv("SDAC_UPDATE_CONFIG", "/etc/sdac-bot/update.env"))
RELEASE_CACHE = {
    "expires_at": 0,
    "status": None,
}
GUILD_MEDIA_BASE_CACHE = {
    "mtime": None,
    "bases": {},
}
BACKGROUND_JOB_THREADS = {}
BACKGROUND_JOB_LOCK = threading.Lock()


def ttl_cache_get(key):
    cached = TTL_CACHE.get(key)
    if not cached:
        return None
    expires_at, value = cached
    if expires_at < time.time():
        TTL_CACHE.pop(key, None)
        return None
    return value


def ttl_cache_set(key, value, seconds=CACHE_TTL_SECONDS):
    TTL_CACHE[key] = (time.time() + max(1, int(seconds or CACHE_TTL_SECONDS)), value)
    if len(TTL_CACHE) > 256:
        oldest_key = min(TTL_CACHE, key=lambda item: TTL_CACHE[item][0])
        TTL_CACHE.pop(oldest_key, None)
    return value


def clear_runtime_caches():
    PUBLIC_PAGE_CACHE.clear()
    TTL_CACHE.clear()
    forget_loaded_settings()


SETTINGS_REQUEST_CACHE = "sdac_loaded_settings"


def forget_loaded_settings():
    if has_request_context():
        g.pop(SETTINGS_REQUEST_CACHE, None)


def stored_settings_for_request():
    """Settings as stored, read from the database once per page load. Each
    caller gets its own copy, so changing one copy never affects another."""
    cached = g.get(SETTINGS_REQUEST_CACHE) if has_request_context() else None
    if cached is None:
        with database() as connection:
            loaded = load_settings(connection, CONFIG_FILE)
        cached = (dict(loaded), loaded.snapshot)
        if has_request_context():
            g.setdefault(SETTINGS_REQUEST_CACHE, cached)
    contents, snapshot = cached
    data = SettingsDict(copy.deepcopy(contents))
    data.snapshot = copy.deepcopy(snapshot)
    return data


from dashboard_templates import (  # noqa: F401  (moved out of this file; still used here)
    HTML,
    ACCOUNT_HOME_HTML,
    ACCOUNT_SERVER_HTML,
    REPORT_HTML,
    USER_PROFILE_HTML,
    MY_SUBMISSIONS_HTML,
    AUDIT_HTML,
    GUESSING_HTML,
    SERVERS_HTML,
    SERVER_PROFILE_HTML,
    ACHIEVEMENTS_HTML,
    GAME_LIBRARY_HTML,
    ANIME_ACTIVITIES_HTML,
    USERS_HTML,
    INVITE_HTML,
    SETTINGS_HTML,
    MAINTENANCE_HTML,
    OPTIMIZATION_HTML,
    MEDIA_CLEANUP_HTML,
    JOBS_HTML,
    PRIVACY_HTML,
    ANALYTICS_HTML,
    MONTHLY_REPORT_HTML,
    POLLS_HTML,
    RELEASES_HTML,
    GO_LIVE_CHECKLIST_HTML,
    RELEASE_CHECKLIST_HTML,
    CONFIG_DIFF_HTML,
    INSTALL_DOCTOR_HTML,
    APPROVALS_HTML,
    ADMIN_OVERVIEW_HTML,
    STAFF_HOME_HTML,
    RELEASE_CENTER_BODY,
    SETUP_WIZARD_BODY,
    MODERATOR_WORKSPACE_BODY,
    SUPPORT_REPORT_BODY,
    ADMIN_SIMPLE_TOOLS_HTML,
    THEME_HTML,
    LAYOUT_HTML,
    OWNER_PORTAL_HTML,
    SERVER_HEALTH_CARDS_HTML,
    PUBLIC_STATS_HTML,
    PRODUCTION_HEALTH_HTML,
    MODERATION_HTML,
    REMOVAL_REASONS_HTML,
    ONBOARDING_HTML,
    ABOUT_HTML,
    BOT_INVITE_HTML,
    PUBLIC_POLICY_HTML,
    SETUP_GUIDE_HTML,
    SEASONS_HTML,
    LIVE_STATUS_BODY,
    BACKUP_EXPORTS_BODY,
    COMMUNITY_LISTING_HTML,
    COMMUNITY_APPROVAL_BODY,
    COMMUNITY_QUOTES_HTML,
    QUOTE_APPROVAL_BODY,
    APP_LOGIN_COMPLETE_HTML,
)




































COMMAND_CENTER_BODY = """
<section class="panel"><h2>Command Center Search</h2><p class="muted">Search common admin jobs by name, role, or problem.</p><input id="commandSearch" placeholder="Search setup, release, moderation, theme, users, backups..." autocomplete="off"></section>
<section class="panel"><h2>Actions</h2><div class="action-list" id="commandResults">{% for action in actions %}<div class="action command-result" data-search="{{ (action.label ~ ' ' ~ action.role ~ ' ' ~ action.detail ~ ' ' ~ action.tags)|lower }}"><div><h3>{{ action.label }}</h3><p class="muted">{{ action.role }} - {{ action.detail }}</p></div><a class="button {{ action.style }}" href="{{ action.url }}">Open</a></div>{% endfor %}</div></section>
<script>(function(){const input=document.getElementById('commandSearch');const rows=Array.from(document.querySelectorAll('.command-result'));if(!input)return;input.addEventListener('input',function(){const q=input.value.trim().toLowerCase();rows.forEach(r=>r.style.display=!q||r.dataset.search.includes(q)?'':'none');});})();</script>
"""

NOTIFICATION_CENTER_BODY = """
<section class="panel"><h2>Notification Center</h2><div class="grid"><div class="metric"><strong>{{ totals.critical }}</strong><span>Critical</span></div><div class="metric"><strong>{{ totals.warning }}</strong><span>Warnings</span></div><div class="metric"><strong>{{ totals.info }}</strong><span>Info</span></div><div class="metric"><strong>{{ totals.total }}</strong><span>Total</span></div></div></section>
<section class="panel"><h2>Alerts</h2><table><thead><tr><th scope="col">Severity</th><th scope="col">Area</th><th scope="col">Message</th><th scope="col">Action</th></tr></thead><tbody>{% for item in notifications %}<tr><td class="{{ item.class }}">{{ item.severity }}</td><td>{{ item.area }}</td><td>{{ item.message }}</td><td><a class="button secondary" href="{{ item.url }}">Open</a></td></tr>{% else %}<tr><td colspan="4" class="muted">No dashboard notifications are active.</td></tr>{% endfor %}</tbody></table></section>
<section class="panel"><h2>Recent Discord Deliveries</h2><div style="overflow-x:auto"><table><thead><tr><th scope="col">When</th><th scope="col">Event</th><th scope="col">Server</th><th scope="col">Channel</th><th scope="col">Status</th><th scope="col">Result</th><th scope="col">Retry</th></tr></thead><tbody>{% for row in deliveries %}<tr><td>{{ row.created_at }}</td><td>{{ row.event_key }}</td><td>{{ row.guild_id or 'Global' }}</td><td>{{ row.channel_id }}</td><td class="{{ 'ok' if row.status == 'sent' else 'bad' }}">{{ row.status.title() }}</td><td>{{ row.response_message_id or row.error_text }}</td><td>{% if row.status == 'failed' and row.payload_text and row.chain_retries < 3 and not row.chain_sent %}<form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="delivery_type" value="discord"><input type="hidden" name="delivery_id" value="{{ row.id }}"><button type="submit">Retry</button></form>{% else %}<span class="muted">—</span>{% endif %}</td></tr>{% else %}<tr><td colspan="7" class="muted">No Discord notification attempts have been recorded yet.</td></tr>{% endfor %}</tbody></table></div></section>
<section class="panel"><h2>Recent Email Deliveries</h2><div style="overflow-x:auto"><table><thead><tr><th scope="col">When</th><th scope="col">Subject</th><th scope="col">Recipient</th><th scope="col">Server</th><th scope="col">Status</th><th scope="col">Result</th><th scope="col">Retry</th></tr></thead><tbody>{% for row in email_deliveries %}<tr><td>{{ row.created_at }}</td><td>{{ row.subject }}</td><td>{{ row.recipient }}</td><td>{{ row.guild_id or 'Global' }}</td><td class="{{ 'ok' if row.status == 'sent' else 'bad' }}">{{ row.status.title() }}</td><td>{{ row.detail }}</td><td>{% if row.status == 'failed' and row.body_text and row.chain_retries < 3 and not row.chain_sent %}<form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="delivery_type" value="email"><input type="hidden" name="delivery_id" value="{{ row.id }}"><button type="submit">Retry</button></form>{% else %}<span class="muted">—</span>{% endif %}</td></tr>{% else %}<tr><td colspan="7" class="muted">No email notification attempts have been recorded yet.</td></tr>{% endfor %}</tbody></table></div></section>
"""

LAUNCH_SCORES_BODY = """
<section class="panel"><h2>Per-Server Launch Score</h2><p class="muted">Scores reuse the setup checklist weighting: required items count twice, optional polish counts once.</p><table><thead><tr><th scope="col">Server</th><th scope="col">Score</th><th scope="col">Required</th><th scope="col">Optional</th><th scope="col">Next Fixes</th><th scope="col">Action</th></tr></thead><tbody>{% for row in rows %}<tr><td><strong>{{ row.name }}</strong><br><code>{{ row.id }}</code></td><td class="{{ 'ok' if row.health_score >= 80 else ('warn' if row.health_score >= 55 else 'bad') }}">{{ row.health_score }}%</td><td>{{ row.complete_count }} / {{ row.total_count }}</td><td>{{ row.optional_complete_count }} / {{ row.optional_total_count }}</td><td>{% for item in row.next_items %}<div>{{ item.label }} <code>{{ item.command }}</code></div>{% else %}<span class="ok">Ready</span>{% endfor %}</td><td><a class="button secondary" href="{{ url_for('admin_setup_wizard', key=admin_key, guild_id=row.id) }}">Fix</a></td></tr>{% else %}<tr><td colspan="6" class="muted">No visible servers.</td></tr>{% endfor %}</tbody></table></section>
"""

DISCORD_PANELS_BODY = """
<section class="panel"><h2>Guided Discord Panels</h2><p class="muted">Mobile-friendly message blueprints for server channels.</p><div class="grid">{% for panel in panels %}<div class="card"><strong>{{ panel.title }}</strong><p>{{ panel.body }}</p><p class="muted">Buttons: {{ panel.buttons|join(', ') }}</p><code>{{ panel.command }}</code></div>{% endfor %}</div></section>
<section class="panel"><h2>Recommended Flow</h2><table><tbody><tr><th>Welcome</th><td>Invite users to submit, vote, play games, and check their profile.</td></tr><tr><th>Moderator</th><td>Pin review, quarantine, reports, and reason presets for quick mobile actions.</td></tr><tr><th>Server Owner</th><td>Pin setup, permissions, categories, launch score, and invite link.</td></tr></tbody></table></section>
"""

UNDO_CENTER_BODY = """
<section class="panel"><h2>Undo Center</h2><p class="muted">Quick recovery for common dashboard changes. Config snapshots remain available in Config History and the backups folder.</p><div class="toolbar"><a class="button secondary" href="{{ url_for('admin_config_history', key=admin_key) }}">Config History</a><a class="button secondary" href="{{ url_for('admin_release_center', key=admin_key) }}">Safe Mode</a><a class="button secondary" href="{{ url_for('admin_ui_health', key=admin_key) }}">UI Health</a></div></section>
<section class="panel"><h2>Fast Reset</h2><form method="post" class="toolbar"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><button name="action" value="theme_defaults" type="submit">Reset Theme</button><button name="action" value="layout_defaults" type="submit">Reset Layout</button><button name="action" value="safe_mode" type="submit">Enable Safe Mode</button></form></section>
<section class="panel"><h2>Recent Audit Trail</h2><table><thead><tr><th scope="col">When</th><th scope="col">Action</th><th scope="col">Actor</th><th scope="col">Details</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{ row.created_at }}</td><td><code>{{ row.action }}</code></td><td>{{ row.actor_username }}</td><td>{{ row.details }}</td></tr>{% else %}<tr><td colspan="4" class="muted">No recent audit rows.</td></tr>{% endfor %}</tbody></table></section>
"""


THEME_PRESETS_BODY = """
<section class="panel"><h2>Theme Presets</h2><p class="muted">Apply a known-good visual baseline when a server theme gets messy or when you want a quick mood change.</p><div class="grid">{% for preset in presets %}<form class="card" method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="preset" value="{{ preset.id }}"><strong>{{ preset.name }}</strong><p class="muted">{{ preset.detail }}</p><button type="submit">Apply Preset</button></form>{% endfor %}</div></section>
"""

TRAINING_MODE_BODY = """
<section class="panel"><h2>Owner Training Mode</h2><p class="muted">Training mode marks the dashboard as a guided practice environment for owners. It keeps the reminder visible without changing bot behavior behind your back.</p><div class="metric"><strong>{{ 'On' if training.enabled else 'Off' }}</strong><span>Status</span></div><form method="post" class="toolbar"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><select name="enabled"><option value="0" {% if not training.enabled %}selected{% endif %}>Off</option><option value="1" {% if training.enabled %}selected{% endif %}>On</option></select><input name="note" value="{{ training.note }}" placeholder="Training note shown to owners"><button type="submit">Save</button></form></section>
<section class="panel"><h2>Practice Path</h2><ol><li>Open Setup Wizard.</li><li>Review Launch Scores.</li><li>Check Discord Panels.</li><li>Run Permission Health.</li><li>Turn training mode off before public launch.</li></ol></section>
"""

MAINTENANCE_PLANNER_BODY = """
<section class="panel"><h2>Scheduled Maintenance Planner</h2><p class="muted">Plan maintenance windows before using Maintenance Mode. These are reminders for owners; the live pause still happens on the Maintenance Mode page.</p><form method="post" class="toolbar"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><select name="guild_id"><option value="all">All servers</option>{% for guild in guild_options %}<option value="{{ guild.id }}">{{ guild.name }}</option>{% endfor %}</select><input name="starts_at" placeholder="Start UTC, e.g. 2026-07-17 22:00"><input name="ends_at" placeholder="End UTC"><input name="reason" placeholder="Reason shown to owners"><button type="submit">Add Window</button></form></section>
<section class="panel"><h2>Upcoming Windows</h2><table><thead><tr><th scope="col">Server</th><th scope="col">Start</th><th scope="col">End</th><th scope="col">Reason</th><th scope="col">Action</th></tr></thead><tbody>{% for window in windows %}<tr><td>{{ window.guild_name }}</td><td>{{ window.starts_at }}</td><td>{{ window.ends_at }}</td><td>{{ window.reason }}</td><td><a class="button secondary" href="{{ url_for('admin_maintenance_mode', key=admin_key, guild_id=window.guild_id) }}">Open</a></td></tr>{% else %}<tr><td colspan="5" class="muted">No scheduled windows.</td></tr>{% endfor %}</tbody></table></section>
"""

POST_UPDATE_WIZARD_BODY = """
<section class="panel"><h2>Post-Update Wizard</h2><div class="grid"><div class="metric"><strong>{{ release.installed_version or release.installed or 'development' }}</strong><span>Installed</span></div><div class="metric"><strong>{{ release.experimental_version or 'unknown' }}</strong><span>Experimental</span></div><div class="metric"><strong>{{ release.official_version or 'unknown' }}</strong><span>Official</span></div><div class="metric"><strong>{{ 'Needed' if restart_warning else 'Current' }}</strong><span>Bot Restart</span></div></div></section>
<section class="panel"><h2>Checks</h2><table><thead><tr><th scope="col">Step</th><th scope="col">Status</th><th scope="col">Action</th></tr></thead><tbody>{% for step in steps %}<tr><td>{{ step.label }}</td><td class="{{ step.class }}">{{ step.state }}</td><td><a class="button secondary" href="{{ step.url }}">Open</a></td></tr>{% endfor %}</tbody></table></section>
<section class="panel"><h2>Update Command</h2><p><code>sana-update latest-experimental</code></p></section>
"""














def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def current_month_key():
    return datetime.now(timezone.utc).strftime("%Y-%m")


def format_bytes(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def fill_nested_defaults(target, defaults):
    changed = False
    for key, value in defaults.items():
        if key not in target:
            target[key] = json.loads(json.dumps(value))
            changed = True
            continue
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            if fill_nested_defaults(target[key], value):
                changed = True
    return changed


def load_config():
    """Settings from the database (config.json is imported once, then only
    written as a read-only copy)."""
    data = stored_settings_for_request()
    data.setdefault("guilds", {})
    limits = data.setdefault("limits", {})
    offsite_backup = data.setdefault("offsite_backup", {})
    for key, value in DEFAULT_LIMITS.items():
        limits.setdefault(key, value)
    fill_nested_defaults(offsite_backup, DEFAULT_OFFSITE_BACKUP)
    for guild_config in (data.get("guilds") or {}).values():
        for key, value in DEFAULT_GUILD_FIELDS.items():
            if key not in guild_config:
                guild_config[key] = json.loads(json.dumps(value))
            elif isinstance(value, dict) and isinstance(guild_config.get(key), dict):
                fill_nested_defaults(guild_config[key], value)
        features = guild_config.setdefault("features", {})
        for key, value in DEFAULT_FEATURES.items():
            features.setdefault(key, value)
    # Defaults are filled in memory only: loading settings never writes, so it
    # is safe inside an open database transaction. They are stored the next
    # time these settings are saved.
    return data


def cleanup_old_config_backups():
    if not BACKUP_DIR.exists():
        return
    backups = sorted(
        BACKUP_DIR.glob("config-*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for backup_path in backups[CONFIG_BACKUP_KEEP_COUNT:]:
        try:
            backup_path.unlink()
        except OSError:
            pass


def backup_config_file(label="auto"):
    if not CONFIG_FILE.is_file():
        return None
    safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(label)).strip("-")
    safe_label = safe_label or "auto"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = BACKUP_DIR / f"config-{safe_label}-{stamp}.json"
    shutil.copy2(CONFIG_FILE, backup_path)
    cleanup_old_config_backups()
    return backup_path


def save_config(data):
    """Save settings to the database. Only settings changed since `data` was
    loaded are written, merged with changes the bot made meanwhile."""
    with database() as connection:
        changed = save_settings(connection, data)
    if changed:
        backup_config_file()
        write_settings_copy(data, CONFIG_FILE)
    clear_runtime_caches()


def cache_key(name, *parts):
    return ":".join([name] + [str(part) for part in parts])


def cached_public_page(key):
    cached = PUBLIC_PAGE_CACHE.get(key)
    if not cached:
        return None
    expires_at, body = cached
    if expires_at < time.time():
        PUBLIC_PAGE_CACHE.pop(key, None)
        return None
    return body


def store_public_page(key, body):
    PUBLIC_PAGE_CACHE[key] = (time.time() + CACHE_TTL_SECONDS, body)
    if len(PUBLIC_PAGE_CACHE) > 128:
        oldest_key = min(
            PUBLIC_PAGE_CACHE,
            key=lambda item: PUBLIC_PAGE_CACHE[item][0],
        )
        PUBLIC_PAGE_CACHE.pop(oldest_key, None)
    return body


def media_directory_stats():
    total = 0
    files = 0
    if not MEDIA_DIR.exists():
        return {"bytes": total, "files": files}
    for path in MEDIA_DIR.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
                files += 1
            except OSError:
                pass
    return {"bytes": total, "files": files}


def media_directory_size():
    return media_directory_stats()["bytes"]


def latest_database_backup():
    if not BACKUP_DIR.exists():
        return None
    backups = sorted(
        BACKUP_DIR.glob("sdac-*.db"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return backups[0] if backups else None


def validate_database_backup(backup_path):
    backup_path = Path(backup_path) if backup_path else None
    if backup_path is None or not backup_path.is_file():
        return False, "Backup file was not found."

    with tempfile.TemporaryDirectory(prefix="sdac-restore-test-") as temp_dir:
        restore_path = Path(temp_dir) / "sdac.db"
        shutil.copy2(backup_path, restore_path)
        connection = sqlite3.connect(restore_path)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA busy_timeout = 30000")
            connection.execute("PRAGMA foreign_keys = ON")
            apply_database_migrations(connection)
            integrity = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]
            if integrity != "ok":
                return False, f"Integrity check failed: {integrity}"
            tables = {
                row["name"]
                for row in connection.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                """).fetchall()
            }
            required = {
                "submissions",
                "admin_audit_log",
                "background_jobs",
                "media_fingerprints",
                "privacy_actions",
                "schema_version",
            }
            missing = sorted(required - tables)
            if missing:
                return (
                    False,
                    "Missing required table(s): " + ", ".join(missing),
                )
            connection.commit()
        finally:
            connection.close()
    return True, f"Restore test passed for {backup_path.name}."


def record_restore_test_run(run_key, backup_path, status, details):
    with database() as connection:
        connection.execute("""
            INSERT INTO restore_test_runs (
                run_key, backup_name, status, details, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(run_key) DO UPDATE SET
                backup_name = excluded.backup_name,
                status = excluded.status,
                details = excluded.details,
                created_at = excluded.created_at
        """, (
            run_key,
            backup_path.name if backup_path else "",
            status,
            details,
            utc_now_iso(),
        ))


def run_manual_restore_test():
    backup_path = latest_database_backup()
    passed, details = validate_database_backup(backup_path)
    status = "passed" if passed else "failed"
    run_key = datetime.now(timezone.utc).strftime("manual:%Y-%m-%d-%H%M%S")
    record_restore_test_run(run_key, backup_path, status, details)
    if backup_path:
        record_backup_integrity(backup_path, status, details)
    return passed, backup_path, details


def archive_old_submission_history(delete_exported=False):
    config_data = load_config()
    limits = config_data.get("limits") or {}
    try:
        months = int(limits.get("archive_full_history_after_months") or 18)
    except (TypeError, ValueError):
        months = 18
    months = max(1, months)
    now = datetime.now(timezone.utc)
    cutoff_year = now.year
    cutoff_month = now.month - months
    while cutoff_month <= 0:
        cutoff_month += 12
        cutoff_year -= 1
    cutoff = f"{cutoff_year:04d}-{cutoff_month:02d}"
    archive_dir = BACKUP_DIR / "history-archives"
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = archive_dir / (
        f"submissions-before-{cutoff}"
        f"{'-removed' if delete_exported else ''}.json.gz"
    )
    with closing(connect_db()) as connection:
        month_rows = connection.execute("""
            SELECT DISTINCT substr(COALESCE(created_at, submitted_at), 1, 7) AS month
            FROM submissions
            WHERE COALESCE(created_at, submitted_at, '') != ''
              AND substr(COALESCE(created_at, submitted_at), 1, 7) < ?
            ORDER BY month
        """, (cutoff,)).fetchall()
        for row in month_rows:
            preserve_monthly_submission_top(connection, row["month"])
        rows = connection.execute("""
            SELECT *
            FROM submissions
            WHERE COALESCE(created_at, submitted_at, '') != ''
              AND substr(COALESCE(created_at, submitted_at), 1, 7) < ?
            ORDER BY created_at, id
        """, (cutoff,)).fetchall()
        payload = {
            "created_at": utc_now_iso(),
            "cutoff_month": cutoff,
            "delete_exported": bool(delete_exported),
            "rows": [
                {key: row[key] for key in row.keys()}
                for row in rows
            ],
        }
        with gzip.open(archive_path, "wt", encoding="utf-8") as archive_file:
            json.dump(payload, archive_file, indent=2)
            archive_file.write("\n")
        if delete_exported and rows:
            connection.execute("""
                DELETE FROM submissions
                WHERE COALESCE(created_at, submitted_at, '') != ''
                  AND substr(COALESCE(created_at, submitted_at), 1, 7) < ?
            """, (cutoff,))
        connection.commit()
    return archive_path, len(rows), cutoff


def storage_warnings(config_data=None):
    config_data = config_data or load_config()
    limits = config_data.get("limits", {})
    warnings = []
    try:
        media_limit = int(limits.get("media_warning_bytes") or 0)
        database_limit = int(limits.get("database_warning_bytes") or 0)
    except (TypeError, ValueError):
        return ["Storage warning thresholds must be numeric."]
    media_size = media_directory_size()
    database_size = DB_FILE.stat().st_size if DB_FILE.exists() else 0
    if media_limit and media_size >= media_limit:
        warnings.append(
            f"Media folder is {format_bytes(media_size)} "
            f"(warning at {format_bytes(media_limit)})."
        )
    if database_limit and database_size >= database_limit:
        warnings.append(
            f"Database is {format_bytes(database_size)} "
            f"(warning at {format_bytes(database_limit)})."
        )
    return warnings


def table_count_rows():
    tables = [
        "submissions",
        "guess_games",
        "guess_points",
        "admin_audit_log",
        "moderation_history",
        "rate_limit_events",
        "background_jobs",
        "media_fingerprints",
        "submission_reports",
    ]
    rows = []
    with closing(connect_db()) as connection:
        for table in tables:
            try:
                total = connection.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
            except sqlite3.Error:
                total = 0
            rows.append({"table": table, "rows": int(total or 0)})
    return rows


def sqlite_status_rows():
    if using_postgres():
        return [{"name": "Backend", "value": "PostgreSQL"}]
    rows = []
    with closing(connect_db()) as connection:
        for pragma in ("journal_mode", "synchronous", "busy_timeout", "foreign_keys"):
            try:
                value = connection.execute(f"PRAGMA {pragma}").fetchone()[0]
            except sqlite3.Error as error:
                value = f"Unavailable: {error}"
            rows.append({"name": pragma, "value": value})
        try:
            checkpoint = connection.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
            rows.append({"name": "wal_checkpoint", "value": tuple(checkpoint)})
        except sqlite3.Error as error:
            rows.append({"name": "wal_checkpoint", "value": f"Unavailable: {error}"})
    return rows


def background_job_status_counts():
    with closing(connect_db()) as connection:
        rows = connection.execute("""
            SELECT status, COUNT(*) AS total
            FROM background_jobs
            GROUP BY status
            ORDER BY status
        """).fetchall()
    return [{"status": row["status"] or "unknown", "total": row["total"]} for row in rows]


def optimization_metrics(config_data=None):
    config_data = config_data or load_config()
    media_stats = media_directory_stats()
    cleanup = media_cleanup_report(limit=25)
    bot_status = read_bot_status()
    maybe_notify_stale_bot(bot_status)
    return {
        "database_size": format_bytes(DB_FILE.stat().st_size) if DB_FILE.exists() else "0 B",
        "database_file": str(DB_FILE),
        "media_size": format_bytes(media_stats["bytes"]),
        "media_files": media_stats["files"],
        "cache_entries": len(PUBLIC_PAGE_CACHE),
        "ttl_cache_entries": len(TTL_CACHE),
        "sqlite": sqlite_status_rows(),
        "tables": table_count_rows(),
        "job_counts": background_job_status_counts(),
        "cleanup": cleanup,
        "storage": storage_forecast_rows(config_data),
        "warnings": security_warnings() + storage_warnings(config_data),
        "bot_status": bot_status,
        "deploy_snapshots": latest_deploy_snapshots(),
        "recent_jobs": recent_background_jobs(limit=12),
        "audit_export_url": url_for("export_audit", key=ADMIN_KEY),
    }


def apply_performance_preset(preset_key, actor_id="", actor_name=""):
    preset = PERFORMANCE_PRESETS.get(preset_key)
    if not preset:
        raise ValueError("Unknown performance preset.")
    config_data = load_config()
    limits = config_data.setdefault("limits", {})
    for key, value in preset["limits"].items():
        limits[key] = value
    save_config(config_data)
    with database() as connection:
        add_admin_audit_log(
            connection,
            None,
            "dashboard_apply_performance_preset",
            actor_id,
            actor_name,
            "limits",
            preset_key,
            f"Applied {preset['label']} performance preset.",
        )
    return preset["label"]


def existing_notification_channel(connection, guild_id, event_key):
    row = connection.execute("""
        SELECT channel_id
        FROM admin_notifications
        WHERE guild_id = ? AND event_key = ?
        LIMIT 1
    """, (str(guild_id), event_key)).fetchone()
    return str(row["channel_id"] or "").strip() if row else ""


def apply_notification_preset(preset_key, guild_id, channel_id, actor_id="", actor_name=""):
    preset = NOTIFICATION_PRESETS.get(preset_key)
    if not preset:
        raise ValueError("Unknown notification preset.")
    config_data = load_config()
    guild_id = str(guild_id or "").strip()
    if guild_id not in (config_data.get("guilds") or {}):
        raise ValueError("Choose a configured server for notification presets.")
    if not can_admin_access_guild(guild_id, config_data):
        abort(403)
    channel_id = str(channel_id or "").strip()
    if channel_id and not channel_id.isdigit():
        raise ValueError("Channel ID must be numeric.")
    enabled_count = 0
    disabled_count = 0
    skipped_count = 0
    now = utc_now_iso()
    with database() as connection:
        for event_key in sorted(NOTIFICATION_EVENT_LABELS):
            should_enable = event_key in preset["enable"]
            should_disable = event_key in preset["disable"]
            if not should_enable and not should_disable:
                continue
            target_channel = channel_id or existing_notification_channel(
                connection,
                guild_id,
                event_key,
            )
            if should_enable and not target_channel:
                skipped_count += 1
                continue
            connection.execute("""
                INSERT INTO admin_notifications (
                    guild_id, event_key, channel_id, enabled,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, event_key) DO UPDATE SET
                    channel_id = excluded.channel_id,
                    enabled = excluded.enabled,
                    updated_at = excluded.updated_at
            """, (
                guild_id,
                event_key,
                target_channel,
                1 if should_enable else 0,
                now,
                now,
            ))
            if should_enable:
                enabled_count += 1
            else:
                disabled_count += 1
        add_admin_audit_log(
            connection,
            guild_id,
            "dashboard_apply_notification_preset",
            actor_id,
            actor_name,
            "admin_notification",
            preset_key,
            (
                f"Applied {preset['label']} notification preset: "
                f"{enabled_count} enabled, {disabled_count} disabled, "
                f"{skipped_count} skipped."
            ),
        )
    return preset["label"], enabled_count, disabled_count, skipped_count


def security_warnings():
    warnings = []
    if ADMIN_KEY:
        warnings.append(
            "Legacy URL-key admin access is enabled. Prefer account login and remove "
            "SDAC_ADMIN_KEY after confirming your owner account works."
        )
    if not os.getenv("SDAC_SECRET_KEY"):
        warnings.append(
            "SDAC_SECRET_KEY is not set. Sessions will reset on dashboard "
            "restart and are not production-stable."
        )
    return warnings


def free_offsite_backup_options():
    return [
        {
            "name": "Google Drive via rclone",
            "details": "Free personal storage tier; easiest rclone target for many small installs.",
        },
        {
            "name": "Mega via rclone",
            "details": "Large free tier in many regions; good for compressed media snapshots.",
        },
        {
            "name": "Backblaze B2 free allowance",
            "details": "Free daily download allowance and small free storage amount; good for testing.",
        },
        {
            "name": "GitHub private release/manual upload",
            "details": "Free for config-only encrypted archives; do not upload tokens or public media dumps.",
        },
        {
            "name": "Another cheap/free VPS with rsync",
            "details": "Free if you already have another machine; use SSH keys and encrypted archives.",
        },
    ]


def production_health_report(config_data=None):
    config_data = config_data or load_config()
    bot_status = read_bot_status()
    warnings = security_warnings() + storage_warnings(config_data)
    offsite = config_data.get("offsite_backup") or {}
    guild_backups = [
        (guild_config.get("external_backup") or {})
        for guild_config in (config_data.get("guilds") or {}).values()
    ]
    configured_guild_backups = [
        backup
        for backup in guild_backups
        if backup.get("enabled") and backup.get("remote")
    ]
    checks = []

    def add(label, ok, details):
        checks.append({"label": label, "ok": bool(ok), "details": details})

    add("Secrets", not security_warnings(), "No default/missing dashboard secrets." if not security_warnings() else "; ".join(security_warnings()))
    add(
        "Dashboard accounts",
        dashboard_user_count() > 0,
        (
            f"{dashboard_user_count()} active dashboard account(s)."
            if dashboard_user_count() > 0
            else "Create an owner with scripts/reset_admin_login.py before exposing the admin dashboard."
        ),
    )
    add("Discord OAuth", oauth_enabled(), "OAuth configured." if oauth_enabled() else "Set SANA_DISCORD_CLIENT_ID and SANA_DISCORD_CLIENT_SECRET.")
    add("Bot heartbeat", bot_status.get("fresh"), bot_status.get("message") or "No heartbeat.")
    add("Database backend", True, "PostgreSQL mode." if using_postgres() else "SQLite mode.")
    add("Backups", bool(recent_database_backups()), "Recent backup found." if recent_database_backups() else "No database backup found yet.")
    add(
        "Offsite backups",
        bool(offsite.get("last_success_at") or offsite.get("remote")),
        offsite.get("last_success_at") or offsite.get("remote") or "No offsite backup destination recorded.",
    )
    add(
        "Per-server backups",
        bool(configured_guild_backups),
        (
            f"{len(configured_guild_backups)} guild backup target(s) configured."
            if configured_guild_backups
            else "No guild-specific backup targets configured."
        ),
    )
    add("Storage warnings", not storage_warnings(config_data), "No storage warnings." if not storage_warnings(config_data) else "; ".join(storage_warnings(config_data)))
    public_status = public_url_launch_status()
    default_account = google_play_test_account_status()
    add("Public URL", public_status["ok"], f"{public_status['state']}: {public_status['detail']}")
    add("Discord callback URL", bool(public_status["callback_url"]), public_status["callback_url"] or "Set SANA_PUBLIC_URL first.")
    add("Google Play tester", default_account["ok"], f"{default_account['state']}: {default_account['detail']}")
    add("Guilds configured", bool(config_data.get("guilds")), f"{len(config_data.get('guilds') or {})} guild(s) configured.")
    add(
        "Instance ID",
        bool(os.getenv("SDAC_INSTANCE_ID")),
        (
            f"Explicit SDAC_INSTANCE_ID={DASHBOARD_INSTANCE_ID}."
            if os.getenv("SDAC_INSTANCE_ID")
            else f"Using generated instance ID {DASHBOARD_INSTANCE_ID}; set SDAC_INSTANCE_ID for multi-instance hosts."
        ),
    )
    add(
        "Release updater",
        bool(release_status().get("configured_tag")),
        f"Configured tag: {release_status().get('configured_tag') or 'unknown'}",
    )
    add("Warnings", not warnings, "No warnings." if not warnings else "; ".join(warnings))
    score = sum(1 for check in checks if check["ok"])
    return {
        "score": score,
        "max_score": len(checks),
        "checks": checks,
    }


def doctor_item(label, ok, details, severity="warn"):
    return {
        "label": label,
        "ok": bool(ok),
        "details": details,
        "severity": severity,
    }


def command_available(command):
    return shutil.which(command) is not None


def check_directory_writable(path):
    path = Path(path)
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".sdac-write-test-{secrets.token_hex(4)}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True, f"Writable: {path}"
    except OSError as error:
        return False, f"Not writable: {path} ({error})"


def install_doctor_report():
    checks = []
    config_data = load_config()
    update_config = read_update_config()

    def add(label, ok, details, severity="warn"):
        checks.append(doctor_item(label, ok, details, severity))

    add("Discord token", bool(TOKEN), "DISCORD_TOKEN is set." if TOKEN else "DISCORD_TOKEN is missing.", "critical")
    add(
        "Dashboard accounts",
        dashboard_user_count() > 0,
        (
            f"{dashboard_user_count()} active dashboard account(s)."
            if dashboard_user_count() > 0
            else "Create an owner with scripts/reset_admin_login.py.",
        ),
        "critical",
    )
    add("Session secret", bool(os.getenv("SDAC_SECRET_KEY")), "SDAC_SECRET_KEY is set." if os.getenv("SDAC_SECRET_KEY") else "Set SDAC_SECRET_KEY for stable sessions.", "critical")
    public_status = public_url_launch_status()
    add("Public URL", public_status["ok"], f"{public_status['public_url'] or 'Missing'} - {public_status['detail']}")
    add("Discord callback", bool(public_status["callback_url"]), public_status["callback_url"] or "Set SANA_PUBLIC_URL or SANA_DOMAIN.")
    add("Configured guilds", bool(config_data.get("guilds")), f"{len(config_data.get('guilds') or {})} guild(s) configured.")
    add("Repository", bool(RELEASE_REPO), f"User/fork repo: {RELEASE_REPO}; original repo: {ORIGINAL_REPO}.")

    for label, path in (
        ("Media folder", MEDIA_DIR),
        ("Backup folder", BACKUP_DIR),
        ("Config folder", CONFIG_FILE.parent),
        ("Quarantine folder", MEDIA_QUARANTINE_DIR),
    ):
        ok, details = check_directory_writable(path)
        add(label, ok, details, "critical" if not ok else "warn")

    try:
        with closing(connect_db()) as connection:
            schema_row = connection.execute("""
                SELECT version
                FROM schema_version
                WHERE id = 1
            """).fetchone()
            version = int(schema_row["version"]) if schema_row else 0
            if using_postgres():
                table_details = "PostgreSQL backend."
            else:
                table_count = connection.execute("""
                    SELECT COUNT(*)
                    FROM sqlite_master
                    WHERE type = 'table'
                """).fetchone()[0]
                table_details = f"{table_count} table(s)."
        add("Database schema", version >= SCHEMA_VERSION, f"Schema v{version}; expected v{SCHEMA_VERSION}; {table_details}", "critical")
    except Exception as error:
        add("Database schema", False, f"Database check failed: {error}", "critical")

    bot_status = read_bot_status()
    add("Bot heartbeat", bot_status.get("fresh"), bot_status.get("message") or "No heartbeat.", "critical")
    add(
        "Instance ID",
        bool(os.getenv("SDAC_INSTANCE_ID")),
        (
            f"Explicit SDAC_INSTANCE_ID={DASHBOARD_INSTANCE_ID}; bot reports {bot_status.get('instance_id') or 'unknown'}."
            if os.getenv("SDAC_INSTANCE_ID")
            else f"Generated ID {DASHBOARD_INSTANCE_ID}; set SDAC_INSTANCE_ID when running multiple installs on one host."
        ),
    )

    add("Updater config", bool(update_config), f"Update config: {UPDATE_ENV_FILE}" if update_config else f"No readable updater config at {UPDATE_ENV_FILE}.")
    add("Updater command", Path("/usr/local/bin/sana-update").exists() or Path("/usr/local/bin/sanachan-update").exists() or (BASE_DIR / "scripts" / "update_from_github.sh").is_file(), "sana-update command or bundled updater script found.")
    add("Rollback script", (BASE_DIR / "scripts" / "rollback_ubuntu.sh").is_file(), "Rollback script is bundled." if (BASE_DIR / "scripts" / "rollback_ubuntu.sh").is_file() else "Missing scripts/rollback_ubuntu.sh.")

    systemd_available = command_available("systemctl")
    add("systemd", systemd_available, "systemctl is available." if systemd_available else "systemctl is not available on this host.")
    if os.name != "nt":
        add("sdac-bot unit", Path("/etc/systemd/system/sdac-bot.service").exists(), "/etc/systemd/system/sdac-bot.service")
        add("sdac-dashboard unit", Path("/etc/systemd/system/sdac-dashboard.service").exists(), "/etc/systemd/system/sdac-dashboard.service")

    nginx_available = command_available("nginx")
    add("Nginx", nginx_available, "nginx command found." if nginx_available else "nginx command not found.")
    if nginx_available:
        try:
            result = subprocess.run(
                ["nginx", "-t"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            add("Nginx config", result.returncode == 0, (result.stderr or result.stdout or "nginx -t ran.")[-500:])
        except (OSError, subprocess.SubprocessError) as error:
            add("Nginx config", False, f"nginx -t failed: {error}")

    certbot_needed = bool(os.getenv("SDAC_PUBLIC_URL") or os.getenv("SDAC_DOMAIN"))
    certbot_available = command_available("certbot")
    add("Certbot", (not certbot_needed) or certbot_available, "certbot found." if certbot_available else "certbot not found; needed for public HTTPS hosts.")

    release = release_status()
    add("Release check", not release.get("error"), release.get("error") or f"Official: {release['official']['tag']}; Experimental: {release['experimental']['tag']}.")

    score = sum(1 for check in checks if check["ok"])
    return {
        "score": score,
        "max_score": len(checks),
        "checks": checks,
    }


def owner_portal_rows():
    cache_id = cache_key("owner_portal_rows")
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return cached
    config_data = load_config()
    onboarding = {row["id"]: row for row in build_onboarding_rows(config_data)}
    forecasts = {row["guild_id"]: row for row in storage_forecast_rows(config_data)}
    backup_rows = {row["guild_id"]: row for row in guild_storage_rows(config_data)}
    rows = []
    for option in guild_options(config_data):
        guild_id = option["id"]
        guild_config = (config_data.get("guilds") or {}).get(guild_id) or {}
        backup = guild_config.get("external_backup") or {}
        rows.append({
            "id": guild_id,
            "name": option["name"],
            "bot_access_disabled": bool(guild_config.get("bot_access_disabled")),
            "bot_access_contact": guild_config.get("bot_access_contact") or "",
            "bot_access_reason": guild_config.get("bot_access_reason") or "",
            "health": (onboarding.get(guild_id) or {}).get("health_score", 0),
            "forecast": forecasts.get(guild_id),
            "storage": backup_rows.get(guild_id),
            "backup": backup,
            "invite_url": bot_invite_url(),
            "commands": [
                "/setup",
                "/diagnose",
                "/repairpermissions",
                "/serverbackupstatus",
            ],
        })
    return ttl_cache_set(cache_id, rows, 60)


def server_health_card_rows(config_data=None):
    use_cache = config_data is None
    cache_id = cache_key("server_health_card_rows")
    if use_cache:
        cached = ttl_cache_get(cache_id)
        if cached is not None:
            return cached
    config_data = config_data or load_config()
    onboarding = {row["id"]: row for row in build_onboarding_rows(config_data)}
    forecasts = {row["guild_id"]: row for row in storage_forecast_rows(config_data)}
    rows = []
    with closing(connect_db()) as connection:
        for option in guild_options(config_data):
            guild_id = option["id"]
            guild_config = (config_data.get("guilds") or {}).get(guild_id) or {}
            backup = {
                **DEFAULT_GUILD_EXTERNAL_BACKUP,
                **(guild_config.get("external_backup") or {}),
            }
            stats = {
                "submissions": connection.execute("""
                    SELECT COUNT(*)
                    FROM submissions
                    WHERE guild_id = ?
                """, (guild_id,)).fetchone()[0],
                "pending_submissions": connection.execute("""
                    SELECT COUNT(*)
                    FROM submissions
                    WHERE guild_id = ?
                      AND status IN ('pending', 'held')
                """, (guild_id,)).fetchone()[0],
                "active_games": connection.execute("""
                    SELECT COUNT(*)
                    FROM guess_games
                    WHERE guild_id = ?
                      AND status = 'active'
                """, (guild_id,)).fetchone()[0],
                "scheduled_games": connection.execute("""
                    SELECT COUNT(*)
                    FROM scheduled_games
                    WHERE guild_id = ?
                      AND status IN ('queued', 'starting', 'running')
                """, (guild_id,)).fetchone()[0],
                "library_items": connection.execute("""
                    SELECT COUNT(*)
                    FROM guess_library_items
                    WHERE guild_id = ?
                """, (guild_id,)).fetchone()[0],
                "enabled_library_items": connection.execute("""
                    SELECT COUNT(*)
                    FROM guess_library_items
                    WHERE guild_id = ?
                      AND status = 'active'
                      AND (enabled IS NULL OR enabled != 0)
                """, (guild_id,)).fetchone()[0],
                "achievements": connection.execute("""
                    SELECT COUNT(*)
                    FROM user_achievements
                    WHERE guild_id = ?
                """, (guild_id,)).fetchone()[0],
            }
            archive = connection.execute("""
                SELECT status, destination, size_bytes, created_at
                FROM backup_archives
                WHERE guild_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
            """, (guild_id,)).fetchone()
            rows.append({
                "guild_id": guild_id,
                "name": option["name"],
                "setup_score": (
                    onboarding.get(guild_id, {}).get("health_score", 0)
                ),
                "storage": forecasts.get(guild_id),
                "backup": backup,
                "last_archive": dict(archive) if archive else {},
                **stats,
            })
    if not use_cache:
        return rows
    return ttl_cache_set(cache_id, rows, 60)


def csv_response(filename, rows, columns):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([row[column] for column in columns])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
        },
    )


def nullable_channel_id(raw_value):
    value = str(raw_value or "").strip()
    if not value:
        return None
    if not value.isdigit():
        raise ValueError("Channel IDs must be numbers.")
    return int(value)


def role_id_list(raw_value):
    role_ids = []
    for value in re_split_ids(raw_value):
        if not value.isdigit():
            raise ValueError("Role IDs must be numbers.")
        role_ids.append(value)
    return sorted(set(role_ids))


def re_split_ids(raw_value):
    return [
        value
        for value in str(raw_value or "").replace(",", " ").split()
        if value.strip()
    ]


def clean_category_name(category):
    return category.lower().strip().replace(" ", "")


def normalize_guess(value):
    cleaned = re.sub(r"[^\w\s]", " ", str(value or "").casefold())
    cleaned = re.sub(r"[_\s]+", " ", cleaned)
    return cleaned.strip()


def parse_answer_aliases(answer):
    aliases = []
    seen = set()
    for part in str(answer or "").split("|"):
        display = part.strip()
        normalized = normalize_guess(display)
        if not display or not normalized or normalized in seen:
            continue
        aliases.append({
            "display": display,
            "normalized": normalized,
        })
        seen.add(normalized)
    return aliases


def parse_metadata_list(raw_value, limit=24, item_limit=40):
    values = []
    seen = set()
    for part in re.split(r"[,|;\n]+", str(raw_value or "")):
        value = re.sub(r"\s+", " ", part.strip())
        if not value:
            continue
        value = value[:item_limit]
        key = value.casefold()
        if key in seen:
            continue
        values.append(value)
        seen.add(key)
        if len(values) >= limit:
            break
    return values


def parse_enabled_field(raw_value, default=True):
    value = str(raw_value if raw_value is not None else "").strip().casefold()
    if not value:
        return 1 if default else 0
    if value in {"1", "true", "yes", "y", "on", "enabled", "active"}:
        return 1
    if value in {"0", "false", "no", "n", "off", "disabled"}:
        return 0
    return 1 if default else 0


def is_allowed_file(filename):
    return Path(filename or "").suffix.lower() in ALLOWED_EXTENSIONS


def get_media_type(filename):
    extension = Path(filename or "").suffix.lower()
    if extension in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
        return "image"
    if extension in {".mp4", ".mov", ".webm", ".mkv"}:
        return "video"
    if extension in {".mp3", ".wav", ".ogg", ".flac", ".m4a"}:
        return "audio"
    return "unknown"


def safe_upload_filename(filename):
    basename = Path(filename or "").name.replace("\\", "_")
    basename = re.sub(r"[^A-Za-z0-9_.-]+", "-", basename).strip("-")
    return basename or "media"


def guess_library_media_metadata(filename, path, content_type=""):
    try:
        size = Path(path).stat().st_size
    except OSError:
        size = 0
    media_type = get_media_type(filename)
    return {
        "filename": filename,
        "media_type": media_type,
        "size": int(size or 0),
        "size_label": format_bytes(int(size or 0)),
        "content_type": content_type or "",
        "thumbnail_path": create_media_thumbnail(path, filename),
    }


def guild_media_size(guild_id):
    folder = MEDIA_DIR / str(guild_id)
    if not folder.exists():
        return 0
    total = 0
    for path in folder.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                pass
    return int(total or 0)


def guild_storage_limit(guild_config, config_data=None):
    guild_config = guild_config or {}
    config_data = config_data or {}
    limits = guild_config.get("limits") or {}
    global_limits = config_data.get("limits") or {}
    raw_limit = limits.get("storage_limit_bytes")
    if raw_limit in (None, "", 0, "0"):
        raw_limit = global_limits.get("guild_storage_limit_bytes")
    try:
        limit = int(raw_limit or 0)
    except (TypeError, ValueError):
        return 0
    return max(0, limit)
def save_guess_library_upload(guild_id, upload, limits):
    if upload is None or not upload.filename:
        raise ValueError("Game media is required.")
    if not is_allowed_file(upload.filename):
        raise ValueError("Game media must be an image, video, or audio file.")

    folder = MEDIA_DIR / str(guild_id) / "guess_library"
    folder.mkdir(parents=True, exist_ok=True)
    filename = safe_upload_filename(upload.filename)
    stored_name = f"{int(time.time())}-{secrets.token_hex(4)}-{filename}"
    path = folder / stored_name
    upload.save(path)
    maybe_compress_image(path, filename)
    scrub_image_metadata(path)

    size = path.stat().st_size if path.exists() else 0
    max_file_bytes = int(limits.get("max_file_bytes", 25 * 1024 * 1024))
    if size <= 0:
        try:
            path.unlink()
        except OSError:
            pass
        raise ValueError("Uploaded media was empty.")
    if max_file_bytes and size > max_file_bytes:
        try:
            path.unlink()
        except OSError:
            pass
        raise ValueError("Uploaded media exceeds the per-file size limit.")

    metadata = guess_library_media_metadata(
        filename,
        path,
        getattr(upload, "mimetype", "") or "",
    )
    return {
        "path": str(path),
        "name": filename,
        "type": metadata["media_type"],
        "size": size,
        "metadata": metadata,
    }


def zip_media_lookup_key(filename):
    value = str(filename or "").strip().replace("\\", "/").lstrip("/")
    value = re.sub(r"/+", "/", value)
    return value.casefold()


class GuessMediaArchiveEntry:
    def __init__(self, filename, file_size=0, member=None, extracted_path=None):
        self.filename = str(filename or "")
        self.file_size = int(file_size or 0)
        self.member = member
        self.extracted_path = Path(extracted_path) if extracted_path else None


class GuessMediaArchive:
    def __init__(self, archive_type, archive=None, temp_dir=None):
        self.archive_type = archive_type
        self.archive = archive
        self.temp_dir = temp_dir

    def open(self, entry, mode="r"):
        if entry.extracted_path:
            return entry.extracted_path.open("rb")
        if self.archive_type in {"zip", "rar"}:
            return self.archive.open(entry.member, "r")
        if self.archive_type == "tar":
            handle = self.archive.extractfile(entry.member)
            if handle is None:
                raise ValueError(f"Media file {entry.filename} could not be opened.")
            return handle
        raise ValueError("Unsupported media archive type.")

    def close(self):
        if self.archive is not None:
            self.archive.close()
        if self.temp_dir is not None:
            self.temp_dir.cleanup()


def guess_archive_extension(filename):
    name = str(filename or "").casefold()
    for suffix in (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz"):
        if name.endswith(suffix):
            return suffix
    return Path(name).suffix


def safe_archive_member_name(filename):
    normalized = zip_media_lookup_key(filename)
    if not normalized or normalized.startswith("/") or any(part in {"", ".", ".."} for part in normalized.split("/")):
        return ""
    return normalized


def add_guess_archive_entry(lookup, entry):
    normalized = safe_archive_member_name(entry.filename)
    if not normalized:
        return
    if not is_allowed_file(entry.filename):
        return
    basename = zip_media_lookup_key(Path(normalized).name)
    lookup.setdefault(normalized, entry)
    lookup.setdefault(basename, entry)


def open_guess_media_zip(upload):
    if upload is None or not upload.filename:
        return None, {}
    extension = guess_archive_extension(upload.filename)
    allowed_extensions = {".zip", ".7z", ".tar", ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz", ".rar"}
    if extension not in allowed_extensions:
        raise ValueError("Media archive must be a .zip, .7z, .tar, .tar.gz, .tgz, or .rar file.")
    raw_content = upload.stream.read()
    if not raw_content:
        raise ValueError("Media archive file was empty.")
    lookup = {}

    if extension == ".zip":
        try:
            zip_archive = zipfile.ZipFile(io.BytesIO(raw_content))
        except zipfile.BadZipFile as archive_error:
            raise ValueError("Media ZIP could not be opened.") from archive_error
        archive = GuessMediaArchive("zip", zip_archive)
        for info in zip_archive.infolist():
            if info.is_dir():
                continue
            add_guess_archive_entry(lookup, GuessMediaArchiveEntry(info.filename, info.file_size, info))
        return archive, lookup

    if extension in {".tar", ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz"}:
        try:
            tar_archive = tarfile.open(fileobj=io.BytesIO(raw_content), mode="r:*")
        except tarfile.TarError as archive_error:
            raise ValueError("Media TAR archive could not be opened.") from archive_error
        archive = GuessMediaArchive("tar", tar_archive)
        for member in tar_archive.getmembers():
            if not member.isfile():
                continue
            add_guess_archive_entry(lookup, GuessMediaArchiveEntry(member.name, member.size, member))
        return archive, lookup

    if extension == ".7z":
        try:
            import py7zr
        except ImportError as import_error:
            raise ValueError("7z media imports need the optional py7zr package. Add SANA_ARCHIVE_IMPORTS=1 to the server's env file and run sana-update.") from import_error
        temp_dir = tempfile.TemporaryDirectory(prefix="sana-7z-media-")
        try:
            with py7zr.SevenZipFile(io.BytesIO(raw_content), mode="r") as seven_archive:
                safe_names = [name for name in seven_archive.getnames() if safe_archive_member_name(name) and is_allowed_file(name)]
                if safe_names:
                    seven_archive.extract(path=temp_dir.name, targets=safe_names)
        except Exception as archive_error:
            temp_dir.cleanup()
            raise ValueError("Media 7z archive could not be opened.") from archive_error
        archive = GuessMediaArchive("7z", None, temp_dir)
        for extracted in Path(temp_dir.name).rglob("*"):
            if not extracted.is_file():
                continue
            relative_name = extracted.relative_to(temp_dir.name).as_posix()
            add_guess_archive_entry(lookup, GuessMediaArchiveEntry(relative_name, extracted.stat().st_size, extracted_path=extracted))
        return archive, lookup

    if extension == ".rar":
        try:
            import rarfile
        except ImportError as import_error:
            raise ValueError("RAR media imports need the optional rarfile package and a RAR tool such as unar, unrar or bsdtar. Add SANA_ARCHIVE_IMPORTS=1 to the server's env file and run sana-update.") from import_error
        try:
            rar_archive = rarfile.RarFile(io.BytesIO(raw_content))
        except rarfile.Error as archive_error:
            raise ValueError("Media RAR archive could not be opened.") from archive_error
        archive = GuessMediaArchive("rar", rar_archive)
        for info in rar_archive.infolist():
            if info.isdir():
                continue
            add_guess_archive_entry(lookup, GuessMediaArchiveEntry(info.filename, info.file_size, info))
        return archive, lookup

    raise ValueError("Unsupported media archive type.")


def save_guess_library_zip_media(guild_id, archive, info, limits):
    if archive is None or info is None:
        return None
    filename = safe_upload_filename(Path(info.filename).name)
    if not is_allowed_file(filename):
        raise ValueError(f"Media file {filename} is not an allowed type.")
    max_file_bytes = int(limits.get("max_file_bytes", 25 * 1024 * 1024))
    if max_file_bytes and int(info.file_size or 0) > max_file_bytes:
        raise ValueError(f"Media file {filename} exceeds the per-file size limit.")
    folder = MEDIA_DIR / str(guild_id) / "guess_library"
    folder.mkdir(parents=True, exist_ok=True)
    stored_name = f"{int(time.time())}-{secrets.token_hex(4)}-{filename}"
    path = folder / stored_name
    with archive.open(info, "r") as source, path.open("wb") as destination:
        shutil.copyfileobj(source, destination)
    maybe_compress_image(path, filename)
    size = path.stat().st_size if path.exists() else 0
    if size <= 0:
        try:
            path.unlink()
        except OSError:
            pass
        raise ValueError(f"Media file {filename} was empty.")
    if max_file_bytes and size > max_file_bytes:
        try:
            path.unlink()
        except OSError:
            pass
        raise ValueError(f"Media file {filename} exceeds the per-file size limit.")
    metadata = guess_library_media_metadata(filename, path, f"application/x-{archive.archive_type}")
    return {
        "path": str(path),
        "name": filename,
        "type": metadata["media_type"],
        "size": size,
        "metadata": metadata,
    }


class LocalStoredUpload:
    def __init__(self, filename, path):
        self.filename = filename
        self.stream = Path(path).open("rb")

    def close(self):
        try:
            self.stream.close()
        except OSError:
            pass


def sqlite_error_is_locked(error):
    return "database is locked" in str(error).lower() or "database table is locked" in str(error).lower()


def run_sqlite_write_with_retry(operation, attempts=6, initial_delay=0.35):
    delay = float(initial_delay)
    last_error = None
    for attempt in range(1, int(attempts) + 1):
        try:
            with database() as connection:
                return operation(connection)
        except sqlite3.OperationalError as error:
            if not sqlite_error_is_locked(error) or attempt >= int(attempts):
                raise
            last_error = error
            time.sleep(delay)
            delay = min(delay * 1.8, 4.0)
    if last_error:
        raise last_error
    return None
def update_guess_import_progress(job_id, **progress):
    if not job_id:
        return
    snapshot = {
        "stage": progress.pop("stage", "running"),
        **progress,
        "updated_at": utc_now_iso(),
    }
    update_background_job(
        job_id,
        result_json=json.dumps(snapshot, separators=(",", ":")),
    )


def stage_guess_library_bulk_import_uploads(csv_upload, media_upload=None):
    if csv_upload is None or not csv_upload.filename:
        raise ValueError("Choose a CSV file to import.")
    token = f"{int(time.time())}-{secrets.token_hex(8)}"
    folder = IMPORT_JOB_DIR / token
    folder.mkdir(parents=True, exist_ok=False)
    csv_path = folder / "import.csv"
    csv_upload.save(csv_path)
    if not csv_path.exists() or csv_path.stat().st_size <= 0:
        shutil.rmtree(folder, ignore_errors=True)
        raise ValueError("CSV file was empty.")
    payload = {
        "csv_path": str(csv_path),
        "staging_dir": str(folder),
        "csv_filename": safe_upload_filename(csv_upload.filename),
    }
    if media_upload is not None and media_upload.filename:
        archive_name = safe_upload_filename(media_upload.filename)
        archive_path = folder / f"media-{archive_name}"
        media_upload.save(archive_path)
        if not archive_path.exists() or archive_path.stat().st_size <= 0:
            shutil.rmtree(folder, ignore_errors=True)
            raise ValueError("Media archive file was empty.")
        payload.update({
            "archive_path": str(archive_path),
            "archive_filename": archive_name,
            "archive_size": archive_path.stat().st_size,
        })
    return payload


class BackgroundJobCancelled(Exception):
    pass


def background_job_cancel_requested(job_id):
    if not job_id:
        return False
    with closing(connect_db()) as connection:
        row = connection.execute(
            "SELECT status FROM background_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
    return bool(row and row["status"] == "canceled")


def ensure_background_job_not_canceled(job_id):
    if background_job_cancel_requested(job_id):
        raise BackgroundJobCancelled("Import canceled by an admin.")


def cancel_background_job(job_id, actor_id="", actor_name=""):
    with database() as connection:
        job = connection.execute(
            "SELECT * FROM background_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        if not job:
            raise ValueError("Import job was not found.")
        if job["job_type"] != "guess_library_bulk_import":
            raise ValueError("Only Game Library import jobs can be canceled from this page.")
        if job["status"] not in {"queued", "running", "retry"}:
            raise ValueError("Only queued or running imports can be canceled.")
        connection.execute(
            """
            UPDATE background_jobs
            SET status = 'canceled', error = ?, finished_at = ?
            WHERE id = ?
            """,
            ("Canceled by admin.", utc_now_iso(), job_id),
        )
        add_admin_audit_log(
            connection,
            job["guild_id"],
            "cancel_guess_library_import",
            actor_id,
            actor_name,
            "background_job",
            str(job_id),
            f"Canceled Game Library import job {job_id}.",
        )
        payload = json.loads(job["payload_json"] or "{}")
        was_queued = job["status"] in {"queued", "retry"}
    if was_queued:
        staging_dir = payload.get("staging_dir") or ""
        if staging_dir:
            shutil.rmtree(staging_dir, ignore_errors=True)
    return job


def retry_guess_library_import_job(job_id, actor_id="", actor_name=""):
    with database() as connection:
        job = connection.execute(
            "SELECT * FROM background_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        if not job:
            raise ValueError("Import job was not found.")
        if job["job_type"] != "guess_library_bulk_import":
            raise ValueError("Only Game Library import jobs can be retried from this page.")
        if job["status"] not in {"failed", "canceled"}:
            raise ValueError("Only failed or canceled imports can be retried.")
        payload = json.loads(job["payload_json"] or "{}")
        staging_dir = Path(payload.get("staging_dir") or "")
        if not staging_dir or not staging_dir.exists():
            raise ValueError("The staged import files are gone. Upload the CSV/archive again.")
        connection.execute(
            """
            UPDATE background_jobs
            SET status = 'retry', error = '', started_at = NULL, finished_at = NULL
            WHERE id = ?
            """,
            (job_id,),
        )
        add_admin_audit_log(
            connection,
            job["guild_id"],
            "retry_guess_library_import",
            actor_id,
            actor_name,
            "background_job",
            str(job_id),
            f"Retried Game Library import job {job_id}.",
        )
    start_background_job(job_id)
    return job


def delete_guess_library_import_files(job_id, actor_id="", actor_name=""):
    with database() as connection:
        job = connection.execute(
            "SELECT * FROM background_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        if not job:
            raise ValueError("Import job was not found.")
        if job["job_type"] != "guess_library_bulk_import":
            raise ValueError("Only Game Library import files can be deleted from this page.")
        if job["status"] in {"queued", "running", "retry"}:
            raise ValueError("Cancel the import before deleting staged files.")
        payload = json.loads(job["payload_json"] or "{}")
        staging_dir = Path(payload.get("staging_dir") or "")
        if staging_dir and staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        connection.execute(
            """
            UPDATE background_jobs
            SET error = CASE
                    WHEN COALESCE(error, '') = '' THEN 'Staged files deleted by admin.'
                    ELSE error || ' Staged files deleted by admin.'
                END,
                finished_at = COALESCE(finished_at, ?)
            WHERE id = ?
            """,
            (utc_now_iso(), job_id),
        )
        add_admin_audit_log(
            connection,
            job["guild_id"],
            "delete_guess_library_import_files",
            actor_id,
            actor_name,
            "background_job",
            str(job_id),
            f"Deleted staged files for Game Library import job {job_id}.",
        )
    return job


def run_guess_library_bulk_import(
    guild_id,
    csv_path,
    media_archive_path="",
    media_archive_filename="",
    actor_id="",
    actor_name="",
    job_id=None,
):
    config_data = load_config()
    if guild_id not in set(config_data.get("guilds", {}).keys()):
        raise ValueError("Choose a valid Discord server.")
    ensure_background_job_not_canceled(job_id)
    update_guess_import_progress(job_id, stage="reading_csv", guild_id=guild_id)
    raw_content = Path(csv_path).read_bytes()
    if not raw_content:
        raise ValueError("CSV file was empty.")
    try:
        decoded = raw_content.decode("utf-8-sig")
    except UnicodeDecodeError as decode_error:
        raise ValueError("CSV must be UTF-8 encoded.") from decode_error
    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise ValueError("CSV must include a header row.")

    media_archive = None
    media_lookup = {}
    stored_upload = None
    if media_archive_path:
        ensure_background_job_not_canceled(job_id)
        update_guess_import_progress(
            job_id,
            stage="opening_archive",
            guild_id=guild_id,
            archive=media_archive_filename or Path(media_archive_path).name,
            archive_size=Path(media_archive_path).stat().st_size if Path(media_archive_path).exists() else 0,
        )
        stored_upload = LocalStoredUpload(
            media_archive_filename or Path(media_archive_path).name,
            media_archive_path,
        )
        try:
            media_archive, media_lookup = open_guess_media_zip(stored_upload)
            ensure_background_job_not_canceled(job_id)
        finally:
            stored_upload.close()
        update_guess_import_progress(
            job_id,
            stage="archive_indexed",
            guild_id=guild_id,
            media_entries=len(media_lookup),
        )

    max_text_length = int(
        config_data.get("limits", {}).get(
            "max_text_length",
            DEFAULT_LIMITS["max_text_length"],
        )
    )
    imported = 0
    imported_with_media = 0
    missing_media = 0
    skipped = 0
    saved_media_paths = []
    now = utc_now_iso()
    storage_limit = guild_storage_limit(
        config_data.get("guilds", {}).get(guild_id, {}),
        config_data,
    )
    try:
        for row_number, raw_row in enumerate(reader, start=1):
            ensure_background_job_not_canceled(job_id)
            row = {
                str(key or "").strip().lower(): str(value or "").strip()
                for key, value in raw_row.items()
            }
            answer_value = (
                row.get("answer")
                or row.get("answers")
                or row.get("answer_aliases")
                or ""
            )
            aliases_value = row.get("aliases") or ""
            alias_source = answer_value
            if aliases_value:
                alias_source = alias_source + "|" + aliases_value.replace(",", "|")
            answer_aliases = parse_answer_aliases(alias_source)
            if not answer_aliases:
                skipped += 1
                continue
            answer_display = answer_aliases[0]["display"]
            normalized_answer = answer_aliases[0]["normalized"]
            title = (row.get("title") or answer_display)[:120]
            prompt_text = (row.get("prompt_text") or row.get("prompt") or "")[:max_text_length]
            category = (row.get("category") or "")[:80]
            hint_text = (row.get("hint") or row.get("hint_text") or "")[:500]
            pack_name = (row.get("pack") or row.get("pack_name") or "")[:80]
            tags = parse_metadata_list(row.get("tags") or "")
            notes = (row.get("notes") or "")[:1000]
            enabled = parse_enabled_field(row.get("enabled"), True)
            try:
                auto_hint_minutes = int(row.get("auto_hint_minutes") or "0")
            except ValueError:
                auto_hint_minutes = 0
            auto_hint_minutes = max(0, min(1440, auto_hint_minutes))
            requested_status = (row.get("status") or "draft").lower()
            media_filename = row.get("media_filename") or row.get("media") or ""
            media_info = None
            if media_filename:
                media_key = zip_media_lookup_key(media_filename)
                media_entry = media_lookup.get(media_key) or media_lookup.get(
                    zip_media_lookup_key(Path(media_filename).name)
                )
                if media_entry:
                    if storage_limit and guild_media_size(guild_id) + int(media_entry.file_size or 0) > storage_limit:
                        raise ValueError("This server has reached its configured media storage limit.")
                    media_info = save_guess_library_zip_media(
                        guild_id,
                        media_archive,
                        media_entry,
                        config_data.get("limits", {}),
                    )
                    saved_media_paths.append(media_info["path"])
                    imported_with_media += 1
                else:
                    missing_media += 1
            status = "draft"
            if requested_status == "disabled":
                status = "disabled"
            elif requested_status == "active" and media_info:
                status = "active"

            row_values = (
                guild_id,
                title,
                normalized_answer,
                answer_display,
                json.dumps(answer_aliases, separators=(",", ":")),
                prompt_text,
                category,
                json.dumps(tags, separators=(",", ":")),
                pack_name,
                enabled,
                notes,
                hint_text,
                auto_hint_minutes,
                media_info["path"] if media_info else "",
                media_info["name"] if media_info else "",
                media_info["type"] if media_info else "unknown",
                int(media_info["size"] or 0) if media_info else 0,
                json.dumps(media_info["metadata"], separators=(",", ":")) if media_info else "{}",
                status,
                actor_name,
                now,
                now,
            )

            def write_import_row(connection, values=row_values):
                connection.execute("""
                    INSERT INTO guess_library_items (
                        guild_id, title, answer, answer_display,
                        answer_aliases_json, prompt_text, category,
                        tags_json, pack_name, enabled, notes,
                        hint_text, auto_hint_minutes, media_path,
                        media_name, media_type, media_size,
                        media_metadata_json, status, times_used,
                        created_by, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """, values)

            run_sqlite_write_with_retry(write_import_row)
            imported += 1
            if job_id and (row_number == 1 or row_number % 10 == 0):
                update_guess_import_progress(
                    job_id,
                    stage="importing_rows",
                    guild_id=guild_id,
                    rows_seen=row_number,
                    imported=imported,
                    attached_media=imported_with_media,
                    missing_media=missing_media,
                    skipped=skipped,
                )

        def write_import_audit(connection):
            add_admin_audit_log(
                connection,
                guild_id,
                "dashboard_bulk_import_guess_library",
                actor_id,
                actor_name,
                "guess_library_item",
                "",
                (
                    f"Imported {imported} library item(s); "
                    f"attached media to {imported_with_media}; "
                    f"missing media for {missing_media}; skipped {skipped}."
                ),
            )
        run_sqlite_write_with_retry(write_import_audit)
    except Exception:
        for saved_path in saved_media_paths:
            delete_guess_library_media(saved_path)
        raise
    finally:
        if media_archive is not None:
            media_archive.close()
    result = {
        "stage": "complete",
        "guild_id": guild_id,
        "imported": imported,
        "attached_media": imported_with_media,
        "missing_media": missing_media,
        "skipped": skipped,
    }
    update_guess_import_progress(job_id, **result)
    return result
def delete_guess_library_media(stored_path):
    relative_path = media_relative_path(stored_path)
    if not relative_path:
        return
    file_path = (MEDIA_DIR / relative_path).resolve()
    try:
        file_path.relative_to(MEDIA_DIR)
    except ValueError:
        return
    if file_path.is_file():
        try:
            file_path.unlink()
        except OSError:
            pass
    thumb_path = thumbnail_path_for_media(file_path)
    if thumb_path and thumb_path.is_file():
        try:
            thumb_path.unlink()
        except OSError:
            pass


def guess_library_import_stage_label(status, stage):
    stage = str(stage or "").strip() or str(status or "queued")
    labels = {
        "queued": "Waiting for the dashboard worker to start.",
        "running": "Worker is active.",
        "reading_csv": "CSV accepted; reading rows now.",
        "opening_archive": "Media archive accepted; opening/extracting index now.",
        "archive_indexed": "Archive opened; matching CSV rows to media files.",
        "importing_rows": "Rows are being saved into the Game Library.",
        "complete": "Import finished.",
        "canceled": "Import was canceled by an admin.",
        "failed": "Import failed. Check the error on this row.",
    }
    return labels.get(stage, stage.replace("_", " ").title())


def kick_queued_background_jobs(job_type=None, limit=5):
    where = ["status = 'queued'"]
    params = []
    if job_type:
        where.append("job_type = ?")
        params.append(str(job_type))
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT id
            FROM background_jobs
            WHERE {' AND '.join(where)}
            ORDER BY id ASC
            LIMIT ?
        """, params + [int(limit)]).fetchall()
    for row in rows:
        start_background_job(int(row["id"]))

def recent_guess_library_import_jobs(limit=8, guild_id=None):
    kick_queued_background_jobs("guess_library_bulk_import", limit=3)
    where = ["job_type = ?"]
    params = ["guess_library_bulk_import"]
    if guild_id:
        where.append("guild_id = ?")
        params.append(str(guild_id))
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT *
            FROM background_jobs
            WHERE {' AND '.join(where)}
            ORDER BY id DESC
            LIMIT ?
        """, params + [int(limit)]).fetchall()
    jobs = []
    for row in rows:
        job = dict(row)
        try:
            payload = json.loads(job.get("payload_json") or "{}")
        except (TypeError, ValueError):
            payload = {}
        try:
            result = json.loads(job.get("result_json") or "{}")
        except (TypeError, ValueError):
            result = {}
        stage = result.get("stage") or job.get("status") or "queued"
        archive_size = result.get("archive_size") or payload.get("archive_size") or 0
        try:
            archive_size = int(archive_size or 0)
        except (TypeError, ValueError):
            archive_size = 0
        job.update({
            "payload": payload,
            "result": result,
            "csv_filename": payload.get("csv_filename") or Path(payload.get("csv_path") or "").name,
            "archive_filename": payload.get("archive_filename") or result.get("archive") or "",
            "archive_size_label": format_bytes(archive_size) if archive_size else "",
            "stage": stage,
            "stage_label": guess_library_import_stage_label(job.get("status"), stage),
            "media_entries": int(result.get("media_entries") or 0),
            "rows_seen": int(result.get("rows_seen") or 0),
            "imported": int(result.get("imported") or 0),
            "attached_media": int(result.get("attached_media") or 0),
            "missing_media": int(result.get("missing_media") or 0),
            "skipped": int(result.get("skipped") or 0),
            "can_cancel": job.get("status") in {"queued", "running", "retry"},
            "can_retry": job.get("status") in {"failed", "canceled"} and bool(payload.get("staging_dir") and Path(payload.get("staging_dir")).exists()),
            "can_delete_files": job.get("status") in {"failed", "canceled"} and bool(payload.get("staging_dir") and Path(payload.get("staging_dir")).exists()),
        })
        jobs.append(job)
    return jobs
def validate_time(value):
    value = str(value or "").strip()
    if not re.match(r"^\d{2}:\d{2}$", value):
        raise ValueError("Time must be HH:MM.")
    hour, minute = [int(part) for part in value.split(":")]
    if hour > 23 or minute > 59:
        raise ValueError("Time must be between 00:00 and 23:59.")
    return value


def feature_enabled(guild_config, feature):
    if (guild_config or {}).get("bot_access_disabled"):
        return False
    features = (guild_config or {}).get("features") or {}
    return bool(features.get(feature, DEFAULT_FEATURES.get(feature, True)))


def feature_guild_ids(config_data, feature):
    return {
        guild_id
        for guild_id, guild_config in (config_data.get("guilds") or {}).items()
        if feature_enabled(guild_config, feature)
    }


def guild_id_filter(column, guild_ids):
    guild_ids = sorted(str(guild_id) for guild_id in (guild_ids or set()))
    if not guild_ids:
        return "1 = 0", []
    placeholders = ", ".join("?" for _ in guild_ids)
    return f"{column} IN ({placeholders})", guild_ids


def admin_scope_filter(column, config_data=None, include_global=False, minimum_role="moderator"):
    if is_bot_owner_username(current_admin_username()):
        return "1 = 1", []
    filter_sql, parameters = guild_id_filter(
        column,
        current_admin_allowed_guild_ids(config_data, minimum_role),
    )
    if include_global:
        filter_sql = f"({filter_sql} OR {column} IS NULL OR {column} = '')"
    return filter_sql, parameters


def current_endpoint_minimum_guild_role(default_role="moderator"):
    if not has_request_context():
        return normalize_role(default_role)
    return normalize_role(
        ADMIN_ENDPOINT_GUILD_ROLE_REQUIREMENTS.get(
            request.endpoint,
            default_role,
        )
    )


def guild_options(config_data=None, public_only=False, cross_server_only=False, minimum_role=None):
    config_data = config_data or load_config()
    allowed_admin_ids = None
    allowed_account_ids = None
    if has_request_context() and is_admin_logged_in() and not is_bot_owner_username(current_admin_username()):
        allowed_admin_ids = current_admin_allowed_guild_ids(
            config_data,
            minimum_role or current_endpoint_minimum_guild_role(),
        )
    elif public_only and has_request_context() and is_account_logged_in():
        allowed_account_ids = current_account_allowed_guild_ids(config_data)
    options = []
    for guild_id, guild_config in sorted(
        (config_data.get("guilds") or {}).items(),
        key=lambda item: (
            item[1].get("guild_name") or item[0]
        ).casefold(),
    ):
        if guild_config.get("bot_access_disabled") and (
            not has_request_context() or not is_bot_owner_username(current_admin_username())
        ):
            continue
        if allowed_admin_ids is not None and str(guild_id) not in allowed_admin_ids:
            continue
        if allowed_account_ids is not None and str(guild_id) not in allowed_account_ids:
            continue
        if public_only and not feature_enabled(guild_config, "public_gallery"):
            continue
        if cross_server_only and not feature_enabled(guild_config, "cross_server_gallery"):
            continue
        display_name = (
            guild_config.get("brand_name")
            or guild_config.get("guild_name")
            or f"Discord {guild_id}"
        )
        options.append({
            "id": guild_id,
            "name": display_name,
            "guild_name": guild_config.get("guild_name") or display_name,
            "brand_accent": guild_config.get("brand_accent") or "#7c9cff",
            "brand_logo_url": guild_config.get("brand_logo_url") or "",
            "bot_nickname": guild_config.get("bot_nickname") or "",
        })
    return options


def guild_name_map(config_data=None):
    return {
        option["id"]: option["name"]
        for option in guild_options(config_data)
    }


def sidebar_server_options(config_data=None):
    config_data = config_data or load_config()
    # every server the signed-in account belongs to (any role)
    allowed_ids = current_account_allowed_guild_ids(config_data) if signed_in_username() else set()
    options = []
    for guild_id, guild_config in sorted(
        (config_data.get("guilds") or {}).items(),
        key=lambda item: (
            item[1].get("guild_name") or item[0]
        ).casefold(),
    ):
        if str(guild_id) not in allowed_ids:
            continue
        display_name = (
            guild_config.get("brand_name")
            or guild_config.get("guild_name")
            or f"Discord {guild_id}"
        )
        options.append({
            "id": guild_id,
            "name": display_name,
        })
    return options


def public_app_metadata():
    public_url = configured_public_url()
    invite_url = bot_invite_url(public_url=public_url)
    return {
        "name": os.getenv("SDAC_PUBLIC_BOT_NAME", "Sana-Chan Bot").strip() or "Sana-Chan Bot",
        "tagline": os.getenv("SDAC_PUBLIC_TAGLINE", "Screenshot, media, and guessing-game management for Discord communities.").strip(),
        "client_id": bot_client_id(),
        "invite_url": invite_url,
        "public_url": public_url,
        "support_url": os.getenv("SDAC_SUPPORT_URL", "").strip(),
        "privacy_url": os.getenv("SDAC_PRIVACY_URL", "").strip() or (f"{public_url}/privacy" if public_url else ""),
        "terms_url": os.getenv("SDAC_TERMS_URL", "").strip() or (f"{public_url}/terms" if public_url else ""),
        "github_url": os.getenv("SDAC_GITHUB_URL", "https://github.com/BaytaeTistear/SDAC-Bot").strip(),
        "wiki_url": os.getenv("SDAC_WIKI_URL", "https://github.com/BaytaeTistear/SDAC-Bot/wiki").strip(),
        "permissions": bot_invite_permissions(),
    }


def configured_public_url(prefer_request=False):
    public_url = (
        os.getenv("SANA_PUBLIC_URL")
        or os.getenv("SDAC_PUBLIC_URL")
        or os.getenv("SANA_DASHBOARD_URL")
        or os.getenv("SDAC_DASHBOARD_URL")
        or ""
    ).strip().rstrip("/")
    domain = (os.getenv("SANA_DOMAIN") or os.getenv("SDAC_DOMAIN") or "").strip().strip("/")
    if not public_url and domain:
        public_url = f"https://{domain}"
    if public_url == "https://freethefuishies.us.to":
        public_url = DEFAULT_PUBLIC_DASHBOARD_URL
    if not public_url and prefer_request and has_request_context():
        public_url = request.host_url.rstrip("/")
    return public_url


def secure_cookies_wanted():
    """Sign-in cookies are HTTPS-only when the site's public address is
    HTTPS. SDAC_SECURE_COOKIES=0/1 overrides (0 for testing over plain HTTP)."""
    setting = os.getenv("SDAC_SECURE_COOKIES", "").strip().casefold()
    if setting in {"0", "false", "no", "off"}:
        return False
    if setting in {"1", "true", "yes", "on"}:
        return True
    return configured_public_url().startswith("https://")


app.config.update(
    SESSION_COOKIE_SECURE=secure_cookies_wanted(),
    REMEMBER_COOKIE_SECURE=secure_cookies_wanted(),
)


def dashboard_oauth_callback_url(public_url=None):
    base_url = (public_url or configured_public_url(prefer_request=True)).strip().rstrip("/")
    return f"{base_url}/account/oauth/callback" if base_url else ""


def is_cloudflare_quick_tunnel_url(public_url=None):
    value = (public_url or configured_public_url()).strip().lower()
    return ".trycloudflare.com" in value


def public_url_launch_status():
    public_url = configured_public_url(prefer_request=True)
    callback_url = dashboard_oauth_callback_url(public_url)
    if not public_url:
        return {
            "ok": False,
            "state": "Missing",
            "public_url": "",
            "callback_url": "",
            "detail": "Set SANA_PUBLIC_URL to the public dashboard URL before enabling Discord OAuth.",
            "next_step": "Set SANA_PUBLIC_URL, restart dashboard and bot, then add the callback URL in Discord Developer Portal.",
        }
    if is_cloudflare_quick_tunnel_url(public_url):
        return {
            "ok": False,
            "state": "Temporary",
            "public_url": public_url,
            "callback_url": callback_url,
            "detail": "This is a Cloudflare quick tunnel URL. It is fine for testing, but it may change after restart.",
            "next_step": "Use this callback for testing now. Before public launch, move to a stable URL or be ready to update Discord OAuth whenever the tunnel changes.",
        }
    if not public_url.startswith("https://"):
        return {
            "ok": False,
            "state": "Needs HTTPS",
            "public_url": public_url,
            "callback_url": callback_url,
            "detail": "The public dashboard URL is not HTTPS.",
            "next_step": "Use HTTPS for Discord OAuth and app login.",
        }
    return {
        "ok": True,
        "state": "Stable",
        "public_url": public_url,
        "callback_url": callback_url,
        "detail": "Public URL is configured and does not look like a temporary quick tunnel.",
        "next_step": "Add the callback URL in Discord Developer Portal and run a login test.",
    }


def google_play_test_account_status():
    try:
        user = dashboard_user("default")
    except sqlite3.Error as error:
        return {
            "ok": False,
            "state": "Unavailable",
            "detail": f"Could not check the Default account: {error}",
            "next_step": "Open Users and verify the permanent tester account manually.",
        }
    if not user:
        return {
            "ok": False,
            "state": "Missing",
            "detail": "Default Google Play tester account was not found.",
            "next_step": "Run database migrations or create a low-access tester account for Google Play review.",
        }
    role = normalize_role(user["role"] or "not_added")
    disabled = bool(user["disabled"])
    low_access = role in {"not_added", "user"}
    return {
        "ok": (not disabled) and low_access,
        "state": "Ready" if (not disabled and low_access) else "Too much access" if not low_access else "Disabled",
        "detail": f"Default account role is {role}; disabled={disabled}.",
        "next_step": "Keep this account active only as Not Added/User for Google Play testing; do not grant moderator, owner, admin, or bot owner access.",
    }

def bot_client_id():
    return (
        os.getenv("SDAC_BOT_CLIENT_ID")
        or os.getenv("DISCORD_CLIENT_ID")
        or DISCORD_OAUTH_CLIENT_ID
        or ""
    ).strip()


def bot_invite_url(public_url=None):
    client_id = bot_client_id()
    if not client_id:
        return ""
    permissions = bot_invite_permissions()
    scopes = os.getenv("SDAC_BOT_SCOPES", "bot applications.commands").strip() or "bot applications.commands"
    params = {
        "client_id": client_id,
        "permissions": permissions,
        "scope": scopes,
    }
    redirect_uri = os.getenv("SDAC_BOT_INVITE_REDIRECT_URI", "").strip()
    if redirect_uri:
        params["redirect_uri"] = redirect_uri
        params["response_type"] = "code"
    elif public_url:
        params["integration_type"] = os.getenv("SDAC_BOT_INTEGRATION_TYPE", "0").strip() or "0"
    return "https://discord.com/oauth2/authorize?" + urlencode(params, quote_via=quote_plus)


def onboarding_item(ok, label, fix, optional=False):
    return {
        "ok": bool(ok),
        "label": label,
        "fix": fix,
        "optional": optional,
    }


def latest_setup_test_rows():
    with closing(connect_db()) as connection:
        rows = connection.execute("""
            SELECT *
            FROM setup_test_runs
            ORDER BY created_at DESC, id DESC
        """).fetchall()
    latest = {}
    for row in rows:
        guild_id = row["guild_id"] or ""
        if guild_id and guild_id not in latest:
            latest[guild_id] = row
    return latest


def season_leaderboard(connection, season, limit=10):
    return connection.execute("""
        SELECT user_id, username, COUNT(*) AS points
        FROM guess_correct_guesses
        WHERE guild_id = ?
          AND guessed_at >= ?
          AND guessed_at <= ?
        GROUP BY user_id, username
        ORDER BY points DESC, MIN(guessed_at) ASC
        LIMIT ?
    """, (
        season["guild_id"],
        season["starts_at"],
        season["ends_at"],
        limit,
    )).fetchall()


def build_onboarding_rows(config_data):
    rows = []
    setup_tests = latest_setup_test_rows()
    allowed_ids = (
        current_admin_allowed_guild_ids(config_data)
        if has_request_context() and is_admin_logged_in()
        else set((config_data.get("guilds") or {}).keys())
    )
    for guild_id, guild_config in sorted(
        (config_data.get("guilds") or {}).items(),
        key=lambda item: (
            item[1].get("guild_name") or item[0]
        ).casefold(),
    ):
        if str(guild_id) not in allowed_ids:
            continue
        categories = guild_config.get("categories") or {}
        approval_enabled = guild_config.get("approval_enabled", False)
        backup = {
            **DEFAULT_GUILD_EXTERNAL_BACKUP,
            **(guild_config.get("external_backup") or {}),
        }
        digest = guild_config.get("notification_digest") or {}
        items = [
            onboarding_item(
                guild_config.get("submit_channel"),
                "Submit channel configured",
                "/setsubmit #channel",
            ),
            onboarding_item(
                categories,
                "At least one submission category",
                "/setcategory category #channel",
            ),
            onboarding_item(
                guild_config.get("timezone"),
                "Timezone configured",
                "/settimezone America/New_York",
            ),
            onboarding_item(
                not approval_enabled or guild_config.get("approval_channel"),
                "Approval channel ready when approval is enabled",
                "/setapproval enabled #channel",
            ),
            onboarding_item(
                guild_config.get("error_channel"),
                "Error notification channel",
                "/seterrorchannel #staff-errors",
                optional=True,
            ),
            onboarding_item(
                guild_config.get("game_summary_channel"),
                "Guessing game summary channel",
                "/setgamesummarychannel #channel",
                optional=True,
            ),
            onboarding_item(
                guild_config.get("daily_top_channel"),
                "Weekly top submissions channel",
                "/setweeklychannel #channel",
                optional=True,
            ),
            onboarding_item(
                guild_config.get("admin_role_ids"),
                "SDAC admin role",
                "/setadminrole @role",
                optional=True,
            ),
            onboarding_item(
                guild_config.get("brand_name"),
                "Server branding",
                "/setbranding name:#7c9cff",
                optional=True,
            ),
            onboarding_item(
                guild_config.get("bot_nickname"),
                "Bot name chosen",
                "/sana -> Setup -> Bot Name",
                optional=True,
            ),
            onboarding_item(
                config_data.get("bot_avatar_updated_at"),
                "Bot image chosen",
                "/sana -> Setup -> Bot Image or dashboard Settings",
                optional=True,
            ),
            onboarding_item(
                backup.get("enabled") and backup.get("remote"),
                "Per-server backup target",
                "/backupguide provider then /backupsetup",
                optional=True,
            ),
            onboarding_item(
                backup.get("zip_backups", True),
                "Zip backup archives enabled",
                "/backupsetup zip_backups:true",
                optional=True,
            ),
            onboarding_item(
                digest.get("enabled") and digest.get("channel_id"),
                "Admin notification digest",
                "/setdigest true weekly #channel",
                optional=True,
            ),
        ]
        required_items = [item for item in items if not item["optional"]]
        optional_items = [item for item in items if item["optional"]]
        weighted_total = len(required_items) * 2 + len(optional_items)
        weighted_complete = (
            sum(1 for item in required_items if item["ok"]) * 2
            + sum(1 for item in optional_items if item["ok"])
        )
        health_score = (
            round((weighted_complete / weighted_total) * 100)
            if weighted_total
            else 100
        )
        rows.append({
            "id": guild_id,
            "name": (
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or f"Discord {guild_id}"
            ),
            "guild_name": guild_config.get("guild_name") or f"Discord {guild_id}",
            "brand_accent": guild_config.get("brand_accent") or "#7c9cff",
            "brand_logo_url": guild_config.get("brand_logo_url") or "",
            "bot_nickname": guild_config.get("bot_nickname") or "",
            "last_setup_test": setup_tests.get(guild_id),
            "command_steps": [
                "/setup",
                "/setupstatus",
                "/setuptest",
                "/settings",
                "/checkpermissions",
            ],
            "items": items,
            "complete_count": sum(1 for item in required_items if item["ok"]),
            "total_count": len(required_items),
            "optional_complete_count": sum(
                1 for item in optional_items if item["ok"]
            ),
            "optional_total_count": len(optional_items),
            "health_score": health_score,
        })
    return rows


def selected_guild_id(options):
    valid_ids = {str(option["id"]) for option in options}
    requested = request.values.get("guild_id", "").strip()
    if requested == "all":
        session.pop("sdac_guild_id", None)
        return ""
    if requested in valid_ids:
        session["sdac_guild_id"] = requested
        return requested

    stored = str(session.get("sdac_guild_id", "") or "")
    if stored in valid_ids:
        return stored
    session.pop("sdac_guild_id", None)
    return ""


def safe_backup_label(label):
    return "".join(
        character if character.isalnum() or character in "_.-" else "-"
        for character in label
    ).strip("-") or "backup"


def cleanup_old_database_backups():
    if not BACKUP_DIR.exists():
        return
    backups = sorted(
        BACKUP_DIR.glob("sdac-*.db"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for backup_path in backups[BACKUP_KEEP_COUNT:]:
        try:
            backup_path.unlink()
        except OSError:
            pass


def create_database_backup(label):
    if not DB_FILE.exists():
        return None, False, "Database file does not exist."

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = BACKUP_DIR / f"sdac-{safe_backup_label(label)}.db"
    if backup_path.exists():
        return backup_path, False, "Backup already exists."

    source = sqlite3.connect(DB_FILE)
    destination = sqlite3.connect(backup_path)
    try:
        with destination:
            source.backup(destination)
    finally:
        destination.close()
        source.close()

    cleanup_old_database_backups()
    record_backup_integrity(backup_path)
    return backup_path, True, "Backup created."


def backup_sha256(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def record_backup_integrity(backup_path, restore_status="", restore_details=""):
    if not backup_path or not Path(backup_path).is_file():
        return
    backup_path = Path(backup_path)
    stat = backup_path.stat()
    digest = backup_sha256(backup_path)
    with database() as connection:
        connection.execute("""
            INSERT INTO backup_integrity (
                backup_name, sha256, size_bytes, restore_status,
                restore_details, checked_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(backup_name) DO UPDATE SET
                sha256 = excluded.sha256,
                size_bytes = excluded.size_bytes,
                restore_status = COALESCE(NULLIF(excluded.restore_status, ''), backup_integrity.restore_status),
                restore_details = COALESCE(NULLIF(excluded.restore_details, ''), backup_integrity.restore_details),
                checked_at = excluded.checked_at
        """, (
            backup_path.name,
            digest,
            int(stat.st_size),
            restore_status,
            restore_details,
            utc_now_iso(),
        ))


def add_admin_audit_log(
    connection,
    guild_id,
    action,
    actor_user_id,
    actor_username,
    target_type="",
    target_id="",
    details="",
):
    connection.execute("""
        INSERT INTO admin_audit_log (
            guild_id, action, actor_user_id, actor_username,
            target_type, target_id, details, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(guild_id) if guild_id is not None else None,
        action,
        str(actor_user_id) if actor_user_id is not None else "",
        str(actor_username) if actor_username is not None else "",
        target_type,
        str(target_id) if target_id is not None else "",
        details,
        utc_now_iso(),
    ))


def available_submission_months(connection, guild_id="", guild_ids=None):
    submission_where = """
            WHERE COALESCE(created_at, submitted_at) IS NOT NULL
              AND COALESCE(created_at, submitted_at) != ''
    """
    submission_parameters = []
    snapshot_where = ""
    snapshot_parameters = []
    if guild_id:
        submission_where += " AND guild_id = ?"
        submission_parameters.append(guild_id)
        snapshot_where = "WHERE guild_id = ?"
        snapshot_parameters.append(guild_id)
    elif guild_ids is not None:
        submission_filter, submission_parameters = guild_id_filter(
            "guild_id",
            guild_ids,
        )
        submission_where += " AND " + submission_filter
        snapshot_filter, snapshot_parameters = guild_id_filter(
            "guild_id",
            guild_ids,
        )
        snapshot_where = "WHERE " + snapshot_filter

    months = {
        row["month"]
        for row in connection.execute("""
            SELECT DISTINCT substr(COALESCE(created_at, submitted_at), 1, 7) AS month
            FROM submissions
            """ + submission_where, submission_parameters)
        if row["month"]
    }
    months.update(
        row["month"]
        for row in connection.execute(f"""
            SELECT DISTINCT month
            FROM monthly_submission_top
            {snapshot_where}
        """, snapshot_parameters)
        if row["month"]
    )
    return sorted(months, reverse=True)


def available_guess_months(connection, guild_ids=None):
    where = "WHERE month IS NOT NULL AND month != ''"
    parameters = []
    if guild_ids is not None:
        guild_filter, parameters = guild_id_filter("guild_id", guild_ids)
        where += " AND " + guild_filter
    months = [
        row["month"]
        for row in connection.execute(f"""
            SELECT DISTINCT month
            FROM guess_points
            {where}
            ORDER BY month DESC
        """, parameters)
        if row["month"]
    ]
    current_month = current_month_key()
    if current_month not in months:
        months.insert(0, current_month)
    return months


def preserve_monthly_submission_top(connection, month):
    existing = connection.execute("""
        SELECT 1
        FROM monthly_submission_top
        WHERE month = ?
        LIMIT 1
    """, (month,)).fetchone()
    if existing:
        return

    rows = connection.execute("""
        SELECT *
        FROM submissions
        WHERE status = 'posted'
          AND substr(COALESCE(created_at, submitted_at), 1, 7) = ?
        ORDER BY category ASC, stars DESC, created_at DESC, id DESC
    """, (month,)).fetchall()

    ranks_by_category = {}
    captured_at = utc_now_iso()
    for row in rows:
        category = row["category"] or "Uncategorized"
        rank = ranks_by_category.get(category, 0) + 1
        if rank > 10:
            continue
        ranks_by_category[category] = rank
        connection.execute("""
            INSERT OR IGNORE INTO monthly_submission_top (
                month, category, rank, submission_id, guild_id,
                original_message_id, repost_message_id, repost_channel_id,
                user_id, username, message_text, file_paths, media_paths,
                media_names, media_types, media_sizes, media_metadata_json,
                stars, voters, submitted_at, created_at, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            month,
            category,
            rank,
            row["id"],
            row["guild_id"],
            row["original_message_id"],
            row["repost_message_id"],
            row["repost_channel_id"],
            row["user_id"],
            row["username"],
            row["message_text"],
            row["file_paths"],
            row["media_paths"],
            row["media_names"],
            row["media_types"],
            row["media_sizes"],
            row["media_metadata_json"],
            row["stars"] or 0,
            row["voters"],
            row["submitted_at"],
            row["created_at"],
            captured_at,
        ))


SQLITE_WAL_ENABLED = False


def tune_sqlite_connection(connection):
    global SQLITE_WAL_ENABLED
    if using_postgres():
        return connection
    try:
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA synchronous = NORMAL")
        if not SQLITE_WAL_ENABLED:
            connection.execute("PRAGMA journal_mode = WAL")
            SQLITE_WAL_ENABLED = True
    except sqlite3.Error:
        pass
    return connection


def connect_db():
    return tune_sqlite_connection(connect_database(DB_FILE, timeout=30))


@contextmanager
def database():
    connection = connect_db()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    # Every table, column and index is defined once in database_schema.py;
    # apply_database_migrations() builds or updates the database from it and
    # then runs the numbered upgrade steps.
    with database() as connection:
        apply_database_migrations(connection)
        import_settings_file_once(connection, CONFIG_FILE)


initialize_database()


def split_values(raw_value):
    if not raw_value:
        return []
    return [value for value in raw_value.split(";") if value]


def parse_media_metadata_list(raw_value):
    """The media details saved with a community post (a JSON list)."""
    if not raw_value:
        return []
    try:
        parsed = json.loads(raw_value)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [item if isinstance(item, dict) else {} for item in parsed]


def duration_label(seconds):
    if seconds in (None, ""):
        return ""
    try:
        total_seconds = int(round(float(seconds)))
    except (TypeError, ValueError):
        return ""
    minutes, remaining = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{remaining:02d}"
    return f"{minutes}:{remaining:02d}"


def media_relative_path(stored_path):
    path = Path(stored_path)
    parts = list(path.parts)
    if "media" in parts:
        parts = parts[parts.index("media") + 1:]
    if not parts:
        return None

    relative_path = Path(*parts)
    resolved_path = (MEDIA_DIR / relative_path).resolve()
    try:
        resolved_path.relative_to(MEDIA_DIR)
    except ValueError:
        return None
    return relative_path.as_posix()


def guild_media_public_base_url(guild_id, config_data=None):
    if not guild_id:
        return ""
    if config_data is not None:
        guild_config = (config_data.get("guilds") or {}).get(str(guild_id)) or {}
        backup = guild_config.get("external_backup") or {}
        return (backup.get("public_base_url") or "").strip().rstrip("/")
    try:
        config_mtime = CONFIG_FILE.stat().st_mtime
    except OSError:
        config_mtime = None
    if GUILD_MEDIA_BASE_CACHE["mtime"] != config_mtime:
        loaded = load_config()
        GUILD_MEDIA_BASE_CACHE["mtime"] = config_mtime
        GUILD_MEDIA_BASE_CACHE["bases"] = {
            str(cached_guild_id): (
                ((cached_guild.get("external_backup") or {}).get("public_base_url") or "")
                .strip()
                .rstrip("/")
            )
            for cached_guild_id, cached_guild in (loaded.get("guilds") or {}).items()
        }
    return GUILD_MEDIA_BASE_CACHE["bases"].get(str(guild_id), "")


def media_url(relative_path, guild_id=None):
    if not relative_path:
        return None
    public_base = guild_media_public_base_url(guild_id)
    if not public_base:
        public_base = os.getenv("SDAC_MEDIA_PUBLIC_BASE_URL", "").strip().rstrip("/")
    if public_base:
        return f"{public_base}/{str(relative_path).lstrip('/')}"
    return url_for("serve_media", filename=relative_path)


def local_media_url(relative_path):
    if not relative_path:
        return None
    return url_for("serve_media", filename=relative_path)


def thumbnail_path_for_media(path):
    try:
        relative_path = Path(path).resolve().relative_to(MEDIA_DIR.resolve())
    except (OSError, ValueError):
        return None
    if relative_path.parts and relative_path.parts[0] == "_thumbs":
        return None
    return (MEDIA_DIR / "_thumbs" / relative_path).with_suffix(".webp")


def create_media_thumbnail(path, filename, max_dimension=None):
    if get_media_type(filename) != "image":
        return ""
    if Path(filename).suffix.lower() == ".gif":
        return ""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return ""
    thumb_path = thumbnail_path_for_media(path)
    if thumb_path is None:
        return ""
    if max_dimension is None:
        try:
            max_dimension = int(
                load_config().get("limits", {}).get("thumbnail_max_dimension", 640)
            )
        except (TypeError, ValueError):
            max_dimension = 640
    max_dimension = max(160, min(2048, int(max_dimension or 640)))
    try:
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((max_dimension, max_dimension))
            if image.mode not in {"RGB", "RGBA"}:
                image = image.convert("RGB")
            image.save(thumb_path, "WEBP", quality=82, method=4)
        return str(thumb_path)
    except (OSError, ValueError):
        return ""


def maybe_compress_image(path, filename):
    limits = load_config().get("limits", {})
    if not limits.get("image_compression_enabled", False):
        return False
    if get_media_type(filename) != "image":
        return False
    if Path(filename).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        return False
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return False
    try:
        quality = int(limits.get("image_compression_quality") or 85)
    except (TypeError, ValueError):
        quality = 85
    quality = max(40, min(95, quality))
    image_path = Path(path)
    try:
        with Image.open(image_path) as image:
            image = ImageOps.exif_transpose(image)
            save_kwargs = {"optimize": True}
            if image_path.suffix.lower() in {".jpg", ".jpeg", ".webp"}:
                save_kwargs["quality"] = quality
            if image_path.suffix.lower() in {".jpg", ".jpeg"}:
                image = image.convert("RGB")
            image.save(image_path, **save_kwargs)
        return True
    except (OSError, ValueError):
        return False


def thumbnail_url(relative_path):
    if not relative_path:
        return None
    return url_for("serve_thumbnail", filename=relative_path)


def thumbnail_url_from_metadata(metadata, fallback_path, filename):
    thumbnail_path = metadata.get("thumbnail_path") if isinstance(metadata, dict) else ""
    thumbnail_relative = media_relative_path(thumbnail_path) if thumbnail_path else None
    if thumbnail_relative and (MEDIA_DIR / thumbnail_relative).is_file():
        return local_media_url(thumbnail_relative)
    predicted_thumb = thumbnail_path_for_media(fallback_path) if fallback_path else None
    if predicted_thumb and predicted_thumb.is_file():
        predicted_relative = media_relative_path(predicted_thumb)
        if predicted_relative:
            return local_media_url(predicted_relative)
    if fallback_path and Path(fallback_path).is_file() and get_media_type(filename) == "image":
        fallback_relative = media_relative_path(fallback_path)
        if fallback_relative and Path(filename).suffix.lower() != ".gif":
            return thumbnail_url(fallback_relative)
        created = create_media_thumbnail(fallback_path, filename)
        created_relative = media_relative_path(created) if created else None
        if created_relative:
            return local_media_url(created_relative)
    return ""


def referenced_media_paths(connection):
    paths = set()
    for row in connection.execute("""
        SELECT media_paths, file_paths
        FROM submissions
    """):
        for value in split_values(row["media_paths"] or row["file_paths"]):
            relative_path = media_relative_path(value)
            if relative_path:
                paths.add((MEDIA_DIR / relative_path).resolve())
    for table in ("guess_games", "guess_library_items"):
        for row in connection.execute(f"""
            SELECT media_path
            FROM {table}
            WHERE media_path IS NOT NULL AND media_path != ''
        """):
            relative_path = media_relative_path(row["media_path"])
            if relative_path:
                paths.add((MEDIA_DIR / relative_path).resolve())
    return paths


def media_cleanup_report(limit=200):
    cache_id = cache_key("media_cleanup_report", limit)
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return cached
    max_file_bytes = int(
        load_config().get("limits", {}).get(
            "max_file_bytes",
            DEFAULT_LIMITS["max_file_bytes"],
        )
    )
    with closing(connect_db()) as connection:
        referenced = referenced_media_paths(connection)
    media_root = MEDIA_DIR.resolve()
    orphaned = []
    oversized = []
    seen_files = set()
    if media_root.exists():
        for file_path in media_root.rglob("*"):
            if not file_path.is_file():
                continue
            try:
                resolved = file_path.resolve()
                resolved.relative_to(media_root)
                size = resolved.stat().st_size
            except (OSError, ValueError):
                continue
            seen_files.add(resolved)
            item = {
                "path": resolved,
                "relative": resolved.relative_to(media_root).as_posix(),
                "size": size,
                "size_label": format_bytes(size),
            }
            if resolved not in referenced:
                orphaned.append(item)
            if size > max_file_bytes:
                oversized.append(item)
    missing = []
    for referenced_path in sorted(referenced):
        if referenced_path not in seen_files and not referenced_path.is_file():
            try:
                relative = referenced_path.relative_to(media_root).as_posix()
            except ValueError:
                relative = str(referenced_path)
            missing.append({
                "path": referenced_path,
                "relative": relative,
                "size": 0,
                "size_label": "Missing",
            })
    report = {
        "orphaned": orphaned[:limit],
        "orphaned_total": len(orphaned),
        "oversized": oversized[:limit],
        "oversized_total": len(oversized),
        "missing": missing[:limit],
        "missing_total": len(missing),
    }
    return ttl_cache_set(cache_id, report, 60)


def delete_orphaned_media_files():
    report = media_cleanup_report(limit=100000)
    deleted = 0
    media_root = MEDIA_DIR.resolve()
    for item in report["orphaned"]:
        path = Path(item["path"])
        try:
            path.resolve().relative_to(media_root)
            path.unlink()
            deleted += 1
        except (OSError, ValueError):
            continue
    return deleted


def path_tree_stats(path):
    path = Path(path)
    total = 0
    files = 0
    oldest = None
    if not path.exists():
        return {"bytes": 0, "files": 0, "oldest": ""}
    for file_path in path.rglob("*"):
        if not file_path.is_file():
            continue
        try:
            stat = file_path.stat()
        except OSError:
            continue
        total += stat.st_size
        files += 1
        if oldest is None or stat.st_mtime < oldest:
            oldest = stat.st_mtime
    oldest_label = (
        datetime.fromtimestamp(oldest, timezone.utc).strftime("%Y-%m-%d")
        if oldest
        else ""
    )
    return {"bytes": total, "files": files, "oldest": oldest_label}


def latest_deploy_snapshots(limit=10):
    deploy_root = BASE_DIR / "deploy-backups"
    if not deploy_root.exists():
        return []
    snapshots = []
    for path in deploy_root.iterdir():
        if not path.is_dir():
            continue
        try:
            modified = datetime.fromtimestamp(
                path.stat().st_mtime,
                timezone.utc,
            ).strftime("%Y-%m-%d %H:%M UTC")
        except OSError:
            modified = ""
        snapshots.append({
            "name": path.name,
            "path": str(path),
            "modified": modified,
        })
    snapshots.sort(key=lambda item: item["modified"], reverse=True)
    return snapshots[:limit]


def run_latest_rollback():
    script_path = BASE_DIR / "scripts" / "rollback_ubuntu.sh"
    if os.name == "nt":
        return {
            "ok": False,
            "message": "Dashboard rollback is only available on Linux hosts.",
        }
    if not script_path.is_file():
        return {
            "ok": False,
            "message": f"Rollback script not found: {script_path}",
        }
    try:
        result = subprocess.run(
            ["bash", str(script_path)],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return {"ok": False, "message": f"Rollback failed to start: {error}"}
    output = (result.stdout or result.stderr or "").strip()
    if result.returncode != 0:
        return {
            "ok": False,
            "message": (output or f"Rollback exited with {result.returncode}")[-1000:],
        }
    return {
        "ok": True,
        "message": (output or "Rollback completed.")[-1000:],
    }


def storage_forecast_rows(config_data=None):
    config_data = config_data or load_config()
    rows = []
    try:
        global_limit = int(
            (config_data.get("limits") or {}).get("guild_storage_limit_bytes") or 0
        )
    except (TypeError, ValueError):
        global_limit = 0
    with closing(connect_db()) as connection:
        for guild_id, guild_config in sorted((config_data.get("guilds") or {}).items()):
            if not can_admin_access_guild(guild_id, config_data):
                continue
            media_stats = path_tree_stats(MEDIA_DIR / str(guild_id))
            limits = guild_config.get("limits") or {}
            try:
                limit_bytes = int(limits.get("storage_limit_bytes") or global_limit)
            except (TypeError, ValueError):
                limit_bytes = 0
            month_rows = connection.execute("""
                SELECT substr(COALESCE(created_at, submitted_at), 1, 7) AS month,
                       SUM(COALESCE(CAST(media_sizes AS INTEGER), 0)) AS bytes,
                       COUNT(*) AS submissions
                FROM submissions
                WHERE guild_id = ?
                  AND status != 'removed'
                  AND COALESCE(created_at, submitted_at, '') != ''
                GROUP BY month
                ORDER BY month DESC
                LIMIT 3
            """, (str(guild_id),)).fetchall()
            recent_bytes = [
                int(row["bytes"] or 0)
                for row in month_rows
                if row["month"]
            ]
            average_monthly_bytes = (
                int(sum(recent_bytes) / len(recent_bytes))
                if recent_bytes
                else 0
            )
            if limit_bytes and average_monthly_bytes > 0 and media_stats["bytes"] < limit_bytes:
                months_left = round(
                    (limit_bytes - media_stats["bytes"]) / average_monthly_bytes,
                    1,
                )
                forecast = f"About {months_left} month(s) until limit."
            elif limit_bytes and media_stats["bytes"] >= limit_bytes:
                forecast = "At or above configured limit."
            elif average_monthly_bytes > 0:
                forecast = f"Growing about {format_bytes(average_monthly_bytes)} per month."
            else:
                forecast = "Not enough history yet."
            rows.append({
                "guild_id": guild_id,
                "name": (
                    guild_config.get("brand_name")
                    or guild_config.get("guild_name")
                    or f"Discord {guild_id}"
                ),
                "current": format_bytes(media_stats["bytes"]),
                "current_bytes": media_stats["bytes"],
                "limit": format_bytes(limit_bytes) if limit_bytes else "No limit",
                "average": (
                    format_bytes(average_monthly_bytes)
                    if average_monthly_bytes
                    else "Unknown"
                ),
                "forecast": forecast,
            })
    rows.sort(key=lambda row: row["current_bytes"], reverse=True)
    return rows


def month_start_end(month):
    if not re.match(r"^\d{4}-\d{2}$", str(month or "")):
        month = current_month_key()
    return month, f"{month}-01T00:00:00", f"{month}-31T23:59:59"


def monthly_report_data(month, guild_id=None):
    month, start_at, end_at = month_start_end(month)
    config_data = load_config()
    allowed_ids = (
        {str(guild_id)}
        if guild_id
        else current_admin_allowed_guild_ids(config_data)
    )
    scope_sql, scope_params = guild_id_filter("guild_id", allowed_ids)
    created_sql = (
        "COALESCE(created_at, submitted_at, '') >= ? "
        "AND COALESCE(created_at, submitted_at, '') <= ?"
    )
    with closing(connect_db()) as connection:
        top_submissions = connection.execute(f"""
            SELECT id, guild_id, username, category, stars, created_at
            FROM submissions
            WHERE {scope_sql}
              AND status = 'posted'
              AND {created_sql}
            ORDER BY stars DESC, created_at DESC, id DESC
            LIMIT 10
        """, scope_params + [start_at, end_at]).fetchall()
        top_guessers = connection.execute(f"""
            SELECT guild_id, user_id, username, SUM(points) AS points
            FROM guess_points
            WHERE {scope_sql}
              AND month = ?
            GROUP BY guild_id, user_id, username
            ORDER BY points DESC, username ASC
            LIMIT 10
        """, scope_params + [month]).fetchall()
        totals = {
            "Submissions": connection.execute(f"""
                SELECT COUNT(*)
                FROM submissions
                WHERE {scope_sql}
                  AND status = 'posted'
                  AND {created_sql}
            """, scope_params + [start_at, end_at]).fetchone()[0],
            "Votes": connection.execute(f"""
                SELECT COALESCE(SUM(stars), 0)
                FROM submissions
                WHERE {scope_sql}
                  AND status = 'posted'
                  AND {created_sql}
            """, scope_params + [start_at, end_at]).fetchone()[0],
            "Guess Points": connection.execute(f"""
                SELECT COALESCE(SUM(points), 0)
                FROM guess_points
                WHERE {scope_sql}
                  AND month = ?
            """, scope_params + [month]).fetchone()[0],
            "Correct Guesses": connection.execute(f"""
                SELECT COUNT(*)
                FROM guess_correct_guesses
                WHERE {scope_sql}
                  AND guessed_at >= ?
                  AND guessed_at <= ?
            """, scope_params + [start_at, end_at]).fetchone()[0],
        }
    return {
        "month": month,
        "totals": totals,
        "top_submissions": top_submissions,
        "top_guessers": top_guessers,
        "activity": [
            {"label": label, "value": value}
            for label, value in totals.items()
        ],
    }


def backup_safe_for_pruning(backup):
    backup = backup or {}
    return bool(
        backup.get("enabled")
        and backup.get("remote")
        and backup.get("public_base_url")
        and backup.get("last_status") == "success"
        and backup.get("last_success_at")
    )


def delete_original_files_keep_thumbnails(paths):
    deleted = 0
    media_root = MEDIA_DIR.resolve()
    for raw_path in paths:
        try:
            path = Path(raw_path).resolve()
            path.relative_to(media_root)
        except (OSError, ValueError):
            continue
        try:
            relative_parts = path.relative_to(media_root).parts
        except ValueError:
            continue
        if relative_parts and relative_parts[0] == "_thumbs":
            continue
        if path.is_file():
            try:
                path.unlink()
                deleted += 1
            except OSError:
                pass
    return deleted


def prune_backed_up_originals(config_data, guild_id=None):
    limits = config_data.get("limits") or {}
    try:
        retention_days = int(limits.get("local_original_retention_days") or 30)
    except (TypeError, ValueError):
        retention_days = 30
    if retention_days <= 0:
        return 0
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=retention_days)
    ).isoformat()
    deleted = 0
    guilds = config_data.get("guilds") or {}
    with closing(connect_db()) as connection:
        for current_guild_id, guild_config in guilds.items():
            if guild_id and str(current_guild_id) != str(guild_id):
                continue
            if not can_admin_access_guild(current_guild_id, config_data):
                continue
            if not backup_safe_for_pruning(guild_config.get("external_backup")):
                continue
            rows = connection.execute("""
                SELECT media_paths, file_paths
                FROM submissions
                WHERE guild_id = ?
                  AND status IN ('posted', 'removed')
                  AND COALESCE(created_at, submitted_at, '') < ?
            """, (str(current_guild_id), cutoff)).fetchall()
            for row in rows:
                deleted += delete_original_files_keep_thumbnails(
                    split_values(row["media_paths"] or row["file_paths"])
                )
            game_rows = connection.execute("""
                SELECT media_path
                FROM guess_games
                WHERE guild_id = ?
                  AND status != 'active'
                  AND COALESCE(started_at, '') < ?
            """, (str(current_guild_id), cutoff)).fetchall()
            for row in game_rows:
                deleted += delete_original_files_keep_thumbnails([row["media_path"]])
    return deleted


def generate_missing_thumbnails(limit=5000):
    generated = 0
    media_root = MEDIA_DIR.resolve()
    if not media_root.exists():
        return 0
    for file_path in media_root.rglob("*"):
        if generated >= limit:
            break
        if not file_path.is_file():
            continue
        try:
            relative_parts = file_path.resolve().relative_to(media_root).parts
        except (OSError, ValueError):
            continue
        if relative_parts and relative_parts[0] == "_thumbs":
            continue
        if get_media_type(file_path.name) != "image":
            continue
        thumb_path = thumbnail_path_for_media(file_path)
        if thumb_path and thumb_path.is_file():
            continue
        if create_media_thumbnail(file_path, file_path.name):
            generated += 1
    return generated


def guild_storage_rows(config_data):
    rows = []
    for guild_id, guild_config in sorted((config_data.get("guilds") or {}).items()):
        if not can_admin_access_guild(guild_id, config_data):
            continue
        guild_media = path_tree_stats(MEDIA_DIR / str(guild_id))
        guild_thumbs = path_tree_stats(MEDIA_DIR / "_thumbs" / str(guild_id))
        limits = guild_config.get("limits") or {}
        try:
            limit_bytes = int(
                limits.get("storage_limit_bytes")
                or (config_data.get("limits") or {}).get("guild_storage_limit_bytes")
                or 0
            )
        except (TypeError, ValueError):
            limit_bytes = 0
        backup = {
            **DEFAULT_GUILD_FIELDS["external_backup"],
            **(guild_config.get("external_backup") or {}),
        }
        rows.append({
            "guild_id": guild_id,
            "name": (
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or f"Discord {guild_id}"
            ),
            "files": guild_media["files"],
            "size_bytes": guild_media["bytes"],
            "size_label": format_bytes(guild_media["bytes"]),
            "thumbnail_files": guild_thumbs["files"],
            "thumbnail_size_label": format_bytes(guild_thumbs["bytes"]),
            "oldest": guild_media["oldest"] or "None",
            "limit_label": format_bytes(limit_bytes) if limit_bytes else "No limit",
            "limit_percent": (
                round((guild_media["bytes"] / limit_bytes) * 100, 1)
                if limit_bytes
                else 0
            ),
            "backup": backup,
            "safe_to_prune": backup_safe_for_pruning(backup),
            "restore_command": (
                f"rclone copy {backup.get('remote', '').rstrip('/')}/media "
                f"{MEDIA_DIR / str(guild_id)}"
                if backup.get("remote")
                else ""
            ),
        })
    return rows


def restore_guild_media_from_remote(config_data, guild_id):
    guild_config = (config_data.get("guilds") or {}).get(str(guild_id)) or {}
    backup = guild_config.get("external_backup") or {}
    remote = str(backup.get("remote") or "").strip().rstrip("/")
    if not remote:
        return False, "No remote is configured for that server."
    if not can_admin_access_guild(guild_id, config_data):
        abort(403)
    destination = (MEDIA_DIR / str(guild_id)).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.relative_to(MEDIA_DIR.resolve())
    try:
        result = subprocess.run(
            [
                "rclone",
                "copy",
                f"{remote}/media",
                str(destination),
                "--copy-links",
                "--fast-list",
            ],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except FileNotFoundError:
        return False, "rclone is not installed on this server."
    except (OSError, subprocess.SubprocessError) as error:
        return False, f"Restore failed: {error}"
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "rclone failed").strip()
        return False, details[-500:]
    return True, f"Restored media for guild {guild_id} from {remote}/media."


def get_voters(raw_value):
    if not raw_value:
        return set()
    return {value for value in str(raw_value).split(",") if value}


def save_voters(voters):
    return ",".join(sorted(voters))


def current_dashboard_voter_id():
    if not is_account_logged_in():
        return ""
    discord_id = str(session.get("sdac_discord_user_id") or "").strip()
    if discord_id:
        return discord_id
    username = current_account_username().strip().casefold()
    return f"account:{username}" if username else ""


def prepare_post(row):
    post = dict(row)
    try:
        post["spam_reasons"] = json.loads(post.get("spam_reasons_json") or "[]")
    except (TypeError, ValueError):
        post["spam_reasons"] = []
    paths = split_values(post.get("media_paths") or post.get("file_paths"))
    names = split_values(post.get("media_names"))
    types = split_values(post.get("media_types"))
    sizes = split_values(post.get("media_sizes"))
    metadata_items = parse_media_metadata_list(post.get("media_metadata_json"))
    media = []

    for index, stored_path in enumerate(paths):
        relative_path = media_relative_path(stored_path)
        if not relative_path:
            continue
        metadata = metadata_items[index] if index < len(metadata_items) else {}
        size = metadata.get("size")
        if size in (None, "") and index < len(sizes):
            try:
                size = int(sizes[index])
            except ValueError:
                size = 0
        try:
            size = int(size or 0)
        except (TypeError, ValueError):
            size = 0
        original_path = (MEDIA_DIR / relative_path).resolve()
        local_original_available = original_path.is_file()
        original_url = media_url(relative_path, post.get("guild_id"))
        local_original_url = local_media_url(relative_path)
        thumbnail_url = thumbnail_url_from_metadata(
            metadata,
            original_path,
            names[index] if index < len(names) else Path(relative_path).name,
        )
        display_url = local_original_url if local_original_available else original_url
        display_thumbnail_url = thumbnail_url or display_url
        media.append({
            "name": (
                names[index]
                if index < len(names)
                else Path(relative_path).name
            ),
            "type": (
                metadata.get("media_type")
                or (types[index] if index < len(types) else "unknown")
            ),
            "url": original_url,
            "local_url": local_original_url,
            "display_url": display_url,
            "thumbnail_url": thumbnail_url,
            "display_thumbnail_url": display_thumbnail_url,
            "local_original_available": local_original_available,
            "size": size,
            "size_label": format_bytes(size) if size else "",
            "content_type": metadata.get("content_type") or "",
            "duration_label": duration_label(
                metadata.get("duration_seconds")
            ),
        })
    post["media"] = media
    return post


def delete_discord_message(channel_id, message_id):
    if not channel_id or not message_id:
        return True, ""

    channel_id = str(channel_id)
    message_id = str(message_id)
    if not channel_id.isdigit() or not message_id.isdigit():
        return False, "Stored Discord message information is invalid."
    if not TOKEN:
        return False, "DISCORD_TOKEN is not set for the dashboard service."

    api_request = Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
        method="DELETE",
        headers={
            "Authorization": f"Bot {TOKEN}",
            "User-Agent": "SDAC-Dashboard/2.0",
        },
    )
    try:
        with urlopen(api_request, timeout=15) as response:
            if response.status == 204:
                return True, ""
            return False, f"Discord returned status {response.status}."
    except HTTPError as error:
        if error.code == 404:
            return True, ""
        if error.code == 403:
            return False, "Discord refused the deletion. Check bot permissions."
        return False, f"Discord returned status {error.code}."
    except (URLError, TimeoutError):
        return False, "Discord could not be reached. Nothing was removed."


def configured_notification_rows(event_key, guild_id=None):
    query = """
        SELECT guild_id, event_key, channel_id
        FROM admin_notifications
        WHERE event_key = ?
          AND enabled = 1
          AND channel_id IS NOT NULL
          AND channel_id != ''
    """
    parameters = [event_key]
    if guild_id is not None:
        query += " AND guild_id = ?"
        parameters.append(str(guild_id))
    query += " ORDER BY guild_id, event_key"
    try:
        with closing(connect_db()) as connection:
            return connection.execute(query, parameters).fetchall()
    except sqlite3.Error:
        return []


def community_discord_api(method, path, payload=None):
    if not TOKEN:
        return None, "Sana's bot token is not configured for the dashboard."
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    api_request = Request(
        f"https://discord.com/api/v10{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bot {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "Sana-Dashboard/4.0",
        },
    )
    try:
        with urlopen(api_request, timeout=15) as response:
            raw = response.read().decode("utf-8")
            return (json.loads(raw) if raw else {}), ""
    except HTTPError as error:
        try:
            detail = error.read().decode("utf-8")[:300]
        except Exception:
            detail = ""
        return None, f"Discord returned HTTP {error.code}. {detail}".strip()
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        return None, f"Could not reach Discord: {error}"


def community_rsvp_assignable_roles(guild_id):
    guild_id = str(guild_id or "")
    if not guild_id.isdigit():
        return []
    roles, error = community_discord_api("GET", f"/guilds/{guild_id}/roles")
    bot_user, user_error = community_discord_api("GET", "/users/@me")
    if error or user_error or not isinstance(roles, list) or not isinstance(bot_user, dict) or not bot_user.get("id"):
        return []
    bot_member, member_error = community_discord_api(
        "GET", f"/guilds/{guild_id}/members/{bot_user['id']}"
    )
    if member_error or not isinstance(bot_member, dict):
        return []
    bot_role_ids = {str(value) for value in (bot_member.get("roles") or [])}
    bot_top = max(
        (int(role.get("position", 0)) for role in roles if str(role.get("id")) in bot_role_ids),
        default=-1,
    )
    dangerous = sum(1 << bit for bit in (0, 1, 2, 3, 4, 5, 13, 27, 28, 29))
    eligible = []
    for role in roles:
        role_id = str(role.get("id") or "")
        if not role_id.isdigit() or role_id == guild_id or role.get("managed"):
            continue
        if int(role.get("position", 0)) >= bot_top:
            continue
        if int(role.get("permissions", "0")) & dangerous:
            continue
        eligible.append({"id": role_id, "name": str(role.get("name") or "Role")})
    return sorted(eligible, key=lambda item: item["name"].casefold())


def publish_community_rsvp_role_panels(post_row, role_id, actor_id):
    guild_id = str(post_row["guild_id"] or "")
    role_id = str(role_id or "")
    role_options = {item["id"]: item for item in community_rsvp_assignable_roles(guild_id)}
    role = role_options.get(role_id)
    if not role:
        return 0, "The selected RSVP role is no longer available or is above Sana's role."
    event_key = community_notification_event_key(post_row["post_type"])
    routes = configured_notification_rows(event_key, guild_id)
    if not routes:
        return 0, "No Discord announcement channel is configured for this event or meetup."

    created = 0
    errors = []
    title = community_clean_text(post_row["title"], 140) or "Community event"
    description = f"React with 🎟️ to get the {role['name']} role for {title}."
    with database() as connection:
        ensure_reaction_role_schema(connection)

    for route in routes:
        channel_id = str(route["channel_id"] or "")
        message, error = community_discord_api(
            "POST",
            f"/channels/{channel_id}/messages",
            {
                "content": f"**{title} — RSVP role**\n{description}",
                "allowed_mentions": {"parse": []},
            },
        )
        if error or not isinstance(message, dict) or not message.get("id"):
            errors.append(error or f"Could not post the role panel in channel {channel_id}.")
            continue
        message_id = str(message["id"])
        emoji = "🎟️"
        _, reaction_error = community_discord_api(
            "PUT",
            f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(emoji, safe='')}/@me",
        )
        if reaction_error:
            delete_discord_message(channel_id, message_id)
            errors.append(f"Could not add the RSVP reaction in channel {channel_id}: {reaction_error}")
            continue
        now = utc_now_iso()
        with database() as connection:
            ensure_reaction_role_schema(connection)
            connection.execute(
                "INSERT INTO reaction_role_panels (message_id,guild_id,channel_id,title,description,mode,display_mode,enabled,created_by,created_at) VALUES (?,?,?,?,?,'single','reactions',1,?,?)",
                (message_id, guild_id, channel_id, f"{title} RSVP"[:100], description[:1000], str(actor_id), now),
            )
            connection.execute(
                "INSERT INTO reaction_role_options (message_id,emoji,role_id,label) VALUES (?,?,?,?)",
                (message_id, canonical_reaction_role_emoji(emoji), role_id, "Going"),
            )
            connection.execute(
                "INSERT INTO community_post_reaction_role_panels (post_id,message_id,guild_id,channel_id,created_at) VALUES (?,?,?,?,?)",
                (int(post_row["id"]), message_id, guild_id, channel_id, now),
            )
        created += 1
    return created, " ".join(errors)


def post_discord_channel_payload(channel_id, payload):
    channel_id = str(channel_id or "")
    if not channel_id.isdigit() or not TOKEN:
        return None
    encoded = json.dumps(payload).encode("utf-8")
    api_request = Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages",
        data=encoded,
        method="POST",
        headers={
            "Authorization": f"Bot {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "Sana-Dashboard/4.0",
        },
    )
    try:
        with urlopen(api_request, timeout=10) as response:
            if response.status not in {200, 201}:
                return None
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None


def post_discord_channel_message(channel_id, content):
    return bool(post_discord_channel_payload(channel_id, {"content": content[:1900]}))


def record_notification_delivery(
    connection,
    event_key,
    guild_id,
    channel_id,
    payload,
    payload_text="",
    related_type="",
    related_id="",
    recipient="",
    retry_of_id=None,
    retry_count=0,
):
    success = bool(payload)
    connection.execute(
        """
        INSERT INTO notification_deliveries (
            event_key, guild_id, channel_id, status, error_text,
            response_message_id, payload_text, related_type, related_id,
            recipient, retry_of_id, retry_count, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(event_key or "")[:80],
            str(guild_id or "")[:32],
            str(channel_id or "")[:32],
            "sent" if success else "failed",
            "" if success else "Discord API request failed or was not configured.",
            str(payload.get("id") or "")[:32] if isinstance(payload, dict) else "",
            str(payload_text or "")[:8000],
            str(related_type or "")[:80],
            str(related_id or "")[:80],
            str(recipient or "")[:180],
            retry_of_id,
            max(0, int(retry_count or 0)),
            utc_now_iso(),
        ),
    )


def community_rsvp_poll_payload(content, row):
    title = community_clean_text(row["title"], 80) or "this community post"
    return {
        "content": content[:1800],
        "poll": {
            "question": {"text": f"RSVP for {title}"[:300]},
            "answers": [
                {"poll_media": {"text": "Going"}},
                {"poll_media": {"text": "Not going"}},
            ],
            "duration": 168,
            "allow_multiselect": False,
            "layout_type": 1,
        },
    }


def poll_answer_id_by_text(message_payload, answer_text):
    wanted = str(answer_text or "").casefold()
    for answer in (((message_payload or {}).get("poll") or {}).get("answers") or []):
        media = answer.get("poll_media") or {}
        if str(media.get("text") or "").casefold() == wanted:
            return str(answer.get("answer_id") or "")
    return ""


def record_community_announcement(connection, post_id, guild_id, channel_id, message_payload):
    message_id = str((message_payload or {}).get("id") or "")
    if not message_id:
        return False
    now = utc_now_iso()
    connection.execute(
        """
        INSERT INTO community_post_announcements (
            post_id, guild_id, channel_id, message_id, poll_question,
            going_answer_id, not_going_answer_id, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(message_id) DO UPDATE SET
            post_id = excluded.post_id,
            guild_id = excluded.guild_id,
            channel_id = excluded.channel_id,
            poll_question = excluded.poll_question,
            going_answer_id = excluded.going_answer_id,
            not_going_answer_id = excluded.not_going_answer_id
        """,
        (
            int(post_id),
            str(guild_id or ""),
            str(channel_id or ""),
            message_id,
            str((((message_payload or {}).get("poll") or {}).get("question") or {}).get("text") or ""),
            poll_answer_id_by_text(message_payload, "Going"),
            poll_answer_id_by_text(message_payload, "Not going"),
            now,
        ),
    )
    return True


def first_env_value(*names):
    for name in names:
        value = os.getenv(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def env_flag(name, default=False):
    value = os.getenv(name)
    if value is None or str(value).strip() == "":
        return bool(default)
    return str(value).strip().casefold() in {"1", "true", "yes", "on"}


def smtp_email_config():
    host = first_env_value("SANA_SMTP_HOST", "SDAC_SMTP_HOST", "SMTP_HOST")
    port_text = first_env_value("SANA_SMTP_PORT", "SDAC_SMTP_PORT", "SMTP_PORT") or "587"
    try:
        port = int(port_text)
    except ValueError as error:
        raise RuntimeError("SANA_SMTP_PORT must be a number.") from error
    username = first_env_value("SANA_SMTP_USERNAME", "SDAC_SMTP_USERNAME", "SMTP_USERNAME")
    password = first_env_value("SANA_SMTP_PASSWORD", "SDAC_SMTP_PASSWORD", "SMTP_PASSWORD")
    from_email = first_env_value("SANA_SMTP_FROM", "SANA_EMAIL_FROM", "SDAC_SMTP_FROM", "SMTP_FROM") or username
    from_name = first_env_value("SANA_SMTP_FROM_NAME", "SANA_EMAIL_FROM_NAME", "SMTP_FROM_NAME") or "Sana-Chan"
    use_ssl = env_flag("SANA_SMTP_USE_SSL", port == 465)
    use_tls = env_flag("SANA_SMTP_USE_TLS", not use_ssl)
    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "from_email": from_email,
        "from_name": from_name,
        "use_ssl": use_ssl,
        "use_tls": use_tls,
    }


def smtp_email_status():
    config = smtp_email_config()
    missing = []
    if not config["host"]:
        missing.append("SANA_SMTP_HOST")
    if not config["from_email"]:
        missing.append("SANA_SMTP_FROM")
    if config["username"] and not config["password"]:
        missing.append("SANA_SMTP_PASSWORD")
    return {
        "configured": not missing,
        "host": config["host"] or "Not set",
        "port": config["port"],
        "from_email": config["from_email"] or "Not set",
        "username_set": bool(config["username"]),
        "password_set": bool(config["password"]),
        "tls": config["use_tls"],
        "ssl": config["use_ssl"],
        "missing": missing,
    }


def extract_email_address(value):
    match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", str(value or ""), re.IGNORECASE)
    if not match:
        return ""
    try:
        return normalize_email(match.group(0))
    except ValueError:
        return ""


def log_email_delivery(
    related_type,
    related_id,
    guild_id,
    recipient,
    subject,
    status,
    detail,
    body_text="",
    retry_of_id=None,
    retry_count=0,
):
    try:
        with database() as connection:
            connection.execute(
                """
                INSERT INTO email_delivery_log (
                    related_type, related_id, guild_id, recipient,
                    subject, status, detail, body_text, retry_of_id,
                    retry_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(related_type or "")[:80],
                    str(related_id or "")[:80],
                    str(guild_id or "")[:40],
                    str(recipient or "")[:180],
                    str(subject or "")[:220],
                    str(status or "")[:40],
                    str(detail or "")[:1000],
                    str(body_text or "")[:8000],
                    retry_of_id,
                    max(0, int(retry_count or 0)),
                    utc_now_iso(),
                ),
            )
    except sqlite3.Error:
        pass


def send_sana_email(
    recipient,
    subject,
    body,
    related_type="",
    related_id="",
    guild_id="",
    retry_of_id=None,
    retry_count=0,
):
    recipient = normalize_email(recipient)
    subject = community_clean_text(subject, 220)
    body = community_clean_text(body, 6000)
    config = smtp_email_config()
    if not config["host"] or not config["from_email"]:
        detail = "SMTP email is not configured. Set SANA_SMTP_HOST and SANA_SMTP_FROM in /etc/sana-bot/sana.env."
        log_email_delivery(related_type, related_id, guild_id, recipient, subject, "failed", detail, body, retry_of_id, retry_count)
        raise RuntimeError(detail)
    if config["username"] and not config["password"]:
        detail = "SMTP username is set but SANA_SMTP_PASSWORD is missing."
        log_email_delivery(related_type, related_id, guild_id, recipient, subject, "failed", detail, body, retry_of_id, retry_count)
        raise RuntimeError(detail)
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"{config['from_name']} <{config['from_email']}>"
    message["To"] = recipient
    message.set_content(body)
    try:
        context = ssl.create_default_context()
        if config["use_ssl"]:
            with smtplib.SMTP_SSL(config["host"], config["port"], timeout=20, context=context) as smtp:
                if config["username"]:
                    smtp.login(config["username"], config["password"])
                smtp.send_message(message)
        else:
            with smtplib.SMTP(config["host"], config["port"], timeout=20) as smtp:
                smtp.ehlo()
                if config["use_tls"]:
                    smtp.starttls(context=context)
                    smtp.ehlo()
                if config["username"]:
                    smtp.login(config["username"], config["password"])
                smtp.send_message(message)
    except Exception as error:
        detail = f"Email send failed: {error}"
        log_email_delivery(related_type, related_id, guild_id, recipient, subject, "failed", detail, body, retry_of_id, retry_count)
        raise RuntimeError(detail) from error
    log_email_delivery(related_type, related_id, guild_id, recipient, subject, "sent", "Sent successfully.", body, retry_of_id, retry_count)
    return True


def dashboard_user_can_receive_guild_notice(user, access_map, guild_id):
    username = str(user["username"] or "").casefold()
    if is_bot_owner_username(username):
        return True
    guild_id = str(guild_id or "").strip()
    if guild_id:
        return role_at_least(access_map.get(guild_id, "not_added"), "moderator")
    return role_at_least(highest_role(access_map.values(), default="not_added"), "moderator")


def community_admin_notice_targets(guild_id):
    targets = []
    seen_emails = set()
    seen_discord_ids = set()
    with closing(connect_db()) as connection:
        users = connection.execute(
            """
            SELECT username, email, display_name, discord_user_id, role, disabled,
                   email_verified, notify_email, notify_discord
            FROM dashboard_admin_users
            WHERE disabled = 0
              AND (COALESCE(email, '') != '' OR COALESCE(discord_user_id, '') != '')
            """
        ).fetchall()
        access_rows = connection.execute(
            "SELECT username, guild_id, role FROM dashboard_user_server_access"
        ).fetchall()
    access_by_user = {}
    for row in access_rows:
        access_by_user.setdefault(str(row["username"] or "").casefold(), {})[str(row["guild_id"])] = row["role"]
    for user in users:
        if not dashboard_user_can_receive_guild_notice(user, access_by_user.get(str(user["username"] or "").casefold(), {}), guild_id):
            continue
        email = extract_email_address(user["email"])
        discord_user_id = ""
        if user["discord_user_id"]:
            try:
                discord_user_id = normalize_discord_user_id(user["discord_user_id"] or "")
            except ValueError:
                discord_user_id = ""
        target = {"email": "", "discord_user_id": "", "name": user["display_name"] or user["username"]}
        if (
            email
            and int(user["email_verified"] or 0)
            and int(user["notify_email"] or 0)
            and email not in seen_emails
        ):
            seen_emails.add(email)
            target["email"] = email
        if (
            discord_user_id
            and int(user["notify_discord"] or 0)
            and discord_user_id not in seen_discord_ids
        ):
            seen_discord_ids.add(discord_user_id)
            target["discord_user_id"] = discord_user_id
        if target["email"] or target["discord_user_id"]:
            targets.append(target)
    return targets


def community_email_subject(row, audience="admin"):
    labels = COMMUNITY_POST_LABELS.get(row["post_type"], {"singular": "Community Post"})
    title = community_clean_text(row["title"], 120)
    if audience == "submitter":
        return f"Sana-Chan received your {labels['singular'].lower()}: {title}"
    return f"Sana-Chan {labels['singular']} needs review: {title}"


def community_email_body(row, audience="admin", reason="submitted"):
    labels = COMMUNITY_POST_LABELS.get(row["post_type"], {"singular": "Community Post"})
    title = community_clean_text(row["title"], 140)
    starts_at = community_datetime_label(row["starts_at"])
    location = community_clean_text(row["location"], 180)
    guild_name = community_guild_name_map().get(str(row["guild_id"]), str(row["guild_id"] or ""))
    lines = []
    if audience == "submitter":
        lines.append(f"Thanks for submitting your {labels['singular'].lower()} to Sana-Chan.")
        lines.append("An admin will review it before it appears publicly.")
    else:
        lines.append(f"A new {labels['singular'].lower()} needs admin review.")
        lines.append(f"Review: {community_admin_review_url(row['post_type'])}")
    lines.append("")
    lines.append(f"Title: {title}")
    if guild_name:
        lines.append(f"Server: {guild_name}")
    if starts_at:
        lines.append(f"When: {starts_at}")
    if location:
        lines.append(f"Where: {location}")
    if row["description"]:
        lines.append("")
        lines.append(community_clean_text(row["description"], 1200))
    lines.append("")
    lines.append(f"Reason: {reason}")
    return "\n".join(lines)


def create_discord_dm_channel(user_id):
    user_id = normalize_discord_user_id(user_id)
    if not user_id or not TOKEN:
        return ""
    api_request = Request(
        "https://discord.com/api/v10/users/@me/channels",
        data=json.dumps({"recipient_id": user_id}).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bot {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "Sana-Dashboard/4.0",
        },
    )
    try:
        with urlopen(api_request, timeout=10) as response:
            if response.status not in {200, 201}:
                return ""
            payload = json.loads(response.read().decode("utf-8"))
            return str(payload.get("id") or "")
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
        return ""


def quote_submitter_status_url(row):
    status_path = url_for(
        "community_quotes",
        guild_id=str(row["guild_id"] or ""),
    ) + "#my-quotes"
    return url_for("account_login", next=status_path, _external=True)


def quote_submitter_notification_text(row, status, review_notes=""):
    status = community_clean_text(status, 20).casefold()
    guild_name = community_guild_name_map().get(
        str(row["guild_id"]),
        str(row["guild_id"] or ""),
    )
    if status == "submitted":
        heading = f"Sana-Chan received community quote #{row['id']}."
        status_line = "Status: Pending admin review"
    else:
        heading = f"Community quote #{row['id']} was {status}."
        status_line = f"Status: {status.title()}"
    lines = [
        heading,
        status_line,
        f'Quote: “{community_clean_text(row["quote_text"], 1000)}”',
        f'Speaker: {community_clean_text(row["speaker"], 160)}',
    ]
    if guild_name:
        lines.append(f"Server: {guild_name}")
    if row["category"]:
        lines.append(f'Category: {community_clean_text(row["category"], 40)}')
    if row["source_text"]:
        lines.append(f'Source: {community_clean_text(row["source_text"], 200)}')
    if review_notes:
        lines.append(f"Reviewer note: {community_clean_text(review_notes, 500)}")
    lines.extend(["", f"Track your quote: {quote_submitter_status_url(row)}"])
    return "\n".join(lines)


def send_quote_submitter_notifications(row, status, review_notes=""):
    email_sent = 0
    dm_sent = 0
    failures = []
    content = quote_submitter_notification_text(row, status, review_notes)
    submitter_email = extract_email_address(row["submitter_email"])
    submitter_user_id = str(row["submitter_user_id"] or "").strip()
    linked_account = None
    if submitter_user_id or submitter_email:
        with closing(connect_db()) as connection:
            linked_account = connection.execute(
                """
                SELECT email, email_verified, notify_email, notify_discord
                FROM dashboard_admin_users
                WHERE disabled = 0
                  AND (
                    (? != '' AND discord_user_id = ?)
                    OR (? != '' AND lower(COALESCE(email, '')) = lower(?))
                  )
                ORDER BY CASE WHEN discord_user_id = ? THEN 0 ELSE 1 END
                LIMIT 1
                """,
                (
                    submitter_user_id,
                    submitter_user_id,
                    submitter_email,
                    submitter_email,
                    submitter_user_id,
                ),
            ).fetchone()
    allow_email = bool(
        submitter_email
        and linked_account
        and int(linked_account["email_verified"] or 0)
        and int(linked_account["notify_email"] or 0)
        and str(linked_account["email"] or "").casefold() == submitter_email.casefold()
    )
    allow_discord = bool(
        submitter_user_id
        and (not linked_account or int(linked_account["notify_discord"] or 0))
    )
    if allow_email:
        subject_status = "received" if status == "submitted" else community_clean_text(status, 20)
        try:
            send_sana_email(
                submitter_email,
                f"Sana-Chan quote #{row['id']} {subject_status}",
                content,
                related_type="community_quote",
                related_id=row["id"],
                guild_id=row["guild_id"],
            )
            email_sent = 1
        except (RuntimeError, ValueError) as error:
            failures.append(f"Email update failed: {error}")
    if allow_discord:
        channel_id = create_discord_dm_channel(submitter_user_id)
        payload = (
            post_discord_channel_payload(channel_id, {"content": content[:1900]})
            if channel_id
            else None
        )
        with database() as connection:
            record_notification_delivery(
                connection,
                f"community_quote_{status}_submitter",
                row["guild_id"],
                channel_id,
                payload,
                payload_text=json.dumps({"content": content[:1900]}),
                related_type="community_quote",
                related_id=row["id"],
                recipient=submitter_user_id,
            )
        if payload:
            dm_sent = 1
        else:
            failures.append("Discord DM update failed or the submitter has DMs disabled.")
    return email_sent, dm_sent, failures


def community_admin_dm_payload(row):
    labels = COMMUNITY_POST_LABELS.get(row["post_type"], {"singular": "Community Post"})
    guild_name = community_guild_name_map().get(str(row["guild_id"]), str(row["guild_id"] or ""))
    review_url = community_admin_review_url(row["post_type"])
    fields = []
    if guild_name:
        fields.append({"name": "Server", "value": guild_name, "inline": False})
    if row["starts_at"]:
        fields.append({"name": "Starts", "value": community_datetime_label(row["starts_at"]), "inline": True})
    if row["location"]:
        fields.append({"name": "Location", "value": community_clean_text(row["location"], 120), "inline": True})
    embed = {
        "title": f"New {labels['singular']} needs review",
        "description": community_clean_text(row["title"], 160),
        "color": 5793266,
        "fields": fields[:6],
        "footer": {"text": "Sana-Chan admin notice"},
    }
    return {
        "content": "A community submission is waiting for review.",
        "embeds": [embed],
        "components": [{
            "type": 1,
            "components": [{
                "type": 2,
                "style": 5,
                "label": "Open review page",
                "url": review_url,
            }],
        }],
    }


def send_community_admin_dms(row):
    sent = 0
    failed = []
    payload = community_admin_dm_payload(row)
    for target in community_admin_notice_targets(row["guild_id"]):
        discord_user_id = target.get("discord_user_id") or ""
        if not discord_user_id:
            continue
        channel_id = create_discord_dm_channel(discord_user_id)
        if not channel_id:
            failed.append(f"{target.get('name') or discord_user_id}: could not open DM channel")
            continue
        if post_discord_channel_payload(channel_id, payload):
            sent += 1
        else:
            failed.append(f"{target.get('name') or discord_user_id}: DM send failed")
    return sent, failed


def send_community_submission_emails(row, reason="submitted"):
    recipients = []
    submitter_email = extract_email_address(row["submitter_contact"])
    if submitter_email:
        with closing(connect_db()) as connection:
            submitter_account = connection.execute(
                """
                SELECT email_verified, notify_email
                FROM dashboard_admin_users
                WHERE disabled = 0
                  AND lower(COALESCE(email, '')) = lower(?)
                LIMIT 1
                """,
                (submitter_email,),
            ).fetchone()
        if (
            submitter_account
            and int(submitter_account["email_verified"] or 0)
            and int(submitter_account["notify_email"] or 0)
        ):
            recipients.append((submitter_email, "submitter"))
    for target in community_admin_notice_targets(row["guild_id"]):
        if target.get("email"):
            recipients.append((target["email"], "admin"))
    sent = 0
    failed = []
    seen = set()
    for email, audience in recipients:
        dedupe_key = (email, audience)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        try:
            send_sana_email(
                email,
                community_email_subject(row, audience),
                community_email_body(row, audience, reason),
                related_type="community_post",
                related_id=row["id"],
                guild_id=row["guild_id"],
            )
            sent += 1
        except (RuntimeError, ValueError) as error:
            failed.append(f"{email}: {error}")
    if not recipients:
        failed.append("No verified, opted-in recipient emails were found for this server.")
    return sent, failed


def send_community_notification(event_key, message, post_id, guild_id=None, throttle_key=None):
    if event_key not in NOTIFICATION_EVENT_LABELS:
        return 0
    route_rows = configured_notification_rows(event_key, guild_id)
    if not route_rows:
        return 0
    throttle_id = throttle_key or f"{event_key}:{post_id}:{message[:80]}"
    now = time.time()
    if now - NOTIFICATION_THROTTLES.get(throttle_id, 0) < 1:
        return 0
    NOTIFICATION_THROTTLES[throttle_id] = now
    title = NOTIFICATION_EVENT_LABELS.get(event_key, event_key)
    content = f"**Sana-Chan {title}**\n{message}"
    with database() as connection:
        post_row = connection.execute("SELECT * FROM community_posts WHERE id = ?", (int(post_id),)).fetchone()
        if not post_row:
            return 0
        preferences = connection.execute(
            "SELECT repeat_times_json FROM community_post_announcement_preferences WHERE post_id = ?",
            (int(post_id),),
        ).fetchone()
        try:
            repeat_times = json.loads(preferences["repeat_times_json"] or "[]") if preferences else []
        except (TypeError, json.JSONDecodeError):
            repeat_times = []
        sent = 0
        for route in route_rows:
            request_payload = community_rsvp_poll_payload(content, post_row)
            payload = post_discord_channel_payload(route["channel_id"], request_payload)
            record_notification_delivery(
                connection,
                event_key,
                route["guild_id"],
                route["channel_id"],
                payload,
                payload_text=json.dumps(request_payload),
                related_type="community_post",
                related_id=post_id,
            )
            if payload and record_community_announcement(connection, post_id, route["guild_id"], route["channel_id"], payload):
                sent += 1
                reminder_content = f"**Reminder**\n{content}"[:1800]
                for scheduled_at in repeat_times[:5]:
                    try:
                        parsed_time = datetime.fromisoformat(str(scheduled_at))
                    except (TypeError, ValueError):
                        continue
                    if parsed_time.tzinfo is None:
                        parsed_time = parsed_time.replace(tzinfo=timezone.utc)
                    parsed_time = parsed_time.astimezone(timezone.utc)
                    if parsed_time <= datetime.now(timezone.utc):
                        continue
                    connection.execute(
                        """
                        INSERT INTO community_announcement_repeats (
                            post_id,guild_id,channel_id,scheduled_at,content,status,created_at,updated_at
                        ) VALUES (?,?,?,?,?,'queued',?,?)
                        ON CONFLICT(post_id,channel_id,scheduled_at) DO UPDATE SET
                            content = excluded.content,
                            status = 'queued',
                            attempts = 0,
                            last_error = '',
                            updated_at = excluded.updated_at
                        WHERE community_announcement_repeats.status = 'cancelled'
                        """,
                        (
                            int(post_id), str(route["guild_id"]), str(route["channel_id"]),
                            parsed_time.isoformat(), reminder_content, utc_now_iso(), utc_now_iso(),
                        ),
                    )
    return sent


def send_admin_notification(
    event_key,
    message,
    guild_id=None,
    throttle_key=None,
    throttle_seconds=3600,
):
    if event_key not in NOTIFICATION_EVENT_LABELS:
        return 0
    route_rows = configured_notification_rows(event_key, guild_id)
    if not route_rows:
        return 0
    throttle_id = throttle_key or f"{event_key}:{guild_id or 'all'}:{message[:80]}"
    now = time.time()
    if now - NOTIFICATION_THROTTLES.get(throttle_id, 0) < throttle_seconds:
        return 0
    NOTIFICATION_THROTTLES[throttle_id] = now
    title = NOTIFICATION_EVENT_LABELS.get(event_key, event_key)
    content = f"**Sana-Chan {title}**\n{message}"
    sent = 0
    with database() as connection:
        for row in route_rows:
            request_payload = {"content": content[:1900]}
            payload = post_discord_channel_payload(row["channel_id"], request_payload)
            record_notification_delivery(
                connection,
                event_key,
                row["guild_id"],
                row["channel_id"],
                payload,
                payload_text=json.dumps(request_payload),
            )
            if payload:
                sent += 1
    return sent


def maybe_notify_stale_bot(bot_status):
    if bot_status.get("fresh"):
        return
    send_admin_notification(
        "heartbeat_stale",
        bot_status.get("message") or "The SDAC bot heartbeat is stale.",
        throttle_key="heartbeat_stale",
        throttle_seconds=3600,
    )


def bot_restart_warning(bot_status, status=None):
    status = status or release_status()
    installed = str(status.get("installed_version") or status.get("installed") or "").strip()
    bot_release = str(bot_status.get("release") or "").strip()
    if not installed or installed == "development" or not bot_release or bot_release == "development":
        return ""
    if bot_release == installed:
        return ""
    return (
        f"Dashboard is on {installed}, but the bot heartbeat reports {bot_release}. "
        "Restart the bot service so Discord commands and background workers use the installed release."
    )


def file_sha256(path):
    digest = hashlib.sha256()
    try:
        with Path(path).open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return ""
    return digest.hexdigest()


def rebuild_media_fingerprints(guild_id=None, limit=10000):
    scanned = 0
    inserted = 0
    updated = 0
    where = []
    params = []
    if guild_id:
        where.append("guild_id = ?")
        params.append(str(guild_id))
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    with database() as connection:
        rows = connection.execute(f"""
            SELECT id, guild_id, media_paths, file_paths, media_names,
                   media_sizes, media_hashes
            FROM submissions
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
        """, params + [int(limit)]).fetchall()
        for row in rows:
            paths = split_values(row["media_paths"] or row["file_paths"])
            names = split_values(row["media_names"])
            sizes = split_values(row["media_sizes"])
            existing_hashes = split_values(row["media_hashes"])
            hashes = []
            for index, raw_path in enumerate(paths):
                if scanned >= limit:
                    break
                relative_path = media_relative_path(raw_path)
                media_path = (
                    (MEDIA_DIR / relative_path)
                    if relative_path
                    else Path(raw_path)
                )
                media_hash = file_sha256(media_path) if media_path.is_file() else ""
                hashes.append(media_hash)
                if media_hash:
                    try:
                        size_bytes = (
                            int(sizes[index])
                            if index < len(sizes)
                            else media_path.stat().st_size
                        )
                    except (OSError, TypeError, ValueError):
                        size_bytes = 0
                    exists = connection.execute("""
                        SELECT 1
                        FROM media_fingerprints
                        WHERE media_hash = ?
                          AND guild_id = ?
                          AND submission_id = ?
                        LIMIT 1
                    """, (
                        media_hash,
                        str(row["guild_id"] or ""),
                        row["id"],
                    )).fetchone()
                    if not exists:
                        connection.execute("""
                            INSERT INTO media_fingerprints (
                                media_hash, guild_id, submission_id,
                                media_path, media_name, size_bytes, created_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (
                            media_hash,
                            str(row["guild_id"] or ""),
                            row["id"],
                            raw_path,
                            names[index] if index < len(names) else "",
                            size_bytes,
                            utc_now_iso(),
                        ))
                        inserted += 1
                scanned += 1
            if hashes and hashes != existing_hashes:
                connection.execute(
                    "UPDATE submissions SET media_hashes = ? WHERE id = ?",
                    (";".join(hashes), row["id"]),
                )
                updated += 1
    return {
        "scanned": scanned,
        "inserted": inserted,
        "updated_submissions": updated,
    }


def background_job_label(job_type):
    labels = {
        "generate_thumbnails": "Generate missing thumbnails",
        "prune_backed_up_originals": "Prune backed-up originals",
        "restore_guild_media": "Restore guild media",
        "archive_history": "Archive old history",
        "rebuild_media_fingerprints": "Rebuild media fingerprints",
        "rollback_latest_snapshot": "Rollback latest deploy snapshot",
        "optimize_database": "Optimize SQLite database",
        "optimization_suite": "Optimization suite",
        "guess_library_bulk_import": "Guess library bulk import",
    }
    return labels.get(job_type, str(job_type or "").replace("_", " ").title())


def create_background_job(job_type, guild_id=None, payload=None, actor_id="", actor_name=""):
    payload = payload or {}
    now = utc_now_iso()
    with database() as connection:
        cursor = connection.execute("""
            INSERT INTO background_jobs (
                job_type, guild_id, status, requested_by,
                requested_by_name, payload_json, created_at
            )
            VALUES (?, ?, 'queued', ?, ?, ?, ?)
        """, (
            job_type,
            str(guild_id) if guild_id else None,
            str(actor_id or ""),
            str(actor_name or ""),
            json.dumps(payload, separators=(",", ":")),
            now,
        ))
        job_id = cursor.lastrowid
        add_admin_audit_log(
            connection,
            guild_id,
            "background_job_queued",
            actor_id,
            actor_name,
            "background_job",
            str(job_id),
            f"Queued {background_job_label(job_type)}.",
        )
    return job_id


def update_background_job(job_id, **fields):
    if not fields:
        return
    allowed = {
        "status",
        "result_json",
        "error",
        "started_at",
        "finished_at",
    }
    assignments = []
    params = []
    for key, value in fields.items():
        if key not in allowed:
            continue
        assignments.append(f"{key} = ?")
        params.append(value)
    if not assignments:
        return
    params.append(job_id)

    def write_job_update(connection):
        connection.execute(
            f"UPDATE background_jobs SET {', '.join(assignments)} WHERE id = ?",
            params,
        )
    run_sqlite_write_with_retry(write_job_update)


def load_background_job(job_id):
    with closing(connect_db()) as connection:
        return connection.execute("""
            SELECT *
            FROM background_jobs
            WHERE id = ?
        """, (job_id,)).fetchone()


def process_background_job(job_id):
    with app.app_context():
        job = load_background_job(job_id)
        if not job or job["status"] not in {"queued", "retry"}:
            return
        update_background_job(
            job_id,
            status="running",
            started_at=utc_now_iso(),
            error="",
        )
        try:
            payload = json.loads(job["payload_json"] or "{}")
            config_data = load_config()
            if job["job_type"] == "generate_thumbnails":
                result = {"generated": generate_missing_thumbnails()}
            elif job["job_type"] == "prune_backed_up_originals":
                result = {
                    "deleted": prune_backed_up_originals(
                        config_data,
                        payload.get("guild_id") or job["guild_id"],
                    )
                }
            elif job["job_type"] == "restore_guild_media":
                ok, message = restore_guild_media_from_remote(
                    config_data,
                    payload.get("guild_id") or job["guild_id"],
                )
                result = {"ok": ok, "message": message}
                if not ok:
                    raise RuntimeError(message)
            elif job["job_type"] == "archive_history":
                archive_path, row_count, cutoff = archive_old_submission_history(
                    delete_exported=bool(payload.get("delete_exported")),
                )
                result = {
                    "archive": archive_path.name,
                    "rows": row_count,
                    "cutoff": cutoff,
                    "delete_exported": bool(payload.get("delete_exported")),
                }
            elif job["job_type"] == "rebuild_media_fingerprints":
                result = rebuild_media_fingerprints(
                    guild_id=payload.get("guild_id") or job["guild_id"],
                    limit=int(payload.get("limit") or 10000),
                )
            elif job["job_type"] == "rollback_latest_snapshot":
                result = run_latest_rollback()
                if not result.get("ok"):
                    raise RuntimeError(result.get("message") or "Rollback failed.")
            elif job["job_type"] == "optimize_database":
                ok, message = optimize_database()
                result = {"ok": ok, "message": message}
                if not ok:
                    raise RuntimeError(message)
            elif job["job_type"] == "optimization_suite":
                generated = generate_missing_thumbnails(limit=1000)
                fingerprints = rebuild_media_fingerprints(limit=10000)
                ok, message = optimize_database()
                if not ok:
                    raise RuntimeError(message)
                result = {
                    "generated_thumbnails": generated,
                    "fingerprints": fingerprints,
                    "database": message,
                }
            elif job["job_type"] == "guess_library_bulk_import":
                result = run_guess_library_bulk_import(
                    payload.get("guild_id") or job["guild_id"],
                    payload.get("csv_path") or "",
                    payload.get("archive_path") or "",
                    payload.get("archive_filename") or "",
                    actor_id=job["requested_by"] or "",
                    actor_name=job["requested_by_name"] or "",
                    job_id=job_id,
                )
                staging_dir = payload.get("staging_dir") or ""
                if staging_dir:
                    shutil.rmtree(staging_dir, ignore_errors=True)
            else:
                raise ValueError(f"Unknown background job type: {job['job_type']}")
            if background_job_cancel_requested(job_id):
                return
            update_background_job(
                job_id,
                status="complete",
                result_json=json.dumps(result, separators=(",", ":")),
                finished_at=utc_now_iso(),
            )
        except BackgroundJobCancelled as error:
            update_background_job(
                job_id,
                status="canceled",
                error=str(error),
                finished_at=utc_now_iso(),
            )
            if job["job_type"] == "guess_library_bulk_import":
                try:
                    staging_dir = payload.get("staging_dir") or ""
                    if staging_dir:
                        shutil.rmtree(staging_dir, ignore_errors=True)
                except Exception:
                    pass
        except Exception as error:
            update_background_job(
                job_id,
                status="failed",
                error=str(error),
                finished_at=utc_now_iso(),
            )
            if job["job_type"] == "guess_library_bulk_import":
                try:
                    staging_dir = payload.get("staging_dir") or ""
                    if staging_dir:
                        shutil.rmtree(staging_dir, ignore_errors=True)
                except Exception:
                    pass
            send_admin_notification(
                "system_errors",
                f"Background job `{job_id}` failed: `{error}`",
                guild_id=job["guild_id"],
                throttle_key=f"background_job_failed:{job_id}",
                throttle_seconds=60,
            )
        finally:
            with BACKGROUND_JOB_LOCK:
                BACKGROUND_JOB_THREADS.pop(job_id, None)


def start_background_job(job_id):
    with BACKGROUND_JOB_LOCK:
        thread = BACKGROUND_JOB_THREADS.get(job_id)
        if thread and thread.is_alive():
            return
        thread = threading.Thread(
            target=process_background_job,
            args=(job_id,),
            daemon=True,
            name=f"sdac-job-{job_id}",
        )
        BACKGROUND_JOB_THREADS[job_id] = thread
        thread.start()


def queue_background_job(job_type, guild_id=None, payload=None, actor_id="", actor_name=""):
    job_id = create_background_job(
        job_type,
        guild_id=guild_id,
        payload=payload,
        actor_id=actor_id,
        actor_name=actor_name,
    )
    start_background_job(job_id)
    return job_id


def recent_background_jobs(limit=50, guild_id=None):
    where = []
    params = []
    if guild_id:
        where.append("guild_id = ?")
        params.append(str(guild_id))
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT *
            FROM background_jobs
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
        """, params + [int(limit)]).fetchall()
    jobs = []
    for row in rows:
        job = dict(row)
        job["label"] = background_job_label(job.get("job_type"))
        try:
            job["payload"] = json.loads(job.get("payload_json") or "{}")
        except (TypeError, ValueError):
            job["payload"] = {}
        try:
            job["result"] = json.loads(job.get("result_json") or "{}")
        except (TypeError, ValueError):
            job["result"] = {}
        jobs.append(job)
    return jobs


def resume_queued_background_jobs(limit=10):
    with closing(connect_db()) as connection:
        rows = connection.execute("""
            SELECT id
            FROM background_jobs
            WHERE status = 'queued'
            ORDER BY id ASC
            LIMIT ?
        """, (int(limit),)).fetchall()
    for row in rows:
        start_background_job(row["id"])


def exportable_guild_config(config_data, guild_id):
    guild_id = str(guild_id)
    guild_config = (config_data.get("guilds") or {}).get(guild_id)
    if not guild_config:
        abort(404)
    return {
        "format": "sdac-guild-config-v1",
        "exported_at": utc_now_iso(),
        "guild_id": guild_id,
        "guild_config": guild_config,
    }


def normalize_imported_guild_config(payload):
    if not isinstance(payload, dict):
        raise ValueError("Imported config must be a JSON object.")
    source = payload.get("guild_config") if "guild_config" in payload else payload
    if not isinstance(source, dict):
        raise ValueError("Imported guild_config must be a JSON object.")
    allowed_keys = set(DEFAULT_GUILD_FIELDS)
    imported = {
        key: value
        for key, value in source.items()
        if key in allowed_keys
    }
    if not imported:
        raise ValueError("No supported guild settings were found.")
    merged = json.loads(json.dumps(DEFAULT_GUILD_FIELDS))
    fill_nested_defaults(imported, merged)
    for key, value in imported.items():
        if key in allowed_keys:
            merged[key] = value
    if not isinstance(merged.get("categories"), dict):
        merged["categories"] = {}
    if not isinstance(merged.get("features"), dict):
        merged["features"] = dict(DEFAULT_FEATURES)
    fill_nested_defaults(merged, DEFAULT_GUILD_FIELDS)
    return merged


def config_value_display(value):
    if value is None:
        return "(unset)"
    if isinstance(value, (dict, list)):
        return json.dumps(value, indent=2, sort_keys=True)
    return str(value)


def flatten_config_values(value, prefix=""):
    rows = {}
    if isinstance(value, dict):
        if not value and prefix:
            rows[prefix] = {}
        for key in sorted(value):
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            rows.update(flatten_config_values(value[key], child_prefix))
    else:
        rows[prefix or "(root)"] = value
    return rows


def guild_config_diff(current_config, imported_config):
    current_flat = flatten_config_values(current_config or {})
    imported_flat = flatten_config_values(imported_config or {})
    rows = []
    for path in sorted(set(current_flat) | set(imported_flat)):
        old_value = current_flat.get(path)
        new_value = imported_flat.get(path)
        if old_value == new_value:
            continue
        rows.append({
            "path": path,
            "old": config_value_display(old_value),
            "new": config_value_display(new_value),
        })
    return rows


def sql_placeholders(values):
    return ",".join("?" for _ in values)


def rows_as_dicts(rows):
    return [dict(row) for row in rows]


def user_privacy_export_payload(guild_id, user_id):
    guild_id = str(guild_id)
    user_id = str(user_id)
    with closing(connect_db()) as connection:
        submissions = connection.execute("""
            SELECT *
            FROM submissions
            WHERE guild_id = ?
              AND user_id = ?
            ORDER BY created_at DESC, id DESC
        """, (guild_id, user_id)).fetchall()
        submission_ids = [row["id"] for row in submissions]
        reports = []
        if submission_ids:
            placeholders = sql_placeholders(submission_ids)
            reports = connection.execute(f"""
                SELECT *
                FROM submission_reports
                WHERE submission_id IN ({placeholders})
                ORDER BY created_at DESC, id DESC
            """, submission_ids).fetchall()
        return {
            "exported_at": utc_now_iso(),
            "guild_id": guild_id,
            "user_id": user_id,
            "submissions": rows_as_dicts(submissions),
            "submission_reports": rows_as_dicts(reports),
            "guess_points": rows_as_dicts(connection.execute("""
                SELECT *
                FROM guess_points
                WHERE guild_id = ?
                  AND user_id = ?
                ORDER BY month DESC, channel_id
            """, (guild_id, user_id)).fetchall()),
            "correct_guesses": rows_as_dicts(connection.execute("""
                SELECT *
                FROM guess_correct_guesses
                WHERE guild_id = ?
                  AND user_id = ?
                ORDER BY guessed_at DESC
            """, (guild_id, user_id)).fetchall()),
            "guess_cooldowns": rows_as_dicts(connection.execute("""
                SELECT *
                FROM guess_cooldowns
                WHERE guild_id = ?
                  AND user_id = ?
            """, (guild_id, user_id)).fetchall()),
            "started_or_won_games": rows_as_dicts(connection.execute("""
                SELECT id, guild_id, channel_id, starter_user_id,
                       starter_username, winner_user_id, winner_username,
                       started_at, solved_at, status
                FROM guess_games
                WHERE guild_id = ?
                  AND (starter_user_id = ? OR winner_user_id = ?)
                ORDER BY started_at DESC, id DESC
            """, (guild_id, user_id, user_id)).fetchall()),
        }


def delete_user_privacy_data(guild_id, user_id, actor_id, actor_name):
    guild_id = str(guild_id)
    user_id = str(user_id)
    payload = user_privacy_export_payload(guild_id, user_id)
    submissions = payload["submissions"]
    discord_deleted = 0
    discord_errors = []
    for row in submissions:
        for channel_id, message_id in (
            (row.get("repost_channel_id"), row.get("repost_message_id")),
            (row.get("approval_channel_id"), row.get("approval_message_id")),
        ):
            if not channel_id or not message_id:
                continue
            deleted, error_message = delete_discord_message(channel_id, message_id)
            if deleted:
                discord_deleted += 1
            else:
                discord_errors.append({
                    "channel_id": channel_id,
                    "message_id": message_id,
                    "error": error_message,
                })

    submission_ids = [row["id"] for row in submissions]
    with database() as connection:
        if submission_ids:
            placeholders = sql_placeholders(submission_ids)
            connection.execute(
                f"DELETE FROM submission_reports WHERE submission_id IN ({placeholders})",
                submission_ids,
            )
            connection.execute(
                f"DELETE FROM media_fingerprints WHERE submission_id IN ({placeholders})",
                submission_ids,
            )
            connection.execute(
                f"DELETE FROM submissions WHERE id IN ({placeholders})",
                submission_ids,
            )
        connection.execute("""
            DELETE FROM guess_points
            WHERE guild_id = ?
              AND user_id = ?
        """, (guild_id, user_id))
        connection.execute("""
            DELETE FROM guess_correct_guesses
            WHERE guild_id = ?
              AND user_id = ?
        """, (guild_id, user_id))
        connection.execute("""
            DELETE FROM guess_cooldowns
            WHERE guild_id = ?
              AND user_id = ?
        """, (guild_id, user_id))
        connection.execute("""
            UPDATE guess_games
            SET starter_username = 'Deleted User',
                starter_user_id = ''
            WHERE guild_id = ?
              AND starter_user_id = ?
        """, (guild_id, user_id))
        connection.execute("""
            UPDATE guess_games
            SET winner_username = 'Deleted User',
                winner_user_id = ''
            WHERE guild_id = ?
              AND winner_user_id = ?
        """, (guild_id, user_id))
        details = {
            "submissions_deleted": len(submissions),
            "discord_messages_deleted": discord_deleted,
            "discord_errors": discord_errors[:10],
        }
        connection.execute("""
            INSERT INTO privacy_actions (
                guild_id, user_id, action, actor_user_id,
                actor_username, details_json, created_at
            )
            VALUES (?, ?, 'delete_user_data', ?, ?, ?, ?)
        """, (
            guild_id,
            user_id,
            actor_id,
            actor_name,
            json.dumps(details, separators=(",", ":")),
            utc_now_iso(),
        ))
        add_admin_audit_log(
            connection,
            guild_id,
            "privacy_delete_user_data",
            actor_id,
            actor_name,
            "user",
            user_id,
            json.dumps(details, separators=(",", ":")),
        )

    for row in submissions:
        delete_local_media(row)
    clear_runtime_caches()
    return details


def purge_server_public_data(guild_id, actor_id, actor_name):
    guild_id = str(guild_id)
    with closing(connect_db()) as connection:
        submissions = connection.execute("""
            SELECT *
            FROM submissions
            WHERE guild_id = ?
        """, (guild_id,)).fetchall()
    submission_ids = [row["id"] for row in submissions]
    discord_deleted = 0
    discord_errors = []
    for row in submissions:
        for channel_id, message_id in (
            (row["repost_channel_id"], row["repost_message_id"]),
            (row["approval_channel_id"], row["approval_message_id"]),
        ):
            if not channel_id or not message_id:
                continue
            deleted, error_message = delete_discord_message(channel_id, message_id)
            if deleted:
                discord_deleted += 1
            else:
                discord_errors.append({
                    "channel_id": channel_id,
                    "message_id": message_id,
                    "error": error_message,
                })
    with database() as connection:
        if submission_ids:
            placeholders = sql_placeholders(submission_ids)
            connection.execute(
                f"DELETE FROM submission_reports WHERE submission_id IN ({placeholders})",
                submission_ids,
            )
            connection.execute(
                f"DELETE FROM media_fingerprints WHERE submission_id IN ({placeholders})",
                submission_ids,
            )
            connection.execute(
                f"DELETE FROM monthly_submission_top WHERE submission_id IN ({placeholders})",
                submission_ids,
            )
            connection.execute(
                f"DELETE FROM submissions WHERE id IN ({placeholders})",
                submission_ids,
            )
        connection.execute("DELETE FROM guess_points WHERE guild_id = ?", (guild_id,))
        connection.execute("DELETE FROM guess_correct_guesses WHERE guild_id = ?", (guild_id,))
        connection.execute("DELETE FROM guess_cooldowns WHERE guild_id = ?", (guild_id,))
        connection.execute("DELETE FROM user_restrictions WHERE guild_id = ?", (guild_id,))
        # Accounts whose only access was a User or Trusted role on this
        # server are deleted; everyone loses their role on this server.
        users = connection.execute("""
            SELECT access.username
            FROM dashboard_user_server_access AS access
            JOIN dashboard_admin_users AS users ON users.username = access.username
            WHERE access.guild_id = ?
              AND access.role IN ('user', 'trusted')
              AND users.role IN ('user', 'trusted')
              AND NOT EXISTS (
                  SELECT 1 FROM dashboard_user_server_access AS other
                  WHERE other.username = access.username AND other.guild_id != access.guild_id
              )
              AND lower(access.username) NOT IN (SELECT lower(username) FROM dashboard_bot_owners)
        """, (guild_id,)).fetchall()
        purged_users = 0
        for user in users:
            connection.execute(
                "DELETE FROM dashboard_admin_users WHERE username = ?",
                (user["username"],),
            )
            purged_users += 1
        affected = [
            row["username"]
            for row in connection.execute(
                "SELECT username FROM dashboard_user_server_access WHERE guild_id = ?",
                (guild_id,),
            ).fetchall()
        ]
        connection.execute("DELETE FROM dashboard_user_server_access WHERE guild_id = ?", (guild_id,))
        connection.execute("UPDATE dashboard_invites SET revoked_at = ? WHERE guild_id = ? AND COALESCE(revoked_at, '') = ''", (utc_now_iso(), guild_id))
        for username in affected:
            sync_account_role(connection, username)
        details = {
            "submissions_deleted": len(submissions),
            "non_admin_users_deleted": purged_users,
            "discord_messages_deleted": discord_deleted,
            "discord_errors": discord_errors[:10],
        }
        connection.execute("""
            INSERT INTO privacy_actions (
                guild_id, user_id, action, actor_user_id,
                actor_username, details_json, created_at
            )
            VALUES (?, '', 'purge_server_public_data', ?, ?, ?, ?)
        """, (
            guild_id,
            actor_id,
            actor_name,
            json.dumps(details, separators=(",", ":")),
            utc_now_iso(),
        ))
        add_admin_audit_log(
            connection,
            guild_id,
            "purge_server_public_data",
            actor_id,
            actor_name,
            "guild",
            guild_id,
            json.dumps(details, separators=(",", ":")),
        )
    for row in submissions:
        delete_local_media(row)
    PUBLIC_PAGE_CACHE.clear()
    return details


def delete_local_media(row):
    for stored_path in split_values(
        row["media_paths"] or row["file_paths"]
    ):
        relative_path = media_relative_path(stored_path)
        if not relative_path:
            continue
        file_path = (MEDIA_DIR / relative_path).resolve()
        if file_path.is_file():
            try:
                file_path.unlink()
            except OSError:
                pass


def move_path_with_parents(source_path, target_path):
    source_path = Path(source_path)
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        target_path = target_path.with_name(
            f"{target_path.stem}-{int(time.time())}{target_path.suffix}"
        )
    shutil.move(str(source_path), str(target_path))
    return target_path


def quarantine_submission_media(submission_id, reason, actor_id, actor_name):
    reason = (reason or "Manual admin quarantine").strip()[:500]
    with closing(connect_db()) as connection:
        row = connection.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
    if not row:
        return False, "Submission not found."

    moved = 0
    now = utc_now_iso()
    paths = split_values(row["media_paths"] or row["file_paths"])
    names = split_values(row["media_names"])
    with database() as connection:
        for index, stored_path in enumerate(paths):
            relative_path = media_relative_path(stored_path)
            if not relative_path:
                continue
            original_path = (MEDIA_DIR / relative_path).resolve()
            try:
                original_path.relative_to(MEDIA_DIR)
            except ValueError:
                continue
            if not original_path.is_file():
                continue
            quarantine_path = move_path_with_parents(
                original_path,
                MEDIA_QUARANTINE_DIR / relative_path,
            )
            moved += 1
            connection.execute("""
                INSERT INTO media_quarantine (
                    guild_id, submission_id, original_path, quarantine_path,
                    media_name, reason, status, actor_user_id,
                    actor_username, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'quarantined', ?, ?, ?)
            """, (
                row["guild_id"],
                row["id"],
                str(original_path),
                str(quarantine_path),
                names[index] if index < len(names) else original_path.name,
                reason,
                actor_id,
                actor_name,
                now,
            ))
        if moved:
            connection.execute(
                "UPDATE submissions SET status = 'needs_review' WHERE id = ?",
                (row["id"],),
            )
            connection.execute("""
                INSERT INTO moderation_history (
                    guild_id, submission_id, action, actor_user_id,
                    actor_username, details, created_at
                )
                VALUES (?, ?, 'quarantine', ?, ?, ?, ?)
            """, (
                row["guild_id"],
                row["id"],
                actor_id,
                actor_name,
                f"Quarantined {moved} file(s): {reason}",
                now,
            ))
            add_admin_audit_log(
                connection,
                row["guild_id"],
                "quarantine_submission_media",
                actor_id,
                actor_name,
                "submission",
                row["id"],
                f"Quarantined {moved} file(s): {reason}",
            )
    if moved:
        clear_runtime_caches()
        return True, f"Quarantined {moved} media file(s)."
    return False, "No local media files were available to quarantine."


def quarantine_items(status="quarantined", limit=100):
    where = []
    params = []
    if status and status != "all":
        where.append("status = ?")
        params.append(status)
    scope_sql, scope_params = admin_scope_filter("guild_id", load_config())
    if scope_sql:
        where.append(scope_sql)
        params.extend(scope_params)
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    with closing(connect_db()) as connection:
        return connection.execute(f"""
            SELECT *
            FROM media_quarantine
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        """, params + [int(limit)]).fetchall()


def resolve_quarantine_item(item_id, action, actor_id, actor_name):
    with closing(connect_db()) as connection:
        item = connection.execute("""
            SELECT *
            FROM media_quarantine
            WHERE id = ?
        """, (item_id,)).fetchone()
    if not item:
        return False, "Quarantine item not found."
    if item["status"] != "quarantined":
        return False, "That quarantine item is already resolved."
    if not can_admin_access_guild(item["guild_id"], load_config()):
        abort(403)

    quarantine_path = Path(item["quarantine_path"])
    original_path = Path(item["original_path"])
    now = utc_now_iso()
    if action == "restore":
        if not quarantine_path.is_file():
            return False, "Quarantined file is missing."
        try:
            restored_path = move_path_with_parents(quarantine_path, original_path)
        except OSError as error:
            return False, f"Restore failed: {error}"
        new_status = "restored"
        details = f"Restored quarantined media to {restored_path}."
        with database() as connection:
            connection.execute(
                "UPDATE submissions SET status = 'posted' WHERE id = ?",
                (item["submission_id"],),
            )
    elif action == "delete":
        try:
            if quarantine_path.is_file():
                quarantine_path.unlink()
        except OSError as error:
            return False, f"Delete failed: {error}"
        new_status = "deleted"
        details = "Deleted quarantined media file."
    else:
        return False, "Unknown quarantine action."

    with database() as connection:
        connection.execute("""
            UPDATE media_quarantine
            SET status = ?, resolved_at = ?
            WHERE id = ?
        """, (new_status, now, item_id))
        add_admin_audit_log(
            connection,
            item["guild_id"],
            f"quarantine_{new_status}",
            actor_id,
            actor_name,
            "media_quarantine",
            item_id,
            details,
        )
    clear_runtime_caches()
    return True, details


def remove_submission_from_dashboard(submission_id, actor_id, actor_name, reason="Removed from dashboard"):
    with closing(connect_db()) as connection:
        row = connection.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
    if not row:
        return False, "Submission not found."
    if not can_admin_access_guild(row["guild_id"], load_config()):
        abort(403)

    for channel_id, message_id in (
        (row["repost_channel_id"], row["repost_message_id"]),
        (row["approval_channel_id"], row["approval_message_id"]),
    ):
        deleted, error_message = delete_discord_message(channel_id, message_id)
        if not deleted:
            send_admin_notification(
                "repost_delete_failed",
                (
                    f"Could not delete Discord message `{message_id}` in "
                    f"channel `{channel_id}` for submission `{row['id']}`: "
                    f"`{error_message}`"
                ),
                guild_id=row["guild_id"],
                throttle_key=f"repost_delete_failed:{row['id']}:{message_id}",
                throttle_seconds=900,
            )
            return False, error_message

    with database() as connection:
        connection.execute("""
            INSERT INTO moderation_history (
                guild_id, submission_id, action, actor_user_id,
                actor_username, details, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            row["guild_id"],
            row["id"],
            "remove",
            actor_id,
            actor_name,
            "Removed from dashboard",
            utc_now_iso(),
        ))
        add_admin_audit_log(
            connection,
            row["guild_id"],
            "remove_submission_dashboard",
            actor_id,
            actor_name,
            "submission",
            row["id"],
            "Removed from dashboard",
        )
        connection.execute("DELETE FROM submissions WHERE id = ?", (submission_id,))
        connection.execute(
            "DELETE FROM media_fingerprints WHERE submission_id = ?",
            (submission_id,),
        )
        connection.execute(
            "DELETE FROM submission_reports WHERE submission_id = ?",
            (submission_id,),
        )
    delete_local_media(row)
    clear_runtime_caches()
    return True, "Submission removed from the website and Discord."


def optimize_database():
    if using_postgres():
        return False, "Database optimize is currently only available for SQLite."
    if not DB_FILE.exists():
        return False, "SQLite database file was not found."
    backup_path, _created, backup_message = create_database_backup("pre-optimize")
    before_size = DB_FILE.stat().st_size
    connection = sqlite3.connect(DB_FILE)
    try:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("ANALYZE")
        connection.commit()
        connection.execute("VACUUM")
        connection.commit()
    finally:
        connection.close()
    after_size = DB_FILE.stat().st_size
    return True, (
        f"Optimized SQLite database. Size {format_bytes(before_size)} -> "
        f"{format_bytes(after_size)}. Backup: {backup_path.name}. {backup_message}"
    )


def two_admin_approval_enabled(config_data=None):
    config_data = config_data or load_config()
    return bool(
        (config_data.get("limits") or {}).get("two_admin_approval_enabled", False)
    )


def create_pending_admin_action(
    action_type,
    target_type,
    target_id,
    payload,
    actor_id,
    actor_name,
    guild_id=None,
):
    with database() as connection:
        cursor = connection.execute("""
            INSERT INTO pending_admin_actions (
                guild_id, action_type, target_type, target_id, payload_json,
                requested_by, requested_by_name, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
        """, (
            str(guild_id) if guild_id is not None else None,
            action_type,
            target_type,
            str(target_id or ""),
            json.dumps(payload or {}, separators=(",", ":")),
            str(actor_id or ""),
            str(actor_name or ""),
            utc_now_iso(),
        ))
        action_id = cursor.lastrowid
        add_admin_audit_log(
            connection,
            guild_id,
            "pending_admin_action_created",
            actor_id,
            actor_name,
            "pending_admin_action",
            action_id,
            f"Requested approval for {action_type}.",
        )
    return action_id


def approval_required_redirect(
    action_type,
    target_type,
    target_id,
    payload,
    actor_id,
    actor_name,
    guild_id=None,
    endpoint="admin_approvals",
    route_values=None,
):
    action_id = create_pending_admin_action(
        action_type,
        target_type,
        target_id,
        payload,
        actor_id,
        actor_name,
        guild_id,
    )
    values = {"key": ADMIN_KEY, **(route_values or {})}
    values["notice"] = (
        f"Created pending approval #{action_id}. A second admin must approve it."
    )
    return redirect(url_for(endpoint, **values))


def pending_admin_action_rows(status="pending", limit=100):
    where = []
    params = []
    if status and status != "all":
        where.append("status = ?")
        params.append(status)
    scope_sql, scope_params = admin_scope_filter("guild_id", load_config(), include_global=True)
    if scope_sql:
        where.append(scope_sql)
        params.extend(scope_params)
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT *
            FROM pending_admin_actions
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        """, params + [int(limit)]).fetchall()
    actions = []
    for row in rows:
        item = dict(row)
        try:
            item["payload"] = json.loads(item.get("payload_json") or "{}")
        except (TypeError, ValueError):
            item["payload"] = {}
        actions.append(item)
    return actions


def execute_pending_admin_action(row, actor_id, actor_name):
    payload = json.loads(row["payload_json"] or "{}")
    action_type = row["action_type"]
    if action_type == "delete_submission":
        return remove_submission_from_dashboard(
            int(payload.get("submission_id") or row["target_id"] or 0),
            actor_id,
            actor_name,
        )
    if action_type == "privacy_delete_user_data":
        details = delete_user_privacy_data(
            payload.get("guild_id") or row["guild_id"],
            payload.get("user_id") or row["target_id"],
            actor_id,
            actor_name,
        )
        return True, f"Deleted privacy data: {details}"
    if action_type == "delete_orphans":
        deleted = delete_orphaned_media_files()
        return True, f"Deleted {deleted} orphaned media file(s)."
    if action_type == "prune_backed_up_originals":
        job_id = queue_background_job(
            "prune_backed_up_originals",
            guild_id=payload.get("guild_id"),
            payload={"guild_id": payload.get("guild_id")},
            actor_id=actor_id,
            actor_name=actor_name,
        )
        return True, f"Queued backed-up original pruning as job #{job_id}."
    if action_type == "rollback_latest_snapshot":
        job_id = queue_background_job(
            "rollback_latest_snapshot",
            actor_id=actor_id,
            actor_name=actor_name,
        )
        return True, f"Queued rollback as background job #{job_id}."
    if action_type == "quarantine_submission":
        return quarantine_submission_media(
            int(payload.get("submission_id") or row["target_id"] or 0),
            payload.get("reason") or "Approved admin quarantine",
            actor_id,
            actor_name,
        )
    return False, f"Unknown pending action type: {action_type}"


def resolve_pending_admin_action(action_id, decision, actor_id, actor_name):
    with closing(connect_db()) as connection:
        row = connection.execute("""
            SELECT *
            FROM pending_admin_actions
            WHERE id = ?
        """, (action_id,)).fetchone()
    if not row:
        return False, "Pending action not found."
    if row["status"] != "pending":
        return False, "Pending action is already resolved."
    if str(row["requested_by"] or "") == str(actor_id or ""):
        return False, "A second admin must approve this action."
    if not can_admin_access_guild(row["guild_id"], load_config()):
        abort(403)

    now = utc_now_iso()
    if decision == "deny":
        ok = True
        message = "Pending action denied."
        status = "denied"
    else:
        ok, message = execute_pending_admin_action(row, actor_id, actor_name)
        status = "complete" if ok else "failed"
    with database() as connection:
        connection.execute("""
            UPDATE pending_admin_actions
            SET status = ?, approved_by = ?, approved_by_name = ?,
                approved_at = ?, completed_at = ?, result_text = ?
            WHERE id = ?
        """, (
            status,
            str(actor_id or ""),
            str(actor_name or ""),
            now,
            now,
            message,
            action_id,
        ))
        add_admin_audit_log(
            connection,
            row["guild_id"],
            f"pending_admin_action_{status}",
            actor_id,
            actor_name,
            "pending_admin_action",
            action_id,
            message,
        )
    return ok, message


def has_valid_key():
    return bool(ADMIN_KEY) and (
        request.args.get("key") == ADMIN_KEY
        or request.form.get("key") == ADMIN_KEY
    )


def get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def require_csrf_token():
    expected = session.get("csrf_token", "")
    provided = request.form.get("csrf_token", "")
    if not expected or not secrets.compare_digest(provided, expected):
        abort(400)


def login_remote_key():
    return request.remote_addr or "unknown"


def public_remote_address():
    trust_proxy = os.getenv("SDAC_TRUST_PROXY", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }
    if trust_proxy:
        forwarded_for = request.headers.get("X-Forwarded-For", "")
        if forwarded_for:
            return forwarded_for.split(",", 1)[0].strip() or "unknown"
    return request.remote_addr or "unknown"


def public_form_rate_limited(bucket, max_attempts=5, window_seconds=600):
    bucket = re.sub(r"[^a-z0-9_.-]+", "-", str(bucket or "public").casefold())[:80]
    remote_hash = hashlib.sha256(public_remote_address().encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(seconds=max(1, int(window_seconds)))).isoformat()
    with database() as connection:
        connection.execute(
            "DELETE FROM public_form_attempts WHERE created_at < ?",
            (cutoff,),
        )
        attempts = connection.execute(
            """
            SELECT COUNT(*)
            FROM public_form_attempts
            WHERE bucket = ? AND remote_hash = ? AND created_at >= ?
            """,
            (bucket, remote_hash, cutoff),
        ).fetchone()[0]
        if int(attempts) >= max(1, int(max_attempts)):
            return True
        connection.execute(
            """
            INSERT INTO public_form_attempts (bucket, remote_hash, created_at)
            VALUES (?, ?, ?)
            """,
            (bucket, remote_hash, now.isoformat()),
        )
    return False


def verify_turnstile_response():
    if not TURNSTILE_SECRET_KEY:
        return True
    token = str(request.form.get("cf-turnstile-response") or "").strip()
    if not token:
        return False
    payload = urlencode({
        "secret": TURNSTILE_SECRET_KEY,
        "response": token,
        "remoteip": public_remote_address(),
    }).encode("utf-8")
    verification_request = Request(
        "https://challenges.cloudflare.com/turnstile/v0/siteverify",
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(verification_request, timeout=8) as response:
            result = json.loads(response.read().decode("utf-8"))
        return bool(result.get("success"))
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return False


def require_public_form_protection(bucket):
    if not verify_turnstile_response():
        raise ValueError("Please complete the anti-spam check and try again.")
    if public_form_rate_limited(bucket):
        raise ValueError("Too many submissions were received. Please wait ten minutes and try again.")


def prune_login_attempts(remote_key):
    cutoff = time.time() - LOGIN_WINDOW_SECONDS
    attempts = [
        attempt
        for attempt in LOGIN_ATTEMPTS.get(remote_key, [])
        if attempt >= cutoff
    ]
    if attempts:
        LOGIN_ATTEMPTS[remote_key] = attempts
    else:
        LOGIN_ATTEMPTS.pop(remote_key, None)
    return attempts


def login_rate_limited(remote_key):
    return len(prune_login_attempts(remote_key)) >= LOGIN_MAX_ATTEMPTS


def record_login_failure(remote_key):
    attempts = prune_login_attempts(remote_key)
    attempts.append(time.time())
    LOGIN_ATTEMPTS[remote_key] = attempts


def clear_login_failures(remote_key):
    LOGIN_ATTEMPTS.pop(remote_key, None)


def normalize_email(email):
    value = str(email or "").strip().casefold()
    if not value:
        return ""
    if len(value) > 254 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
        raise ValueError("Enter a valid email address.")
    return value


def normalize_account_username(username, email=""):
    value = str(username or "").strip().casefold()
    if not value and email:
        value = str(email).split("@", 1)[0].casefold()
    value = re.sub(r"[^a-z0-9_.-]+", "-", value).strip("-._")
    if not value:
        raise ValueError("Username is required when it cannot be derived from email.")
    if not re.match(r"^[a-z0-9_.-]{3,40}$", value):
        raise ValueError(
            "Username must be 3-40 letters, numbers, dots, dashes, or underscores."
        )
    return value


def normalize_discord_user_id(value):
    value = str(value or "").strip()
    if not value:
        return ""
    if not value.isdigit() or len(value) < 15 or len(value) > 25:
        raise ValueError("Discord user ID must be numeric.")
    return value


def unique_account_username(connection, preferred):
    base = preferred[:36].strip("-._") or "user"
    candidate = base
    suffix = 2
    while connection.execute(
        "SELECT 1 FROM dashboard_admin_users WHERE username = ?",
        (candidate,),
    ).fetchone():
        candidate = f"{base[:36]}-{suffix}"
        suffix += 1
        if suffix > 9999:
            raise ValueError("Could not create a unique username.")
    return candidate


def primary_owner_username():
    try:
        with closing(connect_db()) as connection:
            row = connection.execute("""
                SELECT owners.username
                FROM dashboard_bot_owners AS owners
                JOIN dashboard_admin_users AS users
                  ON lower(users.username) = lower(owners.username)
                WHERE owners.source = ?
                  AND COALESCE(users.disabled, 0) = 0
                ORDER BY owners.username
                LIMIT 1
            """, (PRIMARY_OWNER_SOURCE,)).fetchone()
    except sqlite3.Error:
        return ""
    return str(row["username"]).casefold() if row else ""


def is_primary_owner_username(username):
    username = str(username or "").strip().casefold()
    return bool(username) and username == primary_owner_username()


def is_bot_owner_username(username):
    """Full Site Access: an active account with a dashboard_bot_owners row."""
    username = str(username or "").strip().casefold()
    if not username:
        return False
    try:
        with closing(connect_db()) as connection:
            row = connection.execute("""
                SELECT 1
                FROM dashboard_admin_users AS users
                JOIN dashboard_bot_owners AS owners
                  ON lower(owners.username) = lower(users.username)
                WHERE lower(users.username) = ?
                  AND COALESCE(users.disabled, 0) = 0
                LIMIT 1
            """, (username,)).fetchone()
            return row is not None
    except sqlite3.Error:
        return False


def remember_dashboard_session():
    session.permanent = True
    session.modified = True


def signed_in_username():
    """The account this browser is signed in as ("" when signed out).

    The session only remembers who signed in. Roles are always read from the
    database (dashboard_user_server_access and dashboard_bot_owners), so a
    role change applies on the person's next click.
    """
    if not has_request_context():
        return ""
    username = session.get("sdac_account_username") or ""
    if not username and session.get("sdac_admin"):
        # sessions signed in before 4.5.4 kept the name here
        username = session.get("sdac_admin_username") or ""
    return str(username).strip()


def _request_access_cache():
    if not has_request_context():
        return None
    cache = getattr(g, "sdac_access_cache", None)
    if cache is None:
        cache = {}
        g.sdac_access_cache = cache
    return cache


def forget_access_cache():
    if has_request_context():
        g.pop("sdac_access_cache", None)


def account_has_staff_access(username):
    """Moderator or higher on at least one server, or Full Site Access."""
    username = str(username or "").strip().casefold()
    if not username:
        return False
    cache = _request_access_cache()
    key = ("staff", username)
    if cache is not None and key in cache:
        return cache[key]
    result = is_bot_owner_username(username) or role_at_least(
        highest_role(dashboard_user_server_access_map(username).values()),
        "moderator",
    )
    if cache is not None:
        cache[key] = result
    return result


def is_admin_logged_in():
    return account_has_staff_access(signed_in_username())


def current_account_role():
    """The signed-in account's highest role ("bot_owner" = Full Site Access)."""
    username = signed_in_username()
    if not username:
        return "not_added"
    if is_bot_owner_username(username):
        return "bot_owner"
    account = dashboard_user(username)
    return summary_role(
        False,
        dashboard_user_server_access_map(username).values(),
        account["role"] if account else "not_added",
    )


def is_account_logged_in():
    return bool(session.get("sdac_account_username"))


def current_account_username():
    return session.get("sdac_account_username") or ""


def current_requested_guild_id():
    if not has_request_context():
        return ""
    requested = request.values.get("guild_id", "").strip()
    if requested == "all":
        return ""
    return requested or session.get("sdac_guild_id", "")


def current_account_allowed_guild_ids(config_data=None):
    config_data = config_data or load_config()
    all_ids = {str(guild_id) for guild_id in (config_data.get("guilds") or {})}
    username = signed_in_username()
    if not username:
        return set()
    if is_bot_owner_username(username):
        return all_ids
    return all_ids & set(dashboard_user_server_access_map(username))


def current_admin_username():
    return signed_in_username() or "web-admin"


def current_admin_explicit_guild_id():
    if not has_request_context():
        return ""
    requested = request.values.get("guild_id", "").strip()
    if requested == "all":
        return ""
    return requested


def sync_account_role(connection, username):
    """Recalculate the summary role kept on the account (the highest role it
    holds anywhere; see dashboard_admin_roles). Returns that role."""
    username = normalize_account_username(username)
    account = connection.execute(
        "SELECT username, role FROM dashboard_admin_users WHERE username = ?",
        (username,),
    ).fetchone()
    if not account:
        return ""
    owner = connection.execute(
        "SELECT 1 FROM dashboard_bot_owners WHERE lower(username) = ? LIMIT 1",
        (username,),
    ).fetchone()
    server_roles = [
        row["role"]
        for row in connection.execute(
            "SELECT role FROM dashboard_user_server_access WHERE username = ?",
            (username,),
        ).fetchall()
    ]
    role = summary_role(owner is not None, server_roles, account["role"])
    if role != account["role"]:
        connection.execute(
            "UPDATE dashboard_admin_users SET role = ?, updated_at = ? WHERE username = ?",
            (role, utc_now_iso(), username),
        )
    forget_access_cache()
    return role


def set_site_access(connection, username, enabled, source="manual"):
    """Give or take away Full Site Access (a dashboard_bot_owners row)."""
    username = normalize_account_username(username)
    now = utc_now_iso()
    if enabled:
        connection.execute("""
            INSERT INTO dashboard_bot_owners (username, source, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(username) DO UPDATE SET updated_at = excluded.updated_at
        """, (username, source, now, now))
    else:
        if is_primary_owner_username(username):
            raise ValueError("The primary owner always keeps Full Site Access.")
        connection.execute(
            "DELETE FROM dashboard_bot_owners WHERE lower(username) = ?",
            (username,),
        )
    return sync_account_role(connection, username)


def start_signed_in_session(account, method, discord_user_id="", oauth_guild_ids=None):
    """Sign this browser in as `account`. Every way of signing in (password,
    Discord, the app, a new account) goes through here. The session keeps
    only who signed in and how; roles are read from the database."""
    username = str(account["username"])
    clear_signed_in_session()
    remember_dashboard_session()
    session["sdac_account_username"] = username
    session["sdac_discord_user_id"] = str(discord_user_id or account["discord_user_id"] or "")
    session["sdac_admin_auth"] = method
    session["sdac_signed_in_at"] = utc_now_iso()
    if oauth_guild_ids is not None:
        session["sdac_oauth_available_guild_ids"] = sorted(str(item) for item in oauth_guild_ids)
    forget_access_cache()


def current_admin_role_for_guild(guild_id, config_data=None):
    guild_id = str(guild_id or "").strip()
    username = current_admin_username()
    if is_bot_owner_username(username):
        return "bot_owner"
    if not guild_id:
        return current_admin_max_scoped_role(config_data)
    return dashboard_user_server_access_map(username).get(guild_id, "user")


def current_admin_max_scoped_role(config_data=None):
    username = current_admin_username()
    if is_bot_owner_username(username):
        return "bot_owner"
    config_data = config_data or load_config()
    all_ids = {str(guild_id) for guild_id in (config_data.get("guilds") or {})}
    return highest_role(
        role
        for guild_id, role in dashboard_user_server_access_map(username).items()
        if guild_id in all_ids
    )


def current_admin_role():
    guild_id = current_admin_explicit_guild_id()
    if guild_id:
        return current_admin_role_for_guild(guild_id)
    return current_admin_max_scoped_role()


def safe_next_url(value, fallback="/"):
    value = str(value or "").strip()
    if value.startswith("/") and not value.startswith("//"):
        return value
    return fallback


def has_admin_role(required_role, guild_id=None):
    role = current_admin_role_for_guild(guild_id) if guild_id else current_admin_role()
    return ROLE_LEVELS[normalize_role(role)] >= ROLE_LEVELS[normalize_role(required_role)]


def has_sidebar_admin_role(required_role):
    role = current_admin_max_scoped_role()
    return ROLE_LEVELS[normalize_role(role)] >= ROLE_LEVELS[normalize_role(required_role)]


def can_assign_dashboard_role(role):
    role = normalize_role(role)
    if role == "bot_owner":
        return has_admin_role("bot_owner")
    if role in {"admin", "owner"}:
        return has_admin_role("owner")
    return has_admin_role("admin")


def current_admin_is_primary_owner():
    if not is_primary_owner_username(current_admin_username()):
        return False
    if current_admin_role() not in {"owner", "bot_owner"}:
        return False
    user = dashboard_user(current_admin_username())
    return bool(user and normalize_role(user["role"]) in {"owner", "bot_owner"} and not int(user["disabled"] or 0))


def parse_database_datetime(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def owner_ban_code_session_key(target_username):
    return f"owner_ban_code:{str(target_username or '').strip().casefold()}"


def issue_owner_ban_code(target_username):
    code = "".join(secrets.choice("0123456789") for _ in range(6))
    session[owner_ban_code_session_key(target_username)] = {
        "code": code,
        "expires_at": (datetime.now(timezone.utc) + timedelta(
            seconds=OWNER_BAN_CODE_TTL_SECONDS,
        )).isoformat(),
    }
    return code


def valid_owner_ban_code(target_username, code):
    payload = session.get(owner_ban_code_session_key(target_username)) or {}
    if not payload or str(payload.get("code") or "") != str(code or "").strip():
        return False
    expires_at = parse_database_datetime(payload.get("expires_at"))
    if not expires_at or expires_at < datetime.now(timezone.utc):
        session.pop(owner_ban_code_session_key(target_username), None)
        return False
    session.pop(owner_ban_code_session_key(target_username), None)
    return True


def can_promote_dashboard_user(target_role, new_role, target_username=""):
    target_role = normalize_role(target_role)
    new_role = normalize_role(new_role)
    target_username = str(target_username or "").strip().casefold()
    current_level = ROLE_LEVELS[current_admin_role()]
    target_level = ROLE_LEVELS[target_role]
    if current_level < ROLE_LEVELS["admin"]:
        return False
    if new_role == "bot_owner":
        if not has_admin_role("bot_owner"):
            return False
    elif new_role in {"admin", "owner"}:
        if not has_admin_role("owner"):
            return False
    elif not has_admin_role("admin"):
        return False
    if not has_admin_role("owner") and target_level >= current_level:
        return False
    if target_username == current_admin_username().casefold() and not has_admin_role("owner"):
        return False
    return True


def can_ban_dashboard_user(target_role="user", target_username="", owner_code=""):
    target_role = normalize_role(target_role)
    target_username = str(target_username or "").strip().casefold()
    current_username = current_admin_username().casefold()
    current_level = ROLE_LEVELS[current_admin_role()]
    target_level = ROLE_LEVELS[target_role]
    if current_level < ROLE_LEVELS["moderator"]:
        return False
    if target_username and target_username == current_username:
        return False
    if current_level > target_level:
        return True
    if (
        target_role in {"owner", "bot_owner"}
        and current_admin_is_primary_owner()
        and not is_primary_owner_username(target_username)
        and valid_owner_ban_code(target_username, owner_code)
    ):
        return True
    return False


def can_lockout_dashboard_target(target_role="user", target_username=""):
    target_role = normalize_role(target_role)
    target_username = str(target_username or "").strip().casefold()
    current_level = ROLE_LEVELS[current_admin_role()]
    target_level = ROLE_LEVELS[target_role]
    if current_level < ROLE_LEVELS["moderator"]:
        return False
    if target_username and target_username == current_admin_username().casefold():
        return False
    if target_level >= ROLE_LEVELS["moderator"]:
        return current_level > target_level
    return True


def can_manage_dashboard_user(target_role="user", target_username=""):
    target_role = normalize_role(target_role)
    target_username = str(target_username or "").strip().casefold()
    current_level = ROLE_LEVELS[current_admin_role()]
    target_level = ROLE_LEVELS[target_role]
    if current_level < ROLE_LEVELS["admin"]:
        return False
    if target_username == current_admin_username().casefold():
        return has_admin_role("owner")
    return current_level > target_level


def parse_guild_scope(raw_value):
    if raw_value is None:
        return []
    if isinstance(raw_value, (list, tuple, set)):
        return [
            str(item).strip()
            for item in raw_value
            if str(item).strip()
        ]
    text = str(raw_value or "").strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return parse_guild_scope(parsed)
    except json.JSONDecodeError:
        pass
    return [
        item.strip()
        for item in re.split(r"[\s,]+", text)
        if item.strip()
    ]


def current_admin_allowed_guild_ids(config_data=None, minimum_role="moderator"):
    config_data = config_data or load_config()
    minimum_role = normalize_role(minimum_role)
    all_ids = {
        str(guild_id)
        for guild_id in (config_data.get("guilds") or {})
    }
    if is_bot_owner_username(current_admin_username()):
        return all_ids
    return {
        guild_id
        for guild_id, role in dashboard_user_server_access_map(current_admin_username()).items()
        if guild_id in all_ids and role_at_least(role, minimum_role)
    }


def can_admin_access_guild(guild_id, config_data=None, minimum_role="moderator"):
    if not has_request_context():
        return True
    if is_bot_owner_username(current_admin_username()):
        return True
    return ROLE_LEVELS[current_admin_role_for_guild(guild_id, config_data)] >= ROLE_LEVELS[normalize_role(minimum_role)]


def dashboard_user(username):
    username = str(username or "").strip().casefold()
    if not username:
        return None
    with closing(connect_db()) as connection:
        return connection.execute("""
            SELECT username, email, display_name, discord_user_id,
                   password_hash, role, disabled, guild_ids_json, last_login_at,
                   email_verified, notify_email, notify_discord,
                   COALESCE(password_changed_at, '') AS password_changed_at
            FROM dashboard_admin_users
            WHERE username = ?
            LIMIT 1
        """, (username,)).fetchone()


def dashboard_user_by_login(identifier):
    value = str(identifier or "").strip().casefold()
    if not value:
        return None
    with closing(connect_db()) as connection:
        return connection.execute("""
            SELECT username, email, display_name, discord_user_id,
                   password_hash, role, disabled, guild_ids_json, last_login_at,
                   email_verified, notify_email, notify_discord
            FROM dashboard_admin_users
            WHERE username = ?
               OR lower(COALESCE(email, '')) = ?
            LIMIT 1
        """, (value, value)).fetchone()


def dashboard_user_count():
    with closing(connect_db()) as connection:
        return connection.execute("""
            SELECT COUNT(*)
            FROM dashboard_admin_users
            WHERE disabled = 0
        """).fetchone()[0]


def dashboard_users():
    with closing(connect_db()) as connection:
        return connection.execute("""
            SELECT username, email, display_name, discord_user_id, role, disabled,
                   guild_ids_json, created_at, updated_at, last_login_at,
                   approved_by, approved_at, notes
            FROM dashboard_admin_users
            ORDER BY disabled ASC, role DESC, username ASC
        """).fetchall()


def merge_dashboard_users(connection, source_username, target_username, actor_username=""):
    source_username = normalize_account_username(source_username)
    target_username = normalize_account_username(target_username)
    if not source_username or not target_username or source_username == target_username:
        raise ValueError("Choose two different dashboard users to merge.")
    source = connection.execute(
        "SELECT * FROM dashboard_admin_users WHERE username = ? LIMIT 1",
        (source_username,),
    ).fetchone()
    target = connection.execute(
        "SELECT * FROM dashboard_admin_users WHERE username = ? LIMIT 1",
        (target_username,),
    ).fetchone()
    if not source or not target:
        raise ValueError("Both dashboard users must exist before they can be merged.")
    if is_primary_owner_username(source_username):
        raise ValueError("The primary owner account cannot be merged into another account.")
    if not can_manage_dashboard_user(source["role"], source_username):
        abort(403)
    if not can_manage_dashboard_user(target["role"], target_username) and target_username != current_admin_username().casefold():
        abort(403)
    merged_email = target["email"] or source["email"] or ""
    merged_display_name = target["display_name"] or source["display_name"] or target_username
    merged_discord_user_id = target["discord_user_id"] or source["discord_user_id"] or ""
    now = utc_now_iso()
    target_access = {
        str(row["guild_id"]): normalize_role(row["role"])
        for row in connection.execute(
            "SELECT guild_id, role FROM dashboard_user_server_access WHERE username = ?",
            (target_username,),
        ).fetchall()
    }
    for row in connection.execute(
        "SELECT guild_id, role FROM dashboard_user_server_access WHERE username = ?",
        (source_username,),
    ).fetchall():
        guild_id = str(row["guild_id"])
        merged_role = highest_role(
            [target_access.get(guild_id, "not_added"), normalize_server_role(row["role"])],
            default="not_added",
        )
        connection.execute("""
            INSERT INTO dashboard_user_server_access (
                username, guild_id, role, source, verified_at, updated_at
            ) VALUES (?, ?, ?, 'merged', ?, ?)
            ON CONFLICT(username, guild_id) DO UPDATE SET
                role = excluded.role,
                source = 'merged',
                updated_at = excluded.updated_at
        """, (target_username, guild_id, merged_role, now, now))
    connection.execute("DELETE FROM dashboard_user_server_access WHERE username = ?", (source_username,))
    notes = "\n".join(filter(None, [target["notes"] or "", f"Merged dashboard user {source_username} into this account."]))[:1000]
    connection.execute("""
        UPDATE dashboard_admin_users
        SET email = ?, display_name = ?, discord_user_id = ?,
            disabled = 0, notes = ?, updated_at = ?
        WHERE username = ?
    """, (merged_email, merged_display_name, merged_discord_user_id, notes, now, target_username))
    connection.execute(
        "UPDATE dashboard_account_auth_codes SET username = ? WHERE username = ?",
        (target_username, source_username),
    )
    if is_bot_owner_username(source_username):
        connection.execute("""
            INSERT INTO dashboard_bot_owners (username, source, created_at, updated_at)
            VALUES (?, 'merged', ?, ?)
            ON CONFLICT(username) DO UPDATE SET updated_at = excluded.updated_at
        """, (target_username, now, now))
    connection.execute("DELETE FROM dashboard_bot_owners WHERE lower(username) = ?", (source_username,))
    source_notes = "\n".join(filter(None, [source["notes"] or "", f"Merged into {target_username} by {actor_username or 'dashboard'}. "]))[:1000]
    connection.execute("""
        UPDATE dashboard_admin_users
        SET disabled = 1, email = '', discord_user_id = '', guild_ids_json = '[]', notes = ?, updated_at = ?
        WHERE username = ?
    """, (source_notes, now, source_username))
    sync_account_role(connection, target_username)
    sync_account_role(connection, source_username)
    return f"Merged {source_username} into {target_username}. Source account was disabled."


def dashboard_user_server_access(username=""):
    raw_username = str(username or current_account_username() or "").strip()
    if not raw_username:
        return []
    username = normalize_account_username(raw_username)
    with closing(connect_db()) as connection:
        return connection.execute("""
            SELECT username, guild_id, role, source, verified_at, updated_at
            FROM dashboard_user_server_access
            WHERE username = ?
            ORDER BY guild_id ASC
        """, (username,)).fetchall()


def dashboard_user_server_access_map(username=""):
    return {
        str(row["guild_id"]): normalize_role(row["role"])
        for row in dashboard_user_server_access(username)
    }


def upsert_user_server_access(connection, username, guild_ids, role="user", source="manual", preserve_existing_roles=True):
    """Give an account `role` on each server (keeping roles it already has
    there unless preserve_existing_roles is False)."""
    username = normalize_account_username(username)
    role = normalize_server_role(role)
    if role == "not_added":
        return []
    now = utc_now_iso()
    rows = []
    for guild_id in sorted({str(item).strip() for item in guild_ids if str(item).strip()}):
        existing = connection.execute("""
            SELECT role
            FROM dashboard_user_server_access
            WHERE username = ? AND guild_id = ?
        """, (username, guild_id)).fetchone()
        row_role = normalize_server_role(existing["role"]) if existing and preserve_existing_roles else role
        connection.execute("""
            INSERT INTO dashboard_user_server_access (
                username, guild_id, role, source, verified_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(username, guild_id) DO UPDATE SET
                role = ?,
                source = excluded.source,
                verified_at = excluded.verified_at,
                updated_at = excluded.updated_at
        """, (
            username,
            guild_id,
            row_role,
            source,
            now,
            now,
            row_role,
        ))
        rows.append(guild_id)
    sync_account_role(connection, username)
    return rows


def prune_user_server_access(connection, username, guild_ids):
    username = normalize_account_username(username)
    guild_ids = sorted({str(item).strip() for item in guild_ids if str(item).strip()})
    if not guild_ids:
        connection.execute(
            "DELETE FROM dashboard_user_server_access WHERE username = ?",
            (username,),
        )
    else:
        placeholders = ", ".join("?" for _ in guild_ids)
        connection.execute(f"""
            DELETE FROM dashboard_user_server_access
            WHERE username = ?
              AND guild_id NOT IN ({placeholders})
        """, [username] + guild_ids)
    sync_account_role(connection, username)


def set_user_server_role(connection, username, guild_id, role, source="manual"):
    """Set an account's role on one server ("not_added" removes it).
    Returns the account's new summary role."""
    username = normalize_account_username(username)
    guild_id = str(guild_id or "").strip()
    role = normalize_server_role(role)
    if not username or not guild_id:
        raise ValueError("A user and server are required.")
    if role == "not_added":
        return remove_user_server_role(connection, username, guild_id)
    now = utc_now_iso()
    connection.execute("""
        INSERT INTO dashboard_user_server_access (
            username, guild_id, role, source, verified_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(username, guild_id) DO UPDATE SET
            role = excluded.role,
            source = excluded.source,
            updated_at = excluded.updated_at
    """, (username, guild_id, role, source, now, now))
    return sync_account_role(connection, username)


def remove_user_server_role(connection, username, guild_id):
    username = normalize_account_username(username)
    guild_id = str(guild_id or "").strip()
    if not username or not guild_id:
        raise ValueError("A user and server are required.")
    connection.execute(
        "DELETE FROM dashboard_user_server_access WHERE username = ? AND guild_id = ?",
        (username, guild_id),
    )
    return sync_account_role(connection, username)


def dashboard_user_access_rows(user, config_data=None):
    config_data = config_data or load_config()
    configured = config_data.get("guilds") or {}
    username = normalize_account_username(user["username"] if user else "")
    if not username:
        return []
    ordered = sorted(configured.items(), key=lambda item: (item[1].get("guild_name") or item[0]).casefold())

    def server_name(guild_id, guild_config):
        return guild_config.get("brand_name") or guild_config.get("guild_name") or f"Discord {guild_id}"

    if is_bot_owner_username(username):
        return [
            {"id": str(guild_id), "name": server_name(guild_id, guild_config), "role": "bot_owner", "source": "Full Site Access"}
            for guild_id, guild_config in ordered
        ]
    access_map = dashboard_user_server_access_map(username)
    return [
        {"id": str(guild_id), "name": server_name(guild_id, guild_config), "role": access_map[str(guild_id)], "source": "per-server access"}
        for guild_id, guild_config in ordered
        if str(guild_id) in access_map
    ]


def dashboard_user_access_summary(user, config_data=None):
    rows = dashboard_user_access_rows(user, config_data)
    if not rows:
        return "Not Added"
    return "; ".join(
        f"{row['name']} ({ROLE_LABELS.get(row['role'], row['role'])})"
        for row in rows
    )


def dashboard_user_addable_guilds(user, config_data=None):
    config_data = config_data or load_config()
    existing_ids = {row["id"] for row in dashboard_user_access_rows(user, config_data)}
    return [
        guild
        for guild in guild_options(config_data)
        if str(guild["id"]) not in existing_ids
        and can_admin_access_guild(str(guild["id"]), config_data)
    ]


def issue_dashboard_auth_code(connection, username, guild_id, role, created_by):
    username = normalize_account_username(username)
    guild_id = str(guild_id or "").strip()
    role = normalize_role(role)
    if role == "not_added":
        raise ValueError("Choose an access role before issuing a code.")
    if not username or not guild_id:
        raise ValueError("A user and server are required.")
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    now_dt = datetime.now(timezone.utc)
    expires_at = (now_dt + timedelta(hours=24)).isoformat()
    for _ in range(10):
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        existing = connection.execute(
            "SELECT 1 FROM dashboard_account_auth_codes WHERE code = ?",
            (code,),
        ).fetchone()
        if existing:
            continue
        connection.execute("""
            INSERT INTO dashboard_account_auth_codes (
                code, username, guild_id, role, created_by, created_at, expires_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (code, username, guild_id, role, created_by, now_dt.isoformat(), expires_at))
        return code, expires_at
    raise ValueError("Could not create a unique authentication code. Try again.")


def redeem_dashboard_auth_code(connection, username, code, config_data=None):
    config_data = config_data or load_config()
    username = normalize_account_username(username)
    code = str(code or "").strip().upper().replace("-", "")
    if not username or not code:
        raise ValueError("Enter an authentication code.")
    row = connection.execute("""
        SELECT *
        FROM dashboard_account_auth_codes
        WHERE code = ?
          AND used_at IS NULL
        LIMIT 1
    """, (code,)).fetchone()
    if not row:
        raise ValueError("That authentication code was not found or has already been used.")
    if normalize_account_username(row["username"]) != username:
        raise ValueError("That authentication code belongs to a different account.")
    expires_at = parse_database_datetime(row["expires_at"])
    if not expires_at or expires_at < datetime.now(timezone.utc):
        raise ValueError("That authentication code has expired.")
    guild_id = str(row["guild_id"] or "")
    if guild_id not in (config_data.get("guilds") or {}):
        raise ValueError("That authentication code is for an unknown server.")
    role = normalize_server_role(row["role"])
    if role == "not_added":
        raise ValueError("That authentication code does not grant server access.")
    if not connection.execute(
        "SELECT 1 FROM dashboard_admin_users WHERE username = ?", (username,)
    ).fetchone():
        raise ValueError("Account was not found.")
    account_role = set_user_server_role(connection, username, guild_id, role, source="code")
    now = utc_now_iso()
    connection.execute("""
        UPDATE dashboard_account_auth_codes
        SET used_at = ?, used_by = ?
        WHERE code = ?
    """, (now, username, code))
    scope = sorted(
        str(item["guild_id"])
        for item in connection.execute(
            "SELECT guild_id FROM dashboard_user_server_access WHERE username = ?",
            (username,),
        ).fetchall()
    )
    return guild_id, role, scope, account_role


INVITE_EXPIRY_CHOICES = {"1": "1 day", "7": "7 days", "30": "30 days", "0": "Never"}


def dashboard_invite(code):
    code = str(code or "").strip()
    if not code:
        return None
    with closing(connect_db()) as connection:
        return connection.execute(
            "SELECT * FROM dashboard_invites WHERE code = ? LIMIT 1",
            (code,),
        ).fetchone()


def dashboard_invite_problem(invite, config_data=None):
    """Why an invite link cannot be used right now ("" when it can)."""
    config_data = config_data or load_config()
    if not invite:
        return "This invite link is not valid."
    if invite["revoked_at"]:
        return "This invite link was turned off."
    expires_at = parse_database_datetime(invite["expires_at"]) if invite["expires_at"] else None
    if expires_at and expires_at < datetime.now(timezone.utc):
        return "This invite link has expired."
    if int(invite["max_uses"] or 0) and int(invite["uses"] or 0) >= int(invite["max_uses"] or 0):
        return "This invite link has been used up."
    if str(invite["guild_id"]) not in (config_data.get("guilds") or {}):
        return "The server for this invite link is no longer set up."
    return ""


def dashboard_invite_url(code):
    base_url = configured_public_url(prefer_request=True).rstrip("/")
    path = url_for("accept_invite", code=code) if has_request_context() else f"/join/{code}"
    return f"{base_url}{path}" if base_url else path


def create_dashboard_invite(connection, guild_id, role, created_by, expires_days=7, max_uses=0):
    role = normalize_server_role(role)
    if role == "not_added":
        raise ValueError("Choose the role the invite gives.")
    now_dt = datetime.now(timezone.utc)
    expires_days = int(expires_days or 0)
    expires_at = (now_dt + timedelta(days=expires_days)).isoformat() if expires_days > 0 else ""
    max_uses = max(0, int(max_uses or 0))
    for _ in range(10):
        code = secrets.token_urlsafe(9)
        if connection.execute("SELECT 1 FROM dashboard_invites WHERE code = ?", (code,)).fetchone():
            continue
        connection.execute("""
            INSERT INTO dashboard_invites (
                code, guild_id, role, created_by, created_at, expires_at, max_uses, uses, revoked_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, '')
        """, (code, str(guild_id), role, str(created_by or ""), now_dt.isoformat(), expires_at, max_uses))
        return code
    raise ValueError("Could not create a unique invite link. Try again.")


def redeem_dashboard_invite(connection, code, username, config_data=None):
    """Give `username` the invite's role on its server (never lowers a role
    the account already has). Returns a message for the person."""
    config_data = config_data or load_config()
    username = normalize_account_username(username)
    invite = connection.execute(
        "SELECT * FROM dashboard_invites WHERE code = ? LIMIT 1",
        (str(code or "").strip(),),
    ).fetchone()
    problem = dashboard_invite_problem(invite, config_data)
    if problem:
        raise ValueError(problem)
    guild_id = str(invite["guild_id"])
    server = guild_name_map(config_data).get(guild_id, guild_id)
    role = normalize_server_role(invite["role"])
    if is_bot_owner_username(username):
        message = f"You already have Full Site Access, which covers {server}."
    else:
        current = dashboard_user_server_access_map(username).get(guild_id, "not_added")
        if ROLE_LEVELS[role] > ROLE_LEVELS[normalize_role(current)]:
            set_user_server_role(connection, username, guild_id, role, source="invite")
            message = f"You now have {ROLE_LABELS[role]} access on {server}."
        else:
            message = f"You already have {ROLE_LABELS[normalize_role(current)]} access on {server}."
    already_used = connection.execute(
        "SELECT 1 FROM dashboard_invite_uses WHERE code = ? AND username = ?",
        (invite["code"], username),
    ).fetchone()
    if not already_used:
        connection.execute(
            "INSERT INTO dashboard_invite_uses (code, username, used_at) VALUES (?, ?, ?)",
            (invite["code"], username, utc_now_iso()),
        )
        connection.execute(
            "UPDATE dashboard_invites SET uses = uses + 1 WHERE code = ?",
            (invite["code"],),
        )
    return message


def active_dashboard_invites(guild_ids, config_data=None):
    config_data = config_data or load_config()
    guild_ids = {str(item) for item in guild_ids}
    names = guild_name_map(config_data)
    with closing(connect_db()) as connection:
        rows = connection.execute("""
            SELECT *
            FROM dashboard_invites
            WHERE COALESCE(revoked_at, '') = ''
            ORDER BY created_at DESC
        """).fetchall()
    invites = []
    for row in rows:
        if str(row["guild_id"]) not in guild_ids or dashboard_invite_problem(row, config_data):
            continue
        invites.append({
            "code": row["code"],
            "guild_id": str(row["guild_id"]),
            "server": names.get(str(row["guild_id"]), str(row["guild_id"])),
            "role": normalize_role(row["role"]),
            "uses": int(row["uses"] or 0),
            "max_uses": int(row["max_uses"] or 0),
            "expires_at": row["expires_at"] or "",
            "created_by": row["created_by"] or "",
            "url": dashboard_invite_url(row["code"]),
        })
    return invites


def dashboard_user_max_role(username, fallback_role="user"):
    username = normalize_account_username(username)
    if is_bot_owner_username(username):
        return "bot_owner"
    return highest_role(
        dashboard_user_server_access_map(username).values(),
        default=fallback_role if normalize_role(fallback_role) != "bot_owner" else "user",
    )


def dashboard_user_by_discord_id(connection, user_id):
    user_id = str(user_id or "").strip()
    if not user_id:
        return None
    return connection.execute("""
        SELECT username, email, display_name, discord_user_id, role, disabled,
               guild_ids_json, created_at, updated_at, last_login_at,
               approved_by, approved_at, notes
        FROM dashboard_admin_users
        WHERE discord_user_id = ?
        LIMIT 1
    """, (user_id,)).fetchone()


def dashboard_user_restrictions():
    with closing(connect_db()) as connection:
        return connection.execute("""
            SELECT restrictions.*, users.role AS dashboard_role,
                   users.username AS dashboard_username
            FROM user_restrictions AS restrictions
            LEFT JOIN dashboard_admin_users AS users
              ON users.discord_user_id = restrictions.user_id
            WHERE restrictions.active = 1
            ORDER BY restrictions.updated_at DESC, restrictions.created_at DESC,
                     restrictions.id DESC
        """).fetchall()


def active_user_restriction(connection, guild_id, user_id, scope):
    lock_column = (
        "lock_games" if scope == "games" else "lock_submissions"
    )
    return connection.execute(f"""
        SELECT *
        FROM user_restrictions
        WHERE active = 1
          AND user_id = ?
          AND (guild_id = '' OR guild_id = ?)
          AND {lock_column} = 1
        ORDER BY CASE WHEN guild_id = ? THEN 0 ELSE 1 END, updated_at DESC
        LIMIT 1
    """, (str(user_id), str(guild_id), str(guild_id))).fetchone()


def known_discord_users(limit=100):
    with closing(connect_db()) as connection:
        rows = connection.execute("""
            SELECT user_id, MAX(username) AS username, MAX(last_seen_at) AS last_seen_at,
                   SUM(submissions) AS submissions, SUM(guess_points) AS guess_points
            FROM (
                SELECT user_id, username,
                       COALESCE(created_at, submitted_at, '') AS last_seen_at,
                       1 AS submissions, 0 AS guess_points
                FROM submissions
                WHERE COALESCE(user_id, '') != ''
                UNION ALL
                SELECT user_id, username, COALESCE(updated_at, '') AS last_seen_at,
                       0 AS submissions, points AS guess_points
                FROM guess_points
                WHERE COALESCE(user_id, '') != ''
            )
            GROUP BY user_id
            ORDER BY last_seen_at DESC, submissions DESC, guess_points DESC
            LIMIT ?
        """, (limit,)).fetchall()
    return rows


def notification_routes(config_data=None):
    config_data = config_data or load_config()
    guild_names = guild_name_map(config_data)
    scope_sql, scope_params = admin_scope_filter("guild_id", config_data)
    where_sql = f"WHERE {scope_sql}" if scope_sql else ""
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT guild_id, event_key, channel_id, enabled, updated_at
            FROM admin_notifications
            {where_sql}
            ORDER BY guild_id, event_key
        """, scope_params).fetchall()
    return [
        {
            "guild_id": row["guild_id"],
            "guild_name": guild_names.get(row["guild_id"], row["guild_id"]),
            "event_key": row["event_key"],
            "event_label": NOTIFICATION_EVENT_LABELS.get(
                row["event_key"],
                row["event_key"],
            ),
            "channel_id": row["channel_id"],
            "enabled": bool(row["enabled"]),
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def sanitize_theme_color(value, fallback):
    value = str(value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value.lower()
    return fallback


def clamp_int(value, fallback, minimum, maximum):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        number = int(fallback)
    return max(minimum, min(maximum, number))


def layout_item_defaults():
    return [
        {
            "id": item_id,
            "label": label,
            "value": value,
            "tone": tone,
            "width": "medium",
            "visible": True,
            "font_size": "normal",
            "locked": False,
        }
        for item_id, label, value, tone in LAYOUT_EDITOR_ITEMS
    ]


def sanitize_layout_item_order(raw_value):
    allowed = [item["id"] for item in layout_item_defaults()]
    seen = set()
    order = []
    for item_id in str(raw_value or "").split(","):
        item_id = item_id.strip()
        if item_id in allowed and item_id not in seen:
            order.append(item_id)
            seen.add(item_id)
    for item_id in allowed:
        if item_id not in seen:
            order.append(item_id)
    return order


def sanitize_layout_item_properties(raw_value):
    if isinstance(raw_value, str):
        try:
            raw_value = json.loads(raw_value or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            raw_value = {}
    if not isinstance(raw_value, dict):
        raw_value = {}
    defaults = {item["id"]: item for item in layout_item_defaults()}
    clean = {}
    for item_id, values in raw_value.items():
        if item_id not in defaults or not isinstance(values, dict):
            continue
        default = defaults[item_id]
        label = re.sub(r"\s+", " ", str(values.get("label") or default["label"]).strip())[:40]
        value = re.sub(r"\s+", " ", str(values.get("value") or default["value"]).strip())[:40]
        width = str(values.get("width") or default["width"]).strip()
        tone = str(values.get("tone") or default["tone"]).strip()
        if width not in {"small", "medium", "wide", "full"}:
            width = default["width"]
        if tone not in {"surface", "primary", "secondary", "accent"}:
            tone = default["tone"]
        font_size = str(values.get("font_size") or default.get("font_size", "normal")).strip()
        if font_size not in {"small", "normal", "large", "display"}:
            font_size = default.get("font_size", "normal")
        clean[item_id] = {
            "label": label or default["label"],
            "value": value or default["value"],
            "width": width,
            "tone": tone,
            "visible": values.get("visible") is not False,
            "font_size": font_size,
            "locked": values.get("locked") is True,
        }
    return clean


def layout_items_for_editor(layout):
    defaults = {item["id"]: item for item in layout_item_defaults()}
    properties = layout.get("item_properties") or {}
    rows = []
    for item_id in sanitize_layout_item_order(layout.get("item_order")):
        item = dict(defaults[item_id])
        item.update(properties.get(item_id) or {})
        rows.append(item)
    return rows


def dashboard_safe_mode_enabled(config_data=None):
    config_data = config_data or load_config()
    return bool((config_data.get("dashboard_safe_mode") or {}).get("enabled"))


def dashboard_safe_mode_context(config_data=None):
    config_data = config_data or load_config()
    raw = config_data.get("dashboard_safe_mode") or {}
    return {
        "enabled": bool(raw.get("enabled")),
        "reason": str(raw.get("reason") or "").strip(),
        "updated_at": str(raw.get("updated_at") or "").strip(),
        "updated_by": str(raw.get("updated_by") or "").strip(),
    }


def set_dashboard_safe_mode(enabled, reason=""):
    config_data = load_config()
    config_data["dashboard_safe_mode"] = {
        "enabled": bool(enabled),
        "reason": str(reason or "").strip()[:500],
        "updated_at": utc_now_iso(),
        "updated_by": current_admin_username() or current_account_username() or "dashboard",
    }
    save_config(config_data)
    clear_runtime_caches()
    return config_data["dashboard_safe_mode"]

def dashboard_layout(config_data=None):
    config_data = config_data or load_config()
    if dashboard_safe_mode_enabled(config_data):
        raw = {}
    else:
        raw = config_data.get("dashboard_layout") or {}
    layout = dict(DEFAULT_DASHBOARD_LAYOUT)
    layout.update({key: raw.get(key, layout[key]) for key in layout})
    layout["content_width"] = str(clamp_int(layout.get("content_width"), DEFAULT_DASHBOARD_LAYOUT["content_width"], 840, 1600))
    layout["sidebar_width"] = str(clamp_int(layout.get("sidebar_width"), DEFAULT_DASHBOARD_LAYOUT["sidebar_width"], 220, 360))
    layout["card_radius"] = str(clamp_int(layout.get("card_radius"), DEFAULT_DASHBOARD_LAYOUT["card_radius"], 0, 24))
    layout["panel_padding"] = str(clamp_int(layout.get("panel_padding"), DEFAULT_DASHBOARD_LAYOUT["panel_padding"], 10, 34))
    layout["grid_min_width"] = str(clamp_int(layout.get("grid_min_width"), DEFAULT_DASHBOARD_LAYOUT["grid_min_width"], 150, 360))
    layout["background_opacity"] = str(clamp_int(layout.get("background_opacity"), DEFAULT_DASHBOARD_LAYOUT["background_opacity"], 0, 60))
    if layout.get("background_position") not in {"center", "top", "bottom", "left", "right"}:
        layout["background_position"] = DEFAULT_DASHBOARD_LAYOUT["background_position"]
    if layout.get("density") not in {"comfortable", "compact", "spacious"}:
        layout["density"] = DEFAULT_DASHBOARD_LAYOUT["density"]
    if layout.get("menu_button_alignment") not in {"page_left", "sidebar_edge", "viewport_left"}:
        layout["menu_button_alignment"] = DEFAULT_DASHBOARD_LAYOUT["menu_button_alignment"]
    layout["item_order"] = ",".join(sanitize_layout_item_order(layout.get("item_order")))
    layout["item_properties"] = sanitize_layout_item_properties(layout.get("item_properties"))
    return layout


THEME_COLOR_KEYS = ("primary", "secondary", "accent", "background", "surface", "sidebar", "text", "muted")


def dashboard_theme(config_data=None):
    """The saved theme. Every colour key holds a colour (the default when
    none is set); theme["overrides"] holds only the colours an admin set,
    which replace the page's own light/dark colours. A colour left at its
    default (older versions saved every colour) counts as not set."""
    config_data = config_data or load_config()
    if dashboard_safe_mode_enabled(config_data):
        raw = {}
    else:
        raw = config_data.get("dashboard_theme") or {}
    theme = dict(DEFAULT_DASHBOARD_THEME)
    overrides = {}
    for key in THEME_COLOR_KEYS:
        color = sanitize_theme_color(raw.get(key), "")
        if color and color.lower() in LEGACY_DASHBOARD_THEME_DEFAULTS.get(key, set()):
            color = ""
        if color and color != DEFAULT_DASHBOARD_THEME[key]:
            overrides[key] = color
        theme[key] = color or DEFAULT_DASHBOARD_THEME[key]
    theme["background_image"] = str(raw.get("background_image") or "").strip()
    theme["overrides"] = overrides
    return theme


def theme_override_css(overrides):
    """CSS that lets set theme colours win over both light and dark mode."""
    if not overrides:
        return ""
    variables = []
    rules = []
    primary = overrides.get("primary")
    if primary:
        variables += [
            f"--ui-primary:{primary}",
            f"--ui-primary-hover:color-mix(in srgb, {primary} 85%, #000)",
            f"--ui-active-bg:color-mix(in srgb, {primary} 18%, transparent)",
            f"--sdac-primary:{primary}",
        ]
    if overrides.get("secondary"):
        variables += [f"--ui-link:{overrides['secondary']}", f"--sdac-secondary:{overrides['secondary']}"]
    if overrides.get("accent"):
        variables.append(f"--sdac-accent:{overrides['accent']}")
    background = overrides.get("background")
    if background:
        variables += [f"--ui-bg:{background}", f"--sdac-bg:{background}"]
        rules.append(f"html:root,html:root.sdac-dark{{background:{background} !important;}}")
    surface = overrides.get("surface")
    if surface:
        variables += [
            f"--ui-surface:{surface}",
            f"--ui-input-bg:{surface}",
            f"--ui-raised:color-mix(in srgb, {surface} 92%, var(--ui-text))",
            f"--ui-head-bg:color-mix(in srgb, {surface} 92%, var(--ui-text))",
            f"--sdac-surface:{surface}",
        ]
    sidebar = overrides.get("sidebar")
    if sidebar:
        variables.append(f"--sdac-sidebar-bg:{sidebar}")
        rules.append(f"html body.sdac-theme .sdac-sidebar{{background:{sidebar} !important;}}")
    if overrides.get("text"):
        variables += [f"--ui-text:{overrides['text']}", f"--sdac-text:{overrides['text']}"]
    if overrides.get("muted"):
        variables += [f"--ui-muted:{overrides['muted']}", f"--sdac-muted:{overrides['muted']}"]
    declarations = "".join(f"{item} !important;" for item in variables)
    return (
        "<style id=\"sdac-theme-overrides\">"
        f"html body.sdac-theme,html.sdac-dark body.sdac-theme{{{declarations}}}"
        + "".join(rules)
        + "</style>"
    )


def dashboard_theme_css(config_data=None):
    theme = dashboard_theme(config_data)
    layout = dashboard_layout(config_data)
    density_gap = {"compact": "10px", "comfortable": "14px", "spacious": "18px"}[layout["density"]]
    image_rule = ""
    if theme.get("background_image"):
        image_rule = f"--sdac-theme-image: url('{theme['background_image']}');"
    return (
        "<style id=\"sdac-theme-vars\">"
        ":root {"
        f"--sdac-primary: {theme['primary']};"
        f"--sdac-secondary: {theme['secondary']};"
        f"--sdac-accent: {theme['accent']};"
        f"--sdac-bg: {theme['background']};"
        f"--sdac-surface: {theme['surface']};"
        f"--sdac-sidebar-bg: {theme['sidebar']};"
        f"--sdac-text: {theme['text']};"
        f"--sdac-muted: {theme['muted']};"
        f"--sdac-ui-primary: {theme['primary']};"
        f"--sdac-ui-accent: {theme['secondary']};"
        f"--sdac-ui-bg: {theme['background']};"
        f"--sdac-ui-surface: {theme['surface']};"
        "--sdac-border: rgba(148, 163, 184, 0.24);"
        "--bg: var(--sdac-bg);"
        "--panel: var(--sdac-surface);"
        "--border: var(--sdac-border);"
        "--muted: var(--sdac-muted);"
        "--accent: var(--sdac-secondary);"
        f"--sdac-content-width: {layout['content_width']}px;"
        f"--sdac-sidebar-width: {layout['sidebar_width']}px;"
        f"--sdac-card-radius: {layout['card_radius']}px;"
        f"--sdac-panel-padding: {layout['panel_padding']}px;"
        f"--sdac-grid-min: {layout['grid_min_width']}px;"
        f"--sdac-layout-gap: {density_gap};"
        f"--sdac-theme-image-opacity: .{int(layout['background_opacity']):02d};"
        f"--sdac-bg-position: {layout['background_position']};"
        f"{image_rule}"
        "}"
        "body.sdac-theme main{position:relative;}"
        ".sdac-dashboard-grid{display:grid;gap:var(--sdac-layout-gap);grid-template-columns:repeat(auto-fit,minmax(var(--sdac-grid-min),1fr));margin:20px 0;}"
        ".sdac-range-tabs{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0;}"
        "</style>"
        + theme_override_css(theme.get("overrides"))
    )


def update_dashboard_theme(form, uploaded_file=None):
    config_data = load_config()
    theme = dashboard_theme(config_data)
    theme.pop("overrides", None)
    for key in THEME_COLOR_KEYS:
        # Only ticked colours are saved; the rest follow the page's own
        # light/dark colours.
        if form.get(f"use_{key}"):
            theme[key] = sanitize_theme_color(form.get(key), "")
        else:
            theme[key] = ""
    image_url = str(form.get("background_image", "")).strip()
    if image_url:
        theme["background_image"] = image_url
    if uploaded_file and uploaded_file.filename:
        suffix = Path(uploaded_file.filename).suffix.casefold()
        if suffix not in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
            raise ValueError("Theme background must be PNG, JPG, GIF, or WEBP.")
        THEME_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        name = f"background-{int(time.time())}{suffix}"
        destination = THEME_UPLOAD_DIR / name
        uploaded_file.save(destination)
        theme["background_image"] = url_for("media_file", filename=f"dashboard_theme/{name}")
    config_data["dashboard_theme"] = theme
    save_config(config_data)
    return theme


def update_dashboard_layout(form):
    config_data = load_config()
    layout = dashboard_layout(config_data)
    for key, minimum, maximum in (
        ("content_width", 840, 1600),
        ("sidebar_width", 220, 360),
        ("card_radius", 0, 24),
        ("panel_padding", 10, 34),
        ("grid_min_width", 150, 360),
        ("background_opacity", 0, 60),
    ):
        layout[key] = str(clamp_int(form.get(key), layout[key], minimum, maximum))
    background_position = str(form.get("background_position") or "").strip()
    if background_position in {"center", "top", "bottom", "left", "right"}:
        layout["background_position"] = background_position
    density = str(form.get("density") or "").strip()
    if density in {"comfortable", "compact", "spacious"}:
        layout["density"] = density
    menu_button_alignment = str(form.get("menu_button_alignment") or "").strip()
    if menu_button_alignment in {"page_left", "sidebar_edge", "viewport_left"}:
        layout["menu_button_alignment"] = menu_button_alignment
    layout["item_order"] = ",".join(sanitize_layout_item_order(form.get("item_order")))
    layout["item_properties"] = sanitize_layout_item_properties(form.get("item_properties"))
    config_data["dashboard_layout"] = layout
    save_config(config_data)
    return layout


def parse_poll_options(raw_value):
    parts = [
        part.strip()
        for part in re.split(r"[\n|]+", str(raw_value or ""))
        if part.strip()
    ]
    if len(parts) < 2:
        raise ValueError("Polls need at least two options separated by | or new lines.")
    if len(parts) > 10:
        raise ValueError("Polls can have at most 10 options.")
    return [part[:120] for part in parts]


def poll_vote_summary(connection, poll_id, options):
    rows = connection.execute("""
        SELECT option_index, COUNT(*) AS total
        FROM poll_votes
        WHERE poll_id = ?
        GROUP BY option_index
    """, (poll_id,)).fetchall()
    counts = {int(row["option_index"]): int(row["total"] or 0) for row in rows}
    total = sum(counts.values())
    return [
        {
            "index": index,
            "number": index + 1,
            "label": label,
            "votes": counts.get(index, 0),
            "percent": round((counts.get(index, 0) / total) * 100) if total else 0,
        }
        for index, label in enumerate(options)
    ], total


def poll_rows(connection, guild_ids=None, status=""):
    where = []
    params = []
    if guild_ids is not None:
        scope_sql, scope_params = guild_id_filter("guild_id", guild_ids)
        where.append(scope_sql)
        params.extend(scope_params)
    if status:
        where.append("status = ?")
        params.append(status)
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    rows = connection.execute(f"""
        SELECT *
        FROM polls
        {where_sql}
        ORDER BY created_at DESC, id DESC
        LIMIT 200
    """, params).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            options = json.loads(item.get("options_json") or "[]")
        except json.JSONDecodeError:
            options = []
        item["options"] = options
        item["summary"], item["total_votes"] = poll_vote_summary(connection, item["id"], options)
        result.append(item)
    return result


def latest_release_note_entry(path=None):
    path = path or (BASE_DIR / "RELEASE.md")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    parts = re.split(r"\n---\n", text, maxsplit=1)
    return parts[0].strip()


def extract_release_version(text):
    match = re.search(r"([0-9]+(?:\.[0-9]+){1,2})", str(text or ""))
    return match.group(1) if match else ""


def latest_release_note_version(path=None):
    return extract_release_version(latest_release_note_entry(path))


def fetch_recent_releases(limit=8):
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SDAC-Dashboard/3.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    api_request = Request(
        f"https://api.github.com/repos/{RELEASE_REPO}/releases?per_page={max(1, min(limit, 20))}",
        headers=headers,
    )
    with urlopen(api_request, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))
    releases = []
    for item in payload:
        tag = item.get("tag_name") or ""
        if tag in {"latest-official", "latest-experimental"}:
            continue
        releases.append({
            "tag": tag,
            "name": item.get("name") or tag,
            "published_at": item.get("published_at") or "",
            "prerelease": bool(item.get("prerelease")),
            "url": item.get("html_url") or "",
        })
    return releases


def recent_release_rows(limit=8):
    try:
        return fetch_recent_releases(limit)
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError):
        return []


def admin_url(endpoint, **values):
    if ADMIN_KEY and not is_admin_logged_in():
        values.setdefault("key", ADMIN_KEY)
    return url_for(endpoint, **values)


def admin_sidebar_sections():
    return build_admin_sidebar_sections(has_sidebar_admin_role, admin_url)


def public_sidebar_sections():
    return build_public_sidebar_sections()


def custom_pages_sidebar_section():
    """A "Pages" menu section for custom pages set to show in the menu."""
    try:
        viewer = {
            "signed_in": bool(signed_in_username()),
            "staff": is_admin_logged_in(),
            "full_access": is_bot_owner_username(signed_in_username()),
        }
        current = (request.view_args or {}).get("slug", "") if request.endpoint == "custom_pages.view" else ""
        with database() as connection:
            pages = custom_page_menu_links(connection, viewer, current)
    except Exception:
        return None
    if not pages:
        return None
    links = [
        {"label": page["label"], "url": url_for("custom_pages.view", slug=page["slug"]), "active": page["active"]}
        for page in pages
    ]
    return {
        "label": "Pages",
        "active": any(link["active"] for link in links),
        "links": links,
        "groups": [{"label": "", "active": any(link["active"] for link in links), "links": links}],
    }


def sidebar_sections():
    return build_sidebar_sections(is_admin_logged_in, has_sidebar_admin_role, admin_url)


def should_render_public_sidebar():
    return build_should_render_public_sidebar()


def admin_sidebar_links():
    return build_admin_sidebar_links(has_sidebar_admin_role, admin_url)


def should_render_admin_sidebar():
    return build_should_render_admin_sidebar(is_admin_logged_in, ADMIN_KEY)


def add_body_classes(page_html, *classes):
    class_names = [str(item).strip() for item in classes if str(item).strip()]
    if not class_names:
        return page_html

    def replace_body(match):
        attrs = match.group(1) or ""
        class_match = re.search(r'class=(["\'])(.*?)\1', attrs, flags=re.IGNORECASE | re.DOTALL)
        if class_match:
            quote = class_match.group(1)
            existing = class_match.group(2).split()
            merged = existing[:]
            for class_name in class_names:
                if class_name not in merged:
                    merged.append(class_name)
            replacement = f"class={quote}{' '.join(merged)}{quote}"
            attrs = attrs[:class_match.start()] + replacement + attrs[class_match.end():]
        else:
            attrs = attrs + f' class="{" ".join(class_names)}"'
        return f"<body{attrs}>"

    return re.sub(r"<body([^>]*)>", replace_body, page_html, count=1, flags=re.IGNORECASE)


def sidebar_health_badge():
    if not is_admin_logged_in():
        return None
    try:
        production = production_health_report(load_config())
        public_status = public_url_launch_status()
    except Exception:
        return {"state": "Needs Setup", "url": admin_url("admin_production_health")}
    if not public_status.get("ok"):
        return {"state": "OAuth Issue", "url": admin_url("admin_oauth_diagnostics")}
    if production.get("score") == production.get("max_score"):
        return {"state": "Healthy", "url": admin_url("admin_production_health")}
    return {"state": "Needs Setup", "url": admin_url("admin_go_live_control_room")}


def admin_sidebar_html():
    return build_admin_sidebar_html(
        health_badge=sidebar_health_badge(),
        admin_key=ADMIN_KEY,
        role_labels=ROLE_LABELS,
        has_admin_role=has_admin_role,
        is_admin_logged_in=is_admin_logged_in,
        is_account_logged_in=is_account_logged_in,
        current_admin_role=current_admin_role,
        current_admin_username=current_admin_username,
        is_bot_owner_username=is_bot_owner_username,
        current_account_username=current_account_username,
        normalize_role=normalize_role,
        load_config=load_config,
        sidebar_server_options=sidebar_server_options,
        admin_url=admin_url,
        extra_sections=custom_pages_sidebar_section,
    )

def _style_tag_contents(style_html):
    """The CSS inside a <style id="...">...</style> block."""
    text = style_html.strip()
    text = text[text.index(">") + 1:]
    return text[: text.rindex("</style>")].strip() + "\n"


# The site's shared styling, served as files the browser keeps instead of
# being copied into every page. The file name holds a hash of its contents,
# so a new release gets a new name and browsers never use an old copy.
SHARED_STYLESHEETS = {
    "sidebar": ("sdac-sidebar-style", _style_tag_contents(SIDEBAR_STYLE)),
    "look": ("sdac-dashboard-redesign", _style_tag_contents(DASHBOARD_REDESIGN_STYLE)),
}
SHARED_STYLESHEET_FILES = {
    f"{name}-{hashlib.sha256(css.encode('utf-8')).hexdigest()[:12]}.css": css
    for name, (_marker, css) in SHARED_STYLESHEETS.items()
}
SHARED_STYLESHEET_NAMES = {
    file_name.rsplit("-", 1)[0]: file_name for file_name in SHARED_STYLESHEET_FILES
}


def shared_stylesheet_link(name):
    marker_id = SHARED_STYLESHEETS[name][0]
    return f'<link rel="stylesheet" id="{marker_id}" href="/assets/{SHARED_STYLESHEET_NAMES[name]}">'


_PROFESSIONAL_CSS_CACHE = {}


def inline_shared_styles(page_html):
    """Put the shared stylesheets into the page itself. A sealed-off custom
    page has no origin of its own, and some browsers then refuse to fetch
    the site's stylesheet files for it."""
    for name, (marker_id, css) in SHARED_STYLESHEETS.items():
        page_html = page_html.replace(shared_stylesheet_link(name), f'<style id="{marker_id}">{css}</style>')
    professional_link = '<link rel="stylesheet" href="/static/professional.css">'
    if professional_link in page_html:
        if "css" not in _PROFESSIONAL_CSS_CACHE:
            try:
                _PROFESSIONAL_CSS_CACHE["css"] = (Path(app.static_folder) / "professional.css").read_text(encoding="utf-8")
            except OSError:
                _PROFESSIONAL_CSS_CACHE["css"] = ""
        page_html = page_html.replace(professional_link, "<style>" + _PROFESSIONAL_CSS_CACHE["css"] + "</style>")
    return page_html


@app.route("/assets/<file_name>")
def shared_stylesheet(file_name):
    css = SHARED_STYLESHEET_FILES.get(file_name)
    if css is None:
        abort(404)
    response = Response(css, mimetype="text/css")
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.after_request
def inject_admin_sidebar(response):
    response = optimize_response(response, compress=False)
    if (
        response.status_code != 200
        or response.direct_passthrough
        or not response.mimetype.startswith("text/html")
    ):
        return optimize_response(response)
    page_html = response.get_data(as_text=True)
    if "<body" not in page_html:
        return response
    if getattr(g, "sdac_raw_page", False):
        # A custom page on the "Blank page" layout: only the owner's code.
        return response
    if "sdac-pwa-head" not in page_html:
        page_html = page_html.replace("</head>", PWA_HEAD_HTML.replace("<link", "<link id=\"sdac-pwa-head\"", 1) + "\n</head>", 1)
    if "sdac-theme-vars" not in page_html:
        page_html = page_html.replace("</head>", dashboard_theme_css() + "\n</head>", 1)
    if TURNSTILE_SITE_KEY and "cf-turnstile" in page_html and "turnstile/v0/api.js" not in page_html:
        page_html = page_html.replace(
            "</head>",
            '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>\n</head>',
            1,
        )
    page_html = add_body_classes(page_html, "sdac-theme")
    if should_render_admin_sidebar() and request.args.get("embed") != "1" and 'class="sdac-sidebar"' not in page_html:
        if "sdac-sidebar-style" not in page_html:
            page_html = page_html.replace("</head>", shared_stylesheet_link("sidebar") + "\n</head>", 1)
        menu_alignment = dashboard_layout().get("menu_button_alignment", "sidebar_edge")
        menu_class = f"sdac-menu-{menu_alignment.replace('_', '-')}"
        page_html = add_body_classes(page_html, "sdac-has-sidebar", menu_class)
        page_html = re.sub(
            r'(<body[^>]*>)',
            r'\1' + admin_sidebar_html(),
            page_html,
            count=1,
        )
    if "sdac-dashboard-redesign" not in page_html:
        page_html = page_html.replace("</head>", shared_stylesheet_link("look") + "\n</head>", 1)
    if 'id="sdac-color-mode"' not in page_html:
        page_html = page_html.replace("</head>", COLOR_MODE_HEAD_HTML + "\n</head>", 1)
        if request.args.get("embed") != "1":
            page_html = page_html.replace("</body>", COLOR_MODE_TOGGLE_HTML + "\n</body>", 1)
    if "sdac-pwa-script" not in page_html:
        page_html = page_html.replace("</body>", PWA_INSTALL_HTML + "\n</body>", 1)
    if getattr(g, "sdac_inline_styles", False):
        page_html = inline_shared_styles(page_html)
    response.set_data(page_html)
    response.headers["Content-Length"] = str(len(response.get_data()))
    return optimize_response(response)


def optimize_response(response, compress=True):
    if response.status_code == 200:
        path = request.path if has_request_context() else ""
        if path.startswith("/media/") or path == "/app-icon.svg":
            response.headers.setdefault("Cache-Control", "public, max-age=604800, immutable")
        elif path in {"/manifest.webmanifest", "/sw.js"}:
            response.headers.setdefault("Cache-Control", "public, max-age=300")
        elif path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "public, max-age=30")
        elif response.mimetype.startswith("text/html"):
            response.headers.setdefault("Cache-Control", "private, max-age=15")

    if (
        not compress
        or response.status_code != 200
        or response.direct_passthrough
        or response.headers.get("Content-Encoding")
        or "gzip" not in request.headers.get("Accept-Encoding", "")
        or not (
            response.mimetype.startswith("text/")
            or response.mimetype in {
                "application/json",
                "application/javascript",
                "application/manifest+json",
                "image/svg+xml",
            }
        )
    ):
        return response

    body = response.get_data()
    if len(body) < 1024:
        return response
    compressed = gzip.compress(body, compresslevel=5)
    if len(compressed) >= len(body):
        return response
    response.set_data(compressed)
    response.headers["Content-Encoding"] = "gzip"
    response.headers["Content-Length"] = str(len(compressed))
    response.headers["Vary"] = add_vary_header(response.headers.get("Vary"), "Accept-Encoding")
    return response


def add_vary_header(current, value):
    existing = [item.strip() for item in str(current or "").split(",") if item.strip()]
    if value.lower() not in {item.lower() for item in existing}:
        existing.append(value)
    return ", ".join(existing)


def require_admin_key():
    if not is_admin_logged_in() and not has_valid_key():
        abort(403)


def require_admin_login(required_role="moderator"):
    if is_admin_logged_in():
        if not has_admin_role(required_role):
            abort(403)
        return None
    if has_valid_key():
        return redirect(url_for(
            "admin_login",
            key=ADMIN_KEY,
            next=request.full_path,
        ))
    return redirect(url_for("account_login", next=request.full_path))


# Signed-in sessions are checked against the database on every page load, so a
# disabled, banned or deleted account (or one whose password was changed since
# that sign-in) is signed out on its next click instead of staying signed in.
SIGNED_IN_SESSION_KEYS = (
    "sdac_account_username",
    "sdac_account_role",
    "sdac_account_guild_ids",
    "sdac_admin",
    "sdac_admin_username",
    "sdac_admin_role",
    "sdac_admin_auth",
    "sdac_admin_guild_ids",
    "sdac_discord_user_id",
    "sdac_oauth_available_guild_ids",
    "sdac_signed_in_at",
)
SESSION_CHECK_SKIPPED_PREFIXES = ("/media/", "/thumbnail/", "/static/", "/assets/")
SESSION_CHECK_SKIPPED_PATHS = {"/sw.js", "/manifest.webmanifest", "/app-icon.svg", "/favicon.ico"}


def clear_signed_in_session():
    for key in SIGNED_IN_SESSION_KEYS:
        session.pop(key, None)


def signed_in_session_is_stale(user):
    if user is None or int(user["disabled"] or 0):
        return True
    changed_at = str(user["password_changed_at"] or "")
    signed_in_at = str(session.get("sdac_signed_in_at") or "")
    return bool(changed_at and signed_in_at and changed_at > signed_in_at)


@app.before_request
def end_stale_signed_in_session():
    if request.path in SESSION_CHECK_SKIPPED_PATHS or request.path.startswith(SESSION_CHECK_SKIPPED_PREFIXES):
        return None
    username = session.get("sdac_account_username") or (
        session.get("sdac_admin_username") if session.get("sdac_admin") else ""
    )
    if not username:
        return None
    try:
        user = dashboard_user(username)
    except sqlite3.Error:
        return None
    if signed_in_session_is_stale(user):
        clear_signed_in_session()
        return None
    if not session.get("sdac_signed_in_at"):
        session["sdac_signed_in_at"] = utc_now_iso()
    return None


def positive_page(raw_value):
    try:
        return max(1, int(raw_value))
    except (TypeError, ValueError):
        return 1


def web_actor():
    remote_addr = request.remote_addr or "unknown"
    username = current_admin_username()
    role = current_admin_role()
    return username, f"{username} ({role})@{remote_addr}"


def recent_database_backups():
    if not BACKUP_DIR.exists():
        return []
    backups = sorted(
        BACKUP_DIR.glob("sdac-*.db"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    rows = []
    integrity = {}
    try:
        with closing(connect_db()) as connection:
            integrity = {
                row["backup_name"]: row
                for row in connection.execute("""
                    SELECT backup_name, sha256, restore_status,
                           restore_details, checked_at
                    FROM backup_integrity
                """).fetchall()
            }
    except sqlite3.Error:
        integrity = {}
    for backup_path in backups[:10]:
        stat = backup_path.stat()
        integrity_row = integrity.get(backup_path.name)
        rows.append({
            "name": backup_path.name,
            "size": format_bytes(stat.st_size),
            "modified": datetime.fromtimestamp(
                stat.st_mtime,
                timezone.utc,
            ).strftime("%Y-%m-%d %H:%M UTC"),
            "sha256": (
                integrity_row["sha256"] if integrity_row else ""
            ),
            "restore_status": (
                integrity_row["restore_status"] if integrity_row else ""
            ),
            "restore_details": (
                integrity_row["restore_details"] if integrity_row else ""
            ),
            "checked_at": (
                integrity_row["checked_at"] if integrity_row else ""
            ),
        })
    return rows


def recent_config_backups():
    if not BACKUP_DIR.exists():
        return []
    backups = sorted(
        BACKUP_DIR.glob("config-*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    rows = []
    for backup_path in backups[:10]:
        stat = backup_path.stat()
        rows.append({
            "name": backup_path.name,
            "size": format_bytes(stat.st_size),
            "modified": datetime.fromtimestamp(
                stat.st_mtime,
                timezone.utc,
            ).strftime("%Y-%m-%d %H:%M UTC"),
        })
    return rows


def latest_config_backup():
    backups = recent_config_backups()
    if not backups:
        return None
    backup_path = (BACKUP_DIR / backups[0]["name"]).resolve()
    try:
        backup_path.relative_to(BACKUP_DIR.resolve())
    except ValueError:
        return None
    return backup_path if backup_path.is_file() else None


def restore_latest_config_backup():
    backup_path = latest_config_backup()
    if backup_path is None:
        return None, False, "No config backup was found."
    backup_config_file("pre-restore")
    with database() as connection:
        replace_settings_from_file(connection, backup_path)
        restored = read_settings(connection)
    write_settings_copy(restored, CONFIG_FILE)
    clear_runtime_caches()
    return backup_path, True, f"Restored config backup {backup_path.name}."


def read_bot_status():
    if not BOT_STATUS_FILE.is_file():
        return {
            "available": False,
            "message": "No bot status heartbeat has been written yet.",
        }
    try:
        data = json.loads(BOT_STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {
            "available": False,
            "message": f"Bot status file could not be read: {error}",
        }
    updated_at = data.get("updated_at") or ""
    age_seconds = None
    if updated_at:
        try:
            updated = datetime.fromisoformat(updated_at)
            age_seconds = int(
                (datetime.now(timezone.utc) - updated).total_seconds()
            )
        except ValueError:
            age_seconds = None
    data["available"] = True
    data["age_seconds"] = age_seconds
    data["fresh"] = age_seconds is not None and age_seconds <= 600
    data["message"] = (
        "Fresh heartbeat"
        if data["fresh"]
        else "Heartbeat is older than 10 minutes"
    )
    return data


def read_update_config():
    values = {}
    try:
        if not UPDATE_ENV_FILE.is_file():
            return values
        with UPDATE_ENV_FILE.open("r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, raw_value = line.split("=", 1)
                key = key.strip()
                raw_value = raw_value.strip()
                try:
                    parsed = shlex.split(raw_value)
                    values[key] = parsed[0] if parsed else ""
                except ValueError:
                    values[key] = raw_value.strip("'\"")
    except OSError:
        return values
    return values


def release_asset_metadata(payload, asset_name):
    for asset in payload.get("assets") or []:
        if asset.get("name") != asset_name:
            continue
        digest = asset.get("digest") or ""
        if digest.startswith("sha256:"):
            digest = digest.split(":", 1)[1]
        return {
            "name": asset.get("name") or asset_name,
            "url": asset.get("browser_download_url") or "",
            "size": asset.get("size") or 0,
            "sha256": digest,
        }
    return {"name": asset_name, "url": "", "size": 0, "sha256": ""}


def fetch_github_release(tag):
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SDAC-Dashboard/2.5",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    api_request = Request(
        f"https://api.github.com/repos/{RELEASE_REPO}/releases/tags/{tag}",
        headers=headers,
    )
    with urlopen(api_request, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))
    release_tag = payload.get("tag_name") or tag
    release_name = payload.get("name") or ""
    apk = release_asset_metadata(payload, "Sana-Chan-Android-Debug.apk")
    apk_checksum = release_asset_metadata(payload, "Sana-Chan-Android-Debug.apk.sha256")
    return {
        "tag": release_tag,
        "name": release_name,
        "version": extract_release_version(f"{release_name} {release_tag}"),
        "published_at": payload.get("published_at") or "",
        "html_url": payload.get("html_url") or f"https://github.com/{RELEASE_REPO}/releases/tag/{release_tag}",
        "apk": apk,
        "apk_sha256": apk_checksum,
    }


def release_status():
    cached = RELEASE_CACHE.get("status")
    if cached and RELEASE_CACHE.get("expires_at", 0) > time.time():
        return cached

    update_config = read_update_config()
    status = {
        "repo": RELEASE_REPO,
        "original_repo": ORIGINAL_REPO,
        "installed": os.getenv("SDAC_RELEASE") or "development",
        "configured_tag": (
            os.getenv("SDAC_RELEASE_TAG")
            or update_config.get("SDAC_RELEASE_TAG")
            or "latest-official"
        ),
        "official": {"tag": "unknown", "published_at": ""},
        "experimental": {"tag": "unknown", "published_at": ""},
        "error": "",
    }
    try:
        status["official"] = fetch_github_release("latest-official")
        status["experimental"] = fetch_github_release("latest-experimental")
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
        status["error"] = str(error)

    installed = (
        os.getenv("SDAC_RELEASE")
        or update_config.get("SDAC_RELEASE")
        or latest_release_note_version()
        or "development"
    )
    if status["official"].get("tag") == "unknown" and status["configured_tag"] == "latest-official" and installed != "development":
        status["official"] = {"tag": "latest-official", "name": f"Latest Official ({installed})", "version": installed, "published_at": ""}
    if status["experimental"].get("tag") == "unknown" and status["configured_tag"] == "latest-experimental" and installed != "development":
        status["experimental"] = {"tag": "latest-experimental", "name": f"Latest Experimental ({installed})", "version": installed, "published_at": ""}

    status["installed_version"] = installed
    status["official_version"] = status["official"].get("version") or status["official"].get("tag") or "unknown"
    status["experimental_version"] = status["experimental"].get("version") or status["experimental"].get("tag") or "unknown"

    RELEASE_CACHE["status"] = status
    RELEASE_CACHE["expires_at"] = time.time() + 3600
    return status


def oauth_enabled():
    return bool(DISCORD_OAUTH_CLIENT_ID and DISCORD_OAUTH_CLIENT_SECRET)


OAUTH_STATE_TTL_SECONDS = 600


def store_oauth_state(state, next_url):
    expires_at = time.time() + OAUTH_STATE_TTL_SECONDS
    with database() as connection:
        connection.execute("DELETE FROM dashboard_oauth_states WHERE expires_at < ?", (time.time(),))
        connection.execute("""
            INSERT OR REPLACE INTO dashboard_oauth_states (state, next_url, created_at, expires_at)
            VALUES (?, ?, ?, ?)
        """, (state, safe_next_url(next_url, url_for("account_home")), time.time(), expires_at))


def consume_oauth_state(state):
    if not state:
        return None
    with database() as connection:
        row = connection.execute("""
            SELECT next_url, expires_at
            FROM dashboard_oauth_states
            WHERE state = ?
        """, (state,)).fetchone()
        connection.execute("DELETE FROM dashboard_oauth_states WHERE state = ? OR expires_at < ?", (state, time.time()))
    if not row or float(row["expires_at"] or 0) < time.time():
        return None
    return safe_next_url(row["next_url"], url_for("account_home"))


def app_login_serializer():
    return URLSafeTimedSerializer(app.secret_key, salt="sdac-app-login-v1")


def create_app_login_ticket(username, role, login_role, guild_ids, discord_user_id=""):
    return app_login_serializer().dumps({
        "username": username,
        "role": normalize_role(role),
        "login_role": normalize_role(login_role),
        "guild_ids": [str(guild_id) for guild_id in (guild_ids or [])],
        "discord_user_id": str(discord_user_id or ""),
        "created_at": utc_now_iso(),
    })


def load_app_login_ticket(ticket):
    try:
        payload = app_login_serializer().loads(
            str(ticket or ""),
            max_age=APP_LOGIN_TICKET_MAX_AGE_SECONDS,
        )
    except SignatureExpired:
        return None, "That app login link expired. Start Discord login again."
    except BadSignature:
        return None, "That app login link was not valid. Start Discord login again."
    if not isinstance(payload, dict) or not payload.get("username"):
        return None, "That app login link was incomplete. Start Discord login again."
    return payload, ""


def apply_app_login_ticket(payload):
    username = str(payload.get("username") or "").strip()
    account = dashboard_user_by_login(username)
    if not account or int(account["disabled"] or 0):
        return False, "That dashboard account is not available."
    start_signed_in_session(
        account,
        "app-ticket",
        discord_user_id=account["discord_user_id"] or payload.get("discord_user_id") or "",
    )
    return True, "Signed in."


def app_login_deep_link(ticket):
    return f"{APP_LOGIN_DEEP_LINK_SCHEME}://login-complete?ticket={quote_plus(ticket)}"


def app_login_requested(next_url):
    return str(next_url or "").startswith(url_for("app_login_complete"))

def oauth_redirect_uri():
    if DISCORD_OAUTH_REDIRECT_URI:
        return DISCORD_OAUTH_REDIRECT_URI
    return url_for("admin_oauth_callback", key=ADMIN_KEY, _external=True)


def account_oauth_redirect_uri():
    if DISCORD_OAUTH_REDIRECT_URI:
        return DISCORD_OAUTH_REDIRECT_URI
    return dashboard_oauth_callback_url() or url_for("account_oauth_callback", _external=True)


def discord_json_request(url, token, token_type="Bearer", method="GET", payload=None):
    headers = {
        "Accept": "application/json",
        "User-Agent": "SDAC-Dashboard/3.0",
        "Authorization": f"{token_type} {token}",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    api_request = Request(url, data=data, method=method, headers=headers)
    with urlopen(api_request, timeout=12) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else {}


def discord_api_error_message(error):
    try:
        body = error.read().decode("utf-8")
    except Exception:
        body = ""
    if body:
        try:
            parsed = json.loads(body)
            message = parsed.get("message") or body
        except (TypeError, ValueError):
            message = body
        return f"Discord API returned {error.code}: {message[:300]}"
    return f"Discord API returned {error.code}: {error.reason}"


def normalize_bot_nickname(value):
    nickname = str(value or "").strip()
    if len(nickname) > 32:
        raise ValueError("Bot nickname must be 32 characters or fewer.")
    if any(character in nickname for character in "\r\n"):
        raise ValueError("Bot nickname cannot contain line breaks.")
    return nickname


def normalize_bot_username(value):
    username = str(value or "").strip()
    if not 2 <= len(username) <= 32:
        raise ValueError("Global bot username must be 2-32 characters.")
    if any(character in username for character in "\r\n"):
        raise ValueError("Global bot username cannot contain line breaks.")
    return username


def update_discord_bot_nickname(guild_id, nickname):
    if not TOKEN:
        raise ValueError("DISCORD_TOKEN is missing, so the dashboard cannot update the bot nickname.")
    return discord_json_request(
        f"https://discord.com/api/v10/guilds/{guild_id}/members/@me",
        TOKEN,
        token_type="Bot",
        method="PATCH",
        payload={"nick": nickname or None},
    )


def update_discord_bot_username(username):
    if not TOKEN:
        raise ValueError("DISCORD_TOKEN is missing, so the dashboard cannot update the bot username.")
    return discord_json_request(
        "https://discord.com/api/v10/users/@me",
        TOKEN,
        token_type="Bot",
        method="PATCH",
        payload={"username": username},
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
        raise ValueError("Enter an HTTPS image URL or upload an image file.")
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
    request_headers = {"User-Agent": "SDAC-Dashboard/4.1"}
    with urlopen(Request(avatar_url, headers=request_headers), timeout=12) as response:
        content_type = response.headers.get("Content-Type", "")
        data = response.read(BOT_AVATAR_MAX_BYTES + 1)
    return data, validate_bot_avatar_bytes(data, content_type), avatar_url


def discord_avatar_payload(data, content_type):
    mime_type = validate_bot_avatar_bytes(data, content_type)
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def update_discord_bot_avatar(data, content_type):
    if not TOKEN:
        raise ValueError("DISCORD_TOKEN is missing, so the dashboard cannot update the bot image.")
    return discord_json_request(
        "https://discord.com/api/v10/users/@me",
        TOKEN,
        token_type="Bot",
        method="PATCH",
        payload={"avatar": discord_avatar_payload(data, content_type)},
    )


def exchange_discord_oauth_code(code, redirect_uri=None):
    payload = urlencode({
        "client_id": DISCORD_OAUTH_CLIENT_ID,
        "client_secret": DISCORD_OAUTH_CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri or oauth_redirect_uri(),
    }).encode("utf-8")
    api_request = Request(
        "https://discord.com/api/oauth2/token",
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "SDAC-Dashboard/2.7",
        },
    )
    with urlopen(api_request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8"))


def discord_user_guilds(access_token):
    token_hash = hashlib.sha256(str(access_token or "").encode("utf-8")).hexdigest()
    cache_id = cache_key("discord_user_guilds", token_hash)
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return cached
    return ttl_cache_set(cache_id, discord_json_request(
        "https://discord.com/api/users/@me/guilds",
        access_token,
    ), 900)


def discord_current_user(access_token):
    token_hash = hashlib.sha256(str(access_token or "").encode("utf-8")).hexdigest()
    cache_id = cache_key("discord_current_user", token_hash)
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return cached
    return ttl_cache_set(cache_id, discord_json_request(
        "https://discord.com/api/users/@me",
        access_token,
    ), 900)


def discord_member_role_ids(guild_id, user_id):
    if not TOKEN:
        return []
    cache_id = cache_key("discord_member_roles", guild_id, user_id)
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return cached
    try:
        member = discord_json_request(
            f"https://discord.com/api/v10/guilds/{guild_id}/members/{user_id}",
            TOKEN,
            token_type="Bot",
        )
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return []
    return ttl_cache_set(
        cache_id,
        [str(role_id) for role_id in member.get("roles") or []],
        300,
    )


def oauth_configured_member_guild_ids(access_token, config_data):
    configured = config_data.get("guilds") or {}
    try:
        guilds = discord_user_guilds(access_token)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return []
    return sorted({
        str(guild.get("id") or "")
        for guild in guilds
        if str(guild.get("id") or "") in configured
    })


def oauth_allowed_guild_ids(access_token, user_id, config_data):
    configured = config_data.get("guilds") or {}
    try:
        guilds = discord_user_guilds(access_token)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return []
    allowed = []
    for guild in guilds:
        guild_id = str(guild.get("id") or "")
        guild_config = configured.get(guild_id)
        if not guild_config:
            continue
        try:
            permissions = int(guild.get("permissions") or 0)
        except (TypeError, ValueError):
            permissions = 0
        if permissions & DISCORD_ADMINISTRATOR_PERMISSION:
            allowed.append(guild_id)
            continue
        admin_roles = {
            str(role_id)
            for role_id in guild_config.get("admin_role_ids", [])
        }
        if admin_roles and admin_roles.intersection(
            discord_member_role_ids(guild_id, user_id)
        ):
            allowed.append(guild_id)
    return sorted(set(allowed))


@app.route("/admin/oauth/start")
def admin_oauth_start():
    abort(404)


@app.route("/admin/oauth/callback")
def admin_oauth_callback():
    abort(404)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    next_url = safe_next_url(request.values.get("next"), url_for("index"))
    error = request.args.get("error", "")
    username = request.values.get("username", "").strip()

    if request.method == "POST":
        require_csrf_token()
        username = request.form.get("username", "").strip().casefold()
        password = request.form.get("password", "")
        actor_id, actor_name = web_actor()
        remote_key = login_remote_key()
        if login_rate_limited(remote_key):
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_login_rate_limited",
                    actor_id,
                    actor_name,
                    "dashboard",
                    "admin_login",
                    "Too many failed admin login attempts.",
                )
            error = "Too many failed login attempts. Try again in a few minutes."
        else:
            user = dashboard_user_by_login(username)
            login_ok = bool(
                user
                and not int(user["disabled"] or 0)
                and check_password_hash(user["password_hash"], password)
            )
            if login_ok and account_has_staff_access(user["username"]):
                clear_login_failures(remote_key)
                start_signed_in_session(user, "password")
                with database() as connection:
                    connection.execute("""
                        UPDATE dashboard_admin_users
                        SET last_login_at = ?
                        WHERE username = ?
                    """, (utc_now_iso(), user["username"]))
                    add_admin_audit_log(
                        connection,
                        None,
                        "dashboard_login_success",
                        user["username"],
                        f"{user['username']} ({ROLE_LABELS.get(normalize_role(user['role']), user['role'])})",
                        "dashboard",
                        "admin_login",
                        "Admin login succeeded.",
                    )
                return redirect(next_url)

            if login_ok:
                error = "That account is not an admin account yet."
            else:
                error = "Invalid admin username/email or password."

            record_login_failure(remote_key)
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_login_failed",
                    actor_id,
                    actor_name,
                    "dashboard",
                    "admin_login",
                    f"Invalid password for {username}.",
                )

    return render_template_string(
        LOGIN_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        email_status=smtp_email_status(),
        next_url=next_url,
        notice=request.args.get("notice", "") if not error else "",
        oauth_enabled=False,
        username=username,
    )


@app.route("/account/register", methods=["GET", "POST"])
def account_register():
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    email = request.values.get("email", "").strip()
    username = request.values.get("username", "").strip()
    discord_user_id = request.values.get("discord_user_id", "").strip()
    if request.method == "POST":
        require_csrf_token()
        email = request.form.get("email", "")
        username = request.form.get("username", "")
        discord_user_id = request.form.get("discord_user_id", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        try:
            normalized_email = normalize_email(email)
            normalized_discord_user_id = normalize_discord_user_id(discord_user_id)
            preferred_username = normalize_account_username(
                username,
                normalized_email,
            )
            if len(password) < 10:
                raise ValueError("Password must be at least 10 characters.")
            if password != confirm_password:
                raise ValueError("Passwords did not match.")
            now = utc_now_iso()
            with database() as connection:
                existing_email = connection.execute("""
                    SELECT 1
                    FROM dashboard_admin_users
                    WHERE lower(COALESCE(email, '')) = ?
                    LIMIT 1
                """, (normalized_email,)).fetchone()
                if existing_email:
                    raise ValueError("An account with that email already exists.")
                if normalized_discord_user_id:
                    existing_discord_id = connection.execute("""
                        SELECT 1
                        FROM dashboard_admin_users
                        WHERE discord_user_id = ?
                        LIMIT 1
                    """, (normalized_discord_user_id,)).fetchone()
                    if existing_discord_id:
                        raise ValueError("That Discord user ID is already linked.")
                account_username = unique_account_username(
                    connection,
                    preferred_username,
                )
                connection.execute("""
                    INSERT INTO dashboard_admin_users (
                        username, email, display_name, discord_user_id,
                        password_hash, role, disabled, email_verified,
                        created_ip, created_at, updated_at, guild_ids_json
                    )
                    VALUES (?, ?, ?, ?, ?, 'not_added', 0, 0, ?, ?, ?, '[]')
                """, (
                    account_username,
                    normalized_email,
                    (username or account_username).strip()[:80],
                    normalized_discord_user_id,
                    generate_password_hash(password),
                    request.remote_addr or "",
                    now,
                    now,
                ))
                add_admin_audit_log(
                    connection,
                    None,
                    "account_registered",
                    account_username,
                    account_username,
                    "dashboard_user",
                    account_username,
                    f"User account registered with email {normalized_email}.",
                )
            start_signed_in_session(dashboard_user(account_username), "register")
            pending_invite = session.pop("sdac_pending_invite", "")
            if pending_invite:
                return redirect(url_for("accept_invite", code=pending_invite))
            return redirect(url_for(
                "account_home",
                notice="Account created.",
            ))
        except (ValueError, sqlite3.Error) as form_error:
            notice = str(form_error)
            error = True
    return render_template_string(
        ACCOUNT_REGISTER_HTML,
        csrf_token=get_csrf_token(),
        discord_user_id=discord_user_id,
        email=email,
        error=error,
        notice=notice,
        username=username,
    )


@app.route("/account/login", methods=["GET", "POST"])
def account_login():
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    next_url = safe_next_url(request.values.get("next"), url_for("account_home"))
    identifier = request.values.get("identifier", "").strip()
    if request.method == "POST":
        require_csrf_token()
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        remote_key = "account:" + login_remote_key()
        if login_rate_limited(remote_key):
            notice = "Too many failed login attempts. Try again in a few minutes."
            error = True
        else:
            account = dashboard_user_by_login(identifier)
            if (
                account
                and not int(account["disabled"] or 0)
                and check_password_hash(account["password_hash"], password)
            ):
                clear_login_failures(remote_key)
                start_signed_in_session(account, "account")
                with database() as connection:
                    connection.execute("""
                        UPDATE dashboard_admin_users
                        SET last_login_at = ?
                        WHERE username = ?
                    """, (utc_now_iso(), account["username"]))
                    add_admin_audit_log(
                        connection,
                        None,
                        "account_login_success",
                        account["username"],
                        account["username"],
                        "dashboard_user",
                        account["username"],
                        "User account login succeeded.",
                    )
                return redirect(next_url)
            record_login_failure(remote_key)
            notice = "Invalid username/email or password."
            error = True
    return render_template_string(
        ACCOUNT_LOGIN_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        identifier=identifier,
        next_url=next_url,
        notice=notice,
    )


@app.route("/account/oauth/start")
def account_oauth_start():
    if not oauth_enabled():
        return redirect(url_for(
            "account_login",
            notice="Discord login is visible, but OAuth is not configured yet. Set SANA_DISCORD_CLIENT_ID and SANA_DISCORD_CLIENT_SECRET.",
            error=1,
            next=request.args.get("next") or url_for("account_home"),
        ))
    state = secrets.token_urlsafe(24)
    next_url = safe_next_url(request.args.get("next"), url_for("account_home"))
    remember_dashboard_session()
    session["sdac_account_oauth_state"] = state
    session["sdac_account_oauth_next"] = next_url
    store_oauth_state(state, next_url)
    authorize_params = {
        "client_id": DISCORD_OAUTH_CLIENT_ID,
        "redirect_uri": account_oauth_redirect_uri(),
        "response_type": "code",
        "scope": "identify guilds",
        "state": state,
    }
    if request.args.get("silent") == "1":
        authorize_params["prompt"] = "none"
    authorize_url = "https://discord.com/api/oauth2/authorize?" + urlencode(authorize_params)
    return redirect(authorize_url)


@app.route("/account/oauth/callback")
def account_oauth_callback():
    if not oauth_enabled():
        abort(404)
    state = request.args.get("state", "")
    code = request.args.get("code", "")
    session_state = session.get("sdac_account_oauth_state")
    stored_next_url = consume_oauth_state(state)
    if not code or not state or (state != session_state and not stored_next_url):
        return redirect(url_for("account_login", notice="Discord login state did not match. Try again.", error=1))
    try:
        token_payload = exchange_discord_oauth_code(
            code,
            account_oauth_redirect_uri(),
        )
        access_token = token_payload.get("access_token") or ""
        user = discord_current_user(access_token)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
        return redirect(url_for("account_login", notice=f"Discord login failed: {error}", error=1))
    user_id = str(user.get("id") or "")
    if not user_id:
        return redirect(url_for("account_login", notice="Discord did not return a user ID.", error=1))
    username = (user.get("global_name") or user.get("username") or f"discord-{user_id}").strip()[:80]
    now = utc_now_iso()
    config_data = load_config()
    oauth_guild_ids = oauth_configured_member_guild_ids(access_token, config_data)
    with database() as connection:
        account = dashboard_user_by_discord_id(connection, user_id)
        new_account = False
        if not account:
            new_account = True
            base_username = normalize_account_username(username, f"{user_id}@discord.local")
            account_username = unique_account_username(connection, base_username)
            connection.execute("""
                INSERT INTO dashboard_admin_users (
                    username, email, display_name, discord_user_id,
                    password_hash, role, disabled, email_verified,
                    created_ip, created_at, updated_at, guild_ids_json
                )
                VALUES (?, '', ?, ?, ?, 'user', 0, 1, ?, ?, ?, '[]')
            """, (
                account_username,
                username or account_username,
                user_id,
                generate_password_hash(secrets.token_urlsafe(32)),
                request.remote_addr or "",
                now,
                now,
            ))
            account = dashboard_user_by_discord_id(connection, user_id)
        elif int(account["disabled"] or 0):
            return redirect(url_for("account_login", notice="That account is disabled.", error=1))
        # Servers Discord says this person is in get User access (roles they
        # already have there are kept).
        upsert_user_server_access(
            connection,
            account["username"],
            oauth_guild_ids,
            role="user",
            source="oauth",
        )
        connection.execute("""
            UPDATE dashboard_admin_users
            SET last_login_at = ?, updated_at = ?,
                display_name = COALESCE(NULLIF(display_name, ''), ?)
            WHERE username = ?
        """, (now, now, username, account["username"]))
        add_admin_audit_log(
            connection,
            None,
            "account_discord_login_success",
            account["username"],
            account["username"],
            "dashboard_user",
            account["username"],
            "User account Discord OAuth login succeeded.",
        )
    start_signed_in_session(account, "discord", discord_user_id=user_id, oauth_guild_ids=oauth_guild_ids)
    session.pop("sdac_account_oauth_state", None)
    next_url = stored_next_url or safe_next_url(session.pop("sdac_account_oauth_next", None), url_for("account_home"))
    scope_ids = current_account_allowed_guild_ids(config_data)
    if not scope_ids or (new_account and len(scope_ids) != 1):
        return redirect(url_for("account_server", next=next_url, notice="Choose the Discord server you are joining from."))
    return redirect(next_url)


@app.route("/account/server", methods=["GET", "POST"])
def account_server():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.full_path))
    next_url = safe_next_url(request.values.get("next"), url_for("index"))
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()
    available_ids = set(parse_guild_scope(session.get("sdac_oauth_available_guild_ids", [])))
    if not available_ids:
        available_ids = current_account_allowed_guild_ids(config_data)
    guilds = []
    for guild_id, guild_config in sorted(
        (config_data.get("guilds") or {}).items(),
        key=lambda item: (item[1].get("guild_name") or item[0]).casefold(),
    ):
        if str(guild_id) not in available_ids:
            continue
        guilds.append({
            "id": str(guild_id),
            "name": (
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or f"Discord {guild_id}"
            ),
        })
    if request.method == "POST":
        require_csrf_token()
        guild_id = request.form.get("guild_id", "").strip()
        valid_ids = {str(option["id"]) for option in guilds}
        if guild_id not in valid_ids:
            return redirect(url_for(
                "account_server",
                next=next_url,
                notice="Choose one of your Discord-authenticated servers.",
                error=1,
            ))
        session["sdac_guild_id"] = guild_id
        if guild_id not in current_account_allowed_guild_ids(config_data):
            with database() as connection:
                upsert_user_server_access(
                    connection,
                    current_account_username(),
                    [guild_id],
                    role="user",
                    source="selected",
                )
        return redirect(next_url)
    return render_template_string(
        ACCOUNT_SERVER_HTML,
        csrf_token=get_csrf_token(),
        error=error,
        guild_options=guilds,
        next_url=next_url,
        notice=notice,
    )


@app.route("/account/discord/refresh")
def account_refresh_discord():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.full_path))
    return redirect(url_for(
        "account_oauth_start",
        next=request.args.get("next") or url_for("account_access_debug"),
    ))


@app.route("/account/access")
def account_access_debug():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.full_path))
    config_data = load_config()
    account = dashboard_user(current_account_username())
    access_map = dashboard_user_server_access_map(current_account_username())
    allowed_ids = current_account_allowed_guild_ids(config_data)
    admin_ids = current_admin_allowed_guild_ids(config_data) if is_admin_logged_in() else set()
    rows = []
    for guild_id, guild_config in sorted(
        (config_data.get("guilds") or {}).items(),
        key=lambda item: (item[1].get("guild_name") or item[0]).casefold(),
    ):
        guild_id = str(guild_id)
        role = access_map.get(guild_id, normalize_role(account["role"] if account else "user"))
        if is_bot_owner_username(current_account_username()):
            role = "bot_owner"
        reason = "per-server access row" if guild_id in access_map else "legacy account scope"
        if guild_id not in allowed_ids:
            reason = "not in stored Discord/server access scope"
        rows.append({
            "guild_id": guild_id,
            "name": guild_config.get("brand_name") or guild_config.get("guild_name") or f"Discord {guild_id}",
            "account_visible": guild_id in allowed_ids,
            "admin_visible": guild_id in admin_ids,
            "role": role,
            "source": reason,
            "public_gallery": feature_enabled(guild_config, "public_gallery"),
            "cross_server": feature_enabled(guild_config, "cross_server_gallery"),
        })
    return render_template_string("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Access Debug</title>
    <style>
        body { background: var(--ui-raised, #0f172a); color: var(--ui-text, #f8fafc); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 1120px); }
        h1 { text-align: center; }
        a { color: #22d3ee; }
        .panel { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #334155); border-radius: 8px; margin: 16px 0; padding: 16px; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #334155); padding: 10px; text-align: left; vertical-align: top; }
        code { color: #c7d2fe; }
        .muted { color: var(--ui-muted, #94a3b8); }
        .ok { color: #86efac; font-weight: 800; }
        .no { color: #fca5a5; font-weight: 800; }
        .actions { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; }
        .actions a { background: linear-gradient(90deg, #4f46e5, #06b6d4); border-radius: 7px; color: white; font-weight: 800; padding: 10px 12px; text-decoration: none; }
        @media (max-width: 760px) {
            body { padding: 12px; }
            table, thead, tbody, tr, th, td { display: block; }
            thead { display: none; }
            tr { border-bottom: 1px solid var(--ui-border, #334155); padding: 10px 0; }
            th, td { border-bottom: 0; padding: 6px 0; }
        }
    </style>
</head>
<body>
<main>
    <h1>Access Debug</h1>
    <div class="actions">
        <a href="{{ url_for('account_refresh_discord', next=request.full_path) }}">Refresh Discord Servers</a>
        <a href="{{ url_for('account_server', next=request.full_path) }}">Change Server</a>
        <a href="{{ url_for('account_home') }}">My Account</a>
    </div>
    <section class="panel">
        <h2>Current Session</h2>
        <p>Username: <code>{{ current_account_username }}</code></p>
        <p>Account role: <code>{{ account_role }}</code></p>
        <p>Admin role on selected server: <code>{{ admin_role }}</code></p>
        <p>Discord user id: <code>{{ discord_user_id or '' }}</code></p>
        <p>Selected server: <code>{{ selected_guild_id or 'all' }}</code></p>
        {% if not rows %}
            <p class="no">No configured servers were found.</p>
        {% elif not allowed_ids %}
            <p class="no">No servers are linked to this account. Use Refresh Discord Servers or ask a Bot Owner to assign access.</p>
        {% endif %}
    </section>
    <section class="panel">
        <h2>Servers</h2>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Visible</th><th scope="col">Admin Visible</th><th scope="col">Your Role</th><th scope="col">Source</th><th scope="col">Features</th></tr></thead>
            <tbody>
            {% for row in rows %}
                <tr>
                    <td>{{ row.name }}<br><code>{{ row.guild_id }}</code></td>
                    <td><span class="{{ 'ok' if row.account_visible else 'no' }}">{{ 'Yes' if row.account_visible else 'No' }}</span></td>
                    <td><span class="{{ 'ok' if row.admin_visible else 'no' }}">{{ 'Yes' if row.admin_visible else 'No' }}</span></td>
                    <td>{{ role_labels.get(row.role, row.role) }}</td>
                    <td>{{ row.source }}</td>
                    <td>
                        Public gallery: {{ 'on' if row.public_gallery else 'off' }}<br>
                        Cross-server: {{ 'on' if row.cross_server else 'off' }}
                    </td>
                </tr>
            {% else %}
                <tr><td colspan="6" class="muted">No servers configured.</td></tr>
            {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
""",
        account_role=normalize_role(account["role"] if account else current_account_role()),
        admin_role=current_admin_role() if is_admin_logged_in() else "not-admin",
        allowed_ids=allowed_ids,
        current_account_username=current_account_username(),
        discord_user_id=session.get("sdac_discord_user_id", ""),
        role_labels=ROLE_LABELS,
        rows=rows,
        selected_guild_id=current_requested_guild_id(),
    )


def dashboard_mal_connection(username):
    username = str(username or "").strip().casefold()
    if not username:
        return None
    with closing(connect_db()) as connection:
        row = connection.execute("""
            SELECT dashboard_username, mal_user_id, mal_username,
                   access_token_encrypted, refresh_token_encrypted,
                   token_type, expires_at, connected_at, updated_at,
                   last_sync_at, last_sync_status, last_sync_error
            FROM dashboard_mal_connections
            WHERE dashboard_username = ?
            LIMIT 1
        """, (username,)).fetchone()
    if not row:
        return None
    return {key: row[key] for key in row.keys()}


def save_dashboard_mal_connection(username, mal_user, token_payload):
    username = str(username or "").strip().casefold()
    now = utc_now_iso()
    existing = dashboard_mal_connection(username)
    refresh_token = str(token_payload.get("refresh_token") or "")
    if not refresh_token and existing:
        refresh_token_encrypted = existing["refresh_token_encrypted"]
    else:
        refresh_token_encrypted = encrypt_mal_token(refresh_token, app.secret_key)
    with database() as connection:
        connection.execute("""
            INSERT INTO dashboard_mal_connections (
                dashboard_username, mal_user_id, mal_username,
                access_token_encrypted, refresh_token_encrypted,
                token_type, expires_at, connected_at, updated_at,
                last_sync_at, last_sync_status, last_sync_error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', '')
            ON CONFLICT(dashboard_username) DO UPDATE SET
                mal_user_id = excluded.mal_user_id,
                mal_username = excluded.mal_username,
                access_token_encrypted = excluded.access_token_encrypted,
                refresh_token_encrypted = excluded.refresh_token_encrypted,
                token_type = excluded.token_type,
                expires_at = excluded.expires_at,
                updated_at = excluded.updated_at,
                last_sync_error = ''
        """, (
            username,
            str(mal_user.get("id") or ""),
            str(mal_user.get("name") or "")[:120],
            encrypt_mal_token(token_payload.get("access_token"), app.secret_key),
            refresh_token_encrypted,
            str(token_payload.get("token_type") or "Bearer")[:40],
            mal_token_expiry(token_payload),
            existing["connected_at"] if existing else now,
            now,
        ))


def update_dashboard_mal_sync_status(username, status, error_text=""):
    now = utc_now_iso()
    with database() as connection:
        connection.execute("""
            UPDATE dashboard_mal_connections
            SET last_sync_at = ?, last_sync_status = ?,
                last_sync_error = ?, updated_at = ?
            WHERE dashboard_username = ?
        """, (now, str(status or "")[:80], str(error_text or "")[:500], now, username))


def dashboard_mal_access_token(username):
    saved = dashboard_mal_connection(username)
    if not saved:
        raise ValueError("Connect a MyAnimeList account first.")
    access_token = decrypt_mal_token(saved["access_token_encrypted"], app.secret_key)
    if not mal_token_needs_refresh(saved["expires_at"]):
        return access_token
    refresh_token = decrypt_mal_token(saved["refresh_token_encrypted"], app.secret_key)
    if not refresh_token:
        raise ValueError("The MyAnimeList connection cannot be refreshed. Reconnect the account.")
    token_payload = refresh_mal_token(refresh_token)
    mal_user = {
        "id": saved["mal_user_id"],
        "name": saved["mal_username"],
    }
    save_dashboard_mal_connection(username, mal_user, token_payload)
    return str(token_payload.get("access_token") or "")


def anime_profile_snapshot_json(summary, provider):
    keys = (
        "username", "mal_profile_url", "anilist_profile_url",
        "anime_favorites", "anime_watching", "anime_completed",
        "anime_planned", "anime_on_hold", "manga_favorites",
        "manga_reading", "manga_completed", "manga_planned",
        "manga_on_hold", "anime_preview_images", "manga_preview_images",
    )
    snapshot = {
        key: summary.get(key, []) if key.endswith("_images") else str(summary.get(key) or "")
        for key in keys
    }
    snapshot["provider"] = str(provider or "").casefold()
    snapshot["synced_at"] = utc_now_iso()
    return json.dumps(snapshot, separators=(",", ":"))


def sync_dashboard_mal_profile(username, access_token, mal_user=None):
    account = dashboard_user(username)
    if not account or int(account["disabled"] or 0):
        raise ValueError("The Sana-Chan account is unavailable.")
    discord_user_id = str(account["discord_user_id"] or "").strip()
    if not discord_user_id:
        raise ValueError("Sign in with Discord once before syncing MyAnimeList so the bot can match your profile.")
    guild_ids = sorted(current_account_allowed_guild_ids(load_config()))
    if not guild_ids:
        raise ValueError("Authenticate at least one Discord server before syncing MyAnimeList.")
    summary = mal_profile_summary(access_token, mal_user)
    now = utc_now_iso()
    with database() as connection:
        for guild_id in guild_ids:
            connection.execute("""
                INSERT INTO anime_profiles (
                    guild_id, user_id, username, favorites, watching,
                    manga_favorites, manga_reading, mal_profile_url,
                    anime_preview_images, manga_preview_images, anime_completed,
                    anime_planned, anime_on_hold, manga_completed, manga_planned,
                    manga_on_hold, mal_profile_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET
                    username = excluded.username,
                    favorites = excluded.favorites,
                    watching = excluded.watching,
                    manga_favorites = excluded.manga_favorites,
                    manga_reading = excluded.manga_reading,
                    mal_profile_url = excluded.mal_profile_url,
                    anime_preview_images = excluded.anime_preview_images,
                    manga_preview_images = excluded.manga_preview_images,
                    anime_completed = excluded.anime_completed,
                    anime_planned = excluded.anime_planned,
                    anime_on_hold = excluded.anime_on_hold,
                    manga_completed = excluded.manga_completed,
                    manga_planned = excluded.manga_planned,
                    manga_on_hold = excluded.manga_on_hold,
                    mal_profile_json = excluded.mal_profile_json,
                    updated_at = excluded.updated_at
            """, (
                guild_id,
                discord_user_id,
                summary["username"],
                summary["anime_favorites"][:1000],
                summary["anime_watching"][:1000],
                summary["manga_favorites"][:1000],
                summary["manga_reading"][:1000],
                summary["mal_profile_url"][:300],
                json.dumps(summary["anime_preview_images"][:3]),
                json.dumps(summary["manga_preview_images"][:3]),
                summary["anime_completed"][:1000],
                summary["anime_planned"][:1000],
                summary["anime_on_hold"][:1000],
                summary["manga_completed"][:1000],
                summary["manga_planned"][:1000],
                summary["manga_on_hold"][:1000],
                anime_profile_snapshot_json(summary, "mal"),
                now,
            ))
        add_admin_audit_log(
            connection,
            None,
            "account_myanimelist_sync",
            username,
            username,
            "dashboard_mal_connection",
            summary["mal_user_id"],
            f"Synced {summary['anime_count']} anime and {summary['manga_count']} manga across {len(guild_ids)} server(s).",
        )
    update_dashboard_mal_sync_status(username, "Success", "")
    return summary, len(guild_ids)


@app.get("/account/mal/start")
def account_mal_start():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.full_path))
    if not mal_configured():
        return redirect(url_for("account_home", notice="MyAnimeList account connection is not configured on this host.", error=1))
    account = dashboard_user(current_account_username())
    if not account or not str(account["discord_user_id"] or "").strip():
        return redirect(url_for("account_home", notice="Sign in with Discord once before connecting MyAnimeList.", error=1))
    state = secrets.token_urlsafe(32)
    verifier = new_pkce_verifier()
    remember_dashboard_session()
    session["sdac_mal_oauth_state"] = state
    session["sdac_mal_oauth_verifier"] = verifier
    session["sdac_mal_oauth_username"] = current_account_username()
    redirect_uri = mal_redirect_uri(configured_public_url(prefer_request=True))
    return redirect(mal_authorization_url(redirect_uri, state, verifier))


@app.get("/account/mal/callback")
def account_mal_callback():
    if not is_account_logged_in():
        return redirect(url_for("account_login", notice="Sign in again, then reconnect MyAnimeList.", error=1))
    if not mal_configured():
        abort(404)
    state = request.args.get("state", "")
    expected_state = session.pop("sdac_mal_oauth_state", "")
    verifier = session.pop("sdac_mal_oauth_verifier", "")
    started_by = session.pop("sdac_mal_oauth_username", "")
    if request.args.get("error"):
        return redirect(url_for("account_home", notice="MyAnimeList account authorization was canceled.", error=1))
    if (
        not state
        or not expected_state
        or not secrets.compare_digest(state, expected_state)
        or started_by != current_account_username()
        or not verifier
    ):
        return redirect(url_for("account_home", notice="MyAnimeList connection state did not match. Try again.", error=1))
    code = request.args.get("code", "")
    if not code:
        return redirect(url_for("account_home", notice="MyAnimeList did not return an authorization code.", error=1))
    try:
        redirect_uri = mal_redirect_uri(configured_public_url(prefer_request=True))
        token_payload = exchange_mal_code(code, redirect_uri, verifier)
        access_token = str(token_payload.get("access_token") or "")
        mal_user = mal_current_user(access_token)
        save_dashboard_mal_connection(current_account_username(), mal_user, token_payload)
        summary, server_count = sync_dashboard_mal_profile(current_account_username(), access_token, mal_user)
    except ValueError as error:
        if dashboard_mal_connection(current_account_username()):
            update_dashboard_mal_sync_status(current_account_username(), "Failed", str(error))
        return redirect(url_for("account_home", notice=str(error), error=1))
    return redirect(url_for(
        "account_home",
        notice=f"Connected MyAnimeList account {summary['username']} and synced {summary['anime_count']} anime plus {summary['manga_count']} manga across {server_count} server(s).",
    ))


@app.post("/account/mal/sync")
def account_mal_sync():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=url_for("account_home")))
    require_csrf_token()
    username = current_account_username()
    try:
        access_token = dashboard_mal_access_token(username)
        summary, server_count = sync_dashboard_mal_profile(username, access_token)
    except ValueError as error:
        if dashboard_mal_connection(username):
            update_dashboard_mal_sync_status(username, "Failed", str(error))
        return redirect(url_for("account_home", notice=str(error), error=1))
    return redirect(url_for(
        "account_home",
        notice=f"Synced {summary['anime_count']} anime and {summary['manga_count']} manga across {server_count} server(s).",
    ))


@app.post("/account/mal/disconnect")
def account_mal_disconnect():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=url_for("account_home")))
    require_csrf_token()
    username = current_account_username()
    with database() as connection:
        connection.execute(
            "DELETE FROM dashboard_mal_connections WHERE dashboard_username = ?",
            (username,),
        )
        add_admin_audit_log(
            connection, None, "account_myanimelist_disconnect",
            username, username, "dashboard_mal_connection", username,
            "MyAnimeList OAuth tokens removed by the account owner.",
        )
    return redirect(url_for("account_home", notice="MyAnimeList account disconnected. Existing imported profile text was kept."))


def dashboard_anilist_connection(username):
    username = str(username or "").strip().casefold()
    if not username:
        return None
    with closing(connect_db()) as connection:
        row = connection.execute("""
            SELECT dashboard_username, anilist_user_id, anilist_username,
                   access_token_encrypted, token_type, expires_at,
                   connected_at, updated_at, last_sync_at,
                   last_sync_status, last_sync_error
            FROM dashboard_anilist_connections
            WHERE dashboard_username = ?
            LIMIT 1
        """, (username,)).fetchone()
    return {key: row[key] for key in row.keys()} if row else None


def save_dashboard_anilist_connection(username, anilist_user, token_payload):
    username = str(username or "").strip().casefold()
    now = utc_now_iso()
    existing = dashboard_anilist_connection(username)
    with database() as connection:
        connection.execute("""
            INSERT INTO dashboard_anilist_connections (
                dashboard_username, anilist_user_id, anilist_username,
                access_token_encrypted, token_type, expires_at,
                connected_at, updated_at, last_sync_at,
                last_sync_status, last_sync_error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', '', '')
            ON CONFLICT(dashboard_username) DO UPDATE SET
                anilist_user_id = excluded.anilist_user_id,
                anilist_username = excluded.anilist_username,
                access_token_encrypted = excluded.access_token_encrypted,
                token_type = excluded.token_type,
                expires_at = excluded.expires_at,
                updated_at = excluded.updated_at,
                last_sync_error = ''
        """, (
            username,
            str(anilist_user.get("id") or ""),
            str(anilist_user.get("name") or "")[:120],
            encrypt_anilist_token(token_payload.get("access_token"), app.secret_key),
            str(token_payload.get("token_type") or "Bearer")[:40],
            anilist_token_expiry(token_payload),
            existing["connected_at"] if existing else now,
            now,
        ))


def update_dashboard_anilist_sync_status(username, status, error_text=""):
    now = utc_now_iso()
    with database() as connection:
        connection.execute("""
            UPDATE dashboard_anilist_connections
            SET last_sync_at = ?, last_sync_status = ?,
                last_sync_error = ?, updated_at = ?
            WHERE dashboard_username = ?
        """, (now, str(status or "")[:80], str(error_text or "")[:500], now, username))


def dashboard_anilist_access_token(username):
    saved = dashboard_anilist_connection(username)
    if not saved:
        raise ValueError("Connect an AniList account first.")
    if anilist_token_expired(saved["expires_at"]):
        raise ValueError("The AniList connection expired. AniList does not issue refresh tokens, so reconnect the account.")
    return decrypt_anilist_token(saved["access_token_encrypted"], app.secret_key)


def sync_dashboard_anilist_profile(username, access_token, anilist_user=None):
    account = dashboard_user(username)
    if not account or int(account["disabled"] or 0):
        raise ValueError("The Sana-Chan account is unavailable.")
    discord_user_id = str(account["discord_user_id"] or "").strip()
    if not discord_user_id:
        raise ValueError("Sign in with Discord once before syncing AniList so the bot can match your profile.")
    guild_ids = sorted(current_account_allowed_guild_ids(load_config()))
    if not guild_ids:
        raise ValueError("Authenticate at least one Discord server before syncing AniList.")
    summary = anilist_profile_summary(access_token, anilist_user)
    now = utc_now_iso()
    with database() as connection:
        for guild_id in guild_ids:
            connection.execute("""
                INSERT INTO anime_profiles (
                    guild_id, user_id, username, favorites, watching,
                    manga_favorites, manga_reading, anilist_profile_url,
                    anime_preview_images, manga_preview_images, anime_completed,
                    anime_planned, anime_on_hold, manga_completed, manga_planned,
                    manga_on_hold, anilist_profile_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, user_id) DO UPDATE SET
                    username = excluded.username,
                    favorites = excluded.favorites,
                    watching = excluded.watching,
                    manga_favorites = excluded.manga_favorites,
                    manga_reading = excluded.manga_reading,
                    anilist_profile_url = excluded.anilist_profile_url,
                    anime_preview_images = excluded.anime_preview_images,
                    manga_preview_images = excluded.manga_preview_images,
                    anime_completed = excluded.anime_completed,
                    anime_planned = excluded.anime_planned,
                    anime_on_hold = excluded.anime_on_hold,
                    manga_completed = excluded.manga_completed,
                    manga_planned = excluded.manga_planned,
                    manga_on_hold = excluded.manga_on_hold,
                    anilist_profile_json = excluded.anilist_profile_json,
                    updated_at = excluded.updated_at
            """, (
                guild_id, discord_user_id, summary["username"],
                summary["anime_favorites"][:1000], summary["anime_watching"][:1000],
                summary["manga_favorites"][:1000], summary["manga_reading"][:1000],
                summary["anilist_profile_url"][:300],
                json.dumps(summary["anime_preview_images"][:3]),
                json.dumps(summary["manga_preview_images"][:3]),
                summary["anime_completed"][:1000], summary["anime_planned"][:1000],
                summary["anime_on_hold"][:1000], summary["manga_completed"][:1000],
                summary["manga_planned"][:1000], summary["manga_on_hold"][:1000],
                anime_profile_snapshot_json(summary, "anilist"), now,
            ))
        add_admin_audit_log(
            connection, None, "account_anilist_sync", username, username,
            "dashboard_anilist_connection", summary["anilist_user_id"],
            f"Synced {summary['anime_count']} anime and {summary['manga_count']} manga across {len(guild_ids)} server(s).",
        )
    update_dashboard_anilist_sync_status(username, "Success", "")
    return summary, len(guild_ids)


@app.get("/account/anilist/start")
def account_anilist_start():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.full_path))
    if not anilist_configured():
        return redirect(url_for("account_home", notice="AniList account connection is not configured on this host.", error=1))
    account = dashboard_user(current_account_username())
    if not account or not str(account["discord_user_id"] or "").strip():
        return redirect(url_for("account_home", notice="Sign in with Discord once before connecting AniList.", error=1))
    state = secrets.token_urlsafe(32)
    remember_dashboard_session()
    session["sdac_anilist_oauth_state"] = state
    session["sdac_anilist_oauth_username"] = current_account_username()
    redirect_uri = anilist_redirect_uri(configured_public_url(prefer_request=True))
    return redirect(anilist_authorization_url(redirect_uri, state))


@app.get("/account/anilist/callback")
def account_anilist_callback():
    if not is_account_logged_in():
        return redirect(url_for("account_login", notice="Sign in again, then reconnect AniList.", error=1))
    if not anilist_configured():
        abort(404)
    state = request.args.get("state", "")
    expected_state = session.pop("sdac_anilist_oauth_state", "")
    started_by = session.pop("sdac_anilist_oauth_username", "")
    if request.args.get("error"):
        return redirect(url_for("account_home", notice="AniList account authorization was canceled.", error=1))
    if not state or not expected_state or not secrets.compare_digest(state, expected_state) or started_by != current_account_username():
        return redirect(url_for("account_home", notice="AniList connection state did not match. Try again.", error=1))
    code = request.args.get("code", "")
    if not code:
        return redirect(url_for("account_home", notice="AniList did not return an authorization code.", error=1))
    try:
        redirect_uri = anilist_redirect_uri(configured_public_url(prefer_request=True))
        token_payload = exchange_anilist_code(code, redirect_uri)
        access_token = str(token_payload.get("access_token") or "")
        anilist_user = anilist_current_user(access_token)
        save_dashboard_anilist_connection(current_account_username(), anilist_user, token_payload)
        summary, server_count = sync_dashboard_anilist_profile(current_account_username(), access_token, anilist_user)
    except ValueError as error:
        if dashboard_anilist_connection(current_account_username()):
            update_dashboard_anilist_sync_status(current_account_username(), "Failed", str(error))
        return redirect(url_for("account_home", notice=str(error), error=1))
    return redirect(url_for("account_home", notice=f"Connected AniList account {summary['username']} and synced {summary['anime_count']} anime plus {summary['manga_count']} manga across {server_count} server(s)."))


@app.post("/account/anilist/sync")
def account_anilist_sync():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=url_for("account_home")))
    require_csrf_token()
    username = current_account_username()
    try:
        summary, server_count = sync_dashboard_anilist_profile(username, dashboard_anilist_access_token(username))
    except ValueError as error:
        if dashboard_anilist_connection(username):
            update_dashboard_anilist_sync_status(username, "Failed", str(error))
        return redirect(url_for("account_home", notice=str(error), error=1))
    return redirect(url_for("account_home", notice=f"Synced {summary['anime_count']} anime and {summary['manga_count']} manga across {server_count} server(s)."))


@app.get("/account/anilist/export.json")
def account_anilist_export():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.full_path))
    username = current_account_username()
    try:
        payload = anilist_export_payload(dashboard_anilist_access_token(username))
    except ValueError as error:
        return redirect(url_for("account_home", notice=str(error), error=1))
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "-", str((payload.get("user") or {}).get("name") or "account")).strip("-") or "account"
    response = Response(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", mimetype="application/json")
    response.headers["Content-Disposition"] = f'attachment; filename="sana-anilist-{safe_name}.json"'
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/account/anilist/disconnect")
def account_anilist_disconnect():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=url_for("account_home")))
    require_csrf_token()
    username = current_account_username()
    with database() as connection:
        connection.execute("DELETE FROM dashboard_anilist_connections WHERE dashboard_username = ?", (username,))
        add_admin_audit_log(
            connection, None, "account_anilist_disconnect", username, username,
            "dashboard_anilist_connection", username,
            "AniList OAuth token removed by the account owner.",
        )
    return redirect(url_for("account_home", notice="AniList account disconnected. Existing imported profile text was kept."))


@app.route("/account/update", methods=["POST"])
def account_update():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=url_for("account_home")))
    require_csrf_token()
    username = current_account_username()
    raw_email = request.form.get("email", "")
    display_name = community_clean_text(request.form.get("display_name"), 120)
    notify_email = request.form.get("notify_email") == "1"
    notify_discord = request.form.get("notify_discord") == "1"
    try:
        email = normalize_email(raw_email)
    except ValueError as error:
        return redirect(url_for("account_home", notice=str(error), error=1))
    with database() as connection:
        account = connection.execute(
            """
            SELECT username, email, email_verified, disabled
            FROM dashboard_admin_users
            WHERE username = ?
            LIMIT 1
            """,
            (username,),
        ).fetchone()
        if not account or int(account["disabled"] or 0):
            session.pop("sdac_account_username", None)
            return redirect(url_for("account_login", notice="Please log in again.", error=1))
        if email:
            existing = connection.execute(
                """
                SELECT username
                FROM dashboard_admin_users
                WHERE lower(COALESCE(email, '')) = ?
                  AND username != ?
                LIMIT 1
                """,
                (email, username),
            ).fetchone()
            if existing:
                return redirect(url_for(
                    "account_home",
                    notice="That email address already belongs to another account.",
                    error=1,
                ))
        email_changed = email != str(account["email"] or "").casefold()
        email_verified = 0 if email_changed else int(account["email_verified"] or 0)
        if notify_email and not email_verified:
            return redirect(url_for(
                "account_home",
                notice="Verify your email address before enabling email notifications.",
                error=1,
            ))
        connection.execute(
            """
            UPDATE dashboard_admin_users
            SET email = ?, display_name = ?, email_verified = ?,
                notify_email = ?, notify_discord = ?, updated_at = ?
            WHERE username = ?
            """,
            (
                email,
                display_name,
                email_verified,
                1 if notify_email and email_verified else 0,
                1 if notify_discord else 0,
                utc_now_iso(),
                username,
            ),
        )
        add_admin_audit_log(
            connection,
            None,
            "account_update_self",
            username,
            username,
            "dashboard_user",
            username,
            "Account details updated by account owner.",
        )
    return redirect(url_for("account_home", notice="Account details saved."))


@app.post("/account/email-verification/send")
def account_email_verify_send():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=url_for("account_home")))
    require_csrf_token()
    username = current_account_username()
    account = dashboard_user(username)
    if not account or not account["email"]:
        return redirect(url_for("account_home", notice="Add an email address first.", error=1))
    if int(account["email_verified"] or 0):
        return redirect(url_for("account_home", notice="Your email address is already verified."))
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(minutes=30)).isoformat()
    with database() as connection:
        connection.execute(
            "DELETE FROM email_verification_tokens WHERE username = ? AND used_at = ''",
            (username,),
        )
        connection.execute(
            """
            INSERT INTO email_verification_tokens (
                token_hash, username, email, created_at, expires_at, used_at
            ) VALUES (?, ?, ?, ?, ?, '')
            """,
            (token_hash, username, account["email"], now.isoformat(), expires_at),
        )
    verify_url = url_for("account_email_verify_confirm", token=token, _external=True)
    try:
        send_sana_email(
            account["email"],
            "Verify your Sana-Chan email",
            f"Verify this email for Sana-Chan private notifications:\n\n{verify_url}\n\nThis link expires in 30 minutes.",
            related_type="dashboard_user",
            related_id=username,
        )
    except (RuntimeError, ValueError) as error:
        return redirect(url_for("account_home", notice=str(error), error=1))
    return redirect(url_for("account_home", notice="Verification email sent. Check your inbox."))


@app.get("/account/email-verification/confirm")
def account_email_verify_confirm():
    token = request.args.get("token", "")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = utc_now_iso()
    with database() as connection:
        row = connection.execute(
            """
            SELECT token_hash, username, email
            FROM email_verification_tokens
            WHERE token_hash = ? AND used_at = '' AND expires_at >= ?
            LIMIT 1
            """,
            (token_hash, now),
        ).fetchone()
        if not row:
            return redirect(url_for("account_login", notice="That verification link is invalid or expired.", error=1))
        account = connection.execute(
            "SELECT email FROM dashboard_admin_users WHERE username = ? AND disabled = 0",
            (row["username"],),
        ).fetchone()
        if not account or str(account["email"] or "").casefold() != str(row["email"] or "").casefold():
            return redirect(url_for("account_login", notice="That account email has changed.", error=1))
        connection.execute(
            """
            UPDATE dashboard_admin_users
            SET email_verified = 1, notify_email = 1, updated_at = ?
            WHERE username = ?
            """,
            (now, row["username"]),
        )
        connection.execute(
            "UPDATE email_verification_tokens SET used_at = ? WHERE token_hash = ?",
            (now, token_hash),
        )
    if is_account_logged_in() and current_account_username() == row["username"]:
        return redirect(url_for("account_home", notice="Email verified and private email updates enabled."))
    return redirect(url_for("account_login", notice="Email verified. Sign in to manage notification preferences."))


@app.route("/account/auth-code", methods=["POST"])
def account_auth_code():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=url_for("account_home")))
    require_csrf_token()
    code = request.form.get("auth_code", "")
    config_data = load_config()
    try:
        with database() as connection:
            guild_id, role, _scope, _account_role = redeem_dashboard_auth_code(
                connection,
                current_account_username(),
                code,
                config_data,
            )
            add_admin_audit_log(
                connection,
                guild_id,
                "account_auth_code_redeemed",
                current_account_username(),
                current_account_username(),
                "dashboard_user",
                current_account_username(),
                f"Redeemed account authentication code for {guild_id} as {role}.",
            )
        guild_label = guild_name_map(config_data).get(guild_id, guild_id)
        return redirect(url_for("account_home", notice=f"Server access authenticated for {guild_label}."))
    except ValueError as error:
        return redirect(url_for("account_home", notice=str(error), error=1))


@app.route("/account/logout")
def account_logout():
    clear_signed_in_session()
    for key in (
        "sdac_mal_oauth_state",
        "sdac_mal_oauth_verifier",
        "sdac_mal_oauth_username",
        "sdac_anilist_oauth_state",
        "sdac_anilist_oauth_username",
        "sdac_pending_invite",
    ):
        session.pop(key, None)
    return redirect(url_for("index"))


@app.route("/account")
def account_home():
    if not is_account_logged_in():
        return redirect(url_for(
            "account_login",
            next=request.full_path,
        ))
    account = dashboard_user(current_account_username())
    if not account or int(account["disabled"] or 0):
        clear_signed_in_session()
        return redirect(url_for(
            "account_login",
            notice="Please log in again.",
            error=1,
        ))
    return render_template_string(
        ACCOUNT_HOME_HTML,
        account=account,
        access_summary=dashboard_user_access_summary(account, load_config()),
        admin_key=ADMIN_KEY,
        can_open_admin=account_has_staff_access(account["username"]),
        csrf_token=get_csrf_token(),
        error=request.args.get("error") == "1",
        anilist_callback_url=anilist_redirect_uri(configured_public_url(prefer_request=True)),
        anilist_connection=dashboard_anilist_connection(account["username"]),
        anilist_ready=anilist_configured(),
        mal_callback_url=mal_redirect_uri(configured_public_url(prefer_request=True)),
        mal_connection=dashboard_mal_connection(account["username"]),
        mal_ready=mal_configured(),
        notice=request.args.get("notice", ""),
        role_labels=ROLE_LABELS,
    )


@app.route("/admin/logout")
def admin_logout():
    if is_admin_logged_in():
        actor_id, actor_name = web_actor()
        with database() as connection:
            add_admin_audit_log(
                connection,
                None,
                "dashboard_logout",
                actor_id,
                actor_name,
                "dashboard",
                "admin_logout",
                "Admin logged out.",
            )
    # One sign-in: signing out of the admin pages signs the account out too.
    clear_signed_in_session()
    return redirect(url_for("index"))


def game_library_redirect(message, error=False, guild_id="all"):
    return redirect(url_for(
        "admin_game_library",
        key=ADMIN_KEY,
        guild_id=guild_id or "all",
        notice=message,
        error=1 if error else 0,
    ))


@app.route("/admin/game-library/example.csv")
def download_guess_bulk_import_example():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    return csv_response(
        "sdac-guess-games-bulk-import-example.csv",
        GUESS_BULK_IMPORT_EXAMPLE_ROWS,
        GUESS_BULK_IMPORT_EXAMPLE_COLUMNS,
    )


@app.route("/admin/anime-activities", methods=["GET", "POST"])
def admin_anime_activities():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()
    options = guild_options(config_data, minimum_role="admin")
    valid_guild_ids = {option["id"] for option in options}
    selected_server_id = request.values.get("guild_id", "").strip()
    if selected_server_id not in valid_guild_ids:
        selected_server_id = options[0]["id"] if options else ""

    if request.method == "POST":
        admin_response = require_admin_login("admin")
        if admin_response:
            return admin_response
        require_csrf_token()
        action = request.form.get("action", "")
        actor_id, actor_name = web_actor()
        try:
            if action != "seed_anime_library":
                raise ValueError("Unknown anime activity action.")
            guild_id = request.form.get("guild_id", "").strip()
            if guild_id not in valid_guild_ids:
                raise ValueError("Choose a valid Discord server.")
            now = utc_now_iso()
            created = 0
            skipped = 0
            with database() as connection:
                for seed in anime_activity_seed_rows():
                    existing = connection.execute("""
                        SELECT id
                        FROM guess_library_items
                        WHERE guild_id = ?
                          AND pack_name = ?
                          AND category = ?
                        LIMIT 1
                    """, (
                        guild_id,
                        seed["pack_name"],
                        seed["category"],
                    )).fetchone()
                    if existing:
                        skipped += 1
                        continue
                    normalized_answer = seed["answer_aliases"][0]["normalized"]
                    connection.execute("""
                        INSERT INTO guess_library_items (
                            guild_id, title, answer, answer_display,
                            answer_aliases_json, prompt_text, category,
                            tags_json, pack_name, enabled, notes,
                            hint_text, auto_hint_minutes, media_path,
                            media_name, media_type, media_size,
                            media_metadata_json, status, times_used,
                            created_by, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 0,
                                '', '', 'unknown', 0, '{}', 'draft', 0, ?, ?, ?)
                    """, (
                        guild_id,
                        seed["title"],
                        normalized_answer,
                        seed["answer_display"],
                        json.dumps(seed["answer_aliases"], separators=(",", ":")),
                        seed["prompt_text"],
                        seed["category"],
                        json.dumps(seed["tags"], separators=(",", ":")),
                        seed["pack_name"],
                        seed["notes"],
                        seed["hint_text"],
                        actor_name,
                        now,
                        now,
                    ))
                    created += 1
                add_admin_audit_log(
                    connection,
                    guild_id,
                    "dashboard_seed_anime_activities",
                    actor_id,
                    actor_name,
                    "guess_library_item",
                    "",
                    f"Seeded {created} anime activity draft(s); skipped {skipped} existing mode(s).",
                )
            return redirect(url_for(
                "admin_anime_activities",
                key=ADMIN_KEY,
                guild_id=guild_id,
                notice=f"Seeded {created} anime activity draft(s); skipped {skipped} existing mode(s).",
            ))
        except (ValueError, sqlite3.Error) as form_error:
            return redirect(url_for(
                "admin_anime_activities",
                key=ADMIN_KEY,
                guild_id=request.form.get("guild_id", selected_server_id),
                notice=str(form_error),
                error=1,
            ))

    return render_template_string(
        ANIME_ACTIVITIES_HTML,
        activity_key=anime_activity_key,
        admin_key=ADMIN_KEY,
        catalog=ANIME_ACTIVITY_CATALOG,
        csrf_token=get_csrf_token(),
        error=error,
        guild_options=options,
        notice=notice,
        retirement_note=ANIME_ACTIVITY_RETIREMENT_NOTE,
        selected_guild_id=selected_server_id,
    )

@app.route("/admin/game-library", methods=["GET", "POST"])
def admin_game_library():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()
    options = guild_options(config_data)
    valid_guild_ids = {option["id"] for option in options}
    selected_server_id = request.values.get("guild_id", "all").strip()
    if selected_server_id == "all":
        selected_server_id = ""
    if selected_server_id and selected_server_id not in valid_guild_ids:
        selected_server_id = ""
    if current_admin_role() != "bot_owner" and not selected_server_id and options:
        selected_server_id = options[0]["id"]

    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        actor_id, actor_name = web_actor()
        redirect_guild_id = request.form.get(
            "guild_id",
            selected_server_id or "all",
        ).strip() or "all"
        try:
            if action == "cancel_import":
                job_id = int(request.form.get("job_id") or 0)
                cancel_background_job(job_id, actor_id=actor_id, actor_name=actor_name)
                return game_library_redirect(
                    f"Import job #{job_id} canceled.",
                    guild_id=redirect_guild_id,
                )

            if action == "retry_import":
                job_id = int(request.form.get("job_id") or 0)
                retry_guess_library_import_job(job_id, actor_id=actor_id, actor_name=actor_name)
                return game_library_redirect(
                    f"Import job #{job_id} restarted.",
                    guild_id=redirect_guild_id,
                )

            if action == "delete_import_files":
                job_id = int(request.form.get("job_id") or 0)
                delete_guess_library_import_files(job_id, actor_id=actor_id, actor_name=actor_name)
                return game_library_redirect(
                    f"Deleted staged files for import job #{job_id}.",
                    guild_id=redirect_guild_id,
                )

            if action == "bulk_item_action":
                bulk_action = request.form.get("bulk_action", "").strip().lower()
                if bulk_action not in {"enable", "disable", "delete"}:
                    raise ValueError("Choose a valid bulk action.")
                raw_item_ids = []
                for raw_value in request.form.getlist("item_ids"):
                    raw_item_ids.extend(str(raw_value or "").replace("\n", ",").split(","))
                item_ids = []
                seen_item_ids = set()
                for raw_item_id in raw_item_ids:
                    try:
                        item_id = int(str(raw_item_id).strip())
                    except (TypeError, ValueError):
                        continue
                    if item_id > 0 and item_id not in seen_item_ids:
                        seen_item_ids.add(item_id)
                        item_ids.append(item_id)
                if not item_ids:
                    raise ValueError("Select at least one saved item.")

                placeholders = ",".join("?" for _ in item_ids)
                now = utc_now_iso()
                with database() as connection:
                    items = connection.execute(f"""
                        SELECT id, guild_id, title, media_path
                        FROM guess_library_items
                        WHERE id IN ({placeholders})
                    """, item_ids).fetchall()
                    found_ids = {int(item["id"]) for item in items}
                    missing_ids = [str(item_id) for item_id in item_ids if item_id not in found_ids]
                    if missing_ids:
                        raise ValueError(
                            "Saved item(s) not found: " + ", ".join(missing_ids)
                        )
                    for item in items:
                        if not can_admin_access_guild(item["guild_id"], config_data):
                            abort(403)
                    if bulk_action == "delete":
                        connection.execute(
                            f"DELETE FROM guess_library_items WHERE id IN ({placeholders})",
                            item_ids,
                        )
                    else:
                        if bulk_action == "enable":
                            missing_media_ids = [
                                str(item["id"])
                                for item in items
                                if not str(item["media_path"] or "").strip()
                            ]
                            if missing_media_ids:
                                raise ValueError(
                                    "Saved item(s) need media before they can be activated: "
                                    + ", ".join(missing_media_ids)
                                )
                            enabled_value = 1
                            status_value = "active"
                        else:
                            enabled_value = 0
                            status_value = "disabled"
                        connection.execute(
                            f"""
                            UPDATE guess_library_items
                            SET enabled = ?,
                                status = ?,
                                updated_at = ?
                            WHERE id IN ({placeholders})
                            """,
                            [enabled_value, status_value, now, *item_ids],
                        )
                    affected_guild_ids = sorted({str(item["guild_id"] or "") for item in items})
                    audit_guild_id = affected_guild_ids[0] if len(affected_guild_ids) == 1 else None
                    add_admin_audit_log(
                        connection,
                        audit_guild_id,
                        f"dashboard_bulk_{bulk_action}_guess_library_items",
                        actor_id,
                        actor_name,
                        "guess_library_item",
                        ",".join(str(item_id) for item_id in item_ids),
                        f"Bulk {bulk_action}d {len(items)} website game-library item(s).",
                    )
                if bulk_action == "delete":
                    for item in items:
                        delete_guess_library_media(item["media_path"])
                label = {
                    "enable": "Enabled",
                    "disable": "Disabled",
                    "delete": "Deleted",
                }[bulk_action]
                return game_library_redirect(
                    f"{label} {len(items)} saved item(s).",
                    guild_id=redirect_guild_id,
                )

            if action == "create_item":
                guild_id = request.form.get("guild_id", "").strip()
                if guild_id not in valid_guild_ids:
                    raise ValueError("Choose a valid Discord server.")
                answer_aliases = parse_answer_aliases(
                    request.form.get("answer", "")
                )
                if not answer_aliases:
                    raise ValueError("Answer is required.")
                answer_display = answer_aliases[0]["display"]
                normalized_answer = answer_aliases[0]["normalized"]
                title = request.form.get("title", "").strip()[:120]
                prompt_text = request.form.get("prompt_text", "").strip()
                max_text_length = int(
                    config_data.get("limits", {}).get(
                        "max_text_length",
                        DEFAULT_LIMITS["max_text_length"],
                    )
                )
                if len(prompt_text) > max_text_length:
                    raise ValueError(
                        f"Prompt text is limited to {max_text_length} characters."
                    )
                category = request.form.get("category", "").strip()[:80]
                hint_text = request.form.get("hint_text", "").strip()
                if len(hint_text) > 500:
                    raise ValueError("Hints are limited to 500 characters.")
                pack_name = request.form.get("pack_name", "").strip()[:80]
                tags = parse_metadata_list(request.form.get("tags", ""))
                notes = request.form.get("notes", "").strip()[:1000]
                enabled = parse_enabled_field(request.form.get("enabled"), True)
                try:
                    auto_hint_minutes = int(
                        request.form.get("auto_hint_minutes", "0") or 0
                    )
                except ValueError as form_error:
                    raise ValueError(
                        "Automatic hint minutes must be a number."
                    ) from form_error
                if auto_hint_minutes < 0 or auto_hint_minutes > 1440:
                    raise ValueError(
                        "Automatic hint minutes must be between 0 and 1440."
                    )

                media_info = save_guess_library_upload(
                    guild_id,
                    request.files.get("media"),
                    config_data.get("limits", {}),
                )
                now = utc_now_iso()
                try:
                    with database() as connection:
                        cursor = connection.execute("""
                            INSERT INTO guess_library_items (
                                guild_id, title, answer, answer_display,
                                answer_aliases_json, prompt_text, category,
                                tags_json, pack_name, enabled, notes,
                                hint_text, auto_hint_minutes, media_path,
                                media_name, media_type, media_size,
                                media_metadata_json, status, times_used,
                                created_by, created_at, updated_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', 0, ?, ?, ?)
                        """, (
                            guild_id,
                            title or answer_display,
                            normalized_answer,
                            answer_display,
                            json.dumps(answer_aliases, separators=(",", ":")),
                            prompt_text,
                            category,
                            json.dumps(tags, separators=(",", ":")),
                            pack_name,
                            enabled,
                            notes,
                            hint_text,
                            auto_hint_minutes,
                            media_info["path"],
                            media_info["name"],
                            media_info["type"],
                            int(media_info["size"] or 0),
                            json.dumps(
                                media_info["metadata"],
                                separators=(",", ":"),
                            ),
                            actor_name,
                            now,
                            now,
                        ))
                        item_id = cursor.lastrowid
                        add_admin_audit_log(
                            connection,
                            guild_id,
                            "dashboard_create_guess_library_item",
                            actor_id,
                            actor_name,
                            "guess_library_item",
                            item_id,
                            f"Created website game-library item {item_id}.",
                        )
                except Exception:
                    delete_guess_library_media(media_info["path"])
                    raise
                return game_library_redirect(
                    f"Library item {item_id} added.",
                    guild_id=guild_id,
                )

            if action == "bulk_import":
                guild_id = request.form.get("guild_id", "").strip()
                if guild_id not in valid_guild_ids:
                    raise ValueError("Choose a valid Discord server.")
                upload = request.files.get("csv_file")
                if upload is None or not upload.filename:
                    raise ValueError("Choose a CSV file to import.")
                media_upload = request.files.get("media_zip")
                if media_upload is not None and media_upload.filename:
                    payload = stage_guess_library_bulk_import_uploads(upload, media_upload)
                    payload["guild_id"] = guild_id
                    job_id = queue_background_job(
                        "guess_library_bulk_import",
                        guild_id=guild_id,
                        payload=payload,
                        actor_id=actor_id,
                        actor_name=actor_name,
                    )
                    return game_library_redirect(
                        f"Accepted CSV and media archive. Queued extraction as background job #{job_id}; watch Recent Imports below for progress.",
                        guild_id=guild_id,
                    )
                raw_content = upload.stream.read()
                if not raw_content:
                    raise ValueError("CSV file was empty.")
                try:
                    decoded = raw_content.decode("utf-8-sig")
                except UnicodeDecodeError as decode_error:
                    raise ValueError(
                        "CSV must be UTF-8 encoded."
                    ) from decode_error
                reader = csv.DictReader(io.StringIO(decoded))
                if not reader.fieldnames:
                    raise ValueError("CSV must include a header row.")
                media_archive, media_lookup = open_guess_media_zip(
                    request.files.get("media_zip")
                )

                max_text_length = int(
                    config_data.get("limits", {}).get(
                        "max_text_length",
                        DEFAULT_LIMITS["max_text_length"],
                    )
                )
                imported = 0
                imported_with_media = 0
                missing_media = 0
                skipped = 0
                saved_media_paths = []
                now = utc_now_iso()
                storage_limit = guild_storage_limit(
                    config_data.get("guilds", {}).get(guild_id, {}),
                    config_data,
                )
                try:
                    with database() as connection:
                        for raw_row in reader:
                            row = {
                                str(key or "").strip().lower(): str(value or "").strip()
                                for key, value in raw_row.items()
                            }
                            answer_value = (
                                row.get("answer")
                                or row.get("answers")
                                or row.get("answer_aliases")
                                or ""
                            )
                            aliases_value = row.get("aliases") or ""
                            alias_source = answer_value
                            if aliases_value:
                                alias_source = (
                                    alias_source
                                    + "|"
                                    + aliases_value.replace(",", "|")
                                )
                            answer_aliases = parse_answer_aliases(alias_source)
                            if not answer_aliases:
                                skipped += 1
                                continue
                            answer_display = answer_aliases[0]["display"]
                            normalized_answer = answer_aliases[0]["normalized"]
                            title = (row.get("title") or answer_display)[:120]
                            prompt_text = (
                                row.get("prompt_text") or row.get("prompt") or ""
                            )[:max_text_length]
                            category = (row.get("category") or "")[:80]
                            hint_text = (
                                row.get("hint") or row.get("hint_text") or ""
                            )[:500]
                            pack_name = (
                                row.get("pack") or row.get("pack_name") or ""
                            )[:80]
                            tags = parse_metadata_list(row.get("tags") or "")
                            notes = (row.get("notes") or "")[:1000]
                            enabled = parse_enabled_field(row.get("enabled"), True)
                            try:
                                auto_hint_minutes = int(
                                    row.get("auto_hint_minutes") or "0"
                                )
                            except ValueError:
                                auto_hint_minutes = 0
                            auto_hint_minutes = max(0, min(1440, auto_hint_minutes))
                            requested_status = (row.get("status") or "draft").lower()
                            media_filename = row.get("media_filename") or row.get("media") or ""
                            media_info = None
                            if media_filename:
                                media_key = zip_media_lookup_key(media_filename)
                                media_entry = media_lookup.get(media_key) or media_lookup.get(
                                    zip_media_lookup_key(Path(media_filename).name)
                                )
                                if media_entry:
                                    if storage_limit and guild_media_size(guild_id) + int(media_entry.file_size or 0) > storage_limit:
                                        raise ValueError(
                                            "This server has reached its configured media storage limit."
                                        )
                                    media_info = save_guess_library_zip_media(
                                        guild_id,
                                        media_archive,
                                        media_entry,
                                        config_data.get("limits", {}),
                                    )
                                    saved_media_paths.append(media_info["path"])
                                    imported_with_media += 1
                                else:
                                    missing_media += 1
                            status = "draft"
                            if requested_status == "disabled":
                                status = "disabled"
                            elif requested_status == "active" and media_info:
                                status = "active"
                            connection.execute("""
                                INSERT INTO guess_library_items (
                                    guild_id, title, answer, answer_display,
                                    answer_aliases_json, prompt_text, category,
                                    tags_json, pack_name, enabled, notes,
                                    hint_text, auto_hint_minutes, media_path,
                                    media_name, media_type, media_size,
                                    media_metadata_json, status, times_used,
                                    created_by, created_at, updated_at
                                )
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                            """, (
                                guild_id,
                                title,
                                normalized_answer,
                                answer_display,
                                json.dumps(answer_aliases, separators=(",", ":")),
                                prompt_text,
                                category,
                                json.dumps(tags, separators=(",", ":")),
                                pack_name,
                                enabled,
                                notes,
                                hint_text,
                                auto_hint_minutes,
                                media_info["path"] if media_info else "",
                                media_info["name"] if media_info else "",
                                media_info["type"] if media_info else "unknown",
                                int(media_info["size"] or 0) if media_info else 0,
                                json.dumps(
                                    media_info["metadata"],
                                    separators=(",", ":"),
                                ) if media_info else "{}",
                                status,
                                actor_name,
                                now,
                                now,
                            ))
                            imported += 1
                        add_admin_audit_log(
                            connection,
                            guild_id,
                            "dashboard_bulk_import_guess_library",
                            actor_id,
                            actor_name,
                            "guess_library_item",
                            "",
                            (
                                f"Imported {imported} library item(s); "
                                f"attached media to {imported_with_media}; "
                                f"missing media for {missing_media}; skipped {skipped}."
                            ),
                        )
                except Exception:
                    for saved_path in saved_media_paths:
                        delete_guess_library_media(saved_path)
                    raise
                finally:
                    if media_archive is not None:
                        media_archive.close()
                return game_library_redirect(
                    (
                        f"Imported {imported} library item(s); attached media to "
                        f"{imported_with_media}; missing media for {missing_media}; "
                        f"skipped {skipped}."
                    ),
                    guild_id=guild_id,
                )

            if action == "update_item":
                item_id = int(request.form.get("item_id", "0") or 0)
                with database() as connection:
                    existing_item = connection.execute("""
                        SELECT *
                        FROM guess_library_items
                        WHERE id = ?
                    """, (item_id,)).fetchone()
                    if not existing_item:
                        raise ValueError("Library item was not found.")
                    if not can_admin_access_guild(
                        existing_item["guild_id"],
                        config_data,
                    ):
                        abort(403)
                    answer_aliases = parse_answer_aliases(
                        request.form.get("answer", "")
                )
                if not answer_aliases:
                    raise ValueError("Answer is required.")
                answer_display = answer_aliases[0]["display"]
                normalized_answer = answer_aliases[0]["normalized"]
                title = request.form.get("title", "").strip()[:120]
                max_text_length = int(
                    config_data.get("limits", {}).get(
                        "max_text_length",
                        DEFAULT_LIMITS["max_text_length"],
                    )
                )
                prompt_text = request.form.get("prompt_text", "").strip()
                if len(prompt_text) > max_text_length:
                    raise ValueError(
                        f"Prompt text is limited to {max_text_length} characters."
                    )
                hint_text = request.form.get("hint_text", "").strip()
                if len(hint_text) > 500:
                    raise ValueError("Hints are limited to 500 characters.")
                category = request.form.get("category", "").strip()[:80]
                pack_name = request.form.get("pack_name", "").strip()[:80]
                tags = parse_metadata_list(request.form.get("tags", ""))
                notes = request.form.get("notes", "").strip()[:1000]
                enabled = parse_enabled_field(request.form.get("enabled"), True)
                try:
                    auto_hint_minutes = int(
                        request.form.get("auto_hint_minutes", "0") or 0
                    )
                except ValueError as form_error:
                    raise ValueError(
                        "Automatic hint minutes must be a number."
                    ) from form_error
                auto_hint_minutes = max(0, min(1440, auto_hint_minutes))
                new_status = request.form.get("status", "draft").strip()
                if new_status not in {"draft", "active", "disabled"}:
                    raise ValueError("Invalid library item status.")

                media_info = None
                upload = request.files.get("media")
                if upload is not None and upload.filename:
                    media_info = save_guess_library_upload(
                        existing_item["guild_id"],
                        upload,
                        config_data.get("limits", {}),
                    )
                has_media = bool(
                    media_info
                    or (
                        existing_item["media_path"]
                        and Path(existing_item["media_path"]).exists()
                    )
                )
                if new_status == "active" and not has_media:
                    raise ValueError("Active library items must have media attached.")

                old_media_path = existing_item["media_path"] if media_info else ""
                try:
                    with database() as connection:
                        connection.execute("""
                            UPDATE guess_library_items
                            SET title = ?,
                                answer = ?,
                                answer_display = ?,
                                answer_aliases_json = ?,
                                prompt_text = ?,
                                category = ?,
                                tags_json = ?,
                                pack_name = ?,
                                enabled = ?,
                                notes = ?,
                                hint_text = ?,
                                auto_hint_minutes = ?,
                                media_path = ?,
                                media_name = ?,
                                media_type = ?,
                                media_size = ?,
                                media_metadata_json = ?,
                                status = ?,
                                updated_at = ?
                            WHERE id = ?
                        """, (
                            title or answer_display,
                            normalized_answer,
                            answer_display,
                            json.dumps(answer_aliases, separators=(",", ":")),
                            prompt_text,
                            category,
                            json.dumps(tags, separators=(",", ":")),
                            pack_name,
                            enabled,
                            notes,
                            hint_text,
                            auto_hint_minutes,
                            media_info["path"] if media_info else existing_item["media_path"],
                            media_info["name"] if media_info else existing_item["media_name"],
                            media_info["type"] if media_info else existing_item["media_type"],
                            int(media_info["size"] or 0) if media_info else int(existing_item["media_size"] or 0),
                            (
                                json.dumps(
                                    media_info["metadata"],
                                    separators=(",", ":"),
                                )
                                if media_info
                                else existing_item["media_metadata_json"]
                            ),
                            new_status,
                            utc_now_iso(),
                            item_id,
                        ))
                        add_admin_audit_log(
                            connection,
                            existing_item["guild_id"],
                            "dashboard_update_guess_library_item",
                            actor_id,
                            actor_name,
                            "guess_library_item",
                            item_id,
                            f"Updated website game-library item {item_id}.",
                        )
                except Exception:
                    if media_info:
                        delete_guess_library_media(media_info["path"])
                    raise
                if old_media_path:
                    delete_guess_library_media(old_media_path)
                return game_library_redirect(
                    f"Library item {item_id} updated.",
                    guild_id=redirect_guild_id,
                )

            if action == "set_status":
                item_id = int(request.form.get("item_id", "0") or 0)
                new_status = request.form.get("status", "").strip()
                if new_status not in {"active", "disabled", "draft"}:
                    raise ValueError("Invalid library item status.")
                with database() as connection:
                    item = connection.execute("""
                        SELECT id, guild_id, title
                        FROM guess_library_items
                        WHERE id = ?
                    """, (item_id,)).fetchone()
                    if not item:
                        raise ValueError("Library item was not found.")
                    if not can_admin_access_guild(item["guild_id"], config_data):
                        abort(403)
                    connection.execute("""
                        UPDATE guess_library_items
                        SET status = ?,
                            updated_at = ?
                        WHERE id = ?
                    """, (new_status, utc_now_iso(), item_id))
                    add_admin_audit_log(
                        connection,
                        item["guild_id"],
                        "dashboard_update_guess_library_item_status",
                        actor_id,
                        actor_name,
                        "guess_library_item",
                        item_id,
                        f"Set website game-library item to {new_status}.",
                    )
                return game_library_redirect(
                    f"Library item {item_id} set to {new_status}.",
                    guild_id=redirect_guild_id,
                )

            if action == "delete_item":
                item_id = int(request.form.get("item_id", "0") or 0)
                with database() as connection:
                    item = connection.execute("""
                        SELECT id, guild_id, title, media_path
                        FROM guess_library_items
                        WHERE id = ?
                    """, (item_id,)).fetchone()
                    if not item:
                        raise ValueError("Library item was not found.")
                    if not can_admin_access_guild(item["guild_id"], config_data):
                        abort(403)
                    connection.execute(
                        "DELETE FROM guess_library_items WHERE id = ?",
                        (item_id,),
                    )
                    add_admin_audit_log(
                        connection,
                        item["guild_id"],
                        "dashboard_delete_guess_library_item",
                        actor_id,
                        actor_name,
                        "guess_library_item",
                        item_id,
                        "Deleted website game-library item.",
                    )
                delete_guess_library_media(item["media_path"])
                return game_library_redirect(
                    f"Library item {item_id} deleted.",
                    guild_id=redirect_guild_id,
                )

            raise ValueError("Unknown game-library action.")
        except (ValueError, OSError, sqlite3.Error) as form_error:
            return game_library_redirect(
                str(form_error),
                error=True,
                guild_id=redirect_guild_id,
            )

    guild_names = guild_name_map(config_data)
    where = []
    parameters = []
    if selected_server_id:
        where.append("guild_id = ?")
        parameters.append(selected_server_id)
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT *
            FROM guess_library_items
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT 200
        """, parameters).fetchall()

    items = []
    for row in rows:
        item = dict(row)
        try:
            aliases = json.loads(item.get("answer_aliases_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            aliases = []
        try:
            tags = json.loads(item.get("tags_json") or "[]")
        except (TypeError, json.JSONDecodeError):
            tags = []
        relative_path = media_relative_path(item.get("media_path") or "")
        size = int(item.get("media_size") or 0)
        item["alias_count"] = len(aliases)
        item["tags"] = [str(tag) for tag in tags if str(tag).strip()]
        try:
            item_enabled = int(
                item.get("enabled")
                if item.get("enabled") is not None
                else 1
            )
        except (TypeError, ValueError):
            item_enabled = 1
        item["enabled"] = item_enabled != 0
        item["guild_name"] = guild_names.get(
            item.get("guild_id"),
            item.get("guild_id") or "Unknown",
        )
        item["media_url"] = (
            media_url(relative_path, item.get("guild_id"))
            if relative_path
            else ""
        )
        item["size_label"] = format_bytes(size) if size else ""
        item["status"] = item.get("status") or "active"
        items.append(item)

    max_file_bytes = int(
        config_data.get("limits", {}).get(
            "max_file_bytes",
            DEFAULT_LIMITS["max_file_bytes"],
        )
    )
    max_text_length = int(
        config_data.get("limits", {}).get(
            "max_text_length",
            DEFAULT_LIMITS["max_text_length"],
        )
    )
    return render_template_string(
        GAME_LIBRARY_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        guild_options=options,
        import_jobs=recent_guess_library_import_jobs(guild_id=selected_server_id or None),
        items=items,
        max_file_label=format_bytes(max_file_bytes),
        max_text_length=max_text_length,
        notice=notice,
        selected_guild_id=selected_server_id,
    )


@app.route("/admin/users", methods=["GET", "POST"])
def admin_users():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()
    configured_ids = {str(guild_id) for guild_id in (config_data.get("guilds") or {})}
    guild_names = guild_name_map(config_data)
    actor_id, actor_name = web_actor()
    actor_username = current_admin_username().casefold()
    actor_has_site_access = is_bot_owner_username(actor_username)

    def actor_role_on(guild_id):
        return current_admin_role_for_guild(str(guild_id), config_data)

    def load_account(connection, username):
        user = connection.execute("""
            SELECT username, role, disabled
            FROM dashboard_admin_users
            WHERE username = ?
        """, (username,)).fetchone()
        if not user:
            raise ValueError("Dashboard user was not found.")
        return user

    def audit(connection, guild_id, action_name, target, details):
        add_admin_audit_log(
            connection,
            guild_id,
            action_name,
            actor_id,
            actor_name,
            "dashboard_user",
            target,
            details,
        )

    def check_unique_contact(connection, username, email, discord_user_id):
        if email and connection.execute("""
            SELECT 1 FROM dashboard_admin_users
            WHERE lower(COALESCE(email, '')) = ? AND username != ?
            LIMIT 1
        """, (email, username)).fetchone():
            raise ValueError("That email address already belongs to another account.")
        if discord_user_id and connection.execute("""
            SELECT 1 FROM dashboard_admin_users
            WHERE discord_user_id = ? AND username != ?
            LIMIT 1
        """, (discord_user_id, username)).fetchone():
            raise ValueError("That Discord user ID already belongs to another account.")

    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        try:
            with database() as connection:
                if action == "request_owner_ban_code":
                    username = normalize_account_username(request.form.get("username", ""))
                    user = load_account(connection, username)
                    if normalize_role(user["role"]) != "owner":
                        raise ValueError("Owner account was not found.")
                    if not current_admin_is_primary_owner() or is_primary_owner_username(username):
                        abort(403)
                    code = issue_owner_ban_code(username)
                    notice = f"Owner-ban code for {username}: {code}. It expires in 10 minutes."
                elif action == "ban_dashboard_user":
                    username = normalize_account_username(request.form.get("username", ""))
                    user = load_account(connection, username)
                    if not can_ban_dashboard_user(user["role"], username, request.form.get("owner_code", "")):
                        abort(403)
                    connection.execute("""
                        UPDATE dashboard_admin_users
                        SET disabled = 1, updated_at = ?
                        WHERE username = ?
                    """, (utc_now_iso(), username))
                    audit(connection, None, "dashboard_ban_user", username, f"Banned dashboard user {username}.")
                    notice = f"Dashboard user {username} banned."
                elif action == "unban_dashboard_user":
                    username = normalize_account_username(request.form.get("username", ""))
                    user = load_account(connection, username)
                    if not can_manage_dashboard_user(user["role"], username):
                        abort(403)
                    connection.execute("""
                        UPDATE dashboard_admin_users
                        SET disabled = 0, updated_at = ?
                        WHERE username = ?
                    """, (utc_now_iso(), username))
                    audit(connection, None, "dashboard_unban_user", username, f"Unbanned dashboard user {username}.")
                    notice = f"Dashboard user {username} can sign in again."
                elif action in {"set_site_access", "promote_dashboard_user"}:
                    username = normalize_account_username(request.form.get("username", ""))
                    if action == "set_site_access":
                        enabled = request.form.get("enabled") == "1"
                    else:
                        enabled = normalize_role(request.form.get("role", "user")) == "bot_owner"
                    load_account(connection, username)
                    if not actor_has_site_access or username == actor_username:
                        abort(403)
                    set_site_access(connection, username, enabled)
                    audit(
                        connection,
                        None,
                        "dashboard_set_site_access",
                        username,
                        f"{'Granted' if enabled else 'Removed'} Full Site Access for {username}.",
                    )
                    notice = (
                        f"{username} now has Full Site Access."
                        if enabled
                        else f"{username} no longer has Full Site Access."
                    )
                elif action in {"set_dashboard_server_role", "add_dashboard_user_to_server"}:
                    username = normalize_account_username(request.form.get("username", ""))
                    guild_id = request.form.get("guild_id", "").strip()
                    new_role = normalize_role(request.form.get("role", "user"))
                    if guild_id not in configured_ids:
                        raise ValueError("Unknown server selected.")
                    load_account(connection, username)
                    if is_bot_owner_username(username):
                        raise ValueError(f"{username} has Full Site Access, which already covers every server.")
                    current_role = dashboard_user_server_access_map(username).get(guild_id, "not_added")
                    choices = server_role_choices(actor_role_on(guild_id), current_role, username == actor_username)
                    if new_role not in choices:
                        abort(403)
                    server = guild_names.get(guild_id, guild_id)
                    if new_role == current_role:
                        notice = f"{username} already has that role on {server}."
                    else:
                        set_user_server_role(connection, username, guild_id, new_role)
                        if new_role == "not_added":
                            details = f"Removed dashboard user {username} from {guild_id}."
                            notice = f"Removed {username} from {server}."
                        else:
                            details = f"Set dashboard user {username} role to {new_role} on {guild_id}."
                            notice = f"{username} is now {ROLE_LABELS[new_role]} on {server}."
                        audit(connection, guild_id, "dashboard_set_server_role", username, details)
                elif action == "issue_dashboard_auth_code":
                    username = normalize_account_username(request.form.get("username", ""))
                    guild_id = request.form.get("guild_id", "").strip()
                    role = normalize_role(request.form.get("role", "user"))
                    if guild_id not in configured_ids:
                        raise ValueError("Unknown server selected.")
                    load_account(connection, username)
                    if role == "not_added" or role not in server_role_choices(actor_role_on(guild_id), "not_added"):
                        abort(403)
                    code, expires_at = issue_dashboard_auth_code(
                        connection,
                        username,
                        guild_id,
                        role,
                        current_admin_username(),
                    )
                    audit(
                        connection,
                        guild_id,
                        "dashboard_issue_auth_code",
                        username,
                        f"Issued account authentication code for {username} on {guild_id} as {role}.",
                    )
                    notice = f"Auth code for {username} on {guild_names.get(guild_id, guild_id)}: {code}. It expires at {expires_at}."
                elif action == "create_invite":
                    guild_id = request.form.get("guild_id", "").strip()
                    role = normalize_role(request.form.get("role", "user"))
                    expires_days = request.form.get("expires_days", "7").strip()
                    if expires_days not in INVITE_EXPIRY_CHOICES:
                        raise ValueError("Choose how long the invite link works.")
                    try:
                        max_uses = int(request.form.get("max_uses", "").strip() or 0)
                    except ValueError:
                        raise ValueError("Max uses must be a whole number (blank for no limit).")
                    if max_uses < 0:
                        raise ValueError("Max uses must be a whole number (blank for no limit).")
                    if guild_id not in configured_ids:
                        raise ValueError("Unknown server selected.")
                    if role == "not_added" or role not in server_role_choices(actor_role_on(guild_id), "not_added"):
                        abort(403)
                    code = create_dashboard_invite(
                        connection,
                        guild_id,
                        role,
                        current_admin_username(),
                        int(expires_days),
                        max_uses,
                    )
                    add_admin_audit_log(
                        connection,
                        guild_id,
                        "dashboard_create_invite",
                        actor_id,
                        actor_name,
                        "dashboard_invite",
                        code,
                        f"Created an invite link for {ROLE_LABELS[role]} on {guild_id}.",
                    )
                    notice = f"Invite link created: {dashboard_invite_url(code)}"
                elif action == "revoke_invite":
                    code = request.form.get("code", "").strip()
                    invite = connection.execute(
                        "SELECT guild_id FROM dashboard_invites WHERE code = ?",
                        (code,),
                    ).fetchone()
                    if not invite:
                        raise ValueError("Invite link was not found.")
                    if not role_at_least(actor_role_on(invite["guild_id"]), "admin"):
                        abort(403)
                    connection.execute(
                        "UPDATE dashboard_invites SET revoked_at = ? WHERE code = ?",
                        (utc_now_iso(), code),
                    )
                    add_admin_audit_log(
                        connection,
                        str(invite["guild_id"]),
                        "dashboard_revoke_invite",
                        actor_id,
                        actor_name,
                        "dashboard_invite",
                        code,
                        "Turned off an invite link.",
                    )
                    notice = "Invite link turned off."
                elif action == "create_dashboard_user":
                    email = normalize_email(request.form.get("email", "")) if request.form.get("email", "").strip() else ""
                    discord_user_id = normalize_discord_user_id(request.form.get("discord_user_id", ""))
                    username = normalize_account_username(request.form.get("username", ""), email)
                    display_name = request.form.get("display_name", "").strip()[:120]
                    password = request.form.get("password", "")
                    guild_id = request.form.get("guild_id", "").strip()
                    role = normalize_role(request.form.get("role", "user"))
                    if len(password) < 10:
                        raise ValueError("Password must be at least 10 characters.")
                    if guild_id:
                        if guild_id not in configured_ids:
                            raise ValueError("Unknown server selected.")
                        if role == "not_added" or role not in server_role_choices(actor_role_on(guild_id), "not_added"):
                            abort(403)
                    elif not has_sidebar_admin_role("admin"):
                        abort(403)
                    if connection.execute(
                        "SELECT 1 FROM dashboard_admin_users WHERE username = ?",
                        (username,),
                    ).fetchone():
                        raise ValueError("That username is already taken.")
                    check_unique_contact(connection, username, email, discord_user_id)
                    now = utc_now_iso()
                    connection.execute("""
                        INSERT INTO dashboard_admin_users (
                            username, email, display_name, discord_user_id,
                            password_hash, role, disabled, created_at,
                            updated_at, guild_ids_json, approved_by, approved_at
                        )
                        VALUES (?, ?, ?, ?, ?, 'not_added', 0, ?, ?, '[]', ?, ?)
                    """, (
                        username,
                        email,
                        display_name,
                        discord_user_id,
                        generate_password_hash(password),
                        now,
                        now,
                        current_admin_username(),
                        now,
                    ))
                    if guild_id:
                        set_user_server_role(connection, username, guild_id, role)
                        notice = f"Account {username} created as {ROLE_LABELS[role]} on {guild_names.get(guild_id, guild_id)}."
                    else:
                        notice = f"Account {username} created without server access."
                    audit(connection, guild_id or None, "dashboard_create_dashboard_user", username, notice)
                elif action == "update_dashboard_account":
                    username = normalize_account_username(request.form.get("username", ""))
                    user = load_account(connection, username)
                    if not can_manage_dashboard_user(user["role"], username):
                        abort(403)
                    email = normalize_email(request.form.get("email", "")) if request.form.get("email", "").strip() else ""
                    discord_user_id = normalize_discord_user_id(request.form.get("discord_user_id", ""))
                    display_name = request.form.get("display_name", "").strip()[:120]
                    password = request.form.get("password", "")
                    if password and len(password) < 10:
                        raise ValueError("Password must be at least 10 characters.")
                    check_unique_contact(connection, username, email, discord_user_id)
                    now = utc_now_iso()
                    connection.execute("""
                        UPDATE dashboard_admin_users
                        SET email = ?, display_name = ?, discord_user_id = ?, updated_at = ?
                        WHERE username = ?
                    """, (email, display_name, discord_user_id, now, username))
                    if password:
                        connection.execute("""
                            UPDATE dashboard_admin_users
                            SET password_hash = ?, password_changed_at = ?
                            WHERE username = ?
                        """, (generate_password_hash(password), now, username))
                    audit(connection, None, "dashboard_update_dashboard_user", username, f"Updated account details for {username}.")
                    notice = f"Account {username} updated."
                elif action == "merge_dashboard_users":
                    if not has_sidebar_admin_role("admin"):
                        abort(403)
                    if request.form.get("confirm_merge", "").strip() != "MERGE":
                        raise ValueError("Type MERGE to confirm the user merge.")
                    notice = merge_dashboard_users(
                        connection,
                        request.form.get("source_username", ""),
                        request.form.get("target_username", ""),
                        actor_name,
                    )
                    audit(
                        connection,
                        None,
                        "dashboard_merge_users",
                        request.form.get("target_username", ""),
                        notice,
                    )
                elif action == "set_user_lockout":
                    user_id = normalize_discord_user_id(request.form.get("user_id", ""))
                    if not user_id:
                        raise ValueError("Discord user ID is required.")
                    guild_id = request.form.get("guild_id", "").strip()
                    if guild_id and guild_id not in (config_data.get("guilds") or {}):
                        raise ValueError("Unknown server selected.")
                    if guild_id and not can_admin_access_guild(guild_id, config_data):
                        abort(403)
                    linked = dashboard_user_by_discord_id(connection, user_id)
                    if linked and not can_lockout_dashboard_target(linked["role"], linked["username"]):
                        abort(403)
                    scope = request.form.get("scope", "both")
                    if scope not in LOCKOUT_SCOPE_LABELS:
                        raise ValueError("Unknown lockout scope.")
                    lock_games = 1 if scope in {"games", "both"} else 0
                    lock_submissions = 1 if scope in {"submissions", "both"} else 0
                    username = request.form.get("username", "").strip()[:120]
                    reason = request.form.get("reason", "").strip()[:500]
                    now = utc_now_iso()
                    connection.execute("""
                        INSERT INTO user_restrictions (
                            guild_id, user_id, username, lock_games,
                            lock_submissions, reason, active, created_by,
                            created_by_name, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                        ON CONFLICT(guild_id, user_id) DO UPDATE SET
                            username = excluded.username,
                            lock_games = excluded.lock_games,
                            lock_submissions = excluded.lock_submissions,
                            reason = excluded.reason,
                            active = 1,
                            updated_at = excluded.updated_at
                    """, (
                        guild_id,
                        user_id,
                        username,
                        lock_games,
                        lock_submissions,
                        reason,
                        str(actor_id),
                        str(actor_name),
                        now,
                        now,
                    ))
                    add_admin_audit_log(
                        connection,
                        guild_id or None,
                        "dashboard_set_user_lockout",
                        actor_id,
                        actor_name,
                        "discord_user",
                        user_id,
                        f"Set {LOCKOUT_SCOPE_LABELS[scope]} lockout. {reason}",
                    )
                    notice = "User lockout saved."
                elif action == "clear_user_lockout":
                    restriction_id = int(request.form.get("restriction_id", "0") or 0)
                    row = connection.execute("""
                        SELECT restrictions.*, users.role AS dashboard_role,
                               users.username AS dashboard_username
                        FROM user_restrictions AS restrictions
                        LEFT JOIN dashboard_admin_users AS users
                          ON users.discord_user_id = restrictions.user_id
                        WHERE restrictions.id = ?
                    """, (restriction_id,)).fetchone()
                    if not row:
                        raise ValueError("Lockout was not found.")
                    if row["guild_id"] and not can_admin_access_guild(row["guild_id"], config_data):
                        abort(403)
                    if row["dashboard_role"] and not can_lockout_dashboard_target(row["dashboard_role"], row["dashboard_username"]):
                        abort(403)
                    now = utc_now_iso()
                    connection.execute("""
                        UPDATE user_restrictions
                        SET active = 0, updated_at = ?
                        WHERE id = ?
                    """, (now, restriction_id))
                    add_admin_audit_log(
                        connection,
                        row["guild_id"] or None,
                        "dashboard_clear_user_lockout",
                        actor_id,
                        actor_name,
                        "discord_user",
                        row["user_id"],
                        "Cleared user lockout.",
                    )
                    notice = "User lockout cleared."
                else:
                    raise ValueError("Unknown user action.")
        except ValueError as form_error:
            return redirect(url_for(
                "admin_users",
                key=ADMIN_KEY,
                notice=str(form_error),
                error=1,
            ))
        return redirect(url_for("admin_users", key=ADMIN_KEY, notice=notice))

    search = request.args.get("q", "").strip()
    search_key = search.casefold()
    servers = guild_options(config_data)
    actor_roles = {str(server["id"]): actor_role_on(server["id"]) for server in servers}
    with closing(connect_db()) as connection:
        access_rows = connection.execute(
            "SELECT username, guild_id, role FROM dashboard_user_server_access"
        ).fetchall()
        owner_names = {
            str(row["username"]).casefold()
            for row in connection.execute("SELECT username FROM dashboard_bot_owners").fetchall()
        }
    access = {}
    for row in access_rows:
        access.setdefault(str(row["username"]).casefold(), {})[str(row["guild_id"])] = normalize_role(row["role"])
    primary_owner = primary_owner_username()
    actor_is_primary = current_admin_is_primary_owner()
    all_accounts = dashboard_users()
    accounts = []
    for user in all_accounts:
        username = str(user["username"])
        key = username.casefold()
        haystack = " ".join([
            username,
            user["display_name"] or "",
            user["email"] or "",
            user["discord_user_id"] or "",
        ]).casefold()
        if search_key and search_key not in haystack:
            continue
        role = normalize_role(user["role"])
        disabled = bool(int(user["disabled"] or 0))
        site_access = key in owner_names
        user_access = access.get(key, {})
        server_cells = []
        for server in servers:
            guild_id = str(server["id"])
            current = user_access.get(guild_id, "not_added")
            choices = [] if site_access else server_role_choices(actor_roles[guild_id], current, key == actor_username)
            server_cells.append({
                "id": guild_id,
                "name": server["name"],
                "role": current,
                "choices": choices,
            })
        accounts.append({
            "username": username,
            "display_name": user["display_name"] or "",
            "email": user["email"] or "",
            "discord_user_id": user["discord_user_id"] or "",
            "last_login_at": user["last_login_at"] or "",
            "role": role,
            "disabled": disabled,
            "site_access": site_access,
            "is_primary": key == primary_owner,
            "servers": server_cells,
            "hidden_server_count": len([guild_id for guild_id in user_access if guild_id not in actor_roles]),
            "can_toggle_site_access": actor_has_site_access and key != actor_username and not (site_access and key == primary_owner),
            "can_ban": not disabled and can_ban_dashboard_user(role, username),
            "can_owner_code": (not disabled) and actor_is_primary and role == "owner" and key != primary_owner,
            "can_unban": disabled and can_manage_dashboard_user(role, username),
            "can_edit": can_manage_dashboard_user(role, username),
        })
    # Active accounts first, highest role first, then by name.
    accounts.sort(key=lambda account: (
        account["disabled"],
        -ROLE_LEVELS.get(normalize_role(account["role"]), 0),
        account["username"].casefold(),
    ))
    invite_servers = [server for server in servers if role_at_least(actor_roles[str(server["id"])], "admin")]
    invite_roles = [
        role
        for role in SERVER_ROLES
        if any(role in server_role_choices(actor_roles[str(server["id"])], "not_added") for server in invite_servers)
    ]
    return render_template_string(
        USERS_HTML,
        accounts=accounts,
        account_total=len(all_accounts),
        actor_has_site_access=actor_has_site_access,
        admin_key=ADMIN_KEY,
        all_accounts=all_accounts,
        can_merge=has_sidebar_admin_role("admin") and len(all_accounts) >= 2,
        csrf_token=get_csrf_token(),
        error=error,
        expiry_choices=INVITE_EXPIRY_CHOICES,
        guild_names=guild_names,
        guilds=servers,
        invite_roles=invite_roles,
        invite_servers=invite_servers,
        invites=active_dashboard_invites([server["id"] for server in invite_servers], config_data),
        known_users=known_discord_users(),
        lockout_scope_labels=LOCKOUT_SCOPE_LABELS,
        notice=notice,
        restrictions=dashboard_user_restrictions(),
        role_labels=ROLE_LABELS,
        search=search,
        servers=servers,
    )


@app.route("/join/<code>", methods=["GET", "POST"])
def accept_invite(code):
    code = str(code or "").strip()[:64]
    config_data = load_config()
    invite = dashboard_invite(code)
    problem = dashboard_invite_problem(invite, config_data)
    invite_path = url_for("accept_invite", code=code)
    if request.method == "POST":
        require_csrf_token()
        if not is_account_logged_in():
            return redirect(url_for("account_login", next=invite_path))
        try:
            with database() as connection:
                message = redeem_dashboard_invite(connection, code, current_account_username(), config_data)
                add_admin_audit_log(
                    connection,
                    str(invite["guild_id"]) if invite else None,
                    "dashboard_invite_used",
                    current_account_username(),
                    current_account_username(),
                    "dashboard_invite",
                    code,
                    message,
                )
        except ValueError as form_error:
            return redirect(url_for("accept_invite", code=code, notice=str(form_error), error=1))
        session.pop("sdac_pending_invite", None)
        session["sdac_guild_id"] = str(invite["guild_id"])
        return redirect(url_for("account_home", notice=message))
    if not problem and not is_account_logged_in():
        # remembered so that creating an account comes back here
        session["sdac_pending_invite"] = code
    return render_template_string(
        INVITE_HTML,
        csrf_token=get_csrf_token(),
        error=request.args.get("error") == "1",
        invite_path=invite_path,
        notice=request.args.get("notice", ""),
        oauth_enabled=oauth_enabled(),
        problem=problem,
        role_label=ROLE_LABELS.get(normalize_role(invite["role"]), "User") if invite else "",
        server=guild_name_map(config_data).get(str(invite["guild_id"]), str(invite["guild_id"])) if invite else "",
        signed_in=is_account_logged_in(),
        username=current_account_username(),
    )


@app.route("/admin/preview-as")
def admin_preview_as():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    config_data = load_config()
    users = dashboard_users()
    username = normalize_account_username(
        request.args.get("username") or (users[0]["username"] if users else current_admin_username())
    )
    guild_options_rows = guild_options(config_data)
    guild_id = request.args.get("guild_id", "").strip()
    if not guild_id and guild_options_rows:
        guild_id = str(guild_options_rows[0]["id"])
    access_map = dashboard_user_server_access_map(username)
    if is_bot_owner_username(username):
        role = "bot_owner"
    elif guild_id:
        role = access_map.get(guild_id, "not_added")
    else:
        role = highest_role(access_map.values(), default="not_added")
    allowed_ids = set(config_data.get("guilds") or {}) if is_bot_owner_username(username) else set(access_map)
    visible_sections = []
    for label, required_role in [
        ("User", "user"),
        ("Moderation", "moderator"),
        ("Server Owner", "owner"),
        ("Full Site Access", "bot_owner"),
    ]:
        visible_sections.append({
            "label": label,
            "visible": ROLE_LEVELS[role] >= ROLE_LEVELS[required_role],
            "required": ROLE_LABELS[required_role],
        })
    return render_template_string("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Preview Access</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Preview Access</h1>
    <section class="panel">
        <form method="get">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <label>User
                <select name="username">
                    {% for row in users %}
                        <option value="{{ row.username }}" {% if row.username == username %}selected{% endif %}>{{ row.username }}</option>
                    {% endfor %}
                </select>
            </label>
            <label>Server
                <select name="guild_id">
                    {% for guild in guilds %}
                        <option value="{{ guild.id }}" {% if guild.id == guild_id %}selected{% endif %}>{{ guild.name }} ({{ guild.id }})</option>
                    {% endfor %}
                </select>
            </label>
            <button type="submit">Preview</button>
        </form>
    </section>
    <section class="panel">
        <h2>Result</h2>
        <p>User: <code>{{ username }}</code></p>
        <p>Server: <code>{{ guild_id or 'all' }}</code></p>
        <p>Effective role: <strong>{{ role_labels.get(role, role) }}</strong></p>
        <p>Server access: <span class="{{ 'ok' if guild_id in allowed_ids else 'bad' }}">{{ 'Allowed' if guild_id in allowed_ids else 'Not linked' }}</span></p>
        <p class="muted">This is a read-only preview. It does not change your session or perform actions as the selected user.</p>
    </section>
    <section class="panel">
        <h2>Sidebar Sections</h2>
        <table>
            <thead><tr><th scope="col">Section</th><th scope="col">Required</th><th scope="col">Visible</th></tr></thead>
            <tbody>
                {% for section in visible_sections %}
                    <tr>
                        <td>{{ section.label }}</td>
                        <td>{{ section.required }}</td>
                        <td><span class="{{ 'ok' if section.visible else 'bad' }}">{{ 'Yes' if section.visible else 'No' }}</span></td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
""",
        admin_key=ADMIN_KEY,
        allowed_ids=allowed_ids,
        guild_id=guild_id,
        guilds=guild_options_rows,
        role=role,
        role_labels=ROLE_LABELS,
        username=username,
        users=users,
        visible_sections=visible_sections,
    )


@app.route("/admin/settings", methods=["GET", "POST"])
def admin_settings():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()

    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        actor_id, actor_name = web_actor()
        if action in {
            "create_dashboard_user",
            "update_dashboard_user",
            "disable_dashboard_user",
            "merge_dashboard_users",
        }:
            return redirect(url_for(
                "admin_users",
                key=ADMIN_KEY,
                notice="Accounts are managed on the Users page.",
                error=1,
            ))
        if action == "set_bot_nickname":
            config_data = load_config()
            guild_id = request.form.get("guild_id", "").strip()
            guild_config = (config_data.get("guilds") or {}).get(guild_id)
            if not guild_config:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice="Unknown guild for bot nickname.",
                    error=1,
                ))
            if not can_admin_access_guild(guild_id, config_data):
                abort(403)
            if not has_admin_role("owner"):
                abort(403)
            try:
                nickname = normalize_bot_nickname(request.form.get("bot_nickname"))
                update_discord_bot_nickname(guild_id, nickname)
            except ValueError as form_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=str(form_error),
                    error=1,
                    guild_id=guild_id,
                ))
            except HTTPError as discord_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=discord_api_error_message(discord_error),
                    error=1,
                    guild_id=guild_id,
                ))
            except (URLError, TimeoutError, json.JSONDecodeError) as discord_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=f"Discord API request failed: {discord_error}",
                    error=1,
                    guild_id=guild_id,
                ))
            guild_config["bot_nickname"] = nickname
            save_config(config_data)
            message = (
                f"Bot nickname saved for {guild_config.get('guild_name') or guild_id}."
                if nickname
                else f"Bot nickname reset for {guild_config.get('guild_name') or guild_id}."
            )
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    guild_id,
                    "dashboard_set_bot_nickname",
                    actor_id,
                    actor_name,
                    "guild",
                    guild_id,
                    message,
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice=message,
                guild_id=guild_id,
            ))
        if action == "set_global_bot_username":
            if not has_admin_role("bot_owner"):
                abort(403)
            try:
                username = normalize_bot_username(request.form.get("bot_username"))
                update_discord_bot_username(username)
            except ValueError as form_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=str(form_error),
                    error=1,
                ))
            except HTTPError as discord_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=discord_api_error_message(discord_error),
                    error=1,
                ))
            except (URLError, TimeoutError, json.JSONDecodeError) as discord_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=f"Discord API request failed: {discord_error}",
                    error=1,
                ))
            config_data = load_config()
            config_data["bot_username"] = username
            save_config(config_data)
            message = f"Global bot username saved as {username}."
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_set_global_bot_username",
                    actor_id,
                    actor_name,
                    "bot",
                    "@me",
                    message,
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice=message,
            ))
        if action == "set_global_bot_avatar":
            if not has_admin_role("bot_owner"):
                abort(403)
            source = "upload"
            try:
                uploaded = request.files.get("bot_avatar_file")
                if uploaded and uploaded.filename:
                    avatar_data = uploaded.read(BOT_AVATAR_MAX_BYTES + 1)
                    avatar_type = uploaded.mimetype or ""
                else:
                    avatar_data, avatar_type, source = fetch_bot_avatar_url(
                        request.form.get("bot_avatar_url")
                    )
                update_discord_bot_avatar(avatar_data, avatar_type)
            except ValueError as form_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=str(form_error),
                    error=1,
                ))
            except HTTPError as discord_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=discord_api_error_message(discord_error),
                    error=1,
                ))
            except (URLError, TimeoutError, json.JSONDecodeError) as discord_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=f"Discord API request failed: {discord_error}",
                    error=1,
                ))
            config_data = load_config()
            updated_at = datetime.now(timezone.utc).isoformat()
            config_data["bot_avatar_updated_at"] = updated_at
            config_data["bot_avatar_source"] = source
            save_config(config_data)
            message = "Global bot image updated. Discord may take a moment to refresh it everywhere."
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_set_global_bot_avatar",
                    actor_id,
                    actor_name,
                    "bot",
                    "@me",
                    message,
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice=message,
            ))
        if action == "set_notification_route":
            config_data = load_config()
            guild_id = request.form.get("guild_id", "").strip()
            if guild_id not in (config_data.get("guilds") or {}):
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice="Unknown guild for notification route.",
                    error=1,
                ))
            if not can_admin_access_guild(guild_id, config_data):
                abort(403)
            event_key = request.form.get("event_key", "").strip()
            if event_key not in NOTIFICATION_EVENT_LABELS:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice="Unknown notification event.",
                    error=1,
                ))
            try:
                channel_id = nullable_channel_id(request.form.get("channel_id"))
            except ValueError as form_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=str(form_error),
                    error=1,
                ))
            enabled = request.form.get("enabled") == "1"
            if enabled and channel_id is None:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice="Enabled notification routes need a channel ID.",
                    error=1,
                ))
            now = utc_now_iso()
            with database() as connection:
                connection.execute("""
                    INSERT INTO admin_notifications (
                        guild_id, event_key, channel_id, enabled,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(guild_id, event_key) DO UPDATE SET
                        channel_id = excluded.channel_id,
                        enabled = excluded.enabled,
                        updated_at = excluded.updated_at
                """, (
                    guild_id,
                    event_key,
                    str(channel_id) if channel_id is not None else "",
                    1 if enabled else 0,
                    now,
                    now,
                ))
                add_admin_audit_log(
                    connection,
                    guild_id,
                    "dashboard_set_notification_route",
                    actor_id,
                    actor_name,
                    "admin_notification",
                    event_key,
                    (
                        f"Set {NOTIFICATION_EVENT_LABELS[event_key]} route to "
                        f"{channel_id or 'disabled'}."
                    ),
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice="Notification route saved.",
            ))
        if action == "send_test_email":
            if not has_admin_role("admin"):
                abort(403)
            recipient = request.form.get("recipient", "")
            try:
                normalized_recipient = normalize_email(recipient)
                send_sana_email(
                    normalized_recipient,
                    "Sana-Chan test email",
                    "This is a Sana-Chan test email from the dashboard. If you received this, SMTP delivery is working.",
                    related_type="test_email",
                    related_id=actor_name,
                )
                message = f"Test email sent to {normalized_recipient}."
                error_flag = False
            except (RuntimeError, ValueError) as email_error:
                normalized_recipient = recipient
                message = str(email_error)
                error_flag = True
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_send_test_email",
                    actor_id,
                    actor_name,
                    "email",
                    normalized_recipient,
                    message,
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice=message,
                error=1 if error_flag else None,
            ))
        if action == "backup_now":
            label = datetime.now(timezone.utc).strftime("manual-%Y-%m-%d-%H%M%S")
            try:
                backup_path, created, message = create_database_backup(label)
            except (OSError, sqlite3.Error) as backup_error:
                backup_path = None
                created = False
                message = f"Backup failed: {backup_error}"
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "database_backup_manual",
                    actor_id,
                    actor_name,
                    "backup",
                    backup_path.name if backup_path else "",
                    message,
                )
            if not created and message != "Backup already exists.":
                send_admin_notification(
                    "backup_failed",
                    f"Manual dashboard backup failed: `{message}`",
                    throttle_key="dashboard_backup_failed",
                    throttle_seconds=900,
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice=message,
                error=0 if created else 1,
            ))
        if action == "update_limits":
            config_data = load_config()
            limits = config_data.setdefault("limits", {})
            try:
                for field in (
                    "wrong_guess_timeout_seconds",
                    "submission_user_cooldown_seconds",
                    "submission_category_cooldown_seconds",
                    "guess_command_cooldown_seconds",
                    "admin_action_cooldown_seconds",
                    "rate_limit_retention_days",
                    "audit_retention_days",
                    "pending_submission_retention_hours",
                    "media_warning_bytes",
                    "database_warning_bytes",
                    "monthly_submission_limit_per_guild",
                    "active_game_limit_per_guild",
                    "guild_storage_limit_bytes",
                    "offsite_backup_warning_hours",
                    "local_original_retention_days",
                    "thumbnail_max_dimension",
                    "image_compression_quality",
                    "archive_full_history_after_months",
                    "spam_review_threshold",
                    "spam_burst_count",
                    "spam_burst_window_minutes",
                ):
                    value = int(request.form.get(field, "0"))
                    if value < 0:
                        raise ValueError("Limits cannot be negative.")
                    limits[field] = value
                if limits["thumbnail_max_dimension"] and not (
                    160 <= limits["thumbnail_max_dimension"] <= 2048
                ):
                    raise ValueError(
                        "Thumbnail max dimension must be between 160 and 2048."
                    )
                if limits["image_compression_quality"] and not (
                    40 <= limits["image_compression_quality"] <= 95
                ):
                    raise ValueError(
                        "Image compression quality must be between 40 and 95."
                    )
                restore_weekday = request.form.get(
                    "restore_test_weekday",
                    "sunday",
                )
                if restore_weekday not in WEEKDAYS:
                    raise ValueError("Invalid restore test weekday.")
                limits["restore_test_weekday"] = restore_weekday
                limits["restore_test_time_utc"] = validate_time(
                    request.form.get("restore_test_time_utc")
                )
                limits["restore_test_enabled"] = (
                    request.form.get("restore_test_enabled") == "1"
                )
                limits["restore_drill_enabled"] = (
                    request.form.get("restore_drill_enabled") == "1"
                )
                limits["monthly_digest_enabled"] = (
                    request.form.get("monthly_digest_enabled") == "1"
                )
                limits["two_admin_approval_enabled"] = (
                    request.form.get("two_admin_approval_enabled") == "1"
                )
                limits["orphan_media_cleanup_enabled"] = (
                    request.form.get("orphan_media_cleanup_enabled") == "1"
                )
                limits["image_compression_enabled"] = (
                    request.form.get("image_compression_enabled") == "1"
                )
                limits["thumbnail_pregeneration_enabled"] = (
                    request.form.get("thumbnail_pregeneration_enabled") == "1"
                )
                limits["database_maintenance_enabled"] = (
                    request.form.get("database_maintenance_enabled") == "1"
                )
            except ValueError as form_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=str(form_error),
                    error=1,
                ))
            save_config(config_data)
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_update_limits",
                    actor_id,
                    actor_name,
                    "limits",
                    "",
                    "Updated bot limits from dashboard.",
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice="Bot limits saved.",
            ))
        if action in {"update_guild", "save_category", "delete_category"}:
            config_data = load_config()
            guild_id = request.form.get("guild_id", "").strip()
            guild_config = (config_data.get("guilds") or {}).get(guild_id)
            if not guild_config:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice="Unknown guild.",
                    error=1,
                ))
            if not can_admin_access_guild(guild_id, config_data):
                abort(403)
            try:
                if action == "update_guild":
                    brand_accent = (
                        request.form.get("brand_accent", "#7c9cff").strip()
                        or "#7c9cff"
                    )
                    if not re.match(r"^#[0-9A-Fa-f]{6}$", brand_accent):
                        raise ValueError(
                            "Brand accent must be a hex color like #7c9cff."
                        )
                    guild_config["brand_name"] = request.form.get(
                        "brand_name",
                        "",
                    ).strip()[:80]
                    guild_config["brand_accent"] = brand_accent
                    guild_config["brand_logo_url"] = request.form.get(
                        "brand_logo_url",
                        "",
                    ).strip()[:200]
                    guild_config["timezone"] = request.form.get(
                        "timezone",
                        "UTC",
                    ).strip() or "UTC"
                    guild_config["submit_channel"] = nullable_channel_id(
                        request.form.get("submit_channel")
                    )
                    guild_config["daily_top_channel"] = nullable_channel_id(
                        request.form.get("weekly_channel")
                    )
                    guild_config["daily_top_time_utc"] = validate_time(
                        request.form.get("weekly_time")
                    )
                    weekday = request.form.get("weekly_top_day", "sunday")
                    if weekday not in WEEKDAYS:
                        raise ValueError("Invalid weekly day.")
                    guild_config["weekly_top_day"] = weekday
                    guild_config["approval_enabled"] = (
                        request.form.get("approval_enabled") == "1"
                    )
                    guild_config["approval_channel"] = nullable_channel_id(
                        request.form.get("approval_channel")
                    )
                    guild_config["emergency_paused"] = (
                        request.form.get("emergency_paused") == "1"
                    )
                    guild_config["emergency_reason"] = request.form.get(
                        "emergency_reason",
                        "",
                    ).strip()[:300]
                    if not guild_config["emergency_paused"]:
                        guild_config["emergency_reason"] = ""
                    guild_config["game_summary_channel"] = nullable_channel_id(
                        request.form.get("game_summary_channel")
                    )
                    guild_config["error_channel"] = nullable_channel_id(
                        request.form.get("error_channel")
                    )
                    guild_config["admin_role_ids"] = role_id_list(
                        request.form.get("admin_role_ids")
                    )
                    guild_config["public_stats_enabled"] = (
                        request.form.get("public_stats_enabled") == "1"
                    )
                    backup_remote = request.form.get(
                        "external_backup_remote",
                        "",
                    ).strip()[:300]
                    if any(character in backup_remote for character in "\r\n"):
                        raise ValueError(
                            "External backup remote cannot contain line breaks."
                        )
                    backup_public_base = request.form.get(
                        "external_backup_public_base_url",
                        "",
                    ).strip().rstrip("/")[:300]
                    if backup_public_base and not backup_public_base.startswith(
                        ("https://", "http://")
                    ):
                        raise ValueError(
                            "External backup public media URL must start with http:// or https://."
                        )
                    include_media = (
                        request.form.get("external_backup_include_media") == "1"
                    )
                    delete_local_media = (
                        request.form.get(
                            "external_backup_delete_local_media_after_success"
                        ) == "1"
                    )
                    if delete_local_media and not include_media:
                        raise ValueError(
                            "Local media cleanup requires media backup to be enabled."
                        )
                    backup_enabled = (
                        request.form.get("external_backup_enabled") == "1"
                    )
                    if backup_enabled and not backup_remote:
                        raise ValueError(
                            "External backup remote is required when backups are enabled."
                        )
                    existing_backup = guild_config.get("external_backup") or {}
                    guild_config["external_backup"] = {
                        **DEFAULT_GUILD_FIELDS["external_backup"],
                        **existing_backup,
                        "enabled": backup_enabled,
                        "provider": "rclone",
                        "remote": backup_remote,
                        "public_base_url": backup_public_base,
                        "include_media": include_media,
                        "include_database_export": (
                            request.form.get(
                                "external_backup_include_database_export"
                            ) == "1"
                        ),
                        "zip_backups": (
                            request.form.get("external_backup_zip_backups") == "1"
                        ),
                        "delete_local_media_after_success": delete_local_media,
                    }
                    guild_limits = guild_config.setdefault("limits", {})
                    for field, form_name in (
                        ("max_file_bytes", "guild_max_file_bytes"),
                        ("max_total_bytes", "guild_max_total_bytes"),
                        ("monthly_submission_limit", "guild_monthly_submission_limit"),
                        ("active_game_limit", "guild_active_game_limit"),
                        ("storage_limit_bytes", "guild_storage_limit_bytes"),
                    ):
                        value = int(request.form.get(form_name, "0") or 0)
                        if value < 0:
                            raise ValueError("Guild limits cannot be negative.")
                        guild_limits[field] = value
                    media_types = [
                        item.strip().casefold()
                        for item in request.form.get(
                            "allowed_media_types",
                            "image,video,audio",
                        ).split(",")
                        if item.strip()
                    ]
                    invalid_types = sorted(
                        set(media_types) - {"image", "video", "audio"}
                    )
                    if invalid_types:
                        raise ValueError(
                            "Allowed media types can only include image, video, and audio."
                        )
                    new_user_days = int(request.form.get("new_user_days", "7") or 7)
                    if new_user_days < 0 or new_user_days > 365:
                        raise ValueError("New-user days must be 0-365.")
                    spam_burst_count = int(
                        request.form.get("spam_burst_count", "5") or 0
                    )
                    spam_burst_window = int(
                        request.form.get("spam_burst_window_minutes", "10") or 0
                    )
                    spam_review_threshold = int(
                        request.form.get("spam_review_threshold", "40") or 0
                    )
                    if spam_burst_count < 0 or spam_burst_count > 100:
                        raise ValueError("Spam burst count must be 0-100.")
                    if spam_burst_window < 0 or spam_burst_window > 1440:
                        raise ValueError("Spam burst window must be 0-1440 minutes.")
                    if spam_review_threshold < 0 or spam_review_threshold > 1000:
                        raise ValueError("Spam review threshold must be 0-1000.")
                    moderation_config = guild_config.setdefault("moderation", {})
                    moderation_config.update({
                        "blocked_words": [
                            item.strip()
                            for item in request.form.get("blocked_words", "").split(",")
                            if item.strip()
                        ][:100],
                        "allowed_media_types": media_types or ["image", "video", "audio"],
                        "require_approval_for_new_users": (
                            request.form.get("require_approval_for_new_users") == "1"
                        ),
                        "new_user_days": new_user_days,
                        "spoiler_requires_approval": (
                            request.form.get("spoiler_requires_approval") == "1"
                        ),
                        "duplicate_requires_approval": (
                            request.form.get("duplicate_requires_approval") == "1"
                        ),
                        "spam_burst_count": spam_burst_count,
                        "spam_burst_window_minutes": spam_burst_window,
                        "spam_review_threshold": spam_review_threshold,
                    })
                    reuse_days = int(request.form.get("reuse_cooldown_days", "30") or 0)
                    auto_hint = int(request.form.get("default_auto_hint_minutes", "0") or 0)
                    if reuse_days < 0 or reuse_days > 3650:
                        raise ValueError("Reuse cooldown must be 0-3650 days.")
                    if auto_hint < 0 or auto_hint > 1440:
                        raise ValueError("Auto-hint minutes must be 0-1440.")
                    guild_config["game_settings"] = {
                        "reuse_cooldown_days": reuse_days,
                        "default_auto_hint_minutes": auto_hint,
                        "default_difficulty": request.form.get(
                            "default_difficulty",
                            "normal",
                        ).strip()[:40] or "normal",
                    }
                    # Services are switched on and off on the Services page.
                    message = "Guild settings saved."
                elif action == "save_category":
                    category = clean_category_name(request.form.get("category"))
                    channel_id = nullable_channel_id(
                        request.form.get("channel_id")
                    )
                    if not category or channel_id is None:
                        raise ValueError("Category and channel ID are required.")
                    guild_config.setdefault("categories", {})[category] = channel_id
                    message = f"Category {category} saved."
                else:
                    category = clean_category_name(request.form.get("category"))
                    guild_config.setdefault("categories", {}).pop(category, None)
                    message = f"Category {category} deleted."
            except ValueError as form_error:
                return redirect(url_for(
                    "admin_settings",
                    key=ADMIN_KEY,
                    notice=str(form_error),
                    error=1,
                ))

            save_config(config_data)
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    guild_id,
                    f"dashboard_{action}",
                    actor_id,
                    actor_name,
                    "guild",
                    guild_id,
                    message,
                )
            return redirect(url_for(
                "admin_settings",
                key=ADMIN_KEY,
                notice=message,
            ))

    config_data = load_config()
    limits = config_data.get("limits", {})
    warnings = security_warnings() + storage_warnings(config_data)
    guilds = []
    allowed_settings_ids = {option["id"] for option in guild_options(config_data)}
    for guild_id, guild_config in sorted(
        (config_data.get("guilds") or {}).items()
    ):
        if str(guild_id) not in allowed_settings_ids:
            continue
        features = guild_config.get("features") or {}
        guild_limits = guild_config.get("limits") or {}
        moderation = guild_config.get("moderation") or {}
        game_settings = guild_config.get("game_settings") or {}
        external_backup = {
            **DEFAULT_GUILD_FIELDS["external_backup"],
            **(guild_config.get("external_backup") or {}),
        }
        guilds.append({
            "id": guild_id,
            "name": (
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or f"Discord {guild_id}"
            ),
            "guild_name": guild_config.get("guild_name") or f"Discord {guild_id}",
            "brand_name": guild_config.get("brand_name") or "",
            "brand_accent": guild_config.get("brand_accent") or "#7c9cff",
            "brand_logo_url": guild_config.get("brand_logo_url") or "",
            "bot_nickname": guild_config.get("bot_nickname") or "",
            "submit_channel": guild_config.get("submit_channel"),
            "daily_top_channel": guild_config.get("daily_top_channel"),
            "daily_top_time_utc": guild_config.get(
                "daily_top_time_utc",
                "00:00",
            ),
            "weekly_top_day": guild_config.get("weekly_top_day", "sunday").title(),
            "weekly_top_day_lower": guild_config.get("weekly_top_day", "sunday"),
            "timezone": guild_config.get("timezone", "UTC"),
            "approval_enabled": guild_config.get("approval_enabled", False),
            "approval_channel": guild_config.get("approval_channel"),
            "emergency_paused": guild_config.get("emergency_paused", False),
            "emergency_reason": guild_config.get("emergency_reason") or "",
            "limits": {
                **DEFAULT_GUILD_FIELDS["limits"],
                **guild_limits,
            },
            "moderation": {
                **DEFAULT_GUILD_FIELDS["moderation"],
                **moderation,
            },
            "game_settings": {
                **DEFAULT_GUILD_FIELDS["game_settings"],
                **game_settings,
            },
            "public_stats_enabled": guild_config.get("public_stats_enabled", True),
            "external_backup": external_backup,
            "game_summary_channel": guild_config.get("game_summary_channel"),
            "error_channel": guild_config.get("error_channel"),
            "admin_role_ids": " ".join(
                str(role_id)
                for role_id in guild_config.get("admin_role_ids", [])
            ),
            "categories": sorted(
                (guild_config.get("categories") or {}).items()
            ),
            "features": [
                {
                    "key": key,
                    "label": label,
                    "enabled": features.get(key, DEFAULT_FEATURES[key]),
                }
                for key, label in FEATURE_LABELS.items()
            ],
        })

    requested_settings_guild_id = request.args.get("guild_id", "").strip()
    if requested_settings_guild_id not in allowed_settings_ids:
        requested_settings_guild_id = guilds[0]["id"] if guilds else ""
    selected_bot_nickname = ""
    for guild in guilds:
        if guild["id"] == requested_settings_guild_id:
            selected_bot_nickname = guild.get("bot_nickname") or ""
            break
    selected_settings_role = current_admin_role()
    if selected_settings_role != "bot_owner" and requested_settings_guild_id:
        selected_settings_role = normalize_role(
            dashboard_user_server_access_map(current_admin_username()).get(
                requested_settings_guild_id,
                selected_settings_role,
            )
        )
    can_manage_selected_bot_identity = (
        ROLE_LEVELS[selected_settings_role] >= ROLE_LEVELS["owner"]
    )

    scope_sql, scope_params = guild_id_filter("guild_id", allowed_settings_ids)
    with closing(connect_db()) as connection:
        stats = {
            "submissions": connection.execute(
                f"SELECT COUNT(*) FROM submissions WHERE {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "active_games": connection.execute(f"""
                SELECT COUNT(*)
                FROM guess_games
                WHERE status = 'active'
                  AND {scope_sql}
            """, scope_params).fetchone()[0],
            "audit_entries": connection.execute(f"""
                SELECT
                    (SELECT COUNT(*) FROM admin_audit_log WHERE {scope_sql})
                    + (SELECT COUNT(*) FROM moderation_history WHERE {scope_sql})
            """, scope_params + scope_params).fetchone()[0],
            "rate_limit_events": connection.execute(f"""
                SELECT COUNT(*)
                FROM rate_limit_events
                WHERE {scope_sql}
            """, scope_params).fetchone()[0],
            "media_size": format_bytes(media_directory_size()),
        }
        active_games = connection.execute(f"""
            SELECT id, guild_id, channel_id, starter_username,
                   media_name, started_at
            FROM guess_games
            WHERE status = 'active'
              AND {scope_sql}
            ORDER BY started_at DESC, id DESC
        """, scope_params).fetchall()

    db_size = format_bytes(DB_FILE.stat().st_size) if DB_FILE.exists() else "0 B"
    return render_template_string(
        SETTINGS_HTML,
        active_games=active_games,
        admin_key=ADMIN_KEY,
        backups=recent_database_backups(),
        admin_role_choices=ADMIN_ROLE_CHOICES,
        can_manage_bot_identity=can_manage_selected_bot_identity,
        can_manage_global_bot_username=has_admin_role("bot_owner"),
        can_manage_users=has_admin_role("admin"),
        can_merge_users=has_admin_role("admin"),
        csrf_token=get_csrf_token(),
        current_admin_role=current_admin_role(),
        current_admin_username=current_admin_username(),
        dashboard_users=dashboard_users() if has_admin_role("admin") else [],
        db_file=DB_FILE,
        db_size=db_size,
        error=error,
        email_status=smtp_email_status(),
        global_bot_username=config_data.get("bot_username") or "",
        guilds=guilds,
        limits=limits,
        notice=notice,
        notification_event_labels=NOTIFICATION_EVENT_LABELS,
        notification_routes=notification_routes(config_data),
        parse_guild_scope=parse_guild_scope,
        role_labels=ROLE_LABELS,
        security_warnings=warnings,
        selected_bot_nickname=selected_bot_nickname,
        selected_settings_guild_id=requested_settings_guild_id,
        stats=stats,
        weekdays=WEEKDAYS,
    )


@app.route("/admin/optimization", methods=["GET", "POST"])
def admin_optimization():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    actor_id, actor_name = web_actor()

    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        try:
            if action == "apply_performance_preset":
                label = apply_performance_preset(
                    request.form.get("preset", ""),
                    actor_id,
                    actor_name,
                )
                clear_runtime_caches()
                return redirect(url_for(
                    "admin_optimization",
                    key=ADMIN_KEY,
                    notice=f"Applied {label} performance preset.",
                ))
            if action == "apply_notification_preset":
                label, enabled, disabled, skipped = apply_notification_preset(
                    request.form.get("preset", ""),
                    request.form.get("guild_id", ""),
                    request.form.get("channel_id", ""),
                    actor_id,
                    actor_name,
                )
                return redirect(url_for(
                    "admin_optimization",
                    key=ADMIN_KEY,
                    notice=(
                        f"Applied {label} notification preset: {enabled} "
                        f"enabled, {disabled} disabled, {skipped} skipped."
                    ),
                ))
            if action == "clear_caches":
                clear_runtime_caches()
                return redirect(url_for(
                    "admin_optimization",
                    key=ADMIN_KEY,
                    notice="Runtime caches cleared.",
                ))
            queue_actions = {
                "optimization_suite",
                "generate_thumbnails",
                "rebuild_media_fingerprints",
                "optimize_database",
            }
            if action in queue_actions:
                payload = {"limit": 10000} if action == "rebuild_media_fingerprints" else {}
                job_id = queue_background_job(
                    action,
                    payload=payload,
                    actor_id=actor_id,
                    actor_name=actor_name,
                )
                return redirect(url_for(
                    "admin_optimization",
                    key=ADMIN_KEY,
                    notice=f"Queued {background_job_label(action)} as job #{job_id}.",
                ))
        except ValueError as form_error:
            return redirect(url_for(
                "admin_optimization",
                key=ADMIN_KEY,
                notice=str(form_error),
                error=1,
            ))

    config_data = load_config()
    guilds = guild_options(config_data)
    return render_template_string(
        OPTIMIZATION_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        guilds=guilds,
        metrics=optimization_metrics(config_data),
        notice=notice,
        notification_presets=NOTIFICATION_PRESETS,
        performance_presets=PERFORMANCE_PRESETS,
    )


@app.route("/admin/maintenance", methods=["GET", "POST"])
def admin_maintenance():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    actor_id, actor_name = web_actor()

    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        if action == "backup_now":
            label = datetime.now(timezone.utc).strftime("manual-%Y-%m-%d-%H%M%S")
            try:
                backup_path, created, message = create_database_backup(label)
            except (OSError, sqlite3.Error) as backup_error:
                backup_path = None
                created = False
                message = f"Backup failed: {backup_error}"
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "maintenance_backup_manual",
                    actor_id,
                    actor_name,
                    "backup",
                    backup_path.name if backup_path else "",
                    message,
                )
            if not created and message != "Backup already exists.":
                send_admin_notification(
                    "backup_failed",
                    f"Manual maintenance backup failed: `{message}`",
                    throttle_key="maintenance_backup_failed",
                    throttle_seconds=900,
                )
            return redirect(url_for(
                "admin_maintenance",
                key=ADMIN_KEY,
                notice=message,
                error=0 if created else 1,
            ))
        if action == "restore_test":
            try:
                passed, backup_path, message = run_manual_restore_test()
            except (OSError, sqlite3.Error) as restore_error:
                passed = False
                backup_path = None
                message = f"Restore test failed: {restore_error}"
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "maintenance_restore_test",
                    actor_id,
                    actor_name,
                    "backup",
                    backup_path.name if backup_path else "",
                    message,
                )
            if not passed:
                send_admin_notification(
                    "restore_test_failed",
                    f"Manual restore test failed: `{message}`",
                    throttle_key="maintenance_restore_test_failed",
                    throttle_seconds=900,
                )
            return redirect(url_for(
                "admin_maintenance",
                key=ADMIN_KEY,
                notice=message,
                error=0 if passed else 1,
            ))
        if action == "restore_config":
            try:
                backup_path, restored, message = restore_latest_config_backup()
            except OSError as restore_error:
                backup_path = None
                restored = False
                message = f"Config restore failed: {restore_error}"
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "maintenance_restore_config",
                    actor_id,
                    actor_name,
                    "config_backup",
                    backup_path.name if backup_path else "",
                    message,
                )
            return redirect(url_for(
                "admin_maintenance",
                key=ADMIN_KEY,
                notice=message,
                error=0 if restored else 1,
            ))
        if action in {"archive_history", "archive_history_delete"}:
            delete_exported = action == "archive_history_delete"
            job_id = queue_background_job(
                "archive_history",
                payload={"delete_exported": delete_exported},
                actor_id=actor_id,
                actor_name=actor_name,
            )
            message = f"Queued history archive as background job #{job_id}."
            return redirect(url_for(
                "admin_maintenance",
                key=ADMIN_KEY,
                notice=message,
                error=0,
            ))
        if action == "rollback_latest_snapshot":
            if two_admin_approval_enabled(load_config()):
                return approval_required_redirect(
                    "rollback_latest_snapshot",
                    "deploy_snapshot",
                    "latest",
                    {},
                    actor_id,
                    actor_name,
                    endpoint="admin_maintenance",
                )
            job_id = queue_background_job(
                "rollback_latest_snapshot",
                actor_id=actor_id,
                actor_name=actor_name,
            )
            return redirect(url_for(
                "admin_maintenance",
                key=ADMIN_KEY,
                notice=(
                    f"Queued rollback to the latest deploy snapshot as "
                    f"background job #{job_id}. Watch the Jobs page; the "
                    "dashboard may briefly restart if rollback succeeds."
                ),
                error=0,
            ))
        if action == "optimize_database":
            job_id = queue_background_job(
                "optimize_database",
                actor_id=actor_id,
                actor_name=actor_name,
            )
            return redirect(url_for(
                "admin_maintenance",
                key=ADMIN_KEY,
                notice=f"Queued database optimize as background job #{job_id}.",
                error=0,
            ))

    media_stats = media_directory_stats()
    config_data = load_config()
    uptime_seconds = int(
        (datetime.now(timezone.utc) - APP_STARTED_AT).total_seconds()
    )
    days, remainder = divmod(uptime_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes = remainder // 60

    with closing(connect_db()) as connection:
        restore_runs = connection.execute("""
            SELECT run_key, backup_name, status, details, created_at
            FROM restore_test_runs
            ORDER BY created_at DESC
            LIMIT 10
        """).fetchall()

    bot_status = read_bot_status()
    maybe_notify_stale_bot(bot_status)
    allowed_guild_ids = current_admin_allowed_guild_ids(config_data)
    guild_backup_rows = []
    for guild_id, guild_config in sorted((config_data.get("guilds") or {}).items()):
        if allowed_guild_ids is not None and str(guild_id) not in allowed_guild_ids:
            continue
        backup = {
            **DEFAULT_GUILD_FIELDS["external_backup"],
            **(guild_config.get("external_backup") or {}),
        }
        if not (
            backup.get("enabled")
            or backup.get("remote")
            or backup.get("last_status")
            or backup.get("public_base_url")
        ):
            continue
        guild_backup_rows.append({
            "guild_id": guild_id,
            "name": (
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or f"Discord {guild_id}"
            ),
            **backup,
        })

    return render_template_string(
        MAINTENANCE_HTML,
        admin_key=ADMIN_KEY,
        bot_status=bot_status,
        backups=recent_database_backups(),
        cache_entries=len(PUBLIC_PAGE_CACHE),
        config_backups=recent_config_backups(),
        csrf_token=get_csrf_token(),
        dashboard_instance_id=DASHBOARD_INSTANCE_ID,
        db_file=DB_FILE,
        db_size=format_bytes(DB_FILE.stat().st_size) if DB_FILE.exists() else "0 B",
        error=error,
        guild_backup_rows=guild_backup_rows,
        media_files=media_stats["files"],
        media_size=format_bytes(media_stats["bytes"]),
        notice=notice,
        offsite_backup=config_data.get("offsite_backup") or {},
        release=os.getenv("SDAC_RELEASE") or "development",
        release_status=release_status(),
        restore_runs=restore_runs,
        server_name=os.getenv("SDAC_SERVER_NAME") or "local",
        started_at=APP_STARTED_AT.strftime("%Y-%m-%d %H:%M UTC"),
        storage_forecasts=storage_forecast_rows(config_data),
        uptime=f"{days}d {hours}h {minutes}m",
        warnings=security_warnings() + storage_warnings(config_data),
    )


@app.route("/admin/media", methods=["GET", "POST"])
def admin_media_cleanup():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    actor_id, actor_name = web_actor()
    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        config_data = load_config()
        if action == "delete_orphans":
            if two_admin_approval_enabled(config_data):
                return approval_required_redirect(
                    "delete_orphans",
                    "media",
                    "orphans",
                    {},
                    actor_id,
                    actor_name,
                    endpoint="admin_media_cleanup",
                )
            deleted = delete_orphaned_media_files()
            with database() as connection:
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_delete_orphaned_media",
                    actor_id,
                    actor_name,
                    "media",
                    "",
                    f"Deleted {deleted} orphaned media file(s).",
                )
            return redirect(url_for(
                "admin_media_cleanup",
                key=ADMIN_KEY,
                notice=f"Deleted {deleted} orphaned media file(s).",
            ))
        if action == "generate_thumbnails":
            job_id = queue_background_job(
                "generate_thumbnails",
                actor_id=actor_id,
                actor_name=actor_name,
            )
            return redirect(url_for(
                "admin_media_cleanup",
                key=ADMIN_KEY,
                notice=f"Queued thumbnail generation as job #{job_id}.",
            ))
        if action == "rebuild_media_fingerprints":
            job_id = queue_background_job(
                "rebuild_media_fingerprints",
                payload={"limit": 10000},
                actor_id=actor_id,
                actor_name=actor_name,
            )
            return redirect(url_for(
                "admin_media_cleanup",
                key=ADMIN_KEY,
                notice=f"Queued media fingerprint rebuild as job #{job_id}.",
            ))
        if action in {"prune_backed_up_originals", "prune_guild_originals"}:
            guild_id = (
                request.form.get("guild_id", "").strip()
                if action == "prune_guild_originals"
                else None
            )
            if two_admin_approval_enabled(config_data):
                return approval_required_redirect(
                    "prune_backed_up_originals",
                    "guild",
                    guild_id or "all",
                    {"guild_id": guild_id},
                    actor_id,
                    actor_name,
                    guild_id=guild_id,
                    endpoint="admin_media_cleanup",
                )
            job_id = queue_background_job(
                "prune_backed_up_originals",
                guild_id=guild_id,
                payload={"guild_id": guild_id},
                actor_id=actor_id,
                actor_name=actor_name,
            )
            return redirect(url_for(
                "admin_media_cleanup",
                key=ADMIN_KEY,
                notice=f"Queued backed-up original pruning as job #{job_id}.",
            ))
        if action == "restore_guild_media":
            guild_id = request.form.get("guild_id", "").strip()
            job_id = queue_background_job(
                "restore_guild_media",
                guild_id=guild_id,
                payload={"guild_id": guild_id},
                actor_id=actor_id,
                actor_name=actor_name,
            )
            return redirect(url_for(
                "admin_media_cleanup",
                key=ADMIN_KEY,
                notice=f"Queued media restore as job #{job_id}.",
            ))
        if action in {"restore_quarantine", "delete_quarantine"}:
            quarantine_id = int(request.form.get("quarantine_id", "0") or 0)
            ok, message = resolve_quarantine_item(
                quarantine_id,
                "restore" if action == "restore_quarantine" else "delete",
                actor_id,
                actor_name,
            )
            return redirect(url_for(
                "admin_media_cleanup",
                key=ADMIN_KEY,
                notice=message,
                error=0 if ok else 1,
            ))

    config_data = load_config()
    return render_template_string(
        MEDIA_CLEANUP_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        guild_storage_rows=guild_storage_rows(config_data),
        notice=notice,
        quarantine_items=quarantine_items(),
        report=media_cleanup_report(),
    )


@app.route("/admin/jobs")
def admin_jobs():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    resume_queued_background_jobs()
    config_data = load_config()
    options = guild_options(config_data)
    selected_server_id = selected_guild_id(options)
    return render_template_string(
        JOBS_HTML,
        admin_key=ADMIN_KEY,
        jobs=recent_background_jobs(
            limit=75,
            guild_id=selected_server_id,
        ),
    )


@app.route("/admin/install-doctor")
def admin_install_doctor():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    return render_template_string(
        INSTALL_DOCTOR_HTML,
        admin_key=ADMIN_KEY,
        report=install_doctor_report(),
    )


@app.route("/admin/approvals", methods=["GET", "POST"])
def admin_approvals():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    selected_status = request.args.get("status", "pending").strip() or "pending"
    if selected_status not in {"pending", "complete", "denied", "failed", "all"}:
        selected_status = "pending"
    actor_id, actor_name = web_actor()
    if request.method == "POST":
        require_csrf_token()
        action_id = int(request.form.get("action_id", "0") or 0)
        decision = request.form.get("decision", "approve")
        if decision not in {"approve", "deny"}:
            abort(400)
        ok, message = resolve_pending_admin_action(
            action_id,
            decision,
            actor_id,
            actor_name,
        )
        return redirect(url_for(
            "admin_approvals",
            key=ADMIN_KEY,
            status=selected_status,
            notice=message,
            error=0 if ok else 1,
        ))
    return render_template_string(
        APPROVALS_HTML,
        actions=pending_admin_action_rows(selected_status),
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        notice=notice,
        selected_status=selected_status,
    )


@app.route("/admin/privacy", methods=["GET", "POST"])
def admin_privacy():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()
    options = guild_options(config_data)
    valid_guild_ids = {option["id"] for option in options}
    actor_id, actor_name = web_actor()

    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        guild_id = request.form.get("guild_id", "").strip()
        user_id = request.form.get("user_id", "").strip()
        if action == "purge_server":
            if not has_admin_role("owner"):
                abort(403)
            if guild_id not in valid_guild_ids:
                abort(400)
            if request.form.get("confirm_purge", "").strip() != "PURGE SERVER":
                return redirect(url_for(
                    "admin_privacy",
                    key=ADMIN_KEY,
                    notice="Type PURGE SERVER before purging server data.",
                    error=1,
                ))
            details = purge_server_public_data(guild_id, actor_id, actor_name)
            return redirect(url_for(
                "admin_privacy",
                key=ADMIN_KEY,
                notice=(
                    f"Purged {details['submissions_deleted']} submission(s) "
                    f"and {details['non_admin_users_deleted']} non-admin user(s)."
                ),
            ))
        if guild_id not in valid_guild_ids or not user_id:
            abort(400)
        if action == "export":
            payload = user_privacy_export_payload(guild_id, user_id)
            with database() as connection:
                connection.execute("""
                    INSERT INTO privacy_actions (
                        guild_id, user_id, action, actor_user_id,
                        actor_username, details_json, created_at
                    )
                    VALUES (?, ?, 'export_user_data', ?, ?, ?, ?)
                """, (
                    guild_id,
                    user_id,
                    actor_id,
                    actor_name,
                    json.dumps({
                        "submissions": len(payload["submissions"]),
                        "guess_points": len(payload["guess_points"]),
                    }, separators=(",", ":")),
                    utc_now_iso(),
                ))
                add_admin_audit_log(
                    connection,
                    guild_id,
                    "privacy_export_user_data",
                    actor_id,
                    actor_name,
                    "user",
                    user_id,
                    "Exported user privacy data.",
                )
            return Response(
                json.dumps(payload, indent=2),
                mimetype="application/json",
                headers={
                    "Content-Disposition": (
                        f"attachment; filename=sdac-user-{guild_id}-{user_id}.json"
                    )
                },
            )
        if action == "delete":
            if request.form.get("confirm_delete", "").strip() != "DELETE":
                return redirect(url_for(
                    "admin_privacy",
                    key=ADMIN_KEY,
                    notice="Type DELETE before deleting user data.",
                    error=1,
                ))
            if two_admin_approval_enabled(config_data):
                return approval_required_redirect(
                    "privacy_delete_user_data",
                    "user",
                    user_id,
                    {"guild_id": guild_id, "user_id": user_id},
                    actor_id,
                    actor_name,
                    guild_id=guild_id,
                    endpoint="admin_privacy",
                )
            details = delete_user_privacy_data(
                guild_id,
                user_id,
                actor_id,
                actor_name,
            )
            return redirect(url_for(
                "admin_privacy",
                key=ADMIN_KEY,
                notice=(
                    f"Deleted {details['submissions_deleted']} submission(s) "
                    f"and {details['discord_messages_deleted']} Discord message(s)."
                ),
            ))

    with closing(connect_db()) as connection:
        actions = connection.execute("""
            SELECT *
            FROM privacy_actions
            ORDER BY created_at DESC, id DESC
            LIMIT 50
        """).fetchall()
        privacy_requests = connection.execute(
            "SELECT * FROM privacy_requests ORDER BY created_at DESC,id DESC LIMIT 100"
        ).fetchall()
    return render_template_string(
        PRIVACY_HTML,
        actions=actions,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        guild_options=options,
        can_purge_server=has_admin_role("owner"),
        privacy_requests=privacy_requests,
        notice=notice,
    )


@app.get("/admin/guild/<guild_id>/config.json")
def admin_export_guild_config(guild_id):
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    config_data = load_config()
    if not can_admin_access_guild(guild_id, config_data):
        abort(403)
    payload = exportable_guild_config(config_data, guild_id)
    return Response(
        json.dumps(payload, indent=2),
        mimetype="application/json",
        headers={
            "Content-Disposition": (
                f"attachment; filename=sdac-guild-config-{guild_id}.json"
            )
        },
    )


@app.post("/admin/guild-config/import")
def admin_import_guild_config():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    require_csrf_token()
    guild_id = request.form.get("guild_id", "").strip()
    if not guild_id:
        abort(400)
    config_data = load_config()
    if not can_admin_access_guild(guild_id, config_data):
        abort(403)
    raw_config = request.form.get("config_json", "").strip()
    try:
        payload = json.loads(raw_config)
        guild_config = normalize_imported_guild_config(payload)
    except (TypeError, ValueError, json.JSONDecodeError) as import_error:
        return redirect(url_for(
            "admin_settings",
            key=ADMIN_KEY,
            notice=f"Config import failed: {import_error}",
            error=1,
        ))
    if request.form.get("confirm_import") != "1":
        current_config = (config_data.get("guilds") or {}).get(str(guild_id)) or {}
        guild_names = {
            option["id"]: option["name"]
            for option in guild_options(config_data)
        }
        normalized_json = json.dumps({
            "format": "sdac-guild-config-v1",
            "guild_id": payload.get("guild_id") or guild_id,
            "guild_config": guild_config,
        }, indent=2, sort_keys=True)
        return render_template_string(
            CONFIG_DIFF_HTML,
            admin_key=ADMIN_KEY,
            csrf_token=get_csrf_token(),
            diff_rows=guild_config_diff(current_config, guild_config),
            guild_id=str(guild_id),
            guild_name=guild_names.get(str(guild_id), f"Discord {guild_id}"),
            normalized_json=normalized_json,
            source_guild_id=payload.get("guild_id") or "",
        )
    actor_id, actor_name = web_actor()
    config_data.setdefault("guilds", {})[str(guild_id)] = guild_config
    save_config(config_data)
    with database() as connection:
        add_admin_audit_log(
            connection,
            guild_id,
            "import_guild_config",
            actor_id,
            actor_name,
            "guild_config",
            guild_id,
            "Imported guild configuration from dashboard.",
        )
    return redirect(url_for(
        "admin_settings",
        key=ADMIN_KEY,
        notice=f"Imported config for guild {guild_id}.",
    ))


@app.route("/admin/analytics")
def admin_analytics():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    config_data = load_config()
    options = guild_options(config_data)
    selected_server_id = selected_guild_id(options)
    allowed_ids = (
        {selected_server_id}
        if selected_server_id
        else current_admin_allowed_guild_ids(config_data)
    )
    scope_sql, scope_params = guild_id_filter("guild_id", allowed_ids)
    with closing(connect_db()) as connection:
        totals = {
            "Submissions": connection.execute(
                f"SELECT COUNT(*) FROM submissions WHERE {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "Posted Submissions": connection.execute(
                f"SELECT COUNT(*) FROM submissions WHERE status = 'posted' AND {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "Active Games": connection.execute(
                f"SELECT COUNT(*) FROM guess_games WHERE status = 'active' AND {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "Recorded Answers": connection.execute(
                f"SELECT COUNT(*) FROM guess_answer_history WHERE {scope_sql}",
                scope_params,
            ).fetchone()[0],
        }
        quote_status_rows = connection.execute(
            f"""
            SELECT status, COUNT(*) AS count
            FROM community_quotes
            WHERE {scope_sql}
            GROUP BY status
            """,
            scope_params,
        ).fetchall()
        quote_counts = {row["status"]: int(row["count"]) for row in quote_status_rows}
        totals["Quotes Pending"] = quote_counts.get("pending", 0)
        totals["Quotes Approved"] = quote_counts.get("approved", 0)
        totals["Quotes Rejected"] = quote_counts.get("rejected", 0)
        totals["Daily Quotes Posted"] = connection.execute(
            f"SELECT COUNT(*) FROM community_quote_daily_runs WHERE {scope_sql}",
            scope_params,
        ).fetchone()[0]
        reviewed_quotes = connection.execute(
            f"""
            SELECT created_at, reviewed_at
            FROM community_quotes
            WHERE reviewed_at != '' AND {scope_sql}
            """,
            scope_params,
        ).fetchall()
        review_hours = []
        for quote_row in reviewed_quotes:
            try:
                elapsed = datetime.fromisoformat(quote_row["reviewed_at"]) - datetime.fromisoformat(quote_row["created_at"])
                review_hours.append(max(0.0, elapsed.total_seconds() / 3600))
            except (TypeError, ValueError):
                continue
        review_hours.sort()
        if review_hours:
            middle = len(review_hours) // 2
            median_hours = review_hours[middle] if len(review_hours) % 2 else (review_hours[middle - 1] + review_hours[middle]) / 2
            totals["Median Quote Review"] = f"{median_hours:.1f} hours"
        else:
            totals["Median Quote Review"] = "No reviewed quotes"
        submissions_by_month = connection.execute(f"""
            SELECT substr(COALESCE(created_at, submitted_at, ''), 1, 7) AS month,
                   COUNT(*) AS count
            FROM submissions
            WHERE {scope_sql}
            GROUP BY month
            ORDER BY month DESC
            LIMIT 12
        """, scope_params).fetchall()
        top_categories = connection.execute(f"""
            SELECT category, COUNT(*) AS count
            FROM submissions
            WHERE {scope_sql}
            GROUP BY category
            ORDER BY count DESC, category ASC
            LIMIT 10
        """, scope_params).fetchall()
        top_submitters = connection.execute(f"""
            SELECT username, COUNT(*) AS count
            FROM submissions
            WHERE {scope_sql}
            GROUP BY user_id, username
            ORDER BY count DESC, username ASC
            LIMIT 10
        """, scope_params).fetchall()
        answer_history = connection.execute(f"""
            SELECT answer_display, category, source, created_at
            FROM guess_answer_history
            WHERE {scope_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT 25
        """, scope_params).fetchall()

    return render_template_string(
        ANALYTICS_HTML,
        admin_key=ADMIN_KEY,
        answer_history=answer_history,
        guild_options=options,
        selected_guild_id=selected_server_id,
        submissions_by_month=submissions_by_month,
        top_categories=top_categories,
        top_submitters=top_submitters,
        totals=totals,
    )


@app.route("/admin/monthly-report")
def admin_monthly_report():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    config_data = load_config()
    options = guild_options(config_data)
    selected_server_id = selected_guild_id(options)
    month = request.args.get("month", current_month_key()).strip()
    if not re.match(r"^\d{4}-\d{2}$", month):
        month = current_month_key()
    report = monthly_report_data(month, selected_server_id)
    return render_template_string(
        MONTHLY_REPORT_HTML,
        activity=report["activity"],
        admin_key=ADMIN_KEY,
        guild_names=guild_name_map(config_data),
        guild_options=options,
        month=report["month"],
        selected_guild_id=selected_server_id,
        top_guessers=report["top_guessers"],
        top_submissions=report["top_submissions"],
        totals=report["totals"],
    )


@app.route("/admin/polls", methods=["GET", "POST"])
def admin_polls():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()
    options = guild_options(config_data)
    valid_guild_ids = {option["id"] for option in options}
    actor_id, actor_name = web_actor()
    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        try:
            with database() as connection:
                if action == "create_poll":
                    guild_id = request.form.get("guild_id", "").strip()
                    if guild_id not in valid_guild_ids:
                        raise ValueError("Choose a server for this poll.")
                    question = request.form.get("question", "").strip()[:240]
                    if not question:
                        raise ValueError("Question is required.")
                    poll_options = parse_poll_options(request.form.get("options", ""))
                    channel_id = request.form.get("channel_id", "").strip()
                    cursor = connection.execute("""
                        INSERT INTO polls (
                            guild_id, channel_id, message_id, question,
                            options_json, status, created_by, created_by_name,
                            created_at, closes_at
                        )
                        VALUES (?, ?, '', ?, ?, 'active', ?, ?, ?, '')
                    """, (
                        guild_id,
                        channel_id,
                        question,
                        json.dumps(poll_options, separators=(",", ":")),
                        actor_id,
                        actor_name,
                        utc_now_iso(),
                    ))
                    poll_id = cursor.lastrowid
                    add_admin_audit_log(
                        connection,
                        guild_id,
                        "dashboard_create_poll",
                        actor_id,
                        actor_name,
                        "poll",
                        poll_id,
                        f"Created poll: {question}",
                    )
                    notice = f"Poll {poll_id} created."
                elif action in {"close_poll", "reopen_poll"}:
                    poll_id = int(request.form.get("poll_id", "0") or 0)
                    new_status = "closed" if action == "close_poll" else "active"
                    connection.execute(
                        "UPDATE polls SET status = ? WHERE id = ?",
                        (new_status, poll_id),
                    )
                    add_admin_audit_log(
                        connection,
                        None,
                        f"dashboard_{action}",
                        actor_id,
                        actor_name,
                        "poll",
                        poll_id,
                        f"Set poll status to {new_status}.",
                    )
                    notice = f"Poll {poll_id} {new_status}."
                elif action == "delete_poll":
                    poll_id = int(request.form.get("poll_id", "0") or 0)
                    connection.execute("DELETE FROM poll_votes WHERE poll_id = ?", (poll_id,))
                    connection.execute("DELETE FROM polls WHERE id = ?", (poll_id,))
                    add_admin_audit_log(
                        connection,
                        None,
                        "dashboard_delete_poll",
                        actor_id,
                        actor_name,
                        "poll",
                        poll_id,
                        "Deleted poll and votes.",
                    )
                    notice = f"Poll {poll_id} deleted."
                else:
                    raise ValueError("Unknown poll action.")
            return redirect(url_for("admin_polls", key=ADMIN_KEY, notice=notice))
        except (ValueError, sqlite3.Error) as exc:
            notice = str(exc)
            error = True
    with closing(connect_db()) as connection:
        rows = poll_rows(connection, current_admin_allowed_guild_ids(config_data))
    return render_template_string(
        POLLS_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        guild_names=guild_name_map(config_data),
        guild_options=options,
        notice=notice,
        polls=rows,
    )


def go_live_checklist_rows():
    config_data = load_config()
    release = release_status()
    production = production_health_report(config_data)
    doctor = install_doctor_report()
    app_info = public_app_metadata()
    bot_status = read_bot_status()
    backups = recent_database_backups()
    warnings = security_warnings() + storage_warnings(config_data)
    update_config = read_update_config()
    public_status = public_url_launch_status()
    default_account = google_play_test_account_status()
    limits = config_data.get("limits") or {}
    guilds = config_data.get("guilds") or {}
    official_version = release.get("official_version") or "unknown"
    experimental_version = release.get("experimental_version") or "unknown"
    installed_version = release.get("installed_version") or release.get("installed") or "development"
    configured_tag = release.get("configured_tag") or "unknown"
    checklist = []

    def add(label, ok, detail, next_step, severity="blocker"):
        checklist.append({
            "label": label,
            "ok": bool(ok),
            "detail": detail,
            "next_step": next_step,
            "severity": severity,
            "state": "Ready" if ok else ("Warning" if severity == "warning" else "Blocked"),
        })

    add(
        "Release channel",
        configured_tag in {"latest-official", "latest-experimental"} or configured_tag.startswith("version-"),
        f"Configured update tag: {configured_tag}; installed {installed_version}; official {official_version}; experimental {experimental_version}.",
        "Keep production on latest-official or a pinned version. Use latest-experimental only for validation.",
    )
    add(
        "Official release visible",
        official_version not in {"", "unknown"},
        f"Latest official: {official_version}.",
        "Verify the latest-official GitHub release before public launch.",
    )
    add(
        "Experimental release visible",
        experimental_version not in {"", "unknown"},
        f"Latest experimental: {experimental_version}.",
        "Keep latest-experimental available for release-candidate validation.",
        "warning",
    )
    add(
        "Installed build is named",
        installed_version not in {"", "development", "unknown"},
        f"Installed build: {installed_version}.",
        "Deploy a numbered release before public launch so updates and support can target it.",
        "warning" if installed_version == "development" else "blocker",
    )
    add(
        "Discord OAuth",
        oauth_enabled(),
        "Discord OAuth is configured." if oauth_enabled() else "Discord OAuth client ID/secret are missing.",
        "Set SANA_DISCORD_CLIENT_ID and SANA_DISCORD_CLIENT_SECRET, then test dashboard login.",
    )
    add(
        "Discord callback URL",
        bool(public_status["callback_url"]),
        public_status["callback_url"] or "No callback URL can be calculated yet.",
        "Add this exact URL in Discord Developer Portal > OAuth2 > Redirects.",
    )
    add(
        "Stable public URL",
        public_status["ok"],
        f"{public_status['state']}: {public_status['detail']}",
        public_status["next_step"],
        "warning" if public_status["state"] == "Temporary" else "blocker",
    )
    add(
        "Google Play tester account",
        default_account["ok"],
        f"{default_account['state']}: {default_account['detail']}",
        default_account["next_step"],
        "warning" if default_account["state"] == "Missing" else "blocker",
    )
    add(
        "Invite flow",
        bool(app_info.get("invite_url")),
        "Invite URL is available." if app_info.get("invite_url") else "Invite URL is missing.",
        "Set SDAC_BOT_CLIENT_ID or DISCORD_CLIENT_ID and verify /invite opens Discord OAuth.",
    )
    add(
        "Public links",
        bool(app_info.get("github_url") and app_info.get("wiki_url") and app_info.get("privacy_url") and app_info.get("terms_url")),
        "GitHub, wiki, privacy, and terms links are exposed.",
        "Add public GitHub/wiki/privacy/terms links before inviting public servers.",
    )
    add(
        "Configured servers",
        bool(guilds),
        f"{len(guilds)} server(s) configured.",
        "Invite the bot to a test server and complete the setup checklist.",
    )
    add(
        "Production health",
        production["score"] == production["max_score"],
        f"Production health score {production['score']} / {production['max_score']}.",
        "Open Production Health and fix failed checks before launch.",
        "warning" if production["score"] >= max(1, production["max_score"] - 2) else "blocker",
    )
    add(
        "Install doctor",
        doctor["score"] == doctor["max_score"],
        f"Install doctor score {doctor['score']} / {doctor['max_score']}.",
        "Open Install Doctor and fix critical server/runtime warnings.",
        "warning" if doctor["score"] >= max(1, doctor["max_score"] - 2) else "blocker",
    )
    add(
        "Bot heartbeat",
        bool(bot_status.get("fresh") or bot_status.get("event")),
        bot_status.get("message") or "No bot heartbeat recorded.",
        "Restart the bot service and confirm heartbeat updates on Maintenance.",
        "warning" if bot_status.get("event") else "blocker",
    )
    add(
        "Slash commands synced",
        bool(bot_status.get("slash_commands_synced")),
        "Slash commands synced on last bot startup." if bot_status.get("slash_commands_synced") else "Bot has not reported successful slash command sync.",
        "Restart the bot or use the sync command flow, then check Discord for duplicate/stale commands.",
        "warning",
    )
    add(
        "Backups",
        bool(backups),
        backups[0]["modified"] if backups else "No local database backup found.",
        "Create a backup and run a restore test before public launch.",
    )
    add(
        "Restore tooling",
        (BASE_DIR / "scripts" / "test_restore.sh").is_file(),
        "Restore test script is bundled." if (BASE_DIR / "scripts" / "test_restore.sh").is_file() else "Restore test script is missing.",
        "Run SDAC_RUN_RESTORE_TEST=1 sdac-update latest-official or bash scripts/test_restore.sh on the server.",
    )
    add(
        "Cooldowns and spam guard",
        int(limits.get("submission_user_cooldown_seconds") or 0) > 0 and int(limits.get("guess_command_cooldown_seconds") or 0) > 0 and int(limits.get("spam_burst_count") or 0) > 0,
        f"Submit cooldown {limits.get('submission_user_cooldown_seconds')}s; guess cooldown {limits.get('guess_command_cooldown_seconds')}s; spam burst {limits.get('spam_burst_count')}.",
        "Keep cooldowns enabled for public servers, especially submissions, guessing, and admin actions.",
    )
    add(
        "Security warnings",
        not warnings,
        "No security/storage warnings." if not warnings else "; ".join(warnings),
        "Resolve default secrets, missing HTTPS/public URL, and storage warnings before launch.",
    )
    add(
        "Updater config",
        bool(update_config) or (BASE_DIR / "scripts" / "update_from_github.sh").is_file(),
        f"Updater config: {UPDATE_ENV_FILE}" if update_config else "Bundled updater script is available.",
        "Install or verify sdac-update so server owners can safely update.",
        "warning",
    )
    add(
        "Android app updates",
        bool(((release.get("experimental") or {}).get("apk") or {}).get("url") or ((release.get("official") or {}).get("apk") or {}).get("url")),
        "APK release assets are visible to the app updater." if bool(((release.get("experimental") or {}).get("apk") or {}).get("url") or ((release.get("official") or {}).get("apk") or {}).get("url")) else "No APK release assets were detected.",
        "Verify the companion app can see latest-experimental/latest-official APK assets.",
        "warning",
    )
    manual_steps = [
        "Install the latest experimental build on a clean test server and run sdac-update latest-experimental.",
        "Restart sdac-bot and sdac-dashboard, then confirm bot heartbeat and slash command sync.",
        "Invite the bot to a test Discord server using /invite and complete setup from the dashboard.",
        "Submit image, video, and text media; vote from Discord and dashboard; remove/quarantine a test submission.",
        "Run a guessing game with hints and confirm points are awarded only when hints are not exhausted.",
        "Create a database backup, run restore validation, and confirm rollback instructions are visible.",
        "Open OAuth Diagnostics and copy the exact callback URL into Discord Developer Portal > OAuth2 > Redirects.",
        "Install or update the Android app from the release APK and verify login/update diagnostics.",
        "Only after the exact experimental build passes, promote it to latest-official on request.",
    ]
    return checklist, manual_steps

def release_checklist_rows():
    config_data = load_config()
    release = release_status()
    production = production_health_report(config_data)
    app_info = public_app_metadata()
    bot_status = read_bot_status()
    backups = recent_database_backups()
    warnings = security_warnings() + storage_warnings(config_data)
    public_status = public_url_launch_status()
    default_account = google_play_test_account_status()
    official_version = release.get("official_version") or "unknown"
    experimental_version = release.get("experimental_version") or "unknown"
    installed_version = release.get("installed_version") or release.get("installed") or "development"
    checklist = []

    def add(label, ok, detail, state=None, warning=False):
        checklist.append({
            "label": label,
            "ok": bool(ok),
            "warning": bool(warning and not ok),
            "state": state or ("Ready" if ok else "Needs attention"),
            "detail": detail,
        })

    add("Production health", production["score"] == production["max_score"], f"Health score {production['score']} / {production['max_score']}.", warning=production["score"] >= max(1, production["max_score"] - 2))
    add("Discord OAuth", oauth_enabled(), "Discord login client ID and secret are configured." if oauth_enabled() else "Set SANA_DISCORD_CLIENT_ID and SANA_DISCORD_CLIENT_SECRET.")
    add("Discord callback URL", bool(public_status["callback_url"]), public_status["callback_url"] or "Set SANA_PUBLIC_URL first.")
    add("Stable public URL", public_status["ok"], f"{public_status['state']}: {public_status['detail']}", warning=public_status["state"] == "Temporary")
    add("Google Play tester", default_account["ok"], f"{default_account['state']}: {default_account['detail']}", warning=default_account["state"] == "Missing")
    add("Invite link", bool(app_info.get("invite_url")), "Public invite URL is available." if app_info.get("invite_url") else "Set SDAC_BOT_CLIENT_ID or DISCORD_CLIENT_ID.")
    add("Public links", bool(app_info.get("github_url") and app_info.get("wiki_url") and app_info.get("privacy_url") and app_info.get("terms_url")), "GitHub, wiki, privacy, and terms links are exposed to users.")
    add("Bot heartbeat", bool(bot_status.get("fresh") or bot_status.get("event")), bot_status.get("message") or "No bot heartbeat was recorded.", warning=bool(bot_status.get("event")))
    add("Backups", bool(backups), backups[0]["modified"] if backups else "No local database backup found.")
    add("Release channel", bool(release.get("configured_tag")), f"Configured tag: {release.get('configured_tag') or 'unknown'}.")
    add("Experimental visible", experimental_version not in {"", "unknown"}, f"Latest experimental: {experimental_version}.")
    add("Official visible", official_version not in {"", "unknown"}, f"Latest official: {official_version}.")
    add("Installed release", installed_version not in {"", "development", "unknown"}, f"Installed release: {installed_version}.", warning=installed_version == "development")
    add("Security warnings", not warnings, "No security warnings." if not warnings else "; ".join(warnings), warning=bool(warnings))
    return checklist


def admin_command_actions():
    actions = [
        ("Review Queue", "Moderator", "Pending submissions, reports, quarantine decisions, and removal reasons.", "admin_moderation", "review queue moderation reports remove", ""),
        ("Moderator Workspace", "Moderator", "Daily moderation dashboard for reports, quarantine, audit, and game library.", "admin_moderator_workspace", "moderator workspace daily", "secondary"),
        ("Reaction Roles", "Moderator", "Create and manage emoji role panels for your server.", "reaction_roles.manage", "reaction roles emoji self assign", "secondary"),
        ("Setup Wizard", "Server Owner", "Guided first-run setup with direct fix buttons.", "admin_setup_wizard", "setup wizard first run channels categories", "secondary"),
        ("Launch Scores", "Server Owner", "Per-server readiness score and next missing steps.", "admin_launch_scores", "launch score checklist readiness", "secondary"),
        ("Discord Panels", "Server Owner", "Mobile-friendly server panel message blueprints.", "admin_discord_panels", "discord panels mobile messages buttons", "secondary"),
        ("Theme Presets", "Server Owner", "Known-good dashboard theme and layout presets.", "admin_theme_presets", "theme preset layout colors", "secondary"),
        ("Training Mode", "Server Owner", "Guided practice reminder for onboarding owners.", "admin_training_mode", "training practice owner", "secondary"),
        ("Release Center", "Bot Owner", "Release status, safe mode, go-live checks, and support links.", "admin_release_center", "release safe mode latest experimental official", ""),
        ("OAuth Diagnostics", "Bot Owner", "Exact Discord callback URL, OAuth secrets status, and public URL stability.", "admin_oauth_diagnostics", "oauth discord callback login public url", "secondary"),
        ("Notification Center", "Bot Owner", "Important bot, release, backup, security, and queue alerts.", "admin_notification_center", "notifications alerts security backup", "secondary"),
        ("Post-Update Wizard", "Bot Owner", "Checklist after applying a release on the server.", "admin_post_update_wizard", "post update restart checks", "secondary"),
        ("Undo Center", "Bot Owner", "Reset theme/layout, enable safe mode, and view recent audit rows.", "admin_undo_center", "undo restore reset config history", "secondary"),
        ("Maintenance Planner", "Bot Owner", "Schedule maintenance windows and jump to live maintenance mode.", "admin_maintenance_planner", "maintenance schedule planner pause", "secondary"),
        ("Install Doctor", "Bot Owner", "Server install, service, permission, and runtime checks.", "admin_install_doctor", "install doctor service nginx", "secondary"),
    ]
    visible = []
    for label, role, detail, endpoint, tags, style in actions:
        required = "bot_owner" if role == "Bot Owner" else ("owner" if role == "Server Owner" else "moderator")
        if has_admin_role(required):
            visible.append({"label": label, "role": role, "detail": detail, "tags": tags, "style": style, "url": url_for(endpoint, key=ADMIN_KEY)})
    return visible


def dashboard_notifications(config_data=None):
    config_data = config_data or load_config()
    notifications = []
    def add(severity, area, message, endpoint, css=None):
        notifications.append({"severity": severity, "area": area, "message": message, "class": css or ("bad" if severity == "Critical" else "warn" if severity == "Warning" else "ok"), "url": url_for(endpoint, key=ADMIN_KEY)})
    release = release_status()
    restart_warning = bot_restart_warning(read_bot_status(), release)
    if restart_warning:
        add("Warning", "Bot Restart", restart_warning, "admin_post_update_wizard")
    bot_status = read_bot_status()
    if not bot_status.get("event"):
        add("Warning", "Bot Heartbeat", bot_status.get("message") or "No bot heartbeat has been recorded.", "admin_install_doctor")
    if not recent_database_backups():
        add("Critical", "Backups", "No local database backup was found.", "admin_maintenance")
    for warning in security_warnings():
        add("Critical", "Security", warning, "admin_production_health")
    for warning in storage_warnings(config_data):
        add("Warning", "Storage", warning, "admin_media_cleanup")
    with closing(connect_db()) as connection:
        visible = current_admin_allowed_guild_ids(config_data) or set((config_data.get("guilds") or {}).keys())
        pending = count_scoped_rows(connection, "submissions", "", visible, " AND status IN (?, ?)", ["pending", "needs_review"])
        reports = count_scoped_rows(connection, "submission_reports", "", visible, " AND status = ?", ["open"])
    if pending:
        add("Warning", "Review Queue", f"{pending} submissions need review.", "admin_moderation")
    if reports:
        add("Warning", "Reports", f"{reports} public reports are open.", "admin_moderation")
    if not notifications:
        add("Info", "Dashboard", "Everything currently visible to this account looks calm.", "admin_staff_home", "ok")
    return notifications


def theme_preset_rows():
    return [
        {"id": "sana_default", "name": "Sana Default", "detail": "Balanced cyan/purple launch style with the standard layout."},
        {"id": "high_contrast", "name": "High Contrast", "detail": "Brighter text, stronger surface contrast, and compact cards."},
        {"id": "mobile_first", "name": "Mobile First", "detail": "Narrower cards, larger tap targets, and comfortable spacing."},
        {"id": "moderation_dense", "name": "Moderation Dense", "detail": "Compact operational layout for review-heavy screens."},
        {"id": "event_mode", "name": "Event Mode", "detail": "Warmer accent colors for contests, showcases, and seasonal events."},
    ]


def apply_theme_preset(preset_id):
    presets = {
        "sana_default": ({**DEFAULT_DASHBOARD_THEME}, {**DEFAULT_DASHBOARD_LAYOUT}),
        "high_contrast": ({**DEFAULT_DASHBOARD_THEME, "background": "#050814", "surface": "#0b1220", "sidebar": "#050814", "text": "#ffffff", "muted": "#dbeafe", "primary": "#6d5dfc", "secondary": "#22d3ee", "accent": "#f472b6"}, {**DEFAULT_DASHBOARD_LAYOUT, "card_radius": "6", "panel_padding": "18", "grid_min_width": "180"}),
        "mobile_first": ({**DEFAULT_DASHBOARD_THEME, "primary": "#7c5cff", "secondary": "#28d8ff", "accent": "#67e8f9"}, {**DEFAULT_DASHBOARD_LAYOUT, "content_width": "1120", "sidebar_width": "280", "panel_padding": "20", "grid_min_width": "220", "density": "spacious"}),
        "moderation_dense": ({**DEFAULT_DASHBOARD_THEME, "primary": "#5568ff", "secondary": "#06b6d4", "accent": "#fb7185"}, {**DEFAULT_DASHBOARD_LAYOUT, "content_width": "1280", "sidebar_width": "260", "panel_padding": "12", "grid_min_width": "170", "density": "compact"}),
        "event_mode": ({**DEFAULT_DASHBOARD_THEME, "primary": "#8b5cf6", "secondary": "#38bdf8", "accent": "#f59e0b"}, {**DEFAULT_DASHBOARD_LAYOUT, "content_width": "1220", "panel_padding": "18", "background_opacity": "24"}),
    }
    if preset_id not in presets:
        raise ValueError("Unknown theme preset.")
    config_data = load_config()
    theme, layout = presets[preset_id]
    config_data["dashboard_theme"] = theme
    config_data["dashboard_layout"] = layout
    save_config(config_data)
    return preset_id


def maintenance_window_rows(config_data=None):
    config_data = config_data or load_config()
    guild_names = guild_name_map(config_data)
    rows = []
    for window in config_data.get("maintenance_windows") or []:
        guild_id = str(window.get("guild_id") or "all")
        rows.append({"guild_id": guild_id, "guild_name": "All servers" if guild_id == "all" else guild_names.get(guild_id, guild_id), "starts_at": window.get("starts_at") or "", "ends_at": window.get("ends_at") or "", "reason": window.get("reason") or ""})
    return rows[-20:]


def top_release_notes_entry(limit=6000):
    release_path = BASE_DIR / "RELEASE.md"
    if not release_path.is_file():
        return "No RELEASE.md file was found."
    text = release_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return "RELEASE.md is empty."
    marker = "\n# Sana-Chan Version "
    if marker in text:
        text = text.split(marker, 1)[0].strip()
    return text[:limit]


def bot_source_text():
    """bot.py and the part files it loads with load_bot_part() (bot_menus.py and so on)."""
    bot_path = BASE_DIR / "bot.py"
    if not bot_path.is_file():
        return ""
    source = bot_path.read_text(encoding="utf-8", errors="replace")
    for name in re.findall(r'^load_bot_part\("([A-Za-z0-9_]+\.py)"\)$', source, re.MULTILINE):
        part_path = BASE_DIR / name
        if part_path.is_file():
            source += "\n" + part_path.read_text(encoding="utf-8", errors="replace")
    return source


def command_cleanup_audit_rows():
    source = bot_source_text()
    names = sorted(set(re.findall(r'@tree\.command\(name="([^"]+)"', source)))
    core = {"sana", "submit", "guess", "hint"}
    pruned_match = re.search(r'PRUNED_SLASH_COMMANDS\s*=\s*prune_simplified_slash_commands\(\)', source)
    extra = sorted(set(names) - core)
    rows = []
    rows.append({"area": "Public command surface", "state": "Ready" if core.issubset(names) else "Missing", "detail": "Expected visible commands: " + ", ".join("/" + item for item in sorted(core))})
    rows.append({"area": "Advanced commands", "state": "Hidden by simplified mode" if pruned_match else "Check manually", "detail": f"{len(extra)} advanced command declarations should be tucked behind /sana when simplified mode is on."})
    rows.append({"area": "Legacy names", "state": "Needs cleanup" if any("sdac" in item for item in names) else "Clean", "detail": "Command names checked for sdac wording; descriptions may still mention legacy context for compatibility."})
    rows.append({"area": "Custom alias", "state": "Supported", "detail": "Server owners can use the setup flow to choose a launcher alias while /sana remains the safe default."})
    return rows, names, extra


def app_store_readiness_rows():
    app_root = BASE_DIR / "apps" / "sdac-official-app"
    package_json = {}
    try:
        package_json = json.loads((app_root / "package.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        package_json = {}
    variables_text = (app_root / "android" / "variables.gradle").read_text(encoding="utf-8", errors="replace") if (app_root / "android" / "variables.gradle").is_file() else ""
    build_text = (app_root / "android" / "app" / "build.gradle").read_text(encoding="utf-8", errors="replace") if (app_root / "android" / "app" / "build.gradle").is_file() else ""
    def match(pattern, text, default="unknown"):
        found = re.search(pattern, text)
        return found.group(1) if found else default
    rows = [
        {"area": "Package name", "value": match(r'applicationId\s+"([^"]+)"', build_text), "ok": "com.baytae.sanachan" in build_text, "detail": "Google Play package should stay stable once published."},
        {"area": "App version", "value": package_json.get("version", "unknown"), "ok": bool(package_json.get("version")), "detail": "Package metadata used by app tooling."},
        {"area": "Android version", "value": match(r'versionName\s+"([^"]+)"', build_text), "ok": match(r'versionName\s+"([^"]+)"', build_text) != "unknown", "detail": "Displayed to Android users and Play Console."},
        {"area": "Version code", "value": match(r'versionCode\s+(\d+)', build_text), "ok": match(r'versionCode\s+(\d+)', build_text) != "unknown", "detail": "Must increase for every Play upload."},
        {"area": "Target SDK", "value": match(r'targetSdkVersion\s*=\s*(\d+)', variables_text), "ok": int(match(r'targetSdkVersion\s*=\s*(\d+)', variables_text, "0")) >= 35, "detail": "Google Play currently requires API 35 or newer."},
        {"area": "Signed bundle", "value": "Present" if (BASE_DIR / "dist" / "Sana-Chan-Android-Release.aab").is_file() else "Build needed", "ok": (BASE_DIR / "dist" / "Sana-Chan-Android-Release.aab").is_file(), "detail": "Upload the AAB to Play Console, not the debug APK."},
        {"area": "Privacy listing", "value": "Present" if (app_root / "PLAY_STORE_LISTING.md").is_file() else "Missing", "ok": (app_root / "PLAY_STORE_LISTING.md").is_file(), "detail": "Short/full description and listing notes are tracked in the app folder."},
    ]
    return rows


def admin_activity_digest_rows(days=7):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with closing(connect_db()) as connection:
        rows = [
            {"area": "Submissions", "value": connection.execute("SELECT COUNT(*) FROM submissions WHERE COALESCE(created_at, submitted_at, '') >= ?", (since,)).fetchone()[0], "detail": f"Created in the last {days} days."},
            {"area": "Open reports", "value": connection.execute("SELECT COUNT(*) FROM submission_reports WHERE status = 'open'").fetchone()[0], "detail": "Currently waiting for moderation."},
            {"area": "Moderation actions", "value": connection.execute("SELECT COUNT(*) FROM moderation_history WHERE created_at >= ?", (since,)).fetchone()[0], "detail": f"Actions recorded in the last {days} days."},
            {"area": "Config/audit events", "value": connection.execute("SELECT COUNT(*) FROM admin_audit_log WHERE created_at >= ?", (since,)).fetchone()[0], "detail": f"Admin audit rows in the last {days} days."},
            {"area": "Queued jobs", "value": connection.execute("SELECT COUNT(*) FROM background_jobs WHERE status IN ('queued', 'running')").fetchone()[0], "detail": "Maintenance/background jobs still active."},
        ]
        recent = connection.execute("SELECT created_at, action, actor_username, details FROM admin_audit_log ORDER BY datetime(created_at) DESC, id DESC LIMIT 10").fetchall()
    return rows, recent


def self_test_rows():
    release = release_status()
    bot_status = read_bot_status()
    app_info = public_app_metadata()
    return [
        {"test": "Discord OAuth", "state": "Ready" if oauth_enabled() else "Missing", "detail": "Checks that client ID/secret are configured.", "url": url_for("admin_ui_health", key=ADMIN_KEY)},
        {"test": "Bot heartbeat", "state": "Fresh" if bot_status.get("fresh") else "Stale", "detail": bot_status.get("message") or "No heartbeat recorded.", "url": url_for("admin_install_doctor", key=ADMIN_KEY)},
        {"test": "Upload path", "state": "Ready" if MEDIA_DIR.exists() else "Missing", "detail": str(MEDIA_DIR), "url": url_for("admin_media_cleanup", key=ADMIN_KEY)},
        {"test": "Vote/review flow", "state": "Check", "detail": "Open public submissions, vote, report, then review from moderation.", "url": url_for("admin_moderation", key=ADMIN_KEY)},
        {"test": "Invite flow", "state": "Ready" if app_info.get("invite_url") else "Missing", "detail": "OAuth URL and required scopes/permissions.", "url": url_for("bot_invite")},
        {"test": "Release channel", "state": release.get("configured_tag") or "unknown", "detail": f"Official {release.get('official_version')}; experimental {release.get('experimental_version')}.", "url": url_for("admin_release_center", key=ADMIN_KEY)},
        {"test": "Mobile layout", "state": "Script bundled" if (BASE_DIR / "scripts" / "dashboard_layout_check.py").is_file() else "Missing", "detail": "Run dashboard_layout_check.py against a local dashboard server.", "url": url_for("admin_mobile_dashboard_pass", key=ADMIN_KEY)},
    ]


def empty_state_rows():
    return [
        {"page": "Submissions", "message": "No matching submissions. Change filters or submit media.", "cta": "Open Submissions", "url": url_for("index", key=ADMIN_KEY)},
        {"page": "Review Queue", "message": "No review items. Check reports or posted submissions next.", "cta": "Open Moderation", "url": url_for("admin_moderation", key=ADMIN_KEY)},
        {"page": "Users", "message": "No users in this scope. Add a user to a server or refresh Discord servers.", "cta": "Open Users", "url": url_for("admin_users", key=ADMIN_KEY)},
        {"page": "Game Library", "message": "No library items. Import CSV/media or seed anime activity drafts.", "cta": "Open Game Library", "url": url_for("admin_game_library", key=ADMIN_KEY)},
        {"page": "Reports", "message": "No open reports. Review recent moderation history instead.", "cta": "Open Audit", "url": url_for("audit_log", key=ADMIN_KEY)},
        {"page": "Backups", "message": "No backups found. Run backup now or configure offsite backups.", "cta": "Open Maintenance", "url": url_for("admin_maintenance", key=ADMIN_KEY)},
    ]

@app.route("/admin/release-center")
def admin_release_center():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    checklist, _manual_steps = go_live_checklist_rows()
    ready_count = sum(1 for item in checklist if item["ok"])
    tools = [
        {"label": "Releases", "detail": "Installed, official, experimental, patch notes, rollback, and release notification test.", "url": url_for("admin_releases", key=ADMIN_KEY), "style": ""},
        {"label": "Release Checklist", "detail": "Promotion checks before official/full releases.", "url": url_for("admin_release_checklist", key=ADMIN_KEY), "style": "secondary"},
        {"label": "Go Live Checklist", "detail": "Public-launch blockers, warnings, and manual test path.", "url": url_for("admin_go_live_checklist", key=ADMIN_KEY), "style": "secondary"},
        {"label": "Install Doctor", "detail": "Server install, service, permission, and runtime checks.", "url": url_for("admin_install_doctor", key=ADMIN_KEY), "style": "secondary"},
        {"label": "UI Health", "detail": "Dashboard/app/layout health and visual QA links.", "url": url_for("admin_ui_health", key=ADMIN_KEY), "style": "secondary"},
        {"label": "Report A Problem", "detail": "Generate a support-ready page/app state bundle.", "url": url_for("admin_report_problem", key=ADMIN_KEY), "style": "secondary"},
    ]
    return admin_tool_shell(
        "Release Center",
        "One place for release status, go-live readiness, UI checks, install health, safe mode, and support bundles.",
        RELEASE_CENTER_BODY,
        checklist=checklist,
        csrf_token=get_csrf_token(),
        ready_count=ready_count,
        release=release_status(),
        safe_mode=dashboard_safe_mode_context(),
        tools=tools,
        total_count=len(checklist),
    )


@app.post("/admin/dashboard-safe-mode")
def admin_dashboard_safe_mode():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    require_csrf_token()
    enabled = request.form.get("enabled") == "1"
    set_dashboard_safe_mode(enabled, request.form.get("reason", ""))
    return redirect(url_for("admin_release_center", key=ADMIN_KEY, notice="Dashboard safe mode updated."))


@app.route("/admin/setup-wizard")
def admin_setup_wizard():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    config_data = load_config()
    guild_options_rows = guild_options(config_data, minimum_role="owner")
    selected = selected_guild_id(guild_options_rows)
    guild = (config_data.get("guilds") or {}).get(selected, {}) if selected else {}
    categories = guild.get("categories") or {}
    steps = [
        {"label": "Invite Bot", "detail": "Confirm Sana-Chan is installed with bot and application command scopes.", "ok": bool(bot_invite_url()), "url": url_for("bot_invite"), "cta": "Invite", "style": "secondary"},
        {"label": "Pick Command Name", "detail": "Choose /sana, /sanachan, or a custom server command label during setup.", "ok": bool(guild.get("command_name") or guild.get("custom_command_name")), "url": url_for("admin_onboarding", key=ADMIN_KEY, guild_id=selected or "all"), "cta": "Open Setup", "style": "secondary"},
        {"label": "Channels", "detail": "Set submit, approval/review, repost/category, game, and error channels.", "ok": bool(guild.get("submit_channel")), "url": url_for("admin_settings", key=ADMIN_KEY, guild_id=selected or "all"), "cta": "Set Channels", "style": ""},
        {"label": "Categories", "detail": "Create at least one category mapped to a Discord channel.", "ok": bool(categories), "url": url_for("admin_category_manager", key=ADMIN_KEY, guild_id=selected or "all"), "cta": "Add Categories", "style": "secondary"},
        {"label": "Moderation Defaults", "detail": "Choose approval mode, removal reasons, spam limits, and review defaults.", "ok": True, "url": url_for("admin_moderation", key=ADMIN_KEY, guild_id=selected or "all"), "cta": "Review", "style": "secondary"},
        {"label": "Test Setup", "detail": "Run setup health checks and repair missing permissions before launch.", "ok": bool(guild.get("last_setup_test")), "url": url_for("admin_setup_checklist", key=ADMIN_KEY, guild_id=selected or "all"), "cta": "Check", "style": "secondary"},
        {"label": "Finish", "detail": "Open Server Owner Home after all required pieces are ready.", "ok": bool(guild.get("submit_channel") and categories), "url": url_for("admin_staff_home", key=ADMIN_KEY, guild_id=selected or "all"), "cta": "Finish", "style": "secondary"},
    ]
    return admin_tool_shell("First-Run Setup Wizard", "Guided server-owner setup with direct fix buttons.", SETUP_WIZARD_BODY, guild_options=guild_options_rows, selected_guild_id=selected, steps=steps)


@app.route("/admin/moderator-workspace")
def admin_moderator_workspace():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    config_data = load_config()
    visible = current_admin_allowed_guild_ids(config_data, "moderator") or set((config_data.get("guilds") or {}).keys())
    selected = request.args.get("guild_id", "").strip()
    if selected not in {"", "all"} and selected not in {str(guild_id) for guild_id in visible}:
        selected = ""
    if selected == "all":
        selected = ""
    with closing(connect_db()) as connection:
        summary = admin_dashboard_summary(connection, selected, visible, request.args.get("metric_range", "all"))
        quarantine_count = count_scoped_rows(connection, "media_quarantine", selected, visible, " AND status = ?", ["quarantined"])
        removals = connection.execute("SELECT COUNT(*) FROM moderation_history WHERE action IN ('remove','quarantine','status')").fetchone()[0]
        post_count = count_scoped_rows(connection, "community_posts", selected, visible, " AND status IN (?, ?)", ["pending", "quarantined"])
        quote_count = count_scoped_rows(connection, "community_quotes", selected, visible, " AND status IN (?, ?)", ["pending", "quarantined"])
    scope_args = {"key": ADMIN_KEY, "guild_id": selected or "all"}
    review_queues = [
        {"label": "Media & reports", "count": summary["pending"] + summary["open_reports"], "detail": "Review uploaded media and member reports.", "url": url_for("admin_moderation", **scope_args), "style": ""},
        {"label": "Events & meetups", "count": post_count, "detail": "Review community event and meetup submissions.", "url": url_for("admin_community_submissions", **scope_args), "style": "secondary"},
        {"label": "Quotes", "count": quote_count, "detail": "Review community quotes and attribution.", "url": url_for("admin_quote_submissions", **scope_args), "style": "secondary"},
    ]
    actions = [
        {"label": "Next Review Item", "detail": "Open pending submissions and reports.", "url": url_for("admin_moderation", key=ADMIN_KEY, guild_id=selected or "all"), "style": ""},
        {"label": "Quarantine", "detail": "Inspect quarantined files and cleanup decisions.", "url": url_for("admin_media_cleanup", key=ADMIN_KEY, guild_id=selected or "all"), "style": "secondary"},
        {"label": "Reason Presets", "detail": "Use consistent reasons for removals and audit logs.", "url": url_for("admin_removal_reasons", key=ADMIN_KEY), "style": "secondary"},
        {"label": "Audit Log", "detail": "Review recent moderator/admin actions.", "url": url_for("audit_log", key=ADMIN_KEY, guild_id=selected or "all"), "style": "secondary"},
        {"label": "Game Library", "detail": "Moderators can manage guessing-game media and drafts.", "url": url_for("admin_game_library", key=ADMIN_KEY, guild_id=selected or "all"), "style": "secondary"},
        {"label": "Reaction Roles", "detail": "Create and manage role selection panels for server members.", "url": url_for("reaction_roles.manage", key=ADMIN_KEY, guild_id=selected or ""), "style": "secondary"},
    ]
    return admin_tool_shell("Moderator Workspace", "A queue-first workspace for daily moderation.", MODERATOR_WORKSPACE_BODY, actions=actions, review_queues=review_queues, quarantine_count=quarantine_count, removals=removals, removal_reasons=MODERATION_REMOVAL_REASONS, summary=summary)


@app.route("/admin/report-problem")
def admin_report_problem():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    release = release_status()
    selected_server = session.get("sdac_guild_id") or request.args.get("guild_id") or "all"
    support_text = "\n".join([
        "Sana-Chan Support Bundle",
        f"Generated: {utc_now_iso()}",
        f"Page: {request.args.get('page') or request.referrer or request.path}",
        f"Dashboard: {request.host_url.rstrip('/')}",
        f"Selected server: {selected_server}",
        f"Admin user: {current_admin_username() or 'unknown'}",
        f"Admin role: {current_admin_role() or 'unknown'}",
        f"Installed release: {release.get('installed_version') or release.get('installed') or 'development'}",
        f"Latest official: {release.get('official_version') or 'unknown'}",
        f"Latest experimental: {release.get('experimental_version') or 'unknown'}",
        f"Safe mode: {'on' if dashboard_safe_mode_enabled() else 'off'}",
        f"User agent: {request.headers.get('User-Agent', 'unknown')}",
        "What looked wrong:",
        "Steps to reproduce:",
    ])
    return admin_tool_shell("Report A Problem", "Support-ready page, role, release, and browser state.", SUPPORT_REPORT_BODY, support_text=support_text)


@app.route("/admin/command-center")
def admin_command_center():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    return admin_tool_shell("Command Center", "Searchable map of the most-used Sana-Chan admin tools.", COMMAND_CENTER_BODY, actions=admin_command_actions())


@app.route("/admin/notification-center", methods=["GET", "POST"])
def admin_notification_center():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    if request.method == "POST":
        admin_response = require_admin_login("admin")
        if admin_response:
            return admin_response
        require_csrf_token()
        delivery_type = request.form.get("delivery_type", "")
        raw_id = request.form.get("delivery_id", "")
        if delivery_type not in {"discord", "email"} or not raw_id.isdigit():
            return redirect(url_for("admin_notification_center", notice="Invalid retry request.", error=1))
        delivery_id = int(raw_id)
        with closing(connect_db()) as connection:
            table = "notification_deliveries" if delivery_type == "discord" else "email_delivery_log"
            row = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (delivery_id,)).fetchone()
            retry_of_id = int(row["retry_of_id"] or row["id"]) if row else 0
            chain_retries = connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE retry_of_id = ?",
                (retry_of_id,),
            ).fetchone()[0] if row else 0
            chain_sent = connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE retry_of_id = ? AND status = 'sent'",
                (retry_of_id,),
            ).fetchone()[0] if row else 0
        if not row or row["status"] != "failed" or int(chain_retries) >= 3 or int(chain_sent):
            return redirect(url_for("admin_notification_center", notice="That delivery cannot be retried.", error=1))
        guild_id = str(row["guild_id"] or "")
        if guild_id and not can_admin_access_guild(guild_id, minimum_role="admin"):
            abort(403)
        retry_count = int(chain_retries) + 1
        if delivery_type == "discord":
            try:
                request_payload = json.loads(row["payload_text"])
            except (TypeError, json.JSONDecodeError):
                return redirect(url_for("admin_notification_center", notice="The saved Discord payload is invalid.", error=1))
            payload = post_discord_channel_payload(row["channel_id"], request_payload)
            with database() as connection:
                record_notification_delivery(
                    connection,
                    row["event_key"],
                    guild_id,
                    row["channel_id"],
                    payload,
                    payload_text=row["payload_text"],
                    related_type=row["related_type"],
                    related_id=row["related_id"],
                    recipient=row["recipient"],
                    retry_of_id=retry_of_id,
                    retry_count=retry_count,
                )
            notice = "Discord notification retry sent." if payload else "Discord notification retry failed."
            return redirect(url_for("admin_notification_center", notice=notice, error=0 if payload else 1))
        try:
            send_sana_email(
                row["recipient"],
                row["subject"],
                row["body_text"],
                related_type=row["related_type"],
                related_id=row["related_id"],
                guild_id=guild_id,
                retry_of_id=retry_of_id,
                retry_count=retry_count,
            )
            return redirect(url_for("admin_notification_center", notice="Email notification retry sent."))
        except (RuntimeError, ValueError) as error:
            return redirect(url_for("admin_notification_center", notice=str(error), error=1))
    notifications = dashboard_notifications()
    totals = {"critical": sum(1 for item in notifications if item["severity"] == "Critical"), "warning": sum(1 for item in notifications if item["severity"] == "Warning"), "info": sum(1 for item in notifications if item["severity"] == "Info"), "total": len(notifications)}
    allowed_ids = current_admin_allowed_guild_ids(load_config())
    scope_sql, scope_params = guild_id_filter("guild_id", allowed_ids)
    with closing(connect_db()) as connection:
        deliveries = connection.execute(
            f"""
            SELECT d.id, d.event_key, d.guild_id, d.channel_id, d.status, d.error_text,
                   d.response_message_id, d.payload_text, d.related_type, d.related_id,
                   d.recipient, d.retry_of_id, d.retry_count, d.created_at,
                   (SELECT COUNT(*) FROM notification_deliveries r
                    WHERE r.retry_of_id = COALESCE(d.retry_of_id, d.id)) AS chain_retries,
                   (SELECT COUNT(*) FROM notification_deliveries r
                    WHERE r.retry_of_id = COALESCE(d.retry_of_id, d.id)
                      AND r.status = 'sent') AS chain_sent
            FROM notification_deliveries d
            WHERE {scope_sql}
            ORDER BY d.id DESC
            LIMIT 25
            """,
            scope_params,
        ).fetchall()
        email_deliveries = connection.execute(
            f"""
            SELECT e.id, e.related_type, e.related_id, e.guild_id, e.recipient, e.subject,
                   e.status, e.detail, e.body_text, e.retry_of_id, e.retry_count, e.created_at,
                   (SELECT COUNT(*) FROM email_delivery_log r
                    WHERE r.retry_of_id = COALESCE(e.retry_of_id, e.id)) AS chain_retries,
                   (SELECT COUNT(*) FROM email_delivery_log r
                    WHERE r.retry_of_id = COALESCE(e.retry_of_id, e.id)
                      AND r.status = 'sent') AS chain_sent
            FROM email_delivery_log e
            WHERE {scope_sql}
            ORDER BY e.id DESC
            LIMIT 25
            """,
            scope_params,
        ).fetchall()
    return admin_tool_shell(
        "Notification Center",
        "Actionable alerts for review queues, releases, backups, security, and bot health.",
        NOTIFICATION_CENTER_BODY,
        notifications=notifications,
        totals=totals,
        deliveries=deliveries,
        email_deliveries=email_deliveries,
        csrf_token=get_csrf_token(),
    )


@app.route("/admin/launch-scores")
def admin_launch_scores():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    rows = build_onboarding_rows(load_config())
    for row in rows:
        row["next_items"] = [item for item in row.get("items", []) if not item.get("ok")][:4]
    return admin_tool_shell("Per-Server Launch Scores", "Readiness scoring for every server this account can manage.", LAUNCH_SCORES_BODY, rows=rows)


@app.route("/admin/discord-panels")
def admin_discord_panels():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    panels = [
        {"title": "Community Start", "body": "What do you want to do in this community?", "buttons": ["Submit", "Vote", "Games", "Profile"], "command": "/sana panel community"},
        {"title": "Submit Media", "body": "Start a guided submission from mobile or desktop.", "buttons": ["Submit Image", "Submit Video", "My Submissions"], "command": "/sana panel submit"},
        {"title": "Moderator Quick Actions", "body": "Open review, quarantine, reports, and audit history.", "buttons": ["Review", "Reports", "Quarantine", "Reasons"], "command": "/sana panel moderation"},
        {"title": "Guessing Games", "body": "Join an active guessing game or import anime profile data.", "buttons": ["Play", "Leaderboard", "Anime Profile", "Import MAL"], "command": "/sana panel games"},
        {"title": "Server Owner Setup", "body": "Invite, configure channels, run permissions, and check launch score.", "buttons": ["Invite Bot", "Setup", "Permissions", "Launch Score"], "command": "/sana panel owner"},
    ]
    return admin_tool_shell("Guided Discord Panels", "Mobile-friendly message plans for users, moderators, and owners.", DISCORD_PANELS_BODY, panels=panels)


@app.route("/admin/undo-center", methods=["GET", "POST"])
def admin_undo_center():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action")
        config_data = load_config()
        if action == "theme_defaults":
            config_data["dashboard_theme"] = dict(DEFAULT_DASHBOARD_THEME)
            notice = "Theme reset to defaults."
        elif action == "layout_defaults":
            config_data["dashboard_layout"] = dict(DEFAULT_DASHBOARD_LAYOUT)
            notice = "Layout reset to defaults."
        elif action == "safe_mode":
            set_dashboard_safe_mode(True, "Enabled from Undo Center")
            return redirect(url_for("admin_undo_center", key=ADMIN_KEY, notice="Safe mode enabled."))
        else:
            return redirect(url_for("admin_undo_center", key=ADMIN_KEY, notice="Choose an undo action.", error=1))
        save_config(config_data)
        return redirect(url_for("admin_undo_center", key=ADMIN_KEY, notice=notice))
    with closing(connect_db()) as connection:
        rows = connection.execute("SELECT created_at, action, actor_username, details FROM admin_audit_log ORDER BY datetime(created_at) DESC, id DESC LIMIT 20").fetchall()
    return admin_tool_shell("Undo Center", "Recovery shortcuts and recent audit history.", UNDO_CENTER_BODY, rows=rows)


@app.route("/admin/theme-presets", methods=["GET", "POST"])
def admin_theme_presets():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    if request.method == "POST":
        require_csrf_token()
        try:
            preset = apply_theme_preset(request.form.get("preset", ""))
            return redirect(url_for("admin_theme_presets", key=ADMIN_KEY, notice=f"Applied {preset} preset."))
        except ValueError as exc:
            return redirect(url_for("admin_theme_presets", key=ADMIN_KEY, notice=str(exc), error=1))
    return admin_tool_shell("Theme Presets", "Known-good visual baselines for the dashboard.", THEME_PRESETS_BODY, presets=theme_preset_rows())


@app.route("/admin/training-mode", methods=["GET", "POST"])
def admin_training_mode():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    config_data = load_config()
    if request.method == "POST":
        require_csrf_token()
        config_data["owner_training_mode"] = {"enabled": request.form.get("enabled") == "1", "note": request.form.get("note", "").strip()[:300], "updated_at": utc_now_iso(), "updated_by": current_admin_username() or "dashboard"}
        save_config(config_data)
        return redirect(url_for("admin_training_mode", key=ADMIN_KEY, notice="Training mode updated."))
    training = {"enabled": False, "note": ""}
    training.update(config_data.get("owner_training_mode") or {})
    return admin_tool_shell("Owner Training Mode", "A guided practice marker for server owners preparing a launch.", TRAINING_MODE_BODY, training=training)


@app.route("/admin/maintenance-planner", methods=["GET", "POST"])
def admin_maintenance_planner():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    config_data = load_config()
    options = guild_options(config_data)
    allowed_ids = {option["id"] for option in options}
    if request.method == "POST":
        require_csrf_token()
        guild_id = request.form.get("guild_id", "all").strip() or "all"
        if guild_id != "all" and guild_id not in allowed_ids:
            abort(403)
        config_data.setdefault("maintenance_windows", []).append({"guild_id": guild_id, "starts_at": request.form.get("starts_at", "").strip()[:80], "ends_at": request.form.get("ends_at", "").strip()[:80], "reason": request.form.get("reason", "").strip()[:300], "created_at": utc_now_iso(), "created_by": current_admin_username() or "dashboard"})
        save_config(config_data)
        return redirect(url_for("admin_maintenance_planner", key=ADMIN_KEY, notice="Maintenance window added."))
    return admin_tool_shell("Maintenance Planner", "Schedule owner-visible maintenance windows before pausing submissions.", MAINTENANCE_PLANNER_BODY, guild_options=options, windows=maintenance_window_rows(config_data))


@app.route("/admin/post-update-wizard")
def admin_post_update_wizard():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    release = release_status()
    restart_warning = bot_restart_warning(read_bot_status(), release)
    steps = [
        {"label": "Review release state", "state": "Open", "class": "ok", "url": url_for("admin_release_center", key=ADMIN_KEY)},
        {"label": "Restart bot if needed", "state": "Needed" if restart_warning else "Current", "class": "warn" if restart_warning else "ok", "url": url_for("admin_install_doctor", key=ADMIN_KEY)},
        {"label": "Run UI health", "state": "Check", "class": "warn", "url": url_for("admin_ui_health", key=ADMIN_KEY)},
        {"label": "Check notifications", "state": "Check", "class": "warn", "url": url_for("admin_notification_center", key=ADMIN_KEY)},
        {"label": "Verify launch scores", "state": "Check", "class": "warn", "url": url_for("admin_launch_scores", key=ADMIN_KEY)},
        {"label": "Report a problem", "state": "Ready", "class": "ok", "url": url_for("admin_report_problem", key=ADMIN_KEY)},
    ]
    return admin_tool_shell("Post-Update Wizard", "The checklist to run right after sana-update finishes.", POST_UPDATE_WIZARD_BODY, release=release, restart_warning=restart_warning, steps=steps)


@app.route("/admin/go-live-control")
def admin_go_live_control_room():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    config_data = load_config()
    checklist, manual_steps = go_live_checklist_rows()
    notifications = dashboard_notifications(config_data)
    release = release_status()
    app_rows = app_store_readiness_rows()
    with closing(connect_db()) as connection:
        visible = current_admin_allowed_guild_ids(config_data) or set((config_data.get("guilds") or {}).keys())
        summary = admin_dashboard_summary(connection, "", visible, "all")
    ready_count = sum(1 for item in checklist if item["ok"])
    blocker_count = sum(1 for item in checklist if not item["ok"] and item["severity"] != "warning")
    body = """
    <section class="panel"><h2>Go Live Control Room</h2><div class="grid"><div class="metric"><strong>{{ ready_count }} / {{ total_count }}</strong><span>Ready Checks</span></div><div class="metric"><strong>{{ blocker_count }}</strong><span>Blockers</span></div><div class="metric"><strong>{{ notifications|length }}</strong><span>Notifications</span></div><div class="metric"><strong>{{ release.experimental_version }}</strong><span>Candidate</span></div></div></section>
    <section class="panel"><h2>Final Actions</h2><div class="action-list"><div class="action"><div><h3>Review Release Notes</h3><p class="muted">Preview the exact notes before publishing.</p></div><a class="button" href="{{ url_for('admin_release_notes_preview', key=admin_key) }}">Open</a></div><div class="action"><div><h3>Run Self Tests</h3><p class="muted">OAuth, heartbeat, upload, review, invite, release, and mobile checks.</p></div><a class="button secondary" href="{{ url_for('admin_self_tests', key=admin_key) }}">Open</a></div><div class="action"><div><h3>Check App Store</h3><p class="muted">Package name, target SDK, AAB/APK, listing, and version metadata.</p></div><a class="button secondary" href="{{ url_for('admin_app_store_readiness', key=admin_key) }}">Open</a></div></div></section>
    <section class="panel"><h2>Operations Snapshot</h2><div class="grid"><div class="card"><strong>{{ summary.pending }}</strong><span>Pending Review</span></div><div class="card"><strong>{{ summary.open_reports }}</strong><span>Open Reports</span></div><div class="card"><strong>{{ summary.active_games }}</strong><span>Active Games</span></div><div class="card"><strong>{{ summary.media_size }}</strong><span>Media Storage</span></div></div></section>
    <section class="panel"><h2>Blocking Checks</h2><table><thead><tr><th scope="col">Area</th><th scope="col">Status</th><th scope="col">Next Step</th></tr></thead><tbody>{% for item in checklist if not item.ok %}<tr><td>{{ item.label }}</td><td class="{{ 'warn' if item.severity == 'warning' else 'bad' }}">{{ item.state }}</td><td>{{ item.next_step }}</td></tr>{% else %}<tr><td colspan="3" class="ok">No blockers in the automated checklist.</td></tr>{% endfor %}</tbody></table></section>
    <section class="panel"><h2>Manual Path</h2><ol>{% for step in manual_steps %}<li>{{ step }}</li>{% endfor %}</ol></section>
    """
    return admin_tool_shell("Go Live Control Room", "One final screen for official-release confidence.", body, app_rows=app_rows, blocker_count=blocker_count, checklist=checklist, manual_steps=manual_steps, notifications=notifications, ready_count=ready_count, release=release, summary=summary, total_count=len(checklist))


@app.route("/admin/empty-states")
def admin_empty_states():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    body = """
    <section class="panel"><h2>Guided Empty States</h2><p class="muted">Use these as the standard wording and first action when a dashboard page has no rows.</p><table><thead><tr><th scope="col">Page</th><th scope="col">Message</th><th scope="col">Action</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{ row.page }}</td><td>{{ row.message }}</td><td><a class="button secondary" href="{{ row.url }}">{{ row.cta }}</a></td></tr>{% endfor %}</tbody></table></section>
    <section class="panel"><h2>Rules</h2><ul><li>Never leave an empty table without a next action.</li><li>Always mention the current server/filter when possible.</li><li>Prefer one clear button over a paragraph of instructions.</li></ul></section>
    """
    return admin_tool_shell("Guided Empty States", "Standard empty-page wording and CTAs for release polish.", body, rows=empty_state_rows())


@app.route("/admin/mobile-pass")
def admin_mobile_dashboard_pass():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    checks = ["Sidebar has no horizontal scroll.", "Menu and Home remain visible and side by side.", "Server selector text stays inside the control.", "Submission action buttons wrap into compact rows.", "Media previews stay above metadata/action links.", "Tables scroll horizontally inside their panel only.", "Cards/bubbles never overlap text.", "App login, diagnostics, updates, and invite links work in Android WebView/browser flows."]
    body = """
    <section class="panel"><h2>Mobile Dashboard Pass</h2><p class="muted">Run this before every official release and after theme/layout changes.</p><div class="grid">{% for check in checks %}<div class="card"><strong>Check</strong><p>{{ check }}</p></div>{% endfor %}</div></section>
    <section class="panel"><h2>Automated Layout Command</h2><p><code>py -3.12 scripts/dashboard_layout_check.py --base-url http://127.0.0.1:5000</code></p><p class="muted">Start the dashboard locally first, then run this for desktop, tablet, and mobile overflow screenshots.</p></section>
    """
    return admin_tool_shell("Mobile Dashboard Pass", "Phone-width layout checks for dashboard and app polish.", body, checks=checks)


@app.route("/admin/command-audit")
def admin_command_cleanup_audit():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    rows, names, extra = command_cleanup_audit_rows()
    body = """
    <section class="panel"><h2>Bot Command Cleanup Audit</h2><table><thead><tr><th scope="col">Area</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{ row.area }}</td><td class="{{ 'ok' if row.state in ['Ready','Clean','Supported','Hidden by simplified mode'] else 'warn' }}">{{ row.state }}</td><td>{{ row.detail }}</td></tr>{% endfor %}</tbody></table></section>
    <section class="panel"><h2>Declared Commands</h2><p class="muted">Core public commands should be visible; the rest should be reachable through /sana in simplified mode.</p><p>{% for name in names %}<code>/{{ name }}</code>{% if not loop.last %} {% endif %}{% endfor %}</p></section>
    <section class="panel"><h2>Sync Reminder</h2><p>Use <code>/sana -> Setup -> Sync Commands</code> after restart if Discord still shows duplicate/stale commands.</p></section>
    """
    return admin_tool_shell("Bot Command Cleanup Audit", "Checks the slash command surface before public launch.", body, rows=rows, names=names, extra=extra)


@app.route("/admin/permission-simulator")
def admin_permission_simulator():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    config_data = load_config()
    users = dashboard_users()
    options = guild_options(config_data)
    username = request.args.get("username") or (users[0]["username"] if users else current_admin_username() or "Default")
    guild_id = request.args.get("guild_id") or (options[0]["id"] if options else "")
    preview_url = url_for("admin_preview_as", key=ADMIN_KEY, username=username, guild_id=guild_id)
    body = """
    <section class="panel"><h2>Role Permission Simulator</h2><form method="get" class="toolbar"><input type="hidden" name="key" value="{{ admin_key }}"><select name="username">{% for user in users %}<option value="{{ user.username }}" {% if user.username == username %}selected{% endif %}>{{ user.username }} - {{ user.role }}</option>{% endfor %}</select><select name="guild_id">{% for guild in guild_options %}<option value="{{ guild.id }}" {% if guild.id == guild_id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}</select><button type="submit">Preview</button></form></section>
    <section class="panel"><h2>Preview Result</h2><p>Open the detailed route visibility preview for this user/server combination.</p><p><a class="button" href="{{ preview_url }}">Open Preview As</a></p></section>
    """
    return admin_tool_shell("Role Permission Simulator", "Quickly preview access by user and server role.", body, users=users, guild_options=options, username=username, guild_id=guild_id, preview_url=preview_url)


@app.route("/admin/install-success")
def admin_install_success():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    config_data = load_config()
    rows = build_onboarding_rows(config_data)
    app_info = public_app_metadata()
    body = """
    <section class="panel"><h2>First Install Success Screen</h2><div class="grid"><div class="metric"><strong>{{ rows|length }}</strong><span>Configured Servers</span></div><div class="metric"><strong>{{ 'Ready' if app_info.invite_url else 'Missing' }}</strong><span>Invite Bot</span></div><div class="metric"><strong>/sana</strong><span>Default Command</span></div></div></section>
    <section class="panel"><h2>Install On Another Server</h2><p class="muted">Use this on a fresh Linux host. It verifies the release checksum before running the interactive installer.</p><pre id="sdac-install-command">bash -c "$(curl --proto '=https' --tlsv1.2 -fsSL https://github.com/BaytaeTistear/SDAC-Bot/releases/download/latest-experimental/sana-install)"</pre><button type="button" onclick="navigator.clipboard.writeText(document.getElementById('sdac-install-command').textContent.trim())">Copy Install Command</button></section>
    <section class="panel"><h2>Next Steps</h2><div class="action-list"><div class="action"><div><h3>Invite Sana-Chan</h3><p class="muted">Install with bot and applications.commands scopes.</p></div><a class="button" href="{{ url_for('bot_invite') }}">Open</a></div><div class="action"><div><h3>Run Setup Wizard</h3><p class="muted">Pick channels, categories, command name, and setup tests.</p></div><a class="button secondary" href="{{ url_for('admin_setup_wizard', key=admin_key) }}">Open</a></div><div class="action"><div><h3>Open Wiki</h3><p class="muted">Share docs with server owners and moderators.</p></div><a class="button secondary" href="{{ app_info.wiki_url }}">Open</a></div></div></section>
    <section class="panel"><h2>Server Results</h2><table><thead><tr><th scope="col">Server</th><th scope="col">Score</th><th scope="col">Required</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{ row.name }}</td><td>{{ row.health_score }}%</td><td>{{ row.complete_count }} / {{ row.total_count }}</td></tr>{% else %}<tr><td colspan="3" class="muted">No servers configured yet.</td></tr>{% endfor %}</tbody></table></section>
    """
    return admin_tool_shell("First Install Success", "A clean post-setup screen for server owners.", body, rows=rows, app_info=app_info)


@app.route("/admin/release-notes-preview")
def admin_release_notes_preview():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    notes = top_release_notes_entry()
    body = """
    <section class="panel"><h2>Release Notes Preview</h2><p class="muted">Only this top entry should be used for the next GitHub release notes.</p><pre>{{ notes }}</pre></section>
    <section class="panel"><h2>Publish Commands</h2><p><code>tools\\release_official.ps1 -Version 4.3.0</code></p><p><code>sana-update latest-official</code></p></section>
    """
    return admin_tool_shell("Release Notes Preview", "Verify the next release notes before publishing.", body, notes=notes)


@app.route("/admin/self-tests")
def admin_self_tests():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    body = """
    <section class="panel"><h2>Self-Test Buttons</h2><table><thead><tr><th scope="col">Test</th><th scope="col">Status</th><th scope="col">Detail</th><th scope="col">Action</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{ row.test }}</td><td class="{{ 'ok' if row.state in ['Ready','Fresh','Script bundled'] else ('warn' if row.state in ['Check'] else 'bad') }}">{{ row.state }}</td><td>{{ row.detail }}</td><td><a class="button secondary" href="{{ row.url }}">Open</a></td></tr>{% endfor %}</tbody></table></section>
    """
    return admin_tool_shell("Self Tests", "Manual self-test buttons for OAuth, heartbeat, upload, vote/review, invite, release, and mobile layout.", body, rows=self_test_rows())


@app.route("/admin/activity-digest")
def admin_activity_digest():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    days = clamp_int(request.args.get("days"), 7, 1, 30)
    rows, recent = admin_activity_digest_rows(days)
    body = """
    <section class="panel"><h2>Admin Activity Digest</h2><form method="get" class="toolbar"><input type="hidden" name="key" value="{{ admin_key }}"><input name="days" value="{{ days }}"><button type="submit">Refresh</button></form><div class="grid">{% for row in rows %}<div class="card"><strong>{{ row.value }}</strong><span>{{ row.area }}</span><p class="muted">{{ row.detail }}</p></div>{% endfor %}</div></section>
    <section class="panel"><h2>Recent Audit</h2><table><thead><tr><th scope="col">When</th><th scope="col">Action</th><th scope="col">Actor</th><th scope="col">Details</th></tr></thead><tbody>{% for row in recent %}<tr><td>{{ row.created_at }}</td><td><code>{{ row.action }}</code></td><td>{{ row.actor_username }}</td><td>{{ row.details }}</td></tr>{% else %}<tr><td colspan="4" class="muted">No recent audit rows.</td></tr>{% endfor %}</tbody></table></section>
    """
    return admin_tool_shell("Admin Activity Digest", "Recent submissions, reports, moderation, config changes, and jobs.", body, days=days, rows=rows, recent=recent)


@app.route("/admin/oauth-diagnostics")
def admin_oauth_diagnostics():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    public_status = public_url_launch_status()
    app_info = public_app_metadata()
    rows = [
        {
            "area": "Public dashboard URL",
            "value": public_status["public_url"] or "Missing",
            "ok": public_status["ok"],
            "detail": public_status["detail"],
        },
        {
            "area": "Discord callback URL",
            "value": public_status["callback_url"] or "Missing",
            "ok": bool(public_status["callback_url"]),
            "detail": "Copy this exact URL into Discord Developer Portal > OAuth2 > Redirects.",
        },
        {
            "area": "OAuth client ID",
            "value": "Configured" if DISCORD_OAUTH_CLIENT_ID else "Missing",
            "ok": bool(DISCORD_OAUTH_CLIENT_ID),
            "detail": "Set SANA_DISCORD_CLIENT_ID from the Discord application OAuth2 page.",
        },
        {
            "area": "OAuth client secret",
            "value": "Configured" if DISCORD_OAUTH_CLIENT_SECRET else "Missing",
            "ok": bool(DISCORD_OAUTH_CLIENT_SECRET),
            "detail": "Set SANA_DISCORD_CLIENT_SECRET from the Discord application OAuth2 page. Do not commit it.",
        },
        {
            "area": "Bot invite client ID",
            "value": app_info.get("client_id") or "Missing",
            "ok": bool(app_info.get("client_id")),
            "detail": "Set SDAC_BOT_CLIENT_ID or DISCORD_CLIENT_ID so Invite Bot can generate an OAuth link.",
        },
        {
            "area": "FreeDNS friendly URL",
            "value": os.getenv("SANA_FRIENDLY_URL", os.getenv("SDAC_FRIENDLY_URL", DEFAULT_FRIENDLY_DASHBOARD_URL)),
            "ok": True,
            "detail": "Use this only as a human-friendly redirect unless it is the exact public dashboard URL.",
        },
    ]
    body = """
    <section class="panel"><h2>Discord OAuth Callback</h2><p>Discord must contain this exact redirect URL:</p><p><code>{{ callback_url or 'Set SANA_PUBLIC_URL first' }}</code></p><p class="muted">For Cloudflare quick tunnels this URL changes when the tunnel changes, so update Discord OAuth each time the launcher prints a new URL.</p></section>
    <section class="panel"><h2>OAuth Readiness</h2><table><thead><tr><th scope="col">Area</th><th scope="col">Value</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{ row.area }}</td><td><code>{{ row.value }}</code></td><td class="{{ 'ok' if row.ok else 'warn' }}">{{ 'Ready' if row.ok else 'Needs attention' }}</td><td>{{ row.detail }}</td></tr>{% endfor %}</tbody></table></section>
    <section class="panel"><h2>Where To Check It</h2><ol><li>Open Discord Developer Portal.</li><li>Choose the Sana-Chan application.</li><li>Open OAuth2.</li><li>Under Redirects, add the callback URL shown above.</li><li>Save changes, restart the dashboard if you changed .env, then test Login with Discord.</li></ol></section>
    """
    return admin_tool_shell("OAuth Diagnostics", "Exact callback URL and login readiness for Discord OAuth.", body, callback_url=public_status["callback_url"], rows=rows)

@app.route("/admin/app-store-readiness")
def admin_app_store_readiness():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    rows = app_store_readiness_rows()
    body = """
    <section class="panel"><h2>App Store Readiness</h2><table><thead><tr><th scope="col">Area</th><th scope="col">Value</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead><tbody>{% for row in rows %}<tr><td>{{ row.area }}</td><td><code>{{ row.value }}</code></td><td class="{{ 'ok' if row.ok else 'warn' }}">{{ 'Ready' if row.ok else 'Needs attention' }}</td><td>{{ row.detail }}</td></tr>{% endfor %}</tbody></table></section>
    <section class="panel"><h2>Files To Upload</h2><p><code>dist/Sana-Chan-Android-Release.aab</code></p><p><code>dist/Sana-Chan-Android-Release.aab.sha256</code></p><p class="muted">Keep keystores and private signing files out of GitHub.</p></section>
    """
    return admin_tool_shell("App Store Readiness", "Google Play package, SDK, version, listing, and artifact checklist.", body, rows=rows)

@app.route("/admin/go-live-checklist")
def admin_go_live_checklist():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    checklist, manual_steps = go_live_checklist_rows()
    ready_count = sum(1 for item in checklist if item["ok"])
    blocker_count = sum(1 for item in checklist if not item["ok"] and item["severity"] != "warning")
    warning_count = sum(1 for item in checklist if not item["ok"] and item["severity"] == "warning")
    launch_state = "Ready" if blocker_count == 0 else "Blocked"
    return render_template_string(
        GO_LIVE_CHECKLIST_HTML,
        admin_key=ADMIN_KEY,
        blocker_count=blocker_count,
        checklist=checklist,
        launch_state=launch_state,
        manual_steps=manual_steps,
        ready_count=ready_count,
        release=release_status(),
        total_count=len(checklist),
        warning_count=warning_count,
    )


@app.route("/api/admin/go-live-checklist")
def api_admin_go_live_checklist():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    checklist, manual_steps = go_live_checklist_rows()
    ready_count = sum(1 for item in checklist if item["ok"])
    blocker_count = sum(1 for item in checklist if not item["ok"] and item["severity"] != "warning")
    warning_count = sum(1 for item in checklist if not item["ok"] and item["severity"] == "warning")
    return jsonify({
        "ok": blocker_count == 0,
        "ready_count": ready_count,
        "total_count": len(checklist),
        "blocker_count": blocker_count,
        "warning_count": warning_count,
        "checks": checklist,
        "manual_steps": manual_steps,
        "release": release_status(),
    })

@app.route("/admin/release-checklist")
def admin_release_checklist():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    checklist = release_checklist_rows()
    ready = sum(1 for item in checklist if item["ok"])
    return render_template_string(
        RELEASE_CHECKLIST_HTML,
        admin_key=ADMIN_KEY,
        checklist=checklist,
        max_score=len(checklist),
        release=release_status(),
        score=ready,
    )

@app.route("/admin/releases", methods=["GET", "POST"])
def admin_releases():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        if action == "test_release_notification":
            status = release_status()
            release = status.get("official") or {}
            release_name = release.get("name") or release.get("tag") or "latest-official"
            sent = send_admin_notification(
                "release_announcements",
                (
                    f"Test official release announcement for **{release_name}**.\n"
                    "If you can see this, release announcement routing is working."
                ),
                throttle_key=f"test_release_notification:{time.time()}",
                throttle_seconds=0,
            )
            if sent:
                return redirect(url_for(
                    "admin_releases",
                    key=ADMIN_KEY,
                    notice=f"Sent test release notification to {sent} configured channel(s).",
                ))
            return redirect(url_for(
                "admin_releases",
                key=ADMIN_KEY,
                notice="No release notification channels received the test. Configure `/setnotification release_announcements #channel true` or use Settings > Notifications.",
                error=1,
            ))
    return render_template_string(
        RELEASES_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        error=error,
        notice=notice,
        release_status=release_status(),
        latest_patch_notes=latest_release_note_entry(),
        recent_releases=recent_release_rows(),
        snapshots=latest_deploy_snapshots(),
    )


@app.route("/admin/production-health")
def admin_production_health():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    report = production_health_report(load_config())
    return render_template_string(
        PRODUCTION_HEALTH_HTML,
        admin_key=ADMIN_KEY,
        checks=report["checks"],
        free_backup_options=free_offsite_backup_options(),
        max_score=report["max_score"],
        score=report["score"],
    )


@app.route("/admin/setup-checklist")
def admin_setup_checklist():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    config_data = load_config()
    options = guild_options(config_data)
    selected = admin_selected_guild(options)
    body = """
    <form class="toolbar" method="get">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <select name="guild_id">
            {% for guild in guild_options %}<option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
        </select>
        <button type="submit">Open</button>
    </form>
    <section class="panel">
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Score</th><th scope="col">Required</th><th scope="col">Next Steps</th></tr></thead>
            <tbody>
                {% for row in rows %}
                    <tr>
                        <td><strong>{{ row.guild_name }}</strong><br><code>{{ row.id }}</code></td>
                        <td>{{ row.health_score }}%</td>
                        <td><span class="{{ 'ok' if row.complete_count == row.total_count else 'warn' }}">{{ row.complete_count }}/{{ row.total_count }}</span></td>
                        <td>
                            {% set missing = row["items"] | selectattr('ok', 'equalto', false) | list %}
                            {% if missing %}
                                {% for item in missing[:4] %}<div>{{ item.label }}: <code>{{ item.fix }}</code></div>{% endfor %}
                            {% else %}
                                <span class="ok">Ready</span>
                            {% endif %}
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="4" class="muted">No server setup has been saved yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    """
    return admin_tool_shell(
        "Setup Checklist",
        "A single readiness view for server owners.",
        body,
        guild_options=options,
        rows=setup_checklist_rows(config_data, selected),
        selected_guild_id=selected,
    )


@app.route("/admin/categories", methods=["GET", "POST"])
def admin_category_manager():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    config_data = load_config()
    options = guild_options(config_data)
    allowed_ids = {option["id"] for option in options}
    selected = admin_selected_guild(options)
    if request.method == "POST":
        require_csrf_token()
        guild_id = request.form.get("guild_id", "").strip()
        if guild_id not in allowed_ids:
            abort(403)
        action = request.form.get("action", "").strip()
        guild_config = (config_data.get("guilds") or {}).get(guild_id)
        if not guild_config:
            abort(404)
        categories = guild_config.setdefault("categories", {})
        actor_id, actor_name = web_actor()
        try:
            if action == "save_category":
                category = clean_category_name(request.form.get("category"))
                channel_id = nullable_channel_id(request.form.get("channel_id"))
                if not category or not channel_id:
                    raise ValueError("Category and channel ID are required.")
                categories[category] = channel_id
                message = f"Category {category} saved."
            elif action == "rename_category":
                old_category = clean_category_name(request.form.get("old_category"))
                new_category = clean_category_name(request.form.get("new_category"))
                if not old_category or old_category not in categories:
                    raise ValueError("Choose an existing category to rename.")
                if not new_category:
                    raise ValueError("New category name is required.")
                categories[new_category] = categories.pop(old_category)
                message = f"Category {old_category} renamed to {new_category}."
            elif action == "delete_category":
                category = clean_category_name(request.form.get("category"))
                if not category:
                    raise ValueError("Category is required.")
                categories.pop(category, None)
                message = f"Category {category} deleted."
            else:
                abort(400)
        except ValueError as exc:
            return redirect(url_for("admin_category_manager", key=ADMIN_KEY, guild_id=guild_id, notice=str(exc), error=1))
        save_config(config_data)
        with database() as connection:
            add_admin_audit_log(connection, guild_id, f"dashboard_{action}", actor_id, actor_name, "guild", guild_id, message)
        clear_runtime_caches()
        return redirect(url_for("admin_category_manager", key=ADMIN_KEY, guild_id=guild_id, notice=message))
    body = """
    <form class="toolbar" method="get">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <select name="guild_id">
            {% for guild in guild_options %}<option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
        </select>
        <button type="submit">Open</button>
    </form>
    {% for server in rows %}
        {% if server.id == selected_guild_id %}
        <section class="panel">
            <h2>{{ server.name }}</h2>
            <form class="toolbar" method="post">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <input type="hidden" name="guild_id" value="{{ server.id }}">
                <input type="hidden" name="action" value="save_category">
                <input name="category" placeholder="category">
                <input name="channel_id" placeholder="Discord channel ID">
                <button type="submit">Save Category</button>
            </form>
            <table>
                <thead><tr><th scope="col">Category</th><th scope="col">Channel</th><th scope="col">Rename</th><th scope="col">Delete</th></tr></thead>
                <tbody>
                    {% for category, channel_id in server.categories %}
                        <tr>
                            <td><code>{{ category }}</code></td>
                            <td><code>{{ channel_id }}</code></td>
                            <td>
                                <form class="toolbar" method="post">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="guild_id" value="{{ server.id }}">
                                    <input type="hidden" name="action" value="rename_category">
                                    <input type="hidden" name="old_category" value="{{ category }}">
                                    <input name="new_category" placeholder="new name">
                                    <button class="secondary" type="submit">Rename</button>
                                </form>
                            </td>
                            <td>
                                <form method="post">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="guild_id" value="{{ server.id }}">
                                    <input type="hidden" name="action" value="delete_category">
                                    <input type="hidden" name="category" value="{{ category }}">
                                    <button class="danger" type="submit">Delete</button>
                                </form>
                            </td>
                        </tr>
                    {% else %}
                        <tr><td colspan="4" class="muted">No categories set.</td></tr>
                    {% endfor %}
                </tbody>
            </table>
        </section>
        {% endif %}
    {% endfor %}
    """
    return admin_tool_shell(
        "Category Manager",
        "Add, rename, and delete repost categories from one focused page.",
        body,
        guild_options=options,
        rows=category_manager_rows(config_data, allowed_ids),
        selected_guild_id=selected,
    )


@app.route("/admin/permission-health")
def admin_permission_health():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    config_data = load_config()
    options = guild_options(config_data)
    selected = request.args.get("guild_id", "all").strip()
    if selected == "all":
        selected = ""
    elif selected not in {option["id"] for option in options}:
        selected = admin_selected_guild(options)
    body = """
    <form class="toolbar" method="get">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <select name="guild_id">
            <option value="all" {% if not selected_guild_id %}selected{% endif %}>All allowed servers</option>
            {% for guild in guild_options %}<option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
        </select>
        <button type="submit">Check</button>
    </form>
    <section class="panel">
        <p class="muted">This page checks SDAC channel configuration. Live Discord permission checks still happen through the bot diagnostics.</p>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Item</th><th scope="col">State</th><th scope="col">Channel</th><th scope="col">Why It Matters</th></tr></thead>
            <tbody>
                {% for row in rows %}
                    <tr>
                        <td>{{ row.guild_name }}</td>
                        <td>{{ row.label }}</td>
                        <td><span class="{{ row.class }}">{{ row.state }}</span></td>
                        <td><code>{{ row.channel_id or '-' }}</code></td>
                        <td>{{ row.detail }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No configured servers are visible to this account.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    """
    return admin_tool_shell(
        "Permission Health",
        "A quick channel-readiness view before Discord actions fail.",
        body,
        guild_options=options,
        rows=permission_health_rows(config_data, {option["id"] for option in options}, selected),
        selected_guild_id=selected,
    )


@app.route("/admin/global-control")
def admin_global_control():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    config_data = load_config()
    allowed_ids = current_admin_allowed_guild_ids(config_data)
    release_banner = release_banner_context()
    body = """
    <section class="panel">
        <div class="grid">
            <div class="card"><strong>{{ release.installed }}</strong><span>Running</span></div>
            <div class="card"><strong>{{ release.experimental }}</strong><span>Experimental</span></div>
            <div class="card"><strong>{{ release.official }}</strong><span>Official</span></div>
        </div>
    </section>
    <section class="panel">
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Submissions</th><th scope="col">Pending</th><th scope="col">Reports</th><th scope="col">Issues</th><th scope="col">Actions</th></tr></thead>
            <tbody>
                {% for row in rows %}
                    <tr>
                        <td><strong>{{ row.name }}</strong><br><code>{{ row.id }}</code></td>
                        <td>{{ row.total }} total<br>{{ row.posted }} posted</td>
                        <td>{{ row.pending }}</td>
                        <td>{{ row.reports }}</td>
                        <td>{% if row.issues %}{{ row.issues | join(', ') }}{% else %}<span class="ok">None</span>{% endif %}</td>
                        <td><a href="{{ url_for('admin_staff_home', key=admin_key, guild_id=row.id) }}">Open</a></td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No servers visible.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    """
    return admin_tool_shell(
        "Global Control Room",
        "Bot-owner view of all servers and the things most likely to need attention.",
        body,
        release=release_banner,
        rows=global_control_rows(config_data, allowed_ids),
    )


@app.route("/admin/config-history")
def admin_config_history():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    config_data = load_config()
    options = guild_options(config_data)
    selected = request.args.get("guild_id", "all").strip()
    if selected == "all":
        selected = ""
    elif selected not in {option["id"] for option in options}:
        selected = admin_selected_guild(options)
    body = """
    <form class="toolbar" method="get">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <select name="guild_id">
            <option value="all" {% if not selected_guild_id %}selected{% endif %}>All allowed servers</option>
            {% for guild in guild_options %}<option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
        </select>
        <button type="submit">Filter</button>
    </form>
    <section class="panel">
        <table>
            <thead><tr><th scope="col">When</th><th scope="col">Server</th><th scope="col">Action</th><th scope="col">Actor</th><th scope="col">Details</th></tr></thead>
            <tbody>
                {% for row in rows %}
                    <tr>
                        <td>{{ row.created_at }}</td>
                        <td>{{ guild_names.get(row.guild_id, row.guild_id) }}</td>
                        <td><code>{{ row.action }}</code></td>
                        <td>{{ row.actor_username }}</td>
                        <td>{{ row.details }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No config changes were found.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    """
    allowed_ids = {option["id"] for option in options}
    return admin_tool_shell(
        "Config History",
        "Recent setup, category, maintenance, and owner-control changes.",
        body,
        guild_names=guild_name_map(config_data),
        guild_options=options,
        rows=config_history_rows(allowed_ids, selected),
        selected_guild_id=selected,
    )


@app.route("/admin/maintenance-mode", methods=["GET", "POST"])
def admin_maintenance_mode():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    config_data = load_config()
    options = guild_options(config_data)
    allowed_ids = {option["id"] for option in options}
    if request.method == "POST":
        require_csrf_token()
        guild_id = request.form.get("guild_id", "").strip()
        if guild_id not in allowed_ids:
            abort(403)
        paused = request.form.get("paused") == "1"
        reason = request.form.get("reason", "").strip()[:300]
        guild_config = (config_data.get("guilds") or {}).get(guild_id)
        if not guild_config:
            abort(404)
        guild_config["emergency_paused"] = paused
        guild_config["emergency_reason"] = reason if paused else ""
        save_config(config_data)
        actor_id, actor_name = web_actor()
        details = f"Maintenance mode {'enabled' if paused else 'disabled'}. {reason}".strip()
        with database() as connection:
            add_admin_audit_log(connection, guild_id, "maintenance_mode", actor_id, actor_name, "guild", guild_id, details)
        clear_runtime_caches()
        return redirect(url_for("admin_maintenance_mode", key=ADMIN_KEY, notice=details))
    body = """
    <section class="panel">
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Status</th><th scope="col">Reason</th><th scope="col">Action</th></tr></thead>
            <tbody>
                {% for guild in guilds %}
                    <tr>
                        <td><strong>{{ guild.name }}</strong><br><code>{{ guild.id }}</code></td>
                        <td><span class="{{ 'warn' if guild.paused else 'ok' }}">{{ 'Paused' if guild.paused else 'Open' }}</span></td>
                        <td>{{ guild.reason or '-' }}</td>
                        <td>
                            <form class="toolbar" method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="guild_id" value="{{ guild.id }}">
                                <select name="paused">
                                    <option value="0" {% if not guild.paused %}selected{% endif %}>Open submissions</option>
                                    <option value="1" {% if guild.paused %}selected{% endif %}>Pause submissions</option>
                                </select>
                                <input name="reason" value="{{ guild.reason }}" placeholder="Reason shown to staff">
                                <button type="submit">Save</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="4" class="muted">No servers visible.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    """
    guilds = []
    for option in options:
        guild_config = (config_data.get("guilds") or {}).get(option["id"], {})
        guilds.append({
            "id": option["id"],
            "name": option["name"],
            "paused": bool(guild_config.get("emergency_paused")),
            "reason": guild_config.get("emergency_reason") or "",
        })
    return admin_tool_shell(
        "Maintenance Mode",
        "Pause or resume submissions without digging through full settings.",
        body,
        guilds=guilds,
    )


@app.route("/admin/moderation", methods=["GET", "POST"])
def admin_moderation():
    login_response = require_admin_login()
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    config_data = load_config()
    guild_names = guild_name_map(config_data)
    allowed_moderation_ids = current_admin_allowed_guild_ids(config_data)
    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        actor_id, actor_name = web_actor()
        if action == "bulk_resolve_reports":
            report_ids = [
                int(report_id)
                for report_id in request.form.getlist("report_ids")
                if str(report_id).isdigit()
            ]
            admin_notes = request.form.get("admin_notes", "").strip()[:500]
            if not report_ids:
                return redirect(url_for(
                    "admin_moderation",
                    key=ADMIN_KEY,
                    notice="Choose at least one report.",
                ))
            placeholders = ", ".join("?" for _ in report_ids)
            scope_sql, scope_params = guild_id_filter(
                "guild_id",
                allowed_moderation_ids,
            )
            with database() as connection:
                connection.execute(f"""
                    UPDATE submission_reports
                    SET status = 'resolved',
                        admin_notes = ?,
                        resolved_at = ?
                    WHERE id IN ({placeholders})
                      AND {scope_sql}
                """, [admin_notes, utc_now_iso()] + report_ids + scope_params)
                add_admin_audit_log(
                    connection,
                    None,
                    "dashboard_bulk_resolve_reports",
                    actor_id,
                    actor_name,
                    "submission_report",
                    ",".join(str(report_id) for report_id in report_ids),
                    f"Resolved {len(report_ids)} report(s).",
                )
            return redirect(url_for(
                "admin_moderation",
                key=ADMIN_KEY,
                notice=f"Resolved {len(report_ids)} report(s).",
            ))
        if action == "resolve_report":
            report_id = request.form.get("report_id", "").strip()
            admin_notes = request.form.get("admin_notes", "").strip()[:500]
            with database() as connection:
                report = connection.execute("""
                    SELECT *
                    FROM submission_reports
                    WHERE id = ?
                """, (report_id,)).fetchone()
                if report and not can_admin_access_guild(
                    report["guild_id"],
                    config_data,
                ):
                    abort(403)
                if report:
                    connection.execute("""
                        UPDATE submission_reports
                        SET status = 'resolved',
                            admin_notes = ?,
                            resolved_at = ?
                        WHERE id = ?
                    """, (admin_notes, utc_now_iso(), report["id"]))
                    add_admin_audit_log(
                        connection,
                        report["guild_id"],
                        "submission_report_resolved",
                        actor_id,
                        actor_name,
                        "submission_report",
                        report["id"],
                        admin_notes or "Marked reviewed.",
                    )
                    notice = "Report marked reviewed."
                else:
                    notice = "Report not found."
            clear_runtime_caches()
            return redirect(url_for(
                "admin_moderation",
                key=ADMIN_KEY,
                notice=notice,
            ))

    with closing(connect_db()) as connection:
        scope_sql, scope_params = guild_id_filter(
            "reports.guild_id",
            allowed_moderation_ids,
        )
        reports = connection.execute(f"""
            SELECT reports.id, reports.submission_id, reports.guild_id,
                   reports.reporter_name, reports.reason, reports.created_at
            FROM submission_reports AS reports
            WHERE reports.status = 'open'
              AND {scope_sql}
            ORDER BY reports.created_at DESC, reports.id DESC
            LIMIT 50
        """, scope_params).fetchall()
        scope_sql, scope_params = guild_id_filter(
            "guild_id",
            allowed_moderation_ids,
        )
        pending_rows = connection.execute(f"""
            SELECT *
            FROM submissions
            WHERE status IN ('pending', 'needs_review')
              AND {scope_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT 50
        """, scope_params).fetchall()
        history = connection.execute(f"""
            SELECT guild_id, submission_id, action, actor_username,
                   details, created_at
            FROM moderation_history
            WHERE {scope_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT 50
        """, scope_params).fetchall()
    pending_posts = [prepare_post(row) for row in pending_rows]
    return render_template_string(
        MODERATION_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        guild_names=guild_names,
        history=history,
        notice=notice,
        pending_posts=pending_posts,
        reports=reports,
    )


@app.route("/admin/removal-reasons")
def admin_removal_reasons():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    return render_template_string(
        REMOVAL_REASONS_HTML,
        admin_key=ADMIN_KEY,
        removal_reasons=MODERATION_REMOVAL_REASONS,
    )


@app.route("/admin/onboarding")
def admin_onboarding():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    config_data = load_config()
    return render_template_string(
        ONBOARDING_HTML,
        admin_key=ADMIN_KEY,
        invite_url=bot_invite_url(),
        servers=build_onboarding_rows(config_data),
        setup_templates=SETUP_TEMPLATE_ROWS,
    )


@app.route("/admin/theme", methods=["GET", "POST"])
def admin_theme():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    if request.method == "POST":
        require_csrf_token()
        try:
            update_dashboard_theme(request.form, request.files.get("background_file"))
            return redirect(url_for("admin_theme", key=ADMIN_KEY, notice="Theme saved across all pages."))
        except (ValueError, OSError) as exc:
            notice = str(exc)
            error = True
    return render_template_string(
        THEME_HTML,
        admin_key=ADMIN_KEY,
        color_fields=[
            ("primary", "Primary"),
            ("secondary", "Secondary"),
            ("accent", "Accent"),
            ("background", "Page Background"),
            ("surface", "Panels"),
            ("sidebar", "Sidebar"),
            ("text", "Text"),
            ("muted", "Muted Text"),
        ],
        csrf_token=get_csrf_token(),
        error=error,
        notice=notice,
        theme=dashboard_theme(),
    )


@app.route("/admin/layout", methods=["GET", "POST"])
def admin_layout():
    login_response = require_admin_login("owner")
    if login_response:
        return login_response
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    layout = dashboard_layout()
    if request.method == "POST":
        require_csrf_token()
        try:
            update_dashboard_layout(request.form)
            return redirect(url_for("admin_layout", key=ADMIN_KEY, notice="Layout saved across all pages."))
        except ValueError as exc:
            notice = str(exc)
            error = True
        layout = dashboard_layout()
    return render_template_string(
        LAYOUT_HTML,
        admin_key=ADMIN_KEY,
        background_positions=[
            ("center", "Center"),
            ("top", "Top"),
            ("bottom", "Bottom"),
            ("left", "Left"),
            ("right", "Right"),
        ],
        csrf_token=get_csrf_token(),
        densities=[
            ("comfortable", "Comfortable"),
            ("compact", "Compact"),
            ("spacious", "Spacious"),
        ],
        error=error,
        item_defaults_json=json.dumps(layout_item_defaults()),
        item_properties_json=html.escape(json.dumps(layout.get("item_properties") or {}), quote=True),
        layout=layout,
        layout_items=layout_items_for_editor(layout),
        menu_button_alignments=[
            ("page_left", "Page Left"),
            ("sidebar_edge", "Sidebar Edge"),
            ("viewport_left", "Viewport Left"),
        ],
        notice=notice,
    )


@app.route("/admin/server-switcher")
def admin_server_switcher():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    return redirect(url_for("index", key=ADMIN_KEY, guild_id=request.args.get("guild_id", "all")))


@app.route("/admin/owner-portal", methods=["GET", "POST"])
def admin_owner_portal():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    notice = request.args.get("notice", "")
    if request.method == "POST":
        require_admin_login("bot_owner")
        require_csrf_token()
        action = request.form.get("action", "")
        guild_id = request.form.get("guild_id", "").strip()
        config_data = load_config()
        guild_config = (config_data.get("guilds") or {}).get(guild_id)
        if not guild_config:
            abort(404)
        if action not in {"disable_bot_access", "enable_bot_access"}:
            abort(400)
        contact = request.form.get("contact", "").strip()[:500]
        reason = request.form.get("reason", "").strip()[:500]
        disabled = action == "disable_bot_access"
        guild_config["bot_access_disabled"] = disabled
        guild_config["bot_access_contact"] = contact
        guild_config["bot_access_reason"] = reason
        save_config(config_data)
        actor_id, actor_name = web_actor()
        with database() as connection:
            add_admin_audit_log(
                connection,
                guild_id,
                action,
                actor_id,
                actor_name,
                "guild",
                guild_id,
                json.dumps({
                    "disabled": disabled,
                    "contact": contact,
                    "reason": reason,
                }, separators=(",", ":")),
            )
        state = "removed" if disabled else "restored"
        return redirect(url_for(
            "admin_owner_portal",
            key=ADMIN_KEY,
            notice=f"Bot access {state} for {guild_config.get('guild_name') or guild_id}.",
        ))
    return render_template_string(
        OWNER_PORTAL_HTML,
        admin_key=ADMIN_KEY,
        can_manage_bot_access=has_admin_role("bot_owner"),
        csrf_token=get_csrf_token(),
        notice=notice,
        servers=owner_portal_rows(),
    )


@app.route("/admin/server-health")
def admin_server_health_cards():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    return render_template_string(
        SERVER_HEALTH_CARDS_HTML,
        admin_key=ADMIN_KEY,
        servers=server_health_card_rows(),
    )


@app.route("/admin/seasons", methods=["GET", "POST"])
def admin_seasons():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    notice = request.args.get("notice", "")
    config_data = load_config()
    options = guild_options(config_data)
    valid_guild_ids = {option["id"] for option in options}
    actor_id, actor_name = web_actor()

    if request.method == "POST":
        require_csrf_token()
        action = request.form.get("action", "")
        if action == "create_season":
            guild_id = request.form.get("guild_id", "").strip()
            if guild_id not in valid_guild_ids:
                abort(400)
            name = request.form.get("name", "").strip()[:120]
            starts_at = request.form.get("starts_at", "").strip()
            ends_at = request.form.get("ends_at", "").strip()
            if not name or not starts_at or not ends_at:
                return redirect(url_for(
                    "admin_seasons",
                    key=ADMIN_KEY,
                    notice="Name, start date, and end date are required.",
                ))
            if len(starts_at) == 10:
                starts_at = starts_at + "T00:00:00+00:00"
            if len(ends_at) == 10:
                ends_at = ends_at + "T23:59:59+00:00"
            now = utc_now_iso()
            with database() as connection:
                cursor = connection.execute("""
                    INSERT INTO game_seasons (
                        guild_id, name, starts_at, ends_at, status,
                        created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, 'active', ?, ?)
                """, (guild_id, name, starts_at, ends_at, now, now))
                season_id = cursor.lastrowid
                add_admin_audit_log(
                    connection,
                    guild_id,
                    "dashboard_create_game_season",
                    actor_id,
                    actor_name,
                    "game_season",
                    season_id,
                    f"Created season {name}.",
                )
            return redirect(url_for(
                "admin_seasons",
                key=ADMIN_KEY,
                notice=f"Season {name} created.",
            ))

        if action == "close_season":
            season_id = int(request.form.get("season_id", "0") or 0)
            with database() as connection:
                season = connection.execute("""
                    SELECT *
                    FROM game_seasons
                    WHERE id = ?
                """, (season_id,)).fetchone()
                if not season:
                    abort(404)
                leaderboard = season_leaderboard(connection, season, limit=1)
                winner = leaderboard[0] if leaderboard else None
                connection.execute("""
                    UPDATE game_seasons
                    SET status = 'closed',
                        winner_user_id = ?,
                        winner_username = ?,
                        winner_points = ?,
                        updated_at = ?
                    WHERE id = ?
                """, (
                    winner["user_id"] if winner else "",
                    winner["username"] if winner else "",
                    int(winner["points"] or 0) if winner else 0,
                    utc_now_iso(),
                    season_id,
                ))
                add_admin_audit_log(
                    connection,
                    season["guild_id"],
                    "dashboard_close_game_season",
                    actor_id,
                    actor_name,
                    "game_season",
                    season_id,
                    "Closed season and archived winner.",
                )
            return redirect(url_for(
                "admin_seasons",
                key=ADMIN_KEY,
                notice="Season closed and winner archived.",
            ))

    guild_names = guild_name_map(config_data)
    allowed_season_ids = {option["id"] for option in options}
    with closing(connect_db()) as connection:
        where_sql = ""
        parameters = []
        if current_admin_role() != "bot_owner":
            filter_sql, parameters = guild_id_filter("guild_id", allowed_season_ids)
            where_sql = "WHERE " + filter_sql
        rows = connection.execute(f"""
            SELECT *
            FROM game_seasons
            {where_sql}
            ORDER BY starts_at DESC, id DESC
            LIMIT 100
        """, parameters).fetchall()
        seasons = []
        for row in rows:
            season = dict(row)
            season["guild_name"] = guild_names.get(
                season.get("guild_id"),
                season.get("guild_id") or "Unknown",
            )
            season["leaderboard"] = season_leaderboard(connection, row, limit=10)
            seasons.append(season)

    return render_template_string(
        SEASONS_HTML,
        admin_key=ADMIN_KEY,
        csrf_token=get_csrf_token(),
        guild_options=options,
        notice=notice,
        seasons=seasons,
    )


def admin_staff_home_mode():
    if has_admin_role("bot_owner"):
        return "bot_owner"
    if has_admin_role("owner"):
        return "owner"
    return "moderator"


def staff_home_link(endpoint, selected_server_id=None, **values):
    values.setdefault("key", ADMIN_KEY)
    if selected_server_id:
        values.setdefault("guild_id", selected_server_id)
    return url_for(endpoint, **values)


def count_scoped_rows(connection, table_name, selected_server_id, visible_guild_ids, extra_sql="", extra_params=None):
    if selected_server_id:
        scope_sql = "guild_id = ?"
        scope_params = [selected_server_id]
    else:
        scope_sql, scope_params = guild_id_filter("guild_id", visible_guild_ids)
    params = list(scope_params)
    if extra_params:
        params.extend(extra_params)
    return connection.execute(
        f"SELECT COUNT(*) FROM {table_name} WHERE {scope_sql}{extra_sql}",
        params,
    ).fetchone()[0]


def staff_home_setup_status(config_data, selected_server_id, visible_guild_ids):
    guild_configs = config_data.get("guilds") or {}
    if selected_server_id:
        configs = [guild_configs.get(str(selected_server_id), {})]
    else:
        configs = [guild_configs.get(str(guild_id), {}) for guild_id in visible_guild_ids]
    configs = [item for item in configs if item]
    if not configs:
        return [
            {
                "label": "Server Selection",
                "state": "Choose",
                "detail": "Pick a server from the selector to review setup and owner tools.",
                "severity": "warn",
                "url": staff_home_link("admin_server_switcher", selected_server_id),
                "cta": "Choose",
            }
        ]
    missing_submit = sum(1 for item in configs if not item.get("submit_channel"))
    missing_categories = sum(1 for item in configs if not (item.get("categories") or {}))
    approval_without_channel = sum(
        1
        for item in configs
        if item.get("approval_enabled") and not item.get("approval_channel")
    )
    backup_unconfigured = sum(
        1
        for item in configs
        if not ((item.get("external_backup") or {}).get("enabled") and (item.get("external_backup") or {}).get("remote"))
    )
    return [
        {
            "label": "Submit Channel",
            "state": "Ready" if not missing_submit else str(missing_submit),
            "detail": "Every selected server has a submit channel." if not missing_submit else "Servers still need a submit channel.",
            "severity": "" if not missing_submit else "warn",
            "url": staff_home_link("admin_settings", selected_server_id),
            "cta": "Set Channel",
        },
        {
            "label": "Categories",
            "state": "Ready" if not missing_categories else str(missing_categories),
            "detail": "Categories are configured." if not missing_categories else "Servers still need at least one category.",
            "severity": "" if not missing_categories else "warn",
            "url": staff_home_link("admin_category_manager", selected_server_id),
            "cta": "Add Category",
        },
        {
            "label": "Approval Channel",
            "state": "Ready" if not approval_without_channel else str(approval_without_channel),
            "detail": "Approval queues have channels where enabled." if not approval_without_channel else "Approval is enabled without a review channel.",
            "severity": "" if not approval_without_channel else "danger",
            "url": staff_home_link("admin_settings", selected_server_id),
            "cta": "Set Review",
        },
        {
            "label": "Server Backups",
            "state": "Ready" if not backup_unconfigured else str(backup_unconfigured),
            "detail": "External backup targets are configured." if not backup_unconfigured else "Some servers do not have an external backup target.",
            "severity": "" if not backup_unconfigured else "warn",
            "url": staff_home_link("admin_maintenance", selected_server_id),
            "cta": "Open Backups",
        },
    ]


def staff_home_context(mode_key, connection, config_data, selected_server_id, visible_guild_ids):
    summary = admin_dashboard_summary(connection, selected_server_id, visible_guild_ids, request.args.get("metric_range", "all"))
    mode = STAFF_HOME_MODES[mode_key]
    quarantine_count = count_scoped_rows(
        connection,
        "media_quarantine",
        selected_server_id,
        visible_guild_ids,
        " AND status = ?",
        ["quarantined"],
    )
    job_pending = connection.execute(
        "SELECT COUNT(*) FROM background_jobs WHERE status IN ('queued', 'running')"
    ).fetchone()[0]
    if mode_key == "moderator":
        cards = [
            {"label": "Pending Review", "value": summary["pending"]},
            {"label": "Open Reports", "value": summary["open_reports"]},
            {"label": "Quarantine", "value": quarantine_count},
            {"label": "Active Lockouts", "value": summary["lockouts"]},
        ]
        status_items = [
            {
                "label": "Submission Queue",
                "state": "Clear" if not summary["pending"] else str(summary["pending"]),
                "detail": "No submissions need review." if not summary["pending"] else "Submissions are waiting for a moderator decision.",
                "severity": "" if not summary["pending"] else "warn",
            },
            {
                "label": "Reports",
                "state": "Clear" if not summary["open_reports"] else str(summary["open_reports"]),
                "detail": "No public reports are open." if not summary["open_reports"] else "Public reports need review.",
                "severity": "" if not summary["open_reports"] else "warn",
            },
            {
                "label": "Quarantine",
                "state": "Clear" if not quarantine_count else str(quarantine_count),
                "detail": "No quarantined media is waiting." if not quarantine_count else "Quarantined media needs a decision.",
                "severity": "" if not quarantine_count else "danger",
            },
        ]
        actions = [
            {"label": "Review Moderation Queue", "detail": "Pending submissions, public reports, and recent decisions.", "url": staff_home_link("admin_moderation", selected_server_id), "style": ""},
            {"label": "Open Public Submissions", "detail": "Review posted items in the selected server scope.", "url": staff_home_link("index", selected_server_id), "style": "secondary"},
            {"label": "Check Audit History", "detail": "Confirm who took an action and why.", "url": staff_home_link("audit_log", selected_server_id), "style": "secondary"},
            {"label": "One-Click Removal Reasons", "detail": "Use preset removal reasons from the queue or gallery so audit rows stay consistent.", "url": staff_home_link("admin_moderation", selected_server_id), "style": "secondary"},
            {"label": "Manage Polls", "detail": "Create, close, or review website-managed polls.", "url": staff_home_link("admin_polls", selected_server_id), "style": "secondary"},
        ]
    elif mode_key == "owner":
        server_count = len(visible_guild_ids)
        category_count = 0
        for guild_id in visible_guild_ids:
            category_count += len((config_data.get("guilds") or {}).get(str(guild_id), {}).get("categories") or {})
        cards = [
            {"label": "Allowed Servers", "value": server_count},
            {"label": "Configured Categories", "value": category_count},
            {"label": "Pending Review", "value": summary["pending"]},
            {"label": "Media Storage", "value": summary["media_size"]},
        ]
        status_items = staff_home_setup_status(config_data, selected_server_id, visible_guild_ids)
        actions = [
            {"label": "Setup Checklist", "detail": "A focused ready/not-ready list for channels, categories, permissions, backups, and tests.", "url": staff_home_link("admin_setup_checklist", selected_server_id), "style": ""},
            {"label": "Category Manager", "detail": "Add, rename, delete, and audit repost categories without digging through full settings.", "url": staff_home_link("admin_category_manager", selected_server_id), "style": "secondary"},
            {"label": "Permission Health", "detail": "See which configured channels still need attention before Discord actions fail.", "url": staff_home_link("admin_permission_health", selected_server_id), "style": "secondary"},
            {"label": "Setup And Settings", "detail": "Channels, features, limits, moderation, backups, and server import/export.", "url": staff_home_link("admin_settings", selected_server_id), "style": "secondary"},
            {"label": "Server Health Cards", "detail": "Quick per-server setup, storage, backup, game, library, and achievement status.", "url": staff_home_link("admin_server_health_cards", selected_server_id), "style": "secondary"},
            {"label": "Theme And Layout", "detail": "Brand colors, background image, sidebar width, density, and menu placement.", "url": staff_home_link("admin_theme", selected_server_id), "style": "secondary"},
            {"label": "Media And Storage", "detail": "Missing media, oversized files, quarantine, thumbnails, and lifecycle controls.", "url": staff_home_link("admin_media_cleanup", selected_server_id), "style": "secondary"},
            {"label": "Onboarding Checklist", "detail": "Setup score, command hints, templates, and saved setup-test reports.", "url": staff_home_link("admin_onboarding", selected_server_id), "style": "secondary"},
        ]
    else:
        backups = recent_database_backups()
        release = release_status()
        bot_status = read_bot_status()
        restart_warning = bot_restart_warning(bot_status, release)
        production = production_health_report(config_data)
        cards = [
            {"label": "Allowed Servers", "value": len(visible_guild_ids)},
            {"label": "Database", "value": summary["db_size"]},
            {"label": "Queued Jobs", "value": job_pending},
            {
                "label": "Health Score",
                "value": f"{production.get('score', 0)} / {production.get('max_score', 0)}",
                "url": admin_url("admin_production_health"),
            },
        ]
        status_items = [
            {
                "label": "Bot Heartbeat",
                "state": "Seen" if bot_status.get("event") else "Missing",
                "detail": summary["bot_heartbeat"],
                "severity": "" if bot_status.get("event") else "warn",
            },
            {
                "label": "Latest Backup",
                "state": "Ready" if backups else "Missing",
                "detail": backups[0]["modified"] if backups else "No local database backup was found.",
                "severity": "" if backups else "danger",
            },
            {
                "label": "Release Channel",
                "state": release.get("installed_version") or "Unknown",
                "detail": "Official: " + str(release.get("official_version") or "unknown") + "; Experimental: " + str(release.get("experimental_version") or "unknown"),
                "severity": "",
            },
            {
                "label": "Bot Restart",
                "state": "Needed" if restart_warning else "Current",
                "detail": restart_warning or "Bot heartbeat release matches the installed dashboard release.",
                "severity": "warn" if restart_warning else "",
            },
            {
                "label": "Background Jobs",
                "state": str(job_pending),
                "detail": "Queued or running maintenance work.",
                "severity": "warn" if job_pending else "",
            },
        ]
        actions = [
            {"label": "Global Control Room", "detail": "All servers, broken configs, submission volume, reports, and maintenance state in one table.", "url": staff_home_link("admin_global_control", selected_server_id), "style": ""},
            {"label": "Maintenance Mode", "detail": "Pause or resume submissions per server with an owner-facing reason.", "url": staff_home_link("admin_maintenance_mode", selected_server_id), "style": "secondary"},
            {"label": "Config History", "detail": "Recent setup, category, maintenance, and owner-control changes.", "url": staff_home_link("admin_config_history", selected_server_id), "style": "secondary"},
            {"label": "Maintenance", "detail": "Backups, restore tests, checksums, rollback queue, storage forecast, and health.", "url": staff_home_link("admin_maintenance", selected_server_id), "style": "secondary"},
            {"label": "Releases", "detail": "Installed, official, and experimental release status plus notification testing.", "url": staff_home_link("admin_releases", selected_server_id), "style": "secondary"},
            {"label": "Optimization", "detail": "Performance presets, cache metrics, database and media work queues.", "url": staff_home_link("admin_optimization", selected_server_id), "style": "secondary"},
            {"label": "Users And Access", "detail": "Global users, Bot Owner controls, per-server roles, bans, and lockouts.", "url": staff_home_link("admin_users", selected_server_id), "style": "secondary"},
            {"label": "Install Doctor", "detail": "Server install checks, service state, permissions, and production hints.", "url": staff_home_link("admin_install_doctor", selected_server_id), "style": "secondary"},
            {"label": "Server Switcher", "detail": "Jump between server scopes and cross-server views.", "url": staff_home_link("admin_server_switcher", selected_server_id), "style": "secondary"},
        ]
    return {
        "mode": mode,
        "cards": cards,
        "status_items": status_items,
        "actions": actions,
        "release_banner": release_banner_context() if has_admin_role("bot_owner") else None,
    }

def admin_tool_shell(title, subtitle, body_template, **context):
    base_context = {
        "admin_key": ADMIN_KEY,
        "csrf_token": get_csrf_token(),
        "error": request.args.get("error") == "1",
        "notice": request.args.get("notice", ""),
    }
    base_context.update(context)
    body = render_template_string(body_template, **base_context)
    return render_template_string(
        ADMIN_SIMPLE_TOOLS_HTML,
        admin_key=ADMIN_KEY,
        body=body,
        error=base_context["error"],
        notice=base_context["notice"],
        subtitle=subtitle,
        title=title,
    )


def admin_selected_guild(options):
    valid_ids = {option["id"] for option in options}
    requested = request.args.get("guild_id", "").strip()
    if requested in valid_ids:
        return requested
    return options[0]["id"] if options else ""


def category_manager_rows(config_data, allowed_ids):
    rows = []
    for guild_id, guild_config in sorted((config_data.get("guilds") or {}).items()):
        if guild_id not in allowed_ids:
            continue
        categories = guild_config.get("categories") or {}
        rows.append({
            "id": guild_id,
            "name": guild_config.get("guild_name") or f"Discord {guild_id}",
            "categories": sorted(categories.items()),
            "count": len(categories),
        })
    return rows


def setup_checklist_rows(config_data, selected_guild_id=""):
    rows = build_onboarding_rows(config_data)
    if selected_guild_id:
        rows = [row for row in rows if row["id"] == selected_guild_id]
    return rows


def permission_health_rows(config_data, allowed_ids, selected_guild_id=""):
    rows = []
    target_ids = {selected_guild_id} if selected_guild_id else set(allowed_ids)
    for guild_id, guild_config in sorted((config_data.get("guilds") or {}).items()):
        if guild_id not in target_ids:
            continue
        categories = guild_config.get("categories") or {}
        channel_checks = [
            ("Submit channel", guild_config.get("submit_channel"), "Needed for /submit routing."),
            ("Approval channel", guild_config.get("approval_channel"), "Needed when approval mode is enabled."),
            ("Weekly top channel", guild_config.get("daily_top_channel"), "Needed for scheduled top posts."),
            ("Error channel", guild_config.get("error_channel"), "Needed for owner-facing error alerts."),
        ]
        for category, channel_id in sorted(categories.items()):
            channel_checks.append((f"Category: {category}", channel_id, "Needed for Discord reposts."))
        if not categories:
            channel_checks.append(("Categories", "", "At least one category should point to a Discord channel."))
        for label, channel_id, detail in channel_checks:
            rows.append({
                "guild_id": guild_id,
                "guild_name": guild_config.get("guild_name") or f"Discord {guild_id}",
                "label": label,
                "channel_id": channel_id or "",
                "state": "Configured" if channel_id else "Needs channel",
                "class": "ok" if channel_id else "warn",
                "detail": detail,
            })
    return rows


def global_control_rows(config_data, allowed_ids):
    rows = []
    with closing(connect_db()) as connection:
        for guild_id, guild_config in sorted((config_data.get("guilds") or {}).items()):
            if guild_id not in allowed_ids:
                continue
            counts = connection.execute("""
                SELECT
                    SUM(CASE WHEN status = 'posted' THEN 1 ELSE 0 END) AS posted,
                    SUM(CASE WHEN status IN ('pending', 'needs_review') THEN 1 ELSE 0 END) AS pending,
                    COUNT(*) AS total
                FROM submissions
                WHERE guild_id = ?
            """, (guild_id,)).fetchone()
            open_reports = connection.execute("""
                SELECT COUNT(*)
                FROM submission_reports
                WHERE guild_id = ? AND status = 'open'
            """, (guild_id,)).fetchone()[0]
            issues = []
            if not guild_config.get("submit_channel"):
                issues.append("submit channel")
            if not (guild_config.get("categories") or {}):
                issues.append("categories")
            if guild_config.get("emergency_paused"):
                issues.append("maintenance mode")
            if guild_config.get("bot_access_disabled"):
                issues.append("bot access disabled")
            rows.append({
                "id": guild_id,
                "name": guild_config.get("guild_name") or f"Discord {guild_id}",
                "posted": counts["posted"] or 0,
                "pending": counts["pending"] or 0,
                "total": counts["total"] or 0,
                "reports": open_reports,
                "issues": issues,
            })
    return rows


def config_history_rows(allowed_ids, selected_guild_id=""):
    scope_ids = {selected_guild_id} if selected_guild_id else set(allowed_ids)
    scope_sql, scope_params = guild_id_filter("guild_id", scope_ids)
    with closing(connect_db()) as connection:
        return connection.execute(f"""
            SELECT guild_id, action, actor_username, target_type, target_id,
                   details, created_at
            FROM admin_audit_log
            WHERE {scope_sql}
              AND (
                    action LIKE 'dashboard_save%'
                 OR action LIKE 'dashboard_delete%'
                 OR action LIKE 'dashboard_rename%'
                 OR action LIKE 'disable_bot_access%'
                 OR action LIKE 'enable_bot_access%'
                 OR action LIKE 'maintenance_mode%'
              )
            ORDER BY created_at DESC, id DESC
            LIMIT 100
        """, scope_params).fetchall()


def release_banner_context():
    status = release_status()
    installed = status.get("installed_version") or os.getenv("SDAC_RELEASE") or "development"
    experimental = status.get("experimental_version") or "unknown"
    official = status.get("official_version") or "unknown"
    return {
        "installed": installed,
        "experimental": experimental,
        "official": official,
        "detail": f"Running {installed}. Latest official {official}; latest experimental {experimental}.",
    }


def dashboard_remove_reason(form):
    preset = form.get("reason_preset", "").strip()
    custom = form.get("reason", "").strip()[:300]
    label = dict(MODERATION_REMOVAL_REASONS).get(preset, "")
    if preset == "custom":
        return custom or "Custom removal"
    if custom and label:
        return f"{label}: {custom}"
    return label or custom or "Removed from dashboard"


def dashboard_submission_range(range_key):
    now = datetime.now(timezone.utc)
    range_key = str(range_key or "all").strip().casefold()
    if range_key == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif range_key == "week":
        start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    elif range_key == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif range_key == "year":
        start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        return "all", None
    return range_key, start.isoformat()


def admin_dashboard_summary(connection, selected_server_id, visible_guild_ids, range_key):
    range_key, start_at = dashboard_submission_range(range_key)
    summary_cache_key = cache_key(
        "admin_summary",
        selected_server_id or "all",
        ",".join(sorted(str(item) for item in visible_guild_ids)),
        range_key,
    )
    cached = ttl_cache_get(summary_cache_key)
    if cached is not None:
        return cached
    scope_sql, scope_params = guild_id_filter("guild_id", visible_guild_ids)
    where = [scope_sql]
    params = list(scope_params)
    if selected_server_id:
        where = ["guild_id = ?"]
        params = [selected_server_id]
    if start_at:
        where.append("COALESCE(created_at, submitted_at) >= ?")
        params.append(start_at)
    where_sql = " WHERE " + " AND ".join(where)
    base_scope = " WHERE " + ("guild_id = ?" if selected_server_id else scope_sql)
    base_params = [selected_server_id] if selected_server_id else list(scope_params)
    backups = recent_database_backups()
    bot_status = read_bot_status()
    summary = {
        "range_key": range_key,
        "submission_count": connection.execute(f"SELECT COUNT(*) FROM submissions{where_sql}", params).fetchone()[0],
        "total_users": connection.execute("SELECT COUNT(DISTINCT user_id) FROM submissions" + base_scope, base_params).fetchone()[0],
        "pending": connection.execute("SELECT COUNT(*) FROM submissions" + base_scope + " AND status IN ('pending', 'needs_review')", base_params).fetchone()[0],
        "posted": connection.execute("SELECT COUNT(*) FROM submissions" + base_scope + " AND status = 'posted'", base_params).fetchone()[0],
        "active_games": connection.execute("SELECT COUNT(*) FROM guess_games" + base_scope + " AND status = 'active'", base_params).fetchone()[0],
        "open_reports": connection.execute("SELECT COUNT(*) FROM submission_reports" + base_scope + " AND status = 'open'", base_params).fetchone()[0],
        "lockouts": connection.execute("SELECT COUNT(*) FROM user_restrictions" + base_scope + " AND active = 1", base_params).fetchone()[0],
        "last_restart": APP_STARTED_AT.strftime("%Y-%m-%d %H:%M UTC"),
        "last_backup": backups[0]["modified"] if backups else "No backup found",
        "bot_heartbeat": bot_status.get("message") or "No heartbeat",
        "db_size": format_bytes(DB_FILE.stat().st_size) if DB_FILE.exists() else "0 B",
        "media_size": format_bytes(media_directory_size()),
    }
    return ttl_cache_set(summary_cache_key, summary, 30)


@app.route("/admin")
@app.route("/admin/moderator")
@app.route("/admin/server-owner")
@app.route("/admin/bot-owner")
def admin_staff_home():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    if request.path.endswith("/bot-owner"):
        requested_mode = "bot_owner"
    elif request.path.endswith("/server-owner"):
        requested_mode = "owner"
    elif request.path.endswith("/moderator"):
        requested_mode = "moderator"
    else:
        requested_mode = admin_staff_home_mode()
    mode_key = requested_mode if has_admin_role(STAFF_HOME_MODES[requested_mode]["required_role"]) else admin_staff_home_mode()
    config_data = load_config()
    mode_required_role = STAFF_HOME_MODES[mode_key]["required_role"]
    options = guild_options(config_data, minimum_role=mode_required_role)
    guild_names = guild_name_map(config_data)
    visible_guild_ids = {option["id"] for option in options}
    selected_server_id = selected_guild_id(options)
    selected_server_name = (
        guild_names.get(selected_server_id, "Selected Server")
        if selected_server_id
        else "All Allowed Servers"
    )
    with closing(connect_db()) as connection:
        context = staff_home_context(
            mode_key,
            connection,
            config_data,
            selected_server_id,
            visible_guild_ids,
        )
    return render_template_string(
        STAFF_HOME_HTML,
        admin_key=ADMIN_KEY,
        guild_options=options,
        selected_guild_id=selected_server_id,
        selected_guild_name=selected_server_name,
        **context,
    )


@app.route("/admin/overview")
def admin_overview():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    config_data = load_config()
    options = guild_options(config_data, minimum_role="moderator")
    guild_names = guild_name_map(config_data)
    visible_guild_ids = {option["id"] for option in options}
    selected_server_id = selected_guild_id(options)
    selected_server_name = (
        guild_names.get(selected_server_id, "Selected Server")
        if selected_server_id
        else "All Discord Servers"
    )
    with closing(connect_db()) as connection:
        summary = admin_dashboard_summary(
            connection,
            selected_server_id,
            visible_guild_ids,
            request.args.get("metric_range", "all"),
        )
    return render_template_string(
        ADMIN_OVERVIEW_HTML,
        admin_key=ADMIN_KEY,
        dashboard_ranges=[
            ("all", "All Time"),
            ("year", "This Year"),
            ("month", "This Month"),
            ("week", "This Week"),
            ("today", "Today"),
        ],
        dashboard_summary=summary,
        guild_options=options,
        selected_guild_id=selected_server_id,
        selected_guild_name=selected_server_name,
    )

@app.route("/")
def index():
    config_data = load_config()
    has_key = request.args.get("key") == ADMIN_KEY
    if is_admin_logged_in() and not has_key:
        values = request.args.to_dict(flat=True)
        values["key"] = ADMIN_KEY
        return redirect(url_for("index", **values))
    is_admin = has_key and is_admin_logged_in()
    if has_key and not is_admin:
        return redirect(url_for(
            "admin_login",
            key=ADMIN_KEY,
            next=request.full_path,
        ))

    server_options = guild_options(config_data, public_only=not is_admin)
    guild_names = guild_name_map(config_data)
    visible_guild_ids = {option["id"] for option in server_options}
    selected_server_id = selected_guild_id(server_options)
    if not is_admin and not selected_server_id:
        visible_guild_ids &= feature_guild_ids(config_data, "cross_server_gallery")
    selected_server_name = (
        guild_names.get(selected_server_id, "Selected Server")
        if selected_server_id
        else "All Discord Servers"
    )
    selected_category = request.args.get("category", "").strip()
    selected_status = request.args.get("status", "").strip()
    selected_sort = request.args.get("sort", "newest").strip()
    selected_month = request.args.get("month", "").strip()
    search_query = request.args.get("q", "").strip()
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    page = positive_page(request.args.get("page"))
    if selected_sort not in {"newest", "votes"}:
        selected_sort = "newest"

    public_cache_key = None
    if not is_admin and not is_account_logged_in() and not notice and not error and request.method == "GET":
        public_cache_key = cache_key(
            "index",
            selected_server_id or "all",
            selected_category,
            selected_sort,
            selected_month,
            search_query,
            page,
        )
        cached = cached_public_page(public_cache_key)
        if cached is not None:
            return cached

    with closing(connect_db()) as connection:
        months = available_submission_months(
            connection,
            selected_server_id,
            guild_ids=visible_guild_ids if not is_admin and not selected_server_id else None,
        )
        category_conditions = ["category IS NOT NULL", "category != ''"]
        category_parameters = []
        if not is_admin:
            category_conditions.append("status = 'posted'")
        if selected_server_id:
            category_conditions.append("guild_id = ?")
            category_parameters.append(selected_server_id)
        elif not is_admin:
            visible_filter, visible_params = guild_id_filter(
                "guild_id",
                visible_guild_ids,
            )
            category_conditions.append(visible_filter)
            category_parameters.extend(visible_params)
        category_where = " WHERE " + " AND ".join(category_conditions)
        categories = [
            row["category"]
            for row in connection.execute(f"""
                SELECT DISTINCT category
                FROM submissions
                {category_where}
                ORDER BY category
            """, category_parameters)
        ]

        if selected_month:
            preserve_monthly_submission_top(connection, selected_month)
            connection.commit()
            where = ["month = ?"]
            parameters = [selected_month]
            if selected_server_id:
                where.append("guild_id = ?")
                parameters.append(selected_server_id)
            elif not is_admin:
                visible_filter, visible_params = guild_id_filter(
                    "guild_id",
                    visible_guild_ids,
                )
                where.append(visible_filter)
                parameters.extend(visible_params)
            if selected_category:
                where.append("category = ?")
                parameters.append(selected_category)
            if search_query:
                where.append("""
                    (
                        CAST(submission_id AS TEXT) = ?
                        OR username LIKE ?
                        OR category LIKE ?
                        OR message_text LIKE ?
                    )
                """)
                like_query = f"%{search_query}%"
                parameters.extend([
                    search_query,
                    like_query,
                    like_query,
                    like_query,
                ])
            where_sql = " WHERE " + " AND ".join(where)
            total_items = connection.execute(
                f"SELECT COUNT(*) FROM monthly_submission_top{where_sql}",
                parameters,
            ).fetchone()[0]
            total_pages = max(1, math.ceil(total_items / PAGE_SIZE))
            page = min(page, total_pages)
            rows = connection.execute(
                f"""
                    SELECT
                        submission_id AS id,
                        guild_id,
                        original_message_id,
                        repost_message_id,
                        repost_channel_id,
                        NULL AS approval_message_id,
                        NULL AS approval_channel_id,
                        user_id,
                        username,
                        category,
                        message_text,
                        file_paths,
                        media_paths,
                        media_names,
                        media_types,
                        media_sizes,
                        media_metadata_json,
                        NULL AS media_hashes,
                        0 AS spam_score,
                        '[]' AS spam_reasons_json,
                        stars,
                        voters,
                        'posted' AS status,
                        submitted_at,
                        created_at,
                        NULL AS approved_at,
                        NULL AS daily_posted_at
                    FROM monthly_submission_top
                    {where_sql}
                    ORDER BY category ASC, rank ASC
                    LIMIT ? OFFSET ?
                """,
                parameters + [PAGE_SIZE, (page - 1) * PAGE_SIZE],
            ).fetchall()
        else:
            where = []
            parameters = []
            if not is_admin:
                where.append("status = 'posted'")
            elif selected_status in {"posted", "pending", "needs_review", "removed"}:
                where.append("status = ?")
                parameters.append(selected_status)
            if selected_server_id:
                where.append("guild_id = ?")
                parameters.append(selected_server_id)
            elif not is_admin:
                visible_filter, visible_params = guild_id_filter(
                    "guild_id",
                    visible_guild_ids,
                )
                where.append(visible_filter)
                parameters.extend(visible_params)
            if selected_category:
                where.append("category = ?")
                parameters.append(selected_category)
            if search_query:
                where.append("""
                    (
                        CAST(id AS TEXT) = ?
                        OR username LIKE ?
                        OR category LIKE ?
                        OR message_text LIKE ?
                    )
                """)
                like_query = f"%{search_query}%"
                parameters.extend([
                    search_query,
                    like_query,
                    like_query,
                    like_query,
                ])

            where_sql = " WHERE " + " AND ".join(where) if where else ""
            order_sql = (
                "stars DESC, created_at DESC, id DESC"
                if selected_sort == "votes"
                else "created_at DESC, id DESC"
            )
            total_items = connection.execute(
                f"SELECT COUNT(*) FROM submissions{where_sql}",
                parameters,
            ).fetchone()[0]
            total_pages = max(1, math.ceil(total_items / PAGE_SIZE))
            page = min(page, total_pages)
            rows = connection.execute(
                f"""
                    SELECT *
                    FROM submissions
                    {where_sql}
                    ORDER BY {order_sql}
                    LIMIT ? OFFSET ?
                """,
                parameters + [PAGE_SIZE, (page - 1) * PAGE_SIZE],
            ).fetchall()

    voter_id = current_dashboard_voter_id()
    grouped_posts = {}
    for row in rows:
        post = prepare_post(row)
        voters = get_voters(post.get("voters"))
        post["current_user_voted"] = bool(voter_id and voter_id in voters)
        post["guild_name"] = guild_names.get(
            post.get("guild_id"),
            f"Discord {post.get('guild_id')}" if post.get("guild_id") else "",
        )
        grouped_posts.setdefault(
            post["category"] or "Uncategorized",
            [],
        ).append(post)

    def page_url(page_number):
        values = {
            "category": selected_category,
            "month": selected_month,
            "page": page_number,
            "q": search_query,
            "sort": selected_sort,
            "guild_id": selected_server_id or "all",
        }
        if is_admin:
            values["key"] = ADMIN_KEY
            values["status"] = selected_status
        return url_for("index", **values)

    rendered = render_template_string(
        HTML,
        account_logged_in=is_account_logged_in(),
        account_username=current_account_username(),
        admin_key=ADMIN_KEY,
        categories=categories,
        error=error,
        grouped_posts=grouped_posts,
        csrf_token=get_csrf_token() if (is_admin or is_account_logged_in()) else "",
        guild_options=server_options,
        is_admin=is_admin,
        months=months,
        notice=notice,
        page=page,
        page_url=page_url,
        selected_category=selected_category,
        selected_guild_name=selected_server_name,
        selected_guild_id=selected_server_id,
        selected_month=selected_month,
        search_query=search_query,
        selected_sort=selected_sort,
        selected_status=selected_status,
        total_pages=total_pages,
    )
    if public_cache_key:
        return store_public_page(public_cache_key, rendered)
    return rendered


@app.post("/submission/<int:submission_id>/vote")
def vote_submission(submission_id):
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.referrer or url_for("index")))
    require_csrf_token()

    voter_id = current_dashboard_voter_id()
    if not voter_id:
        return redirect(url_for(
            "account_home",
            notice="Link Discord or finish your account before voting.",
            error=1,
        ))

    config_data = load_config()
    allowed_guild_ids = current_account_allowed_guild_ids(config_data)
    redirect_values = {
        "category": request.args.get("category", "").strip(),
        "guild_id": request.args.get("guild_id", "all").strip() or "all",
        "q": request.args.get("q", "").strip(),
        "sort": request.args.get("sort", "newest").strip() or "newest",
        "status": request.args.get("status", "").strip(),
        "page": positive_page(request.args.get("page")),
    }
    if is_admin_logged_in():
        redirect_values["key"] = ADMIN_KEY

    with database() as connection:
        row = connection.execute(
            "SELECT id, guild_id, status, voters FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
        if not row or row["status"] != "posted":
            return redirect(url_for(
                "index",
                notice="Only posted submissions can be voted on.",
                error=1,
                **redirect_values,
            ))
        if str(row["guild_id"] or "") not in allowed_guild_ids:
            abort(403)

        voters = get_voters(row["voters"])
        if voter_id in voters:
            voters.remove(voter_id)
            delta = -1
            notice = "Vote removed."
        else:
            voters.add(voter_id)
            delta = 1
            notice = "Vote added."
        connection.execute(
            """
            UPDATE submissions
            SET stars = CASE
                    WHEN COALESCE(stars, 0) + ? < 0 THEN 0
                    ELSE COALESCE(stars, 0) + ?
                END,
                voters = ?
            WHERE id = ?
            """,
            (delta, delta, save_voters(voters), row["id"]),
        )

    clear_runtime_caches()
    return redirect(url_for("index", notice=notice, **redirect_values))


@app.route("/about")
def about():
    app_info = public_app_metadata()
    return render_template_string(
        ABOUT_HTML,
        invite_url=app_info["invite_url"],
        app_info=app_info,
    )


@app.route("/invite")
def bot_invite():
    app_info = public_app_metadata()
    config_data = load_config()
    guild_count = len(config_data.get("guilds") or {})
    invite_readiness = [
        {
            "label": "OAuth link",
            "state": "Ready" if app_info.get("invite_url") else "Needs setup",
            "detail": "Discord invite URL is available." if app_info.get("invite_url") else "Set SANA_BOT_CLIENT_ID, SDAC_BOT_CLIENT_ID, or DISCORD_CLIENT_ID.",
        },
        {
            "label": "Discord login",
            "state": "Ready" if oauth_enabled() else "Needs setup",
            "detail": "Dashboard and app login can use Discord OAuth." if oauth_enabled() else "Set Discord client ID and secret before public launch.",
        },
        {
            "label": "Required permissions",
            "state": "Ready" if app_info.get("permissions") else "Default",
            "detail": f"Permissions integer: {app_info.get('permissions') or BOT_INVITE_PERMISSIONS}.",
        },
        {
            "label": "Setup status",
            "state": "Configured" if guild_count else "Waiting",
            "detail": f"{guild_count} server(s) are currently configured. New owners should finish Setup Checklist after invite.",
        },
        {
            "label": "Public docs",
            "state": "Ready" if app_info.get("github_url") and app_info.get("wiki_url") else "Needs links",
            "detail": "GitHub and wiki links are shown below for users and server owners.",
        },
    ]
    return render_template_string(
        BOT_INVITE_HTML,
        app_info=app_info,
        invite_readiness=invite_readiness,
    )


@app.route("/privacy")
def public_privacy_policy():
    app_info = public_app_metadata()
    if app_info["privacy_url"] and not app_info["privacy_url"].rstrip("/").endswith("/privacy"):
        return redirect(app_info["privacy_url"])
    return render_template_string(
        PUBLIC_POLICY_HTML,
        title="Sana-Chan Privacy Policy",
        env_var="SDAC_PRIVACY_URL",
        body="SDAC stores Discord IDs, usernames, submitted media metadata, moderation actions, setup state, and game scores needed to run the bot and dashboard. Server owners should publish their final privacy policy before opening the bot broadly.",
    )


@app.route("/terms")
def public_terms():
    app_info = public_app_metadata()
    if app_info["terms_url"] and not app_info["terms_url"].rstrip("/").endswith("/terms"):
        return redirect(app_info["terms_url"])
    return render_template_string(
        PUBLIC_POLICY_HTML,
        title="Sana-Chan Terms of Service",
        env_var="SDAC_TERMS_URL",
        body="Use SDAC only in Discord servers where you have permission to install and configure bots. Server owners are responsible for moderation, channel permissions, submitted media rules, and public-facing community policy before a broad public release.",
    )


@app.route("/setup-guide")
def setup_guide():
    app_info = public_app_metadata()
    return render_template_string(
        SETUP_GUIDE_HTML,
        invite_url=app_info["invite_url"],
        app_info=app_info,
    )


@app.route("/report/<int:submission_id>", methods=["GET", "POST"])
def report_submission(submission_id):
    config_data = load_config()
    guild_names = guild_name_map(config_data)
    with closing(connect_db()) as connection:
        row = connection.execute("""
            SELECT *
            FROM submissions
            WHERE id = ?
              AND status = 'posted'
        """, (submission_id,)).fetchone()

    if not row:
        abort(404)

    guild_config = (config_data.get("guilds") or {}).get(row["guild_id"], {})
    if not feature_enabled(guild_config, "public_gallery"):
        abort(404)

    notice = ""
    error = False
    if request.method == "POST":
        require_csrf_token()
        reporter_name = request.form.get("reporter_name", "").strip()[:120]
        reason = request.form.get("reason", "").strip()[:1000]
        if not reason:
            notice = "Please include a reason so admins know what to review."
            error = True
        else:
            actor_id = request.remote_addr or "public"
            actor_name = reporter_name or f"public-report@{actor_id}"
            with database() as connection:
                connection.execute("""
                    INSERT INTO submission_reports (
                        submission_id, guild_id, reporter_name,
                        reason, status, created_at
                    )
                    VALUES (?, ?, ?, ?, 'open', ?)
                """, (
                    row["id"],
                    row["guild_id"],
                    actor_name,
                    reason,
                    utc_now_iso(),
                ))
                add_admin_audit_log(
                    connection,
                    row["guild_id"],
                    "submission_report_created",
                    actor_id,
                    actor_name,
                    "submission",
                    row["id"],
                    reason,
                )
            clear_runtime_caches()
            notice = "Report sent. Thank you."

    submission = dict(row)
    submission["guild_name"] = guild_names.get(
        submission.get("guild_id"),
        f"Discord {submission.get('guild_id')}" if submission.get("guild_id") else "",
    )
    return render_template_string(
        REPORT_HTML,
        csrf_token=get_csrf_token(),
        error=error,
        notice=notice,
        submission=submission,
    )


@app.route("/user/<user_id>")
def user_profile(user_id):
    user_id = str(user_id or "").strip()
    if not user_id:
        abort(404)

    config_data = load_config()
    has_key = request.args.get("key") == ADMIN_KEY
    is_admin = has_key and is_admin_logged_in()
    if has_key and not is_admin:
        return redirect(url_for(
            "admin_login",
            key=ADMIN_KEY,
            next=request.full_path,
        ))

    server_options = guild_options(config_data, public_only=not is_admin)
    guild_names = guild_name_map(config_data)
    selected_server_id = selected_guild_id(server_options)
    visible_guild_ids = {option["id"] for option in server_options}

    submission_where = ["user_id = ?", "status = 'posted'"]
    submission_params = [user_id]
    guess_where = ["user_id = ?"]
    guess_params = [user_id]
    correct_where = ["user_id = ?"]
    correct_params = [user_id]
    if selected_server_id:
        submission_where.append("guild_id = ?")
        submission_params.append(selected_server_id)
        guess_where.append("guild_id = ?")
        guess_params.append(selected_server_id)
        correct_where.append("guild_id = ?")
        correct_params.append(selected_server_id)
    elif not is_admin:
        visible_filter, visible_params = guild_id_filter(
            "guild_id",
            visible_guild_ids,
        )
        submission_where.append(visible_filter)
        submission_params.extend(visible_params)
        guess_where.append(visible_filter)
        guess_params.extend(visible_params)
        correct_where.append(visible_filter)
        correct_params.extend(visible_params)

    with closing(connect_db()) as connection:
        stats = connection.execute(f"""
            SELECT
                COALESCE(MAX(NULLIF(username, '')), ?) AS username,
                COUNT(*) AS submissions,
                COALESCE(SUM(stars), 0) AS total_votes
            FROM submissions
            WHERE {" AND ".join(submission_where)}
        """, [user_id] + submission_params).fetchone()
        guess_stats = connection.execute(f"""
            SELECT
                COALESCE(MAX(NULLIF(username, '')), ?) AS username,
                COALESCE(SUM(points), 0) AS points
            FROM guess_points
            WHERE {" AND ".join(guess_where)}
        """, [stats["username"] or user_id] + guess_params).fetchone()
        correct_count = connection.execute(f"""
            SELECT COUNT(*)
            FROM guess_correct_guesses
            WHERE {" AND ".join(correct_where)}
        """, correct_params).fetchone()[0]
        posts = connection.execute(f"""
            SELECT id, guild_id, username, category, stars,
                   created_at, submitted_at
            FROM submissions
            WHERE {" AND ".join(submission_where)}
            ORDER BY created_at DESC, id DESC
            LIMIT 25
        """, submission_params).fetchall()
        monthly_points = connection.execute(f"""
            SELECT month, SUM(points) AS points
            FROM guess_points
            WHERE {" AND ".join(guess_where)}
            GROUP BY month
            ORDER BY month DESC
            LIMIT 12
        """, guess_params).fetchall()

    username = (
        guess_stats["username"]
        or stats["username"]
        or f"Discord user {user_id}"
    )
    profile = {
        "username": username,
        "submissions": stats["submissions"] or 0,
        "total_votes": stats["total_votes"] or 0,
        "guess_points": guess_stats["points"] or 0,
        "correct_guesses": correct_count,
    }
    return render_template_string(
        USER_PROFILE_HTML,
        admin_key=ADMIN_KEY,
        guild_names=guild_names,
        is_admin=is_admin,
        monthly_points=monthly_points,
        posts=posts,
        profile=profile,
        selected_guild_id=selected_server_id,
    )


@app.route("/my-submissions")
@app.route("/me")
def my_submissions():
    config_data = load_config()
    is_admin = is_admin_logged_in()
    account = dashboard_user(current_account_username()) if is_account_logged_in() else None
    if not account and not is_admin:
        return redirect(url_for("account_login", next=request.full_path))
    account_user_id = str((account["discord_user_id"] if account else "") or "").strip()
    # staff can search anyone's submissions; with no search they see their own
    search_query = (request.args.get("q", "").strip() or account_user_id) if is_admin else account_user_id
    server_options = guild_options(config_data, public_only=not is_admin)
    guild_names = guild_name_map(config_data)
    selected_server_id = selected_guild_id(server_options)
    visible_guild_ids = {option["id"] for option in server_options}
    all_rows = []
    page = positive_page(request.args.get("page"))
    total_pages = 1

    if search_query:
        parameters = []
        if search_query.isdigit():
            media_owner = "user_id = ?"
            quote_owner = "submitter_user_id = ?"
            post_owner = "submitter_user_id = ?"
        else:
            media_owner = "username LIKE ?"
            quote_owner = "submitter_name LIKE ?"
            post_owner = "submitter_name LIKE ?"
            search_query = f"%{search_query}%"
        parameters.append(search_query)
        if selected_server_id:
            guild_clause = " AND guild_id = ?"
            guild_parameters = [selected_server_id]
        else:
            guild_clause = ""
            guild_parameters = []
        with closing(connect_db()) as connection:
            media_rows = connection.execute(f"""
                SELECT id, guild_id, category, status,
                       COALESCE(created_at, submitted_at, '') AS created_at
                FROM submissions
                WHERE {media_owner}{guild_clause}
            """, parameters + guild_parameters).fetchall()
            quote_rows = connection.execute(f"""
                SELECT id, guild_id, quote_text, category, status,
                       review_notes, created_at
                FROM community_quotes
                WHERE {quote_owner}{guild_clause}
            """, parameters + guild_parameters).fetchall()
            post_rows = connection.execute(f"""
                SELECT id, guild_id, post_type, title, category, status,
                       review_notes, created_at
                FROM community_posts
                WHERE {post_owner}{guild_clause}
            """, parameters + guild_parameters).fetchall()
        for row in media_rows:
            all_rows.append({
                "id": row["id"], "guild_id": str(row["guild_id"] or ""),
                "type": "Media", "title": f"Media submission #{row['id']}",
                "category": row["category"] or "", "status": row["status"] or "pending",
                "review_notes": "", "created_at": row["created_at"] or "",
                "url": url_for("index", q=row["id"], guild_id=row["guild_id"] or "all"),
                "edit_url": url_for("edit_own_submission", entity_type="media", entity_id=row["id"])
                if account_user_id and (row["status"] or "pending") in {"pending", "quarantined"} else "",
            })
        for row in quote_rows:
            all_rows.append({
                "id": row["id"], "guild_id": str(row["guild_id"] or ""),
                "type": "Quote", "title": community_clean_text(row["quote_text"], 90),
                "category": row["category"] or "", "status": row["status"] or "pending",
                "review_notes": row["review_notes"] or "", "created_at": row["created_at"] or "",
                "url": url_for("community_quotes", guild_id=row["guild_id"]) + "#my-quotes",
                "edit_url": url_for("edit_own_submission", entity_type="quote", entity_id=row["id"])
                if account_user_id and (row["status"] or "pending") in {"pending", "quarantined"} else "",
            })
        for row in post_rows:
            endpoint = "community_events" if row["post_type"] == "event" else "community_meetups"
            all_rows.append({
                "id": row["id"], "guild_id": str(row["guild_id"] or ""),
                "type": "Event" if row["post_type"] == "event" else "Meetup",
                "title": row["title"] or f"Community post #{row['id']}",
                "category": row["category"] or "", "status": row["status"] or "pending",
                "review_notes": row["review_notes"] or "", "created_at": row["created_at"] or "",
                "url": url_for(endpoint, guild_id=row["guild_id"]),
                "edit_url": url_for("edit_own_submission", entity_type="post", entity_id=row["id"])
                if account_user_id and (row["status"] or "pending") in {"pending", "quarantined"} else "",
            })
        if not is_admin:
            all_rows = [row for row in all_rows if row["guild_id"] in visible_guild_ids]
        all_rows.sort(key=lambda row: (row["created_at"], int(row["id"])), reverse=True)
    total_pages = max(1, math.ceil(len(all_rows) / PAGE_SIZE))
    page = min(page, total_pages)
    rows = all_rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]

    def page_url(page_number):
        values = {
            "q": search_query,
            "guild_id": selected_server_id or "all",
            "page": page_number,
        }
        if is_admin:
            values["key"] = ADMIN_KEY
        return url_for("my_submissions", **values)

    return render_template_string(
        MY_SUBMISSIONS_HTML,
        admin_key=ADMIN_KEY,
        guild_names=guild_names,
        guild_options=server_options,
        is_admin=is_admin,
        identity_missing=not search_query,
        page=page,
        page_url=page_url,
        rows=rows,
        search_query=search_query,
        selected_guild_id=selected_server_id,
        total_pages=total_pages,
    )


@app.route("/audit")
@app.route("/admin/audit")
def audit_log():
    login_response = require_admin_login()
    if login_response:
        return login_response

    page = positive_page(request.args.get("page"))
    config_data = load_config()
    server_options = guild_options(config_data)
    selected_server_id = selected_guild_id(server_options)
    action_filter = request.args.get("action", "").strip()
    search_query = request.args.get("q", "").strip()
    actor_filter = request.args.get("actor", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_from):
        date_from = ""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_to):
        date_to = ""

    base_query = """
        SELECT *
        FROM (
            SELECT
                id,
                guild_id,
                action,
                actor_user_id,
                actor_username,
                target_type,
                target_id,
                details,
                created_at
            FROM admin_audit_log
            UNION ALL
            SELECT
                id,
                guild_id,
                'moderation_' || action AS action,
                actor_user_id,
                actor_username,
                'submission' AS target_type,
                CAST(submission_id AS TEXT) AS target_id,
                details,
                created_at
            FROM moderation_history
            UNION ALL
            SELECT
                id,
                guild_id,
                'rate_limit_' || bucket AS action,
                user_id AS actor_user_id,
                username AS actor_username,
                action AS target_type,
                CAST(retry_after_seconds AS TEXT) AS target_id,
                details,
                created_at
            FROM rate_limit_events
        )
    """
    where = []
    parameters = []
    if selected_server_id:
        where.append("guild_id = ?")
        parameters.append(selected_server_id)
    if action_filter:
        where.append("action = ?")
        parameters.append(action_filter)
    if search_query:
        where.append("""
            (
                action LIKE ?
                OR actor_username LIKE ?
                OR target_type LIKE ?
                OR target_id LIKE ?
                OR details LIKE ?
            )
        """)
        like_query = f"%{search_query}%"
        parameters.extend([like_query] * 5)
    if actor_filter:
        where.append("""
            (
                actor_user_id LIKE ?
                OR actor_username LIKE ?
            )
        """)
        like_actor = f"%{actor_filter}%"
        parameters.extend([like_actor, like_actor])
    if date_from:
        where.append("created_at >= ?")
        parameters.append(f"{date_from}T00:00:00")
    if date_to:
        where.append("created_at <= ?")
        parameters.append(f"{date_to}T23:59:59")
    where_sql = " WHERE " + " AND ".join(where) if where else ""

    with closing(connect_db()) as connection:
        action_options = [
            row["action"]
            for row in connection.execute(f"""
                SELECT DISTINCT action
                FROM ({base_query})
                WHERE action IS NOT NULL AND action != ''
                ORDER BY action
            """)
        ]
        total_items = connection.execute(
            f"SELECT COUNT(*) FROM ({base_query}{where_sql})",
            parameters,
        ).fetchone()[0]
        total_pages = max(1, math.ceil(total_items / PAGE_SIZE))
        page = min(page, total_pages)
        rows = connection.execute(f"""
            {base_query}
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
        """, parameters + [PAGE_SIZE, (page - 1) * PAGE_SIZE]).fetchall()

    return render_template_string(
        AUDIT_HTML,
        actor_filter=actor_filter,
        action_filter=action_filter,
        action_options=action_options,
        admin_key=ADMIN_KEY,
        date_from=date_from,
        date_to=date_to,
        guild_options=server_options,
        page=page,
        rows=rows,
        search_query=search_query,
        selected_guild_id=selected_server_id,
        total_pages=total_pages,
    )


@app.route("/guessing")
def guessing_leaderboard():
    config_data = load_config()
    has_key = request.args.get("key") == ADMIN_KEY
    is_admin = has_key and is_admin_logged_in()
    if has_key and not is_admin:
        return redirect(url_for(
            "admin_login",
            key=ADMIN_KEY,
            next=request.full_path,
        ))
    all_server_options = guild_options(config_data, public_only=not is_admin)
    guild_configs = config_data.get("guilds") or {}
    server_options = [
        option
        for option in all_server_options
        if feature_enabled(guild_configs.get(option["id"], {}), "guessing_games")
    ]
    visible_guess_ids = {option["id"] for option in server_options}
    cross_server_ids = visible_guess_ids & feature_guild_ids(
        config_data,
        "cross_server_leaderboard",
    )
    guild_names = guild_name_map(config_data)
    selected_server_id = selected_guild_id(server_options)

    month = request.args.get("month", "").strip()
    page = positive_page(request.args.get("page"))

    public_cache_key = None
    if not is_admin and request.method == "GET":
        public_cache_key = cache_key(
            "guessing",
            selected_server_id or "all",
            month or current_month_key(),
            page,
        )
        cached = cached_public_page(public_cache_key)
        if cached is not None:
            return cached

    with closing(connect_db()) as connection:
        months = available_guess_months(connection, visible_guess_ids)
        if not month:
            month = months[0] if months else current_month_key()
        cross_filter, cross_filter_params = guild_id_filter(
            "guild_id",
            cross_server_ids,
        )
        total_cross = connection.execute("""
            SELECT COUNT(*)
            FROM (
                SELECT user_id
                FROM guess_points
                WHERE month = ?
                  AND """ + cross_filter + """
                GROUP BY user_id
            )
        """, [month] + cross_filter_params).fetchone()[0]
        total_pages = max(1, math.ceil(total_cross / PAGE_SIZE))
        page = min(page, total_pages)
        cross_server_scores = connection.execute("""
            SELECT
                COALESCE(MAX(NULLIF(username, '')), user_id) AS username,
                SUM(points) AS points,
                COUNT(DISTINCT guild_id) AS server_count
            FROM guess_points
            WHERE month = ?
              AND """ + cross_filter + """
            GROUP BY user_id
            ORDER BY points DESC, username ASC
            LIMIT ? OFFSET ?
        """, [month] + cross_filter_params + [
            PAGE_SIZE,
            (page - 1) * PAGE_SIZE,
        ]).fetchall()

        where = ["month = ?"]
        parameters = [month]
        if selected_server_id:
            where.append("guild_id = ?")
            parameters.append(selected_server_id)
        else:
            visible_filter, visible_params = guild_id_filter(
                "guild_id",
                visible_guess_ids,
            )
            where.append(visible_filter)
            parameters.extend(visible_params)
        rows = connection.execute(f"""
            SELECT guild_id, channel_id, username, points
            FROM guess_points
            WHERE {" AND ".join(where)}
            ORDER BY guild_id ASC, channel_id ASC, points DESC, username ASC
        """, parameters).fetchall()

    grouped_lookup = {}
    for row in rows:
        key = (row["guild_id"], row["channel_id"])
        if key not in grouped_lookup:
            grouped_lookup[key] = {
                "guild_id": row["guild_id"],
                "guild_name": guild_names.get(
                    row["guild_id"],
                    f"Discord {row['guild_id']}",
                ),
                "channel_id": row["channel_id"],
                "rows": [],
            }
        grouped_lookup[key]["rows"].append(row)
    grouped_scores = list(grouped_lookup.values())

    selected_guild_name = (
        guild_names.get(selected_server_id, "Selected Server")
        if selected_server_id
        else "All Servers"
    )

    def page_url(page_number):
        values = {
            "guild_id": selected_server_id or "all",
            "month": month,
            "page": page_number,
        }
        if is_admin:
            values["key"] = ADMIN_KEY
        return url_for("guessing_leaderboard", **values)

    rendered = render_template_string(
        GUESSING_HTML,
        admin_key=ADMIN_KEY,
        cross_server_scores=cross_server_scores,
        grouped_scores=grouped_scores,
        guild_options=server_options,
        is_admin=is_admin,
        month=month,
        months=months,
        page=page,
        page_url=page_url,
        selected_guild_id=selected_server_id,
        selected_guild_name=selected_guild_name,
        total_pages=total_pages,
    )
    if public_cache_key:
        return store_public_page(public_cache_key, rendered)
    return rendered


@app.route("/servers")
def servers():
    config_data = load_config()
    options = guild_options(config_data, public_only=True)
    with closing(connect_db()) as connection:
        rows = []
        for option in options:
            submissions = connection.execute("""
                SELECT COUNT(*)
                FROM submissions
                WHERE guild_id = ? AND status = 'posted'
            """, (option["id"],)).fetchone()[0]
            guess_points = connection.execute("""
                SELECT COALESCE(SUM(points), 0)
                FROM guess_points
                WHERE guild_id = ?
            """, (option["id"],)).fetchone()[0]
            categories = len(
                (config_data.get("guilds") or {})
                .get(option["id"], {})
                .get("categories", {})
            )
            rows.append({
                "id": option["id"],
                "name": option["name"],
                "submissions": submissions,
                "guess_points": guess_points,
                "categories": categories,
            })
    return render_template_string(SERVERS_HTML, servers=rows)


@app.route("/stats")
def public_stats():
    config_data = load_config()
    public_guilds = {
        option["id"]: option["name"]
        for option in guild_options(config_data, public_only=True)
        if (config_data.get("guilds") or {})
        .get(option["id"], {})
        .get("public_stats_enabled", True)
    }
    visible_ids = set(public_guilds)
    scope_sql, scope_params = guild_id_filter("guild_id", visible_ids)
    with closing(connect_db()) as connection:
        totals = {
            "Servers": len(public_guilds),
            "Submissions": connection.execute(
                f"SELECT COUNT(*) FROM submissions WHERE status = 'posted' AND {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "Guess Points": connection.execute(
                f"SELECT COALESCE(SUM(points), 0) FROM guess_points WHERE {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "Active Games": connection.execute(
                f"SELECT COUNT(*) FROM guess_games WHERE status = 'active' AND {scope_sql}",
                scope_params,
            ).fetchone()[0],
        }
        servers_rows = []
        for guild_id, name in public_guilds.items():
            servers_rows.append({
                "id": guild_id,
                "name": name,
                "submissions": connection.execute("""
                    SELECT COUNT(*)
                    FROM submissions
                    WHERE guild_id = ? AND status = 'posted'
                """, (guild_id,)).fetchone()[0],
                "guess_points": connection.execute("""
                    SELECT COALESCE(SUM(points), 0)
                    FROM guess_points
                    WHERE guild_id = ?
                """, (guild_id,)).fetchone()[0],
            })
        servers_rows.sort(
            key=lambda row: (row["submissions"], row["guess_points"]),
            reverse=True,
        )
        winners = connection.execute(f"""
            SELECT month, username, SUM(points) AS points
            FROM guess_points
            WHERE {scope_sql}
            GROUP BY month, user_id, username
            ORDER BY month DESC, points DESC, username ASC
            LIMIT 20
        """, scope_params).fetchall()
    return render_template_string(
        PUBLIC_STATS_HTML,
        servers=servers_rows[:10],
        totals=totals,
        winners=winners,
    )


@app.route("/api/stats")
def api_stats():
    config_data = load_config()
    public_guilds = {
        option["id"]: option["name"]
        for option in guild_options(config_data, public_only=True)
        if (config_data.get("guilds") or {})
        .get(option["id"], {})
        .get("public_stats_enabled", True)
    }
    cache_id = cache_key("api_stats", ",".join(sorted(public_guilds)))
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return jsonify(cached)
    scope_sql, scope_params = guild_id_filter("guild_id", set(public_guilds))
    with closing(connect_db()) as connection:
        payload = {
            "servers": len(public_guilds),
            "submissions": connection.execute(
                f"SELECT COUNT(*) FROM submissions WHERE status = 'posted' AND {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "guess_points": connection.execute(
                f"SELECT COALESCE(SUM(points), 0) FROM guess_points WHERE {scope_sql}",
                scope_params,
            ).fetchone()[0],
            "active_games": connection.execute(
                f"SELECT COUNT(*) FROM guess_games WHERE status = 'active' AND {scope_sql}",
                scope_params,
            ).fetchone()[0],
        }
    return jsonify(ttl_cache_set(cache_id, payload, 30))


@app.route("/api/servers")
def api_servers():
    config_data = load_config()
    config_mtime = CONFIG_FILE.stat().st_mtime if CONFIG_FILE.exists() else 0
    cache_id = cache_key("api_servers", config_mtime)
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return jsonify(cached)
    rows = []
    with closing(connect_db()) as connection:
        for option in guild_options(config_data, public_only=True):
            guild_config = (config_data.get("guilds") or {}).get(option["id"], {})
            if not guild_config.get("public_stats_enabled", True):
                continue
            rows.append({
                "id": option["id"],
                "name": option["name"],
                "submissions": connection.execute("""
                    SELECT COUNT(*)
                    FROM submissions
                    WHERE guild_id = ? AND status = 'posted'
                """, (option["id"],)).fetchone()[0],
                "guess_points": connection.execute("""
                    SELECT COALESCE(SUM(points), 0)
                    FROM guess_points
                    WHERE guild_id = ?
                """, (option["id"],)).fetchone()[0],
            })
    payload = {"servers": rows}
    return jsonify(ttl_cache_set(cache_id, payload, 30))


@app.route("/api/leaderboard")
def api_leaderboard():
    config_data = load_config()
    visible_ids = {
        option["id"]
        for option in guild_options(config_data, public_only=True)
        if (config_data.get("guilds") or {})
        .get(option["id"], {})
        .get("public_stats_enabled", True)
    }
    month = request.args.get("month", current_month_key()).strip()
    if not re.match(r"^\d{4}-\d{2}$", month):
        month = current_month_key()
    cache_id = cache_key("api_leaderboard", month, ",".join(sorted(visible_ids)))
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return jsonify(cached)
    scope_sql, scope_params = guild_id_filter("guild_id", visible_ids)
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT guild_id, user_id, username, SUM(points) AS points
            FROM guess_points
            WHERE {scope_sql}
              AND month = ?
            GROUP BY guild_id, user_id, username
            ORDER BY points DESC, username ASC
            LIMIT 25
        """, scope_params + [month]).fetchall()
    payload = {
        "month": month,
        "leaderboard": rows_as_dicts(rows),
    }
    return jsonify(ttl_cache_set(cache_id, payload, 30))


def public_submission_row(row, guild_id):
    """A posted submission for the public API, with links to its media."""
    types = split_values(row["media_types"]) if row["media_types"] else []
    media = []
    for index, value in enumerate(split_values(row["media_paths"] or row["file_paths"])):
        relative_path = media_relative_path(value)
        url = media_url(relative_path, guild_id) if relative_path else None
        if url:
            media.append({"url": url, "type": types[index] if index < len(types) else ""})
    return {
        "id": row["id"],
        "username": row["username"],
        "category": row["category"],
        "stars": row["stars"],
        "created_at": row["created_at"],
        "media": media,
    }


# Read-only public feeds that anyone may read, including sealed-off custom
# pages (which have no origin of their own). No cookies are involved: these
# return the same public data to every caller.
PUBLIC_DATA_ENDPOINTS = {
    "api_stats",
    "api_servers",
    "api_leaderboard",
    "api_server",
    "public_quotes_api",
    "public_community_api",
    "levels.public_api",
}


@app.after_request
def allow_public_data_from_any_page(response):
    if request.endpoint in PUBLIC_DATA_ENDPOINTS and request.method == "GET":
        response.headers.setdefault("Access-Control-Allow-Origin", "*")
    return response


@app.route("/api/server/<guild_id>")
def api_server(guild_id):
    config_data = load_config()
    guild_config = (config_data.get("guilds") or {}).get(str(guild_id))
    if not guild_config or not feature_enabled(guild_config, "public_gallery"):
        abort(404)
    if not guild_config.get("public_stats_enabled", True):
        abort(404)
    cache_id = cache_key("api_server", str(guild_id))
    cached = ttl_cache_get(cache_id)
    if cached is not None:
        return jsonify(cached)
    with closing(connect_db()) as connection:
        recent = connection.execute("""
            SELECT id, username, category, stars, created_at, media_paths, file_paths, media_types
            FROM submissions
            WHERE guild_id = ?
              AND status = 'posted'
            ORDER BY created_at DESC, id DESC
            LIMIT 20
        """, (str(guild_id),)).fetchall()
        totals = {
            "submissions": connection.execute("""
                SELECT COUNT(*)
                FROM submissions
                WHERE guild_id = ? AND status = 'posted'
            """, (str(guild_id),)).fetchone()[0],
            "guess_points": connection.execute("""
                SELECT COALESCE(SUM(points), 0)
                FROM guess_points
                WHERE guild_id = ?
            """, (str(guild_id),)).fetchone()[0],
        }
    payload = {
        "id": str(guild_id),
        "name": (
            guild_config.get("brand_name")
            or guild_config.get("guild_name")
            or f"Discord {guild_id}"
        ),
        "totals": totals,
        "recent_submissions": [public_submission_row(row, guild_id) for row in recent],
    }
    return jsonify(ttl_cache_set(cache_id, payload, 30))


DEFAULT_APP_ALLOWED_ORIGINS = {
    "capacitor://localhost",
    "ionic://localhost",
    "http://localhost",
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    DEFAULT_PUBLIC_DASHBOARD_URL,
    DEFAULT_FRIENDLY_DASHBOARD_URL,
    "http://freethefishies.us.to",
    "https://freethefishies.us.to",
}


def app_allowed_cors_origin():
    origin = request.headers.get("Origin", "").strip().rstrip("/")
    if not origin:
        return ""
    allowed = set(DEFAULT_APP_ALLOWED_ORIGINS)
    allowed.update(
        item.strip().rstrip("/")
        for item in (os.getenv("SANA_APP_ALLOWED_ORIGINS") or os.getenv("SDAC_APP_ALLOWED_ORIGINS", "")).split(",")
        if item.strip()
    )
    if origin in allowed:
        return origin
    return ""


def app_json_response(payload, status=200):
    response = jsonify(payload)
    response.status_code = status
    origin = app_allowed_cors_origin()
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Vary"] = "Origin"
    return response


@app.route("/api/app/bootstrap", methods=["GET", "OPTIONS"])
def api_app_bootstrap():
    if request.method == "OPTIONS":
        return app_json_response({})
    config_data = load_config()
    account_logged_in = is_account_logged_in()
    admin_logged_in = is_admin_logged_in()
    account_role = current_account_role() if account_logged_in else "user"
    current_guild = (
        request.args.get("guild_id")
        or session.get("sdac_guild_id")
        or "all"
    )
    if account_logged_in or admin_logged_in:
        server_rows = sidebar_server_options(config_data)
    else:
        server_rows = guild_options(config_data, public_only=True)
    app_info = public_app_metadata()
    release = release_status()
    installed_version = release.get("installed_version") or release.get("installed") or os.getenv("SDAC_RELEASE") or "development"
    official_version = release.get("official_version") or "unknown"
    experimental_version = release.get("experimental_version") or "unknown"
    configured_tag = release.get("configured_tag") or os.getenv("SDAC_RELEASE_TAG") or "latest-official"
    target_version = official_version if configured_tag == "latest-official" else experimental_version
    update_available = bool(
        target_version
        and target_version not in {"unknown", installed_version}
        and installed_version not in {"development", "unknown", ""}
    )
    session_cookie_name = app.config.get("SESSION_COOKIE_NAME", "session")
    payload = {
        "app": {
            "name": "Sana-Chan",
            "display_name": "Sana-Chan Bot and App",
            "public_name": app_info["name"],
            "tagline": app_info["tagline"],
            "entry_url": url_for("app_home"),
            "manifest_url": url_for("pwa_manifest"),
            "icon_url": url_for("pwa_icon"),
            "invite_url": app_info["invite_url"],
            "support_url": app_info["support_url"],
            "privacy_url": app_info["privacy_url"],
            "terms_url": app_info["terms_url"],
            "github_url": app_info["github_url"],
            "wiki_url": app_info["wiki_url"],
            "version": os.getenv("SANA_APP_VERSION") or os.getenv("SDAC_APP_VERSION") or installed_version,
        },
        "auth": {
            "account_logged_in": account_logged_in,
            "account_username": current_account_username() if account_logged_in else "",
            "account_role": account_role,
            "admin_logged_in": admin_logged_in,
            "admin_username": current_admin_username() if admin_logged_in else "",
            "admin_role": current_admin_role() if admin_logged_in else "",
            "discord_oauth_enabled": oauth_enabled(),
        },
        "theme": dashboard_theme(config_data),
        "layout": dashboard_layout(config_data),
        "server": {
            "selected_guild_id": current_guild,
            "servers": server_rows,
            "allow_all_servers": bool(account_logged_in or admin_logged_in),
        },
        "routes": {
            "home": url_for("app_home"),
            "login": url_for("account_login"),
            "discord_login": url_for("account_oauth_start", next=url_for("app_login_complete"), app="1"),
            "account": url_for("account_home"),
            "logout": url_for("account_logout"),
            "submissions": url_for("index"),
            "my_submissions": url_for("my_submissions"),
            "guessing": url_for("guessing_leaderboard"),
            "servers": url_for("servers"),
            "stats": url_for("public_stats"),
            "invite": url_for("bot_invite"),
            "setup_guide": url_for("setup_guide"),
            "privacy": url_for("public_privacy_policy"),
            "terms": url_for("public_terms"),
            "admin": url_for("admin_staff_home") if admin_logged_in else url_for("admin_login"),
            "admin_releases": url_for("admin_releases") if admin_logged_in else url_for("admin_login"),
            "release_center": url_for("admin_release_center") if admin_logged_in else url_for("admin_login"),
            "release_checklist": url_for("admin_release_checklist") if admin_logged_in else url_for("admin_login"),
            "setup_wizard": url_for("admin_setup_wizard") if admin_logged_in else url_for("admin_login"),
            "moderator_workspace": url_for("admin_moderator_workspace") if admin_logged_in else url_for("admin_login"),
            "report_problem": url_for("admin_report_problem") if admin_logged_in else url_for("admin_login"),
            "command_center": url_for("admin_command_center") if admin_logged_in else url_for("admin_login"),
            "notification_center": url_for("admin_notification_center") if admin_logged_in else url_for("admin_login"),
            "launch_scores": url_for("admin_launch_scores") if admin_logged_in else url_for("admin_login"),
            "discord_panels": url_for("admin_discord_panels") if admin_logged_in else url_for("admin_login"),
            "undo_center": url_for("admin_undo_center") if admin_logged_in else url_for("admin_login"),
            "theme_presets": url_for("admin_theme_presets") if admin_logged_in else url_for("admin_login"),
            "training_mode": url_for("admin_training_mode") if admin_logged_in else url_for("admin_login"),
            "maintenance_planner": url_for("admin_maintenance_planner") if admin_logged_in else url_for("admin_login"),
            "post_update_wizard": url_for("admin_post_update_wizard") if admin_logged_in else url_for("admin_login"),
            "go_live_control": url_for("admin_go_live_control_room") if admin_logged_in else url_for("admin_login"),
            "release_notes_preview": url_for("admin_release_notes_preview") if admin_logged_in else url_for("admin_login"),
            "self_tests": url_for("admin_self_tests") if admin_logged_in else url_for("admin_login"),
            "command_audit": url_for("admin_command_cleanup_audit") if admin_logged_in else url_for("admin_login"),
            "app_store_readiness": url_for("admin_app_store_readiness") if admin_logged_in else url_for("admin_login"),
            "mobile_pass": url_for("admin_mobile_dashboard_pass") if admin_logged_in else url_for("admin_login"),
            "empty_states": url_for("admin_empty_states") if admin_logged_in else url_for("admin_login"),
            "permission_simulator": url_for("admin_permission_simulator") if admin_logged_in else url_for("admin_login"),
            "install_success": url_for("admin_install_success") if admin_logged_in else url_for("admin_login"),
            "activity_digest": url_for("admin_activity_digest") if admin_logged_in else url_for("admin_login"),
            "admin_theme": url_for("admin_theme") if admin_logged_in else url_for("admin_login"),
            "admin_layout": url_for("admin_layout") if admin_logged_in else url_for("admin_login"),
        },
        "api": {
            "stats": url_for("api_stats"),
            "servers": url_for("api_servers"),
            "leaderboard": url_for("api_leaderboard"),
        },
        "release": {
            "installed": os.getenv("SDAC_RELEASE") or "development",
            "configured_tag": configured_tag,
            "installed_version": installed_version,
            "official_version": official_version,
            "experimental_version": experimental_version,
            "official_tag": (release.get("official") or {}).get("tag") or "unknown",
            "experimental_tag": (release.get("experimental") or {}).get("tag") or "unknown",
            "official_release_url": (release.get("official") or {}).get("html_url") or "",
            "experimental_release_url": (release.get("experimental") or {}).get("html_url") or "",
            "official_apk_url": ((release.get("official") or {}).get("apk") or {}).get("url") or "",
            "experimental_apk_url": ((release.get("experimental") or {}).get("apk") or {}).get("url") or "",
            "official_apk_sha256_url": ((release.get("official") or {}).get("apk_sha256") or {}).get("url") or "",
            "experimental_apk_sha256_url": ((release.get("experimental") or {}).get("apk_sha256") or {}).get("url") or "",
            "official_apk_sha256": ((release.get("official") or {}).get("apk") or {}).get("sha256") or "",
            "experimental_apk_sha256": ((release.get("experimental") or {}).get("apk") or {}).get("sha256") or "",
            "update_available": update_available,
            "recommended_channel": "latest-official" if configured_tag == "latest-official" else "latest-experimental",
        },
        "diagnostics": {
            "dashboard_url": request.host_url.rstrip("/"),
            "backend_reachable": True,
            "native": request.headers.get("X-Requested-With", "").startswith("app."),
            "platform": request.headers.get("Sec-CH-UA-Platform", "web").strip('"') or "web",
            "session_cookie_name": session_cookie_name,
            "session_cookie_seen": bool(request.cookies.get(session_cookie_name)),
            "account_session_seen": account_logged_in,
            "admin_session_seen": admin_logged_in,
            "discord_login_url": url_for("account_oauth_start", next=url_for("app_login_complete"), app="1", _external=True),
            "invite_url": app_info["invite_url"],
            "release_changed": update_available,
        },
    }
    return app_json_response(payload)

@app.route("/server/<guild_id>")
def server_profile(guild_id):
    config_data = load_config()
    names = guild_name_map(config_data)
    if guild_id not in names:
        abort(404)
    guild_config = (config_data.get("guilds") or {}).get(guild_id, {})
    if not feature_enabled(guild_config, "public_gallery"):
        abort(404)
    with closing(connect_db()) as connection:
        stats = {
            "submissions": connection.execute("""
                SELECT COUNT(*)
                FROM submissions
                WHERE guild_id = ? AND status = 'posted'
            """, (guild_id,)).fetchone()[0],
            "guess_points": connection.execute("""
                SELECT COALESCE(SUM(points), 0)
                FROM guess_points
                WHERE guild_id = ?
            """, (guild_id,)).fetchone()[0],
            "categories": len(
                (config_data.get("guilds") or {})
                .get(guild_id, {})
                .get("categories", {})
            ),
        }
        top_posts = connection.execute("""
            SELECT username, category, stars
            FROM submissions
            WHERE guild_id = ? AND status = 'posted'
            ORDER BY stars DESC, created_at DESC
            LIMIT 5
        """, (guild_id,)).fetchall()
        top_guessers = connection.execute("""
            SELECT username, SUM(points) AS points
            FROM guess_points
            WHERE guild_id = ?
            GROUP BY user_id
            ORDER BY points DESC, username ASC
            LIMIT 5
        """, (guild_id,)).fetchall()
    return render_template_string(
        SERVER_PROFILE_HTML,
        server={"id": guild_id, "name": names[guild_id]},
        stats=stats,
        top_guessers=top_guessers,
        top_posts=top_posts,
    )


@app.route("/achievements")
def achievements():
    config_data = load_config()
    has_key = request.args.get("key") == ADMIN_KEY
    is_admin = has_key and is_admin_logged_in()
    if has_key and not is_admin:
        return redirect(url_for(
            "admin_login",
            key=ADMIN_KEY,
            next=request.full_path,
        ))
    server_options = guild_options(config_data, public_only=not is_admin)
    visible_guild_ids = {option["id"] for option in server_options}
    selected_server_id = selected_guild_id(server_options)
    month = request.args.get("month", "").strip()

    with closing(connect_db()) as connection:
        month_guild_ids = (
            {selected_server_id}
            if selected_server_id
            else visible_guild_ids
        )
        months = available_guess_months(
            connection,
            month_guild_ids,
        )
        for submission_month in available_submission_months(
            connection,
            selected_server_id,
            guild_ids=visible_guild_ids if not selected_server_id else None,
        ):
            if submission_month not in months:
                months.append(submission_month)
        months = sorted(months, reverse=True)
        if not month:
            month = months[0] if months else current_month_key()

        guess_where = ["month = ?"]
        guess_params = [month]
        submission_where = [
            "status = 'posted'",
            "substr(COALESCE(created_at, submitted_at), 1, 7) = ?",
        ]
        submission_params = [month]
        if selected_server_id:
            guess_where.append("guild_id = ?")
            guess_params.append(selected_server_id)
            submission_where.append("guild_id = ?")
            submission_params.append(selected_server_id)
        else:
            visible_filter, visible_params = guild_id_filter(
                "guild_id",
                visible_guild_ids,
            )
            guess_where.append(visible_filter)
            guess_params.extend(visible_params)
            submission_where.append(visible_filter)
            submission_params.extend(visible_params)

        top_guesser = connection.execute(f"""
            SELECT username, SUM(points) AS points
            FROM guess_points
            WHERE {" AND ".join(guess_where)}
            GROUP BY user_id
            ORDER BY points DESC, username ASC
            LIMIT 1
        """, guess_params).fetchone()
        top_submission = connection.execute(f"""
            SELECT username, category, stars
            FROM submissions
            WHERE {" AND ".join(submission_where)}
            ORDER BY stars DESC, created_at DESC
            LIMIT 1
        """, submission_params).fetchone()
        top_submitter = connection.execute(f"""
            SELECT username, COUNT(*) AS submission_count
            FROM submissions
            WHERE {" AND ".join(submission_where)}
            GROUP BY user_id
            ORDER BY submission_count DESC, username ASC
            LIMIT 1
        """, submission_params).fetchone()
        achievement_where = [
            "substr(COALESCE(awarded_at, ''), 1, 7) = ?",
        ]
        achievement_params = [month]
        if selected_server_id:
            achievement_where.append("guild_id = ?")
            achievement_params.append(selected_server_id)
        else:
            achievement_filter, achievement_filter_params = guild_id_filter(
                "guild_id",
                visible_guild_ids,
            )
            achievement_where.append(achievement_filter)
            achievement_params.extend(achievement_filter_params)
        achievement_rows = connection.execute(f"""
            SELECT guild_id, username, achievement_key, label,
                   details, month, awarded_at
            FROM user_achievements
            WHERE {" AND ".join(achievement_where)}
            ORDER BY awarded_at DESC, id DESC
            LIMIT 25
        """, achievement_params).fetchall()
        achievement_totals = connection.execute(f"""
            SELECT label, COUNT(*) AS award_count
            FROM user_achievements
            WHERE {" AND ".join(achievement_where)}
            GROUP BY achievement_key, label
            ORDER BY award_count DESC, label ASC
        """, achievement_params).fetchall()

    return render_template_string(
        ACHIEVEMENTS_HTML,
        admin_key=ADMIN_KEY,
        achievement_rows=achievement_rows,
        achievement_totals=achievement_totals,
        guild_options=server_options,
        is_admin=is_admin,
        month=month,
        months=months,
        selected_guild_id=selected_server_id,
        top_guesser=top_guesser,
        top_submission=top_submission,
        top_submitter=top_submitter,
    )


@app.route("/health")
def health():
    bot_status = read_bot_status()
    return jsonify({
        "ok": True,
        "service": "sdac-dashboard",
        "dashboard_instance_id": DASHBOARD_INSTANCE_ID,
        "bot_heartbeat_fresh": bool(bot_status.get("fresh")),
    })


@app.route("/admin/ui-preview")
def admin_ui_preview():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    sample_servers = sidebar_server_options(load_config())[:3]
    return render_template_string("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan UI Preview</title>
    <style>
        body { background: var(--ui-bg, #030713); color: var(--ui-text, #f8fbff); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1180px); }
        a { color: #18d9ff; }
        .panel { background: var(--ui-raised, #080f20); border: 1px solid rgba(126,151,255,.24); border-radius: 12px; margin: 16px 0; padding: 16px; }
        .grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
        .card { background: var(--ui-raised, #050a17); border: 1px solid rgba(126,151,255,.24); border-radius: 10px; min-width: 0; padding: 14px; }
        .bubble-grid { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 10rem), 1fr)); }
        .bubble-card { background: var(--ui-raised, #081126); border: 1px solid rgba(24,217,255,.24); border-radius: 14px; padding: 12px; }
        .bubble-value { display: block; font-size: 1.25rem; font-weight: 850; }
        .muted { color: var(--ui-muted, #a6b0ca); }
        .toolbar, .button-row { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; }
        button, .button, input, select, textarea { border: 1px solid rgba(126,151,255,.24); border-radius: 8px; box-sizing: border-box; color: var(--ui-text, #f8fbff); font: inherit; padding: 10px 12px; }
        button, .button { background: linear-gradient(100deg, #7c5cff, #18d9ff); color: #fff; font-weight: 850; text-decoration: none; }
        .secondary { background: var(--ui-raised, #111827) !important; }
        .danger { background: #be123c !important; }
        input, select, textarea { background: var(--ui-raised, #071022); width: 100%; }
        option { background: var(--ui-raised, #071022); color: var(--ui-text, #f8fbff); }
        table { border-collapse: separate; border-spacing: 0 .35rem; display: block; max-width: 100%; overflow-x: auto; width: 100%; }
        th, td { background: var(--ui-raised, #050a17); padding: 10px; text-align: left; vertical-align: top; }
        .badge, .pill, .status { background: var(--ui-raised, #071022); border: 1px solid rgba(24,217,255,.28); border-radius: 999px; display: inline-flex; gap: 6px; margin: 2px; padding: 4px 8px; }
        .empty-state { border: 1px dashed rgba(24,217,255,.28); border-radius: 10px; color: var(--ui-muted, #a6b0ca); padding: 14px; text-align: center; }
        .submission-card { background: var(--ui-raised, #050a17); border: 1px solid rgba(126,151,255,.24); border-radius: 12px; overflow: hidden; }
        .submission-media { aspect-ratio: 16 / 9; background: linear-gradient(135deg, rgba(124,92,255,.25), rgba(24,217,255,.18)); display: grid; place-items: center; }
        @media (max-width: 720px) { .toolbar > *, .button-row > * { flex: 1 1 9rem; } }
    </style>
</head>
<body>
<main>
    <p><a href="{{ url_for('admin_ui_health') }}">Back to UI Health</a></p>
    <h1>Sana-Chan UI Preview</h1>
    <p class="muted">Shared components in one place so layout, colors, wrapping, and mobile behavior can be checked before a release.</p>
    <section class="panel">
        <h2>Controls</h2>
        <div class="toolbar">
            <button type="button">Primary</button>
            <button class="secondary" type="button">Secondary</button>
            <button class="danger" type="button">Danger</button>
            <a class="button" href="{{ url_for('bot_invite') }}">Invite Bot</a>
        </div>
        <div class="grid" style="margin-top:12px">
            <label>Server<select><option>All Allowed Servers</option>{% for server in sample_servers %}<option>{{ server.name }}</option>{% endfor %}</select></label>
            <label>Reason<input value="Spam or unsafe media"></label>
            <label>Notes<textarea>Moderator note wraps without breaking the panel.</textarea></label>
        </div>
    </section>
    <section class="panel">
        <h2>Badges And Bubbles</h2>
        <p><span class="pill">posted</span><span class="status">needs_review</span><span class="badge">image/webp</span></p>
        <div class="bubble-grid">
            <div class="bubble-card"><strong>Storage</strong><span class="bubble-value">136.5 KB</span><span class="muted">Growing about 5.9 MB per month.</span></div>
            <div class="bubble-card"><strong>Release</strong><span class="bubble-value">Current</span><span class="muted">Bot heartbeat release matches installed dashboard release.</span></div>
            <div class="bubble-card"><strong>Background Jobs</strong><span class="bubble-value">0</span><span class="muted">Queued or running maintenance work.</span></div>
        </div>
    </section>
    <section class="panel">
        <h2>Moderation Card</h2>
        <article class="submission-card">
            <div style="padding:14px"><strong>ID 16 · Sana Test · screenshots · 0 votes</strong></div>
            <div class="button-row" style="padding:0 14px 14px"><button>Vote</button><select><option>Remove because</option></select><input value="Audit note"><button>Remove</button><button>Needs Review</button><button>Quarantine</button></div>
            <div class="submission-media">Media preview area</div>
        </article>
    </section>
    <section class="panel">
        <h2>Tables And Empty States</h2>
        <table><thead><tr><th scope="col">User</th><th scope="col">Role</th><th scope="col">Server Access</th><th scope="col">Action</th></tr></thead><tbody><tr><td>Default</td><td>Not Added</td><td>All Allowed Servers</td><td><button>Save</button></td></tr></tbody></table>
        <p class="empty-state">No items match this view. Check the selected server and role scope.</p>
    </section>
</main>
</body>
</html>
""", sample_servers=sample_servers)

@app.route("/admin/ui-health")
def admin_ui_health():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response

    config_data = load_config()
    release = release_status()
    app_info = public_app_metadata()
    bot_status = read_bot_status()
    session_cookie_name = app.config.get("SESSION_COOKIE_NAME", "session")
    sidebar_sections_count = len(admin_sidebar_sections())
    server_rows = sidebar_server_options(config_data)
    selected_server = session.get("sdac_guild_id") or request.args.get("guild_id") or "all"
    health_cards = [
        {
            "label": "Dashboard URL",
            "value": request.host_url.rstrip("/"),
            "detail": "Expected public URL should be https://sanachan.bot.nu unless testing locally.",
            "ok": request.host_url.startswith("https://") or request.host.startswith(("127.0.0.1", "localhost")),
        },
        {
            "label": "Release Channel",
            "value": release.get("configured_tag") or os.getenv("SDAC_RELEASE_TAG") or "latest-official",
            "detail": f"Running {release.get('installed_version') or os.getenv('SDAC_RELEASE') or 'development'}; official {release.get('official_version') or 'unknown'}; experimental {release.get('experimental_version') or 'unknown'}.",
            "ok": bool(release.get("configured_tag") or os.getenv("SDAC_RELEASE_TAG")),
        },
        {
            "label": "Bot Heartbeat",
            "value": "Fresh" if bot_status.get("fresh") else "Stale",
            "detail": bot_status.get("detail") or bot_status.get("updated_at") or "No heartbeat detail was recorded.",
            "ok": bool(bot_status.get("fresh")),
        },
        {
            "label": "Sidebar",
            "value": f"{sidebar_sections_count} sections",
            "detail": "Menu, Home, server selector, account links, and role sections are rendered by the shared shell.",
            "ok": sidebar_sections_count > 0,
        },
        {
            "label": "Server Selector",
            "value": f"{len(server_rows)} visible",
            "detail": f"Current selection: {selected_server}. Access is scoped by the logged-in account/server role matrix.",
            "ok": bool(server_rows),
        },
        {
            "label": "Discord OAuth",
            "value": "Configured" if oauth_enabled() else "Missing",
            "detail": "Required for Discord login in browser and app.",
            "ok": oauth_enabled(),
        },
        {
            "label": "Invite Bot",
            "value": "Ready" if app_info.get("invite_url") else "Missing",
            "detail": "The invite button needs a bot client ID and permissions integer.",
            "ok": bool(app_info.get("invite_url")),
        },
        {
            "label": "Session Cookie",
            "value": "Seen" if request.cookies.get(session_cookie_name) else "Not seen",
            "detail": f"Cookie name: {session_cookie_name}. Useful when debugging app/browser login state.",
            "ok": bool(request.cookies.get(session_cookie_name)),
        },
        {
            "label": "Automated Layout Checks",
            "value": "Bundled" if (BASE_DIR / "scripts" / "dashboard_layout_check.py").is_file() else "Missing",
            "detail": "Run py -3.12 scripts/dashboard_layout_check.py --base-url http://127.0.0.1:5000 after starting the dashboard.",
            "ok": (BASE_DIR / "scripts" / "dashboard_layout_check.py").is_file(),
        },
    ]
    layout_checks = [
        "Open /admin, /admin/moderation, /admin/users, /admin/setup-checklist, /admin/releases, and / in desktop and mobile widths.",
        "Confirm the sidebar cannot scroll horizontally and that Menu/Home remain side by side.",
        "Confirm server selector text fits and action buttons wrap into rows instead of single full-width stacks.",
        "Confirm empty states and status badges are readable on mobile.",
        "Confirm app login, reset login, diagnostics, update notice, and Invite Bot actions work inside the Android app.",
        "Run py -3.12 scripts/dashboard_layout_check.py --base-url http://127.0.0.1:5000 for automated desktop/tablet/mobile overflow checks.",
    ]
    return render_template_string("""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan UI Health</title>
    <style>
        body { background: var(--ui-bg, #030713); color: var(--ui-text, #f8fbff); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 1180px); }
        a { color: #18d9ff; }
        .panel { background: var(--ui-raised, #080f20); border: 1px solid rgba(126,151,255,.24); border-radius: 12px; margin: 16px 0; padding: 16px; }
        .grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
        .card { background: var(--ui-raised, #050a17); border: 1px solid rgba(126,151,255,.24); border-left: 4px solid #18d9ff; border-radius: 10px; padding: 14px; }
        .card.bad { border-left-color: #fb7185; }
        .card strong { display: block; font-size: 1.35rem; overflow-wrap: anywhere; }
        .card span { color: var(--ui-muted, #a6b0ca); display: block; font-size: .75rem; font-weight: 800; margin-top: 4px; text-transform: uppercase; }
        .muted, li { color: var(--ui-muted, #a6b0ca); }
        code, pre { background: rgba(2,6,23,.72); border: 1px solid rgba(126,151,255,.24); border-radius: 8px; color: #dbeafe; display: block; overflow-x: auto; padding: 10px; }
        .toolbar { display: flex; flex-wrap: wrap; gap: 10px; }
        .button { background: linear-gradient(100deg, #7c5cff, #18d9ff); border-radius: 8px; color: #fff; font-weight: 800; padding: 10px 12px; text-decoration: none; }
    </style>
</head>
<body>
<main>
    <p><a href="{{ url_for('admin_staff_home') }}">Back to admin home</a></p>
    <h1>Sana-Chan UI Health</h1>
    <p class="muted">A single place to check dashboard, app, login, release, sidebar, and invite readiness before a release.</p>
    <section class="panel">
        <h2>Status</h2>
        <div class="grid">
            {% for card in health_cards %}
                <article class="card {{ '' if card.ok else 'bad' }}">
                    <strong>{{ card.value }}</strong>
                    <span>{{ card.label }}</span>
                    <p class="muted">{{ card.detail }}</p>
                </article>
            {% endfor %}
        </div>
    </section>
    <section class="panel">
        <h2>Layout Check</h2>
        <ol>
            {% for item in layout_checks %}<li>{{ item }}</li>{% endfor %}
        </ol>
        <div class="toolbar">
            <a class="button" href="{{ url_for('admin_health') }}">JSON Health</a>
            <a class="button" href="{{ url_for('admin_release_checklist') }}">Release Checklist</a>
            <a class="button" href="{{ url_for('admin_ui_preview') }}">UI Preview</a>
            <a class="button" href="{{ url_for('bot_invite') }}">Invite Bot</a>
        </div>
    </section>
    <section class="panel">
        <h2>Report Layout Issue</h2>
        <p class="muted">Copy this into an issue or support note when a page breaks.</p>
        <pre>Page: {{ request.path }}
URL: {{ request.url }}
Dashboard: {{ request.host_url.rstrip('/') }}
Release: {{ release.get('installed_version') or 'development' }}
Channel: {{ release.get('configured_tag') or 'unknown' }}
Server selection: {{ selected_server }}
Browser/app:
Viewport:
What looked wrong:</pre>
    </section>
</main>
</body>
</html>
""", health_cards=health_cards, layout_checks=layout_checks, release=release, selected_server=selected_server)



SCHEDULED_GAMES_BODY = """
<section class="panel">
    <h2>Scheduled Guessing Games</h2>
    <p class="muted">Shows upcoming and running scheduled games. Cancel from Discord with /sana -> Games -> Cancel Scheduled or /cancelscheduledgame if advanced commands are enabled.</p>
    <table><thead><tr><th scope="col">ID</th><th scope="col">Server</th><th scope="col">Channel</th><th scope="col">Status</th><th scope="col">Starts</th><th scope="col">Item</th><th scope="col">Category</th><th scope="col">Hint Timing</th><th scope="col">Created By</th></tr></thead><tbody>
    {% for row in rows %}
        <tr><td>#{{ row.id }}</td><td>{{ row.guild_name }}</td><td>{{ row.channel_id }}</td><td>{{ row.status }}</td><td>{{ row.starts_at }}</td><td>{{ row.item }}</td><td>{{ row.category }}</td><td>{{ row.hints }}</td><td>{{ row.created_by }}</td></tr>
    {% else %}
        <tr><td colspan="9" class="muted">No queued or running scheduled games.</td></tr>
    {% endfor %}
    </tbody></table>
</section>
"""


def dashboard_live_status_items(config_data):
    bot_status = read_bot_status()
    release = release_status()
    with closing(connect_db()) as connection:
        active_games = connection.execute("SELECT COUNT(*) FROM guess_games WHERE status = 'active'").fetchone()[0]
        scheduled = connection.execute("SELECT COUNT(*) FROM scheduled_games WHERE status IN ('queued', 'starting', 'running')").fetchone()[0]
        jobs = connection.execute("SELECT COUNT(*) FROM background_jobs WHERE status IN ('queued', 'running', 'retry')").fetchone()[0]
        failed_jobs = connection.execute("SELECT COUNT(*) FROM background_jobs WHERE status = 'failed'").fetchone()[0]
    oauth_ready = bool(DISCORD_OAUTH_CLIENT_ID and DISCORD_OAUTH_CLIENT_SECRET)
    return [
        {"label": "Bot heartbeat", "value": "Seen" if bot_status else "Missing", "detail": (bot_status or {}).get("updated_at", "No heartbeat file found.")},
        {"label": "Dashboard URL", "value": configured_public_url() or "Not set", "detail": "Public links and OAuth callback base."},
        {"label": "OAuth", "value": "Ready" if oauth_ready else "Needs env", "detail": "SANA_DISCORD_CLIENT_ID and SANA_DISCORD_CLIENT_SECRET."},
        {"label": "Release", "value": release.get("installed_version") or "development", "detail": f"Experimental {release.get('latest_experimental') or 'unknown'}; official {release.get('latest_official') or 'unknown'}."},
        {"label": "Database", "value": format_bytes(DB_FILE.stat().st_size if DB_FILE.exists() else 0), "detail": str(DB_FILE)},
        {"label": "Active games", "value": active_games, "detail": "Currently open guessing games."},
        {"label": "Scheduled games", "value": scheduled, "detail": "Queued, starting, or running schedules."},
        {"label": "Background jobs", "value": jobs, "detail": f"Failed jobs needing attention: {failed_jobs}."},
    ]


def scheduled_game_dashboard_rows(config_data, limit=50):
    guild_names = {str(guild_id): cfg.get("guild_name") or str(guild_id) for guild_id, cfg in (config_data.get("guilds") or {}).items()}
    with closing(connect_db()) as connection:
        rows = connection.execute("""
            SELECT id, guild_id, channel_id, status, starts_at, library_item_id, category,
                   close_after_minutes, scale_hint_timing, random_item, created_by_name
            FROM scheduled_games
            WHERE status IN ('queued', 'starting', 'running')
            ORDER BY starts_at ASC, id ASC
            LIMIT ?
        """, (int(limit),)).fetchall()
    output = []
    for row in rows:
        try:
            starts = datetime.fromisoformat(row["starts_at"]) if row["starts_at"] else None
        except (TypeError, ValueError):
            starts = None
        starts_text = starts.strftime("%Y-%m-%d %H:%M UTC") if starts else (row["starts_at"] or "unknown")
        output.append({
            "id": row["id"],
            "guild_name": guild_names.get(str(row["guild_id"]), str(row["guild_id"] or "unknown")),
            "channel_id": row["channel_id"] or "unknown",
            "status": row["status"],
            "starts_at": starts_text,
            "item": row["library_item_id"] or ("random" if row["random_item"] else "auto"),
            "category": row["category"] or "any",
            "hints": "Auto-scaled" if int(row["scale_hint_timing"] if row["scale_hint_timing"] is not None else 1) else "Normal",
            "created_by": row["created_by_name"] or "unknown",
            "detail": f"item {row['library_item_id'] or 'auto'}; category {row['category'] or 'any'}",
        })
    return output


def backup_download_rows(limit=20):
    rows = []
    if BACKUP_DIR.exists():
        for backup in sorted(BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)[:limit]:
            stat = backup.stat()
            rows.append({
                "name": backup.name,
                "size": format_bytes(stat.st_size),
                "modified": datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            })
    return rows


COMMUNITY_TAGS = [
    "Convention",
    "Game Night",
    "Online",
    "Local",
    "Anime",
    "Community",
    "Tournament",
    "Watch Party",
]

COMMUNITY_REPORT_REASON_PRESETS = [
    "Expired or incorrect date",
    "Broken or unsafe link",
    "Wrong category",
    "Duplicate listing",
    "Spam or inappropriate content",
]

COMMUNITY_NOTIFICATION_EVENT_KEYS = {
    "event": "community_event_approved",
    "meetup": "community_meetup_approved",
}

COMMUNITY_SUBMITTED_NOTIFICATION_EVENT_KEYS = {
    "event": "community_event_submitted",
    "meetup": "community_meetup_submitted",
}

SAN_DIEGO_ANIME_CLUB_EVENT_TITLE = "SDAC Theatre Trip: Your Name in 4K!"
SAN_DIEGO_ANIME_CLUB_EVENT_DESCRIPTION = (
    "A San Diego Anime Club theatre trip for the 4K screening of Your Name. "
    "Details can be updated by server moderators after the listing is seeded."
)

COMMUNITY_POST_LABELS = {
    "event": {
        "title": "Events",
        "singular": "Event",
        "path": "community_events",
        "intro": "Community-promoted conventions, club days, watch parties, tournaments, and other larger happenings.",
        "submit_help": "Use this for events promoted by the community, such as conventions, club days, tournaments, watch parties, and larger public gatherings. Admins review each submission before it appears here.",
        "host_label": "Promoting community or organizer",
        "category": "Events",
    },
    "meetup": {
        "title": "Meetups",
        "singular": "Meetup",
        "path": "community_meetups",
        "intro": "Smaller gatherings hosted by individuals, friend groups, or partner communities.",
        "submit_help": "Use this for smaller meetups hosted by people, clubs, or other communities. Admins review each submission before it appears here.",
        "host_label": "Host or community name",
        "category": "Meetups",
    },
}


def community_notification_event_key(post_type):
    return COMMUNITY_NOTIFICATION_EVENT_KEYS.get(str(post_type or "").strip().lower(), "")


def community_submitted_notification_event_key(post_type):
    return COMMUNITY_SUBMITTED_NOTIFICATION_EVENT_KEYS.get(str(post_type or "").strip().lower(), "")


def community_admin_review_url(post_type):
    review_path = url_for(
        "admin_community_submissions",
        status="pending",
        post_type=str(post_type or "").strip().lower(),
    )
    return url_for("account_login", next=review_path, _external=True)


EDIT_OWN_SUBMISSION_HTML = """
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Edit Submission</title><style>:root{color-scheme:dark}body{background:var(--ui-bg, #101114);color:var(--ui-text, #f4f5f7);font-family:Arial,sans-serif;margin:0;padding:1rem}main{margin:auto;max-width:760px}.panel{background:var(--ui-surface, #1b1d22);border:1px solid var(--ui-border, #30333b);border-radius:.75rem;padding:1rem}label{display:grid;gap:.35rem;margin:.8rem 0}input,textarea,button{background:var(--ui-bg, #101114);border:1px solid #454956;border-radius:.5rem;color:#fff;font:inherit;padding:.7rem}textarea{min-height:7rem}button{background:var(--ui-primary, #7c9cff);color:#081020;cursor:pointer;font-weight:700}.danger{background:#ff6b7f}.actions{display:flex;gap:.7rem;flex-wrap:wrap}a{color:#8eabff}</style></head>
<body><main><p><a href="{{ url_for('my_submissions') }}">Back to My Submissions</a></p><section class="panel"><h1>Edit {{ entity_label }} #{{ row.id }}</h1><p>Pending items can be corrected or withdrawn. The previous version is retained for audit purposes.</p><form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}">
{% if entity_type == 'quote' %}<label>Quote<textarea name="quote_text" maxlength="1000" required>{{ row.quote_text }}</textarea></label><label>Speaker<input name="speaker" maxlength="160" value="{{ row.speaker }}" required></label><label>Source<input name="source_text" maxlength="200" value="{{ row.source_text or '' }}"></label><label>Context<textarea name="context_text" maxlength="500">{{ row.context_text or '' }}</textarea></label>
{% elif entity_type == 'post' %}<label>Title<input name="title" maxlength="140" value="{{ row.title }}" required></label><label>Description<textarea name="description" maxlength="3000" required>{{ row.description }}</textarea></label><label>Location<input name="location" maxlength="180" value="{{ row.location or '' }}"></label><label>Information URL<input name="contact_url" maxlength="300" value="{{ row.contact_url or '' }}"></label>
{% else %}<p>Media files cannot be replaced after upload. Withdraw this item and submit a corrected file.</p>{% endif %}
<div class="actions">{% if entity_type != 'media' %}<button name="action" value="save" type="submit">Save Changes</button>{% endif %}<button class="danger" name="action" value="withdraw" type="submit" onclick="return confirm('Withdraw this submission?')">Withdraw</button></div></form></section></main></body></html>
"""


@app.route("/my-submissions/<entity_type>/<int:entity_id>/edit", methods=["GET", "POST"])
def edit_own_submission(entity_type, entity_id):
    account = dashboard_user(current_account_username()) if is_account_logged_in() else None
    user_id = str((account["discord_user_id"] if account else "") or "").strip()
    if not user_id:
        return redirect(url_for("account_login", next=request.full_path))
    mapping = {
        "media": ("submissions", "user_id", "Media"),
        "quote": ("community_quotes", "submitter_user_id", "Quote"),
        "post": ("community_posts", "submitter_user_id", "Community post"),
    }
    if entity_type not in mapping:
        abort(404)
    table, owner_column, entity_label = mapping[entity_type]
    with database() as connection:
        row = connection.execute(f"SELECT * FROM {table} WHERE id = ? AND {owner_column} = ?", (entity_id, user_id)).fetchone()
        if not row:
            abort(404)
        if str(row["status"] or "") not in {"pending", "quarantined"}:
            abort(409, "This submission is locked because review has finished.")
        if request.method == "POST":
            require_csrf_token()
            record_revision(connection, entity_type, entity_id, user_id, dict(row))
            action = community_clean_text(request.form.get("action"), 20)
            now = utc_now_iso()
            if action == "withdraw":
                connection.execute(f"UPDATE {table} SET status = 'withdrawn' WHERE id = ?", (entity_id,))
            elif action == "save" and entity_type == "quote":
                quote_text = community_clean_text(request.form.get("quote_text"), 1000)
                speaker = community_clean_text(request.form.get("speaker"), 160)
                if not quote_text or not speaker:
                    abort(400, "Quote and speaker are required.")
                findings = screen_content(quote_text, speaker, request.form.get("source_text"), request.form.get("context_text"))
                connection.execute("""UPDATE community_quotes SET quote_text=?, speaker=?, source_text=?, context_text=?, normalized_hash=?, status=?, updated_at=? WHERE id=?""", (quote_text, speaker, community_clean_text(request.form.get("source_text"), 200), community_clean_text(request.form.get("context_text"), 500), quote_fingerprint(quote_text, speaker), safety_status(findings), now, entity_id))
                record_safety_findings(connection, "quote", entity_id, row["guild_id"], findings)
            elif action == "save" and entity_type == "post":
                title = community_clean_text(request.form.get("title"), 140)
                description = community_clean_text(request.form.get("description"), 3000)
                if not title or not description:
                    abort(400, "Title and description are required.")
                location = community_clean_text(request.form.get("location"), 180)
                contact_url = community_clean_url(request.form.get("contact_url"))
                findings = screen_content(title, description, location, contact_url)
                connection.execute("UPDATE community_posts SET title=?, description=?, location=?, contact_url=?, status=?, updated_at=? WHERE id=?", (title, description, location, contact_url, safety_status(findings), now, entity_id))
                record_safety_findings(connection, "post", entity_id, row["guild_id"], findings)
            else:
                abort(400, "Unknown edit action.")
        else:
            return render_template_string(EDIT_OWN_SUBMISSION_HTML, row=row, entity_type=entity_type, entity_label=entity_label, csrf_token=get_csrf_token())
    return redirect(url_for("my_submissions"))


def community_quote_admin_review_url():
    review_path = url_for("admin_quote_submissions", status="pending")
    return url_for("account_login", next=review_path, _external=True)


def community_submission_notification_message(row):
    post_type = row["post_type"]
    labels = COMMUNITY_POST_LABELS.get(post_type, {"singular": "Community Post"})
    title = community_clean_text(row["title"], 140)
    starts_at = community_datetime_label(row["starts_at"])
    location = community_clean_text(row["location"], 120)
    lines = [f"A new {labels['singular'].lower()} needs review: **{title}**"]
    details = []
    if starts_at:
        details.append(f"When: {starts_at}")
    if location:
        details.append(f"Where: {location}")
    details.append(f"Review: {community_admin_review_url(post_type)}")
    lines.append("\n".join(details))
    return "\n\n".join(lines)[:1800]


def community_discord_notification_message(row, page_url=""):
    post_type = row["post_type"]
    labels = COMMUNITY_POST_LABELS.get(post_type, {"singular": "Community Post", "title": "Community Posts"})
    title = community_clean_text(row["title"], 140)
    description = community_clean_text(row["description"], 700)
    location = community_clean_text(row["location"], 180)
    starts_at = community_datetime_label(row["starts_at"])
    host_name = community_clean_text(row["host_name"], 140)
    tags = community_clean_text(row["tags"], 120)
    lines = [f"**New {labels['singular']}: {title}**"]
    if description:
        lines.append(description)
    details = []
    if starts_at:
        details.append(f"When: {starts_at}")
    if location:
        details.append(f"Where: {location}")
    if host_name:
        details.append(f"Host: {host_name}")
    if tags:
        details.append(f"Tag: {tags}")
    if details:
        lines.append("\n".join(details))
    if page_url:
        lines.append(f"View approved {labels['title']}: {page_url}")
    lines.append("||@here||")
    return "\n\n".join(lines)[:1800]



def community_clean_text(value, limit=3000):
    return (value or "").replace("\x00", "").strip()[:limit]


def community_clean_url(value):
    cleaned = community_clean_text(value, 300)
    if not cleaned:
        return ""
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        return ""
    return cleaned


def community_datetime_label(value):
    if not value:
        return ""
    normalized = str(value).strip()
    try:
        parsed = datetime.fromisoformat(normalized)
        return parsed.strftime("%Y-%m-%d %H:%M %Z") if parsed.tzinfo else parsed.strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return normalized


def community_guild_name_map(config_data=None):
    config_data = config_data or load_config()
    return {str(guild_id): cfg.get("guild_name") or str(guild_id) for guild_id, cfg in (config_data.get("guilds") or {}).items()}


def san_diego_anime_club_guild_id(config_data=None):
    config_data = config_data or load_config()
    for guild_id, guild_config in (config_data.get("guilds") or {}).items():
        names = {
            str(guild_config.get("guild_name") or "").casefold(),
            str(guild_config.get("brand_name") or "").casefold(),
        }
        if "san diego anime club" in names:
            return str(guild_id)
    return ""


def seed_san_diego_anime_club_event(connection, config_data=None):
    guild_id = san_diego_anime_club_guild_id(config_data)
    if not guild_id:
        return False
    existing = connection.execute(
        """
        SELECT id, guild_id
        FROM community_posts
        WHERE post_type = 'event'
          AND lower(title) = lower(?)
        ORDER BY CASE WHEN guild_id = ? THEN 0 ELSE 1 END, id ASC
        LIMIT 1
        """,
        (SAN_DIEGO_ANIME_CLUB_EVENT_TITLE, guild_id),
    ).fetchone()
    now = utc_now_iso()
    if existing:
        connection.execute(
            """
            UPDATE community_posts
            SET guild_id = ?,
                category = 'Events',
                status = 'approved',
                host_name = COALESCE(NULLIF(host_name, ''), 'San Diego Anime Club'),
                tags = COALESCE(NULLIF(tags, ''), 'Anime'),
                updated_at = ?
            WHERE id = ?
            """,
            (guild_id, now, existing["id"]),
        )
        return str(existing["guild_id"] or "") != guild_id
    connection.execute(
        """
        INSERT INTO community_posts (
            post_type, category, status, title, description, location, starts_at, ends_at,
            host_name, contact_url, guild_id, submitter_name, submitter_contact,
            tags, created_at, updated_at, reviewed_at, reviewed_by, review_notes, is_featured
        ) VALUES (
            'event', 'Events', 'approved', ?, ?, 'San Diego area theatre', '', '',
            'San Diego Anime Club', '', ?, 'Sana-Chan', '',
            'Anime', ?, ?, ?, 'system', 'Seeded for San Diego Anime Club.', 1
        )
        """,
        (
            SAN_DIEGO_ANIME_CLUB_EVENT_TITLE,
            SAN_DIEGO_ANIME_CLUB_EVENT_DESCRIPTION,
            guild_id,
            now,
            now,
            now,
        ),
    )
    return True


def default_community_guild_id(server_options):
    requested = community_clean_text(request.args.get("guild_id") or request.form.get("guild_id"), 32)
    if requested == "all":
        return ""
    allowed = {str(option["id"]) for option in server_options}
    if requested in allowed:
        return requested
    return ""


def community_rsvp_summary(post_ids):
    post_ids = [int(post_id) for post_id in post_ids if str(post_id).isdigit()]
    if not post_ids:
        return {}
    placeholders = ",".join("?" for _ in post_ids)
    with closing(connect_db()) as connection:
        rows = connection.execute(
            f"""
            SELECT post_id, user_id, username, updated_at
            FROM community_post_rsvps
            WHERE status = 'going'
              AND post_id IN ({placeholders})
            ORDER BY username COLLATE NOCASE, updated_at DESC
            """,
            post_ids,
        ).fetchall()
    summary = {post_id: {"count": 0, "names": []} for post_id in post_ids}
    for row in rows:
        post_id = int(row["post_id"])
        name = row["username"] or row["user_id"]
        summary.setdefault(post_id, {"count": 0, "names": []})["names"].append(name)
        summary[post_id]["count"] += 1
    return summary

def discord_message_url(guild_id, channel_id, message_id):
    guild_id = community_clean_text(guild_id, 32)
    channel_id = community_clean_text(channel_id, 32)
    message_id = community_clean_text(message_id, 32)
    if not channel_id or not message_id:
        return ""
    return f"https://discord.com/channels/{guild_id or '@me'}/{channel_id}/{message_id}"


def community_rsvp_links(post_ids):
    post_ids = [int(post_id) for post_id in post_ids if str(post_id).isdigit()]
    if not post_ids:
        return {}
    placeholders = ",".join("?" for _ in post_ids)
    with closing(connect_db()) as connection:
        rows = connection.execute(
            f"""
            SELECT post_id, guild_id, channel_id, message_id
            FROM community_post_announcements
            WHERE post_id IN ({placeholders})
            ORDER BY id DESC
            """,
            post_ids,
        ).fetchall()
    links = {}
    for row in rows:
        post_id = int(row["post_id"])
        if post_id not in links:
            links[post_id] = discord_message_url(row["guild_id"], row["channel_id"], row["message_id"])
    return links


def community_safety_findings(entity_type, entity_ids):
    entity_ids = [str(entity_id) for entity_id in entity_ids]
    if not entity_ids:
        return {}
    placeholders = ",".join("?" for _ in entity_ids)
    with closing(connect_db()) as connection:
        rows = connection.execute(
            f"SELECT entity_id, findings_json FROM content_safety_flags WHERE entity_type = ? AND status = 'open' AND entity_id IN ({placeholders}) ORDER BY id DESC",
            (entity_type, *entity_ids),
        ).fetchall()
    findings = {}
    for row in rows:
        try:
            values = json.loads(row["findings_json"] or "[]")
        except (TypeError, ValueError):
            values = []
        findings.setdefault(str(row["entity_id"]), []).extend(item.get("message", "") for item in values if isinstance(item, dict) and item.get("message"))
    return findings


def community_post_rows(post_type=None, status="approved", limit=100, tag="", when="all", guild_id="", allowed_guild_ids=None):
    clauses = []
    params = []
    if post_type and post_type != "all":
        clauses.append("post_type = ?")
        params.append(post_type)
    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)
    guild_id = community_clean_text(guild_id, 32)
    if guild_id:
        clauses.append("guild_id = ?")
        params.append(guild_id)
    tag = community_clean_text(tag, 60)
    if tag:
        clauses.append("tags = ?")
        params.append(tag)
    now_text = datetime.now().strftime("%Y-%m-%dT%H:%M")
    if when == "upcoming":
        clauses.append("(starts_at = '' OR starts_at >= ?)")
        params.append(now_text)
    elif when == "past":
        clauses.append("starts_at != '' AND starts_at < ?")
        params.append(now_text)
    elif when == "this_week":
        end_text = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M")
        clauses.append("starts_at != '' AND starts_at >= ? AND starts_at <= ?")
        params.extend([now_text, end_text])
    elif when == "this_month":
        end_text = (datetime.now() + timedelta(days=31)).strftime("%Y-%m-%dT%H:%M")
        clauses.append("starts_at != '' AND starts_at >= ? AND starts_at <= ?")
        params.extend([now_text, end_text])
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    guild_names = community_guild_name_map()
    with closing(connect_db()) as connection:
        rows = connection.execute(
            f"""
            SELECT * FROM community_posts
            {where}
            ORDER BY is_featured DESC, COALESCE(NULLIF(starts_at, ''), created_at) ASC, id DESC
            LIMIT ?
            """,
            (*params, int(limit)),
        ).fetchall()
    post_ids = [row["id"] for row in rows]
    rsvp_summary = community_rsvp_summary(post_ids)
    rsvp_links = community_rsvp_links(post_ids)
    safety_findings = community_safety_findings("post", post_ids)
    output = []
    for row in rows:
        item = dict(row)
        item["guild_name"] = guild_names.get(str(row["guild_id"]), "") if row["guild_id"] else ""
        item["category"] = row["category"] or COMMUNITY_POST_LABELS.get(row["post_type"], {}).get("category", row["post_type"].title())
        item["starts_at_label"] = community_datetime_label(row["starts_at"])
        item["created_at_label"] = community_datetime_label(row["created_at"])
        item["is_featured"] = bool(row["is_featured"])
        item_summary = rsvp_summary.get(int(row["id"]), {"count": 0, "names": []})
        item["rsvp_count"] = item_summary["count"]
        item["rsvp_names"] = item_summary["names"]
        item["rsvp_url"] = rsvp_links.get(int(row["id"]), "")
        item["can_view_rsvp_names"] = can_admin_access_guild(row["guild_id"], minimum_role="moderator")
        item["safety_findings"] = safety_findings.get(str(row["id"]), [])
        output.append(item)
    return output


def community_repeat_times_from_form():
    now = datetime.now(timezone.utc)
    scheduled = []
    for index in range(1, 6):
        raw_value = community_clean_text(request.form.get(f"repeat_time_{index}"), 40)
        if not raw_value:
            continue
        try:
            normalized = raw_value[:-1] + "+00:00" if raw_value.upper().endswith("Z") else raw_value
            local_time = datetime.fromisoformat(normalized)
        except ValueError as error:
            raise ValueError(f"Reminder {index} has an invalid date or time. Refresh the page and try again.") from error
        if local_time.tzinfo is None:
            raise ValueError("Your browser could not convert a reminder time to UTC. Refresh the page and try again.")
        scheduled_time = local_time.astimezone(timezone.utc)
        if scheduled_time <= now:
            raise ValueError(f"Reminder {index} must be in the future.")
        scheduled.append(scheduled_time.replace(microsecond=0).isoformat())
    if len(set(scheduled)) != len(scheduled):
        raise ValueError("Choose a different time for each reminder.")
    return sorted(scheduled)


def save_community_post(post_type):
    labels = COMMUNITY_POST_LABELS[post_type]
    title = community_clean_text(request.form.get("title"), 140)
    description = community_clean_text(request.form.get("description"), 3000)
    if not title or not description:
        raise ValueError(f"{labels['singular']} title and description are required.")
    server_options = guild_options(load_config(), public_only=True)
    valid_guilds = {str(option["id"]) for option in server_options}
    guild_id = community_clean_text(request.form.get("guild_id"), 32)
    if guild_id not in valid_guilds:
        raise ValueError(f"Choose one of your available servers before submitting this {labels['singular'].lower()}.")
    tag = community_clean_text(request.form.get("tag"), 60)
    if tag not in COMMUNITY_TAGS:
        tag = ""
    now = utc_now_iso()
    location = community_clean_text(request.form.get("location"), 180)
    repeat_times = community_repeat_times_from_form()
    starts_at = community_clean_text(request.form.get("starts_at"), 40)
    ends_at = community_clean_text(request.form.get("ends_at"), 40)
    if starts_at.upper().endswith("Z"):
        starts_at = starts_at[:-1] + "+00:00"
    if ends_at.upper().endswith("Z"):
        ends_at = ends_at[:-1] + "+00:00"
    try:
        starts_at_dt = datetime.fromisoformat(starts_at) if starts_at else None
        ends_at_dt = datetime.fromisoformat(ends_at) if ends_at else None
    except ValueError as error:
        raise ValueError("Event start or end time is invalid. Refresh the page and try again.") from error
    if starts_at_dt and starts_at_dt.tzinfo is None:
        raise ValueError("Your browser could not convert the event start time. Refresh the page and try again.")
    if ends_at_dt and ends_at_dt.tzinfo is None:
        raise ValueError("Your browser could not convert the event end time. Refresh the page and try again.")
    if starts_at_dt and ends_at_dt and ends_at_dt <= starts_at_dt:
        raise ValueError("The end time must be after the start time.")
    if starts_at_dt and any(datetime.fromisoformat(value) >= starts_at_dt for value in repeat_times):
        raise ValueError("Choose reminder times before the event starts.")
    contact_url = community_clean_url(request.form.get("contact_url"))
    findings = screen_content(title, description, location, contact_url)
    initial_status = safety_status(findings)
    with database() as connection:
        cursor = connection.execute(
            """
            INSERT INTO community_posts (
                post_type, category, status, title, description, location, starts_at, ends_at,
                host_name, contact_url, guild_id, submitter_name, submitter_contact,
                submitter_user_id, tags, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                post_type,
                labels["category"],
                initial_status,
                title,
                description,
                location,
                starts_at,
                ends_at,
                community_clean_text(request.form.get("host_name"), 140),
                contact_url,
                guild_id,
                community_clean_text(request.form.get("submitter_name"), 120),
                community_clean_text(request.form.get("submitter_contact"), 180),
                community_clean_text(session.get("sdac_discord_user_id"), 32),
                tag,
                now,
                now,
            ),
        )
        post_id = int(cursor.lastrowid)
        connection.execute(
            "INSERT INTO community_post_announcement_preferences (post_id, repeat_times_json, created_at) VALUES (?, ?, ?)",
            (post_id, json.dumps(repeat_times), now),
        )
        record_safety_findings(connection, "post", post_id, guild_id, findings)
        return post_id


def community_page(post_type):
    labels = COMMUNITY_POST_LABELS[post_type]
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    selected_tag = community_clean_text(request.args.get("tag"), 60)
    if selected_tag not in COMMUNITY_TAGS:
        selected_tag = ""
    selected_when = community_clean_text(request.args.get("when"), 30) or "upcoming"
    if selected_when not in {"upcoming", "this_week", "this_month", "past", "all"}:
        selected_when = "upcoming"
    config_data = load_config()
    server_options = guild_options(config_data, public_only=True)
    selected_guild_id = default_community_guild_id(server_options)
    selected_guild_name = next((option["name"] for option in server_options if str(option["id"]) == selected_guild_id), "")
    can_submit = bool(server_options)
    if request.method == "POST":
        require_csrf_token()
        try:
            require_public_form_protection(f"community_{post_type}")
            post_id = save_community_post(post_type)
            with closing(connect_db()) as connection:
                submitted_row = connection.execute("SELECT * FROM community_posts WHERE id = ?", (post_id,)).fetchone()
            if submitted_row:
                message = community_submission_notification_message(submitted_row)
                event_key = community_submitted_notification_event_key(post_type)
                sent = send_admin_notification(
                    event_key,
                    message,
                    guild_id=submitted_row["guild_id"],
                    throttle_key=f"{event_key}:{post_id}",
                    throttle_seconds=0,
                )
                if not sent:
                    fallback_key = community_notification_event_key(post_type)
                    send_admin_notification(
                        fallback_key,
                        message,
                        guild_id=submitted_row["guild_id"],
                        throttle_key=f"{fallback_key}:submitted:{post_id}",
                        throttle_seconds=0,
                    )
                email_sent, email_failed = send_community_submission_emails(submitted_row, "submitted")
                dm_sent, dm_failed = send_community_admin_dms(submitted_row)
            email_notice = f" Email: {email_sent} sent. Discord DMs: {dm_sent} sent."
            if email_failed:
                email_notice += " " + email_failed[0]
            if dm_failed:
                email_notice += " " + dm_failed[0]
            return redirect(url_for(labels["path"], guild_id=request.form.get("guild_id") or selected_guild_id, notice=f"{labels['singular']} submitted for admin approval." + email_notice))
        except ValueError as exc:
            return redirect(url_for(labels["path"], guild_id=request.form.get("guild_id") or selected_guild_id, notice=str(exc), error=1))
    return render_template_string(
        COMMUNITY_LISTING_HTML,
        csrf_token=get_csrf_token(),
        error=error,
        guild_options=server_options,
        labels=labels,
        notice=notice,
        posts=community_post_rows(post_type, "approved", tag=selected_tag, when=selected_when, guild_id=selected_guild_id),
        selected_guild_id=selected_guild_id,
        selected_guild_name=selected_guild_name,
        can_submit=can_submit,
        selected_tag=selected_tag,
        selected_when=selected_when,
        tags=COMMUNITY_TAGS,
        turnstile_site_key=TURNSTILE_SITE_KEY,
    )




def community_quote_rows(
    guild_id="", status="approved", limit=100, allowed_guild_ids=None,
    submitter_user_id="",
):
    clauses = []
    params = []
    guild_id = community_clean_text(guild_id, 32)
    if guild_id:
        clauses.append("guild_id = ?")
        params.append(guild_id)
    if allowed_guild_ids is not None:
        allowed_guild_ids = [str(item) for item in allowed_guild_ids]
        if not allowed_guild_ids:
            return []
        clauses.append("guild_id IN (" + ",".join("?" for _ in allowed_guild_ids) + ")")
        params.extend(allowed_guild_ids)
    if allowed_guild_ids is not None:
        allowed_guild_ids = [str(item) for item in allowed_guild_ids]
        if not allowed_guild_ids:
            return []
        clauses.append("guild_id IN (" + ",".join("?" for _ in allowed_guild_ids) + ")")
        params.extend(allowed_guild_ids)
    if status and status != "all":
        clauses.append("status = ?")
        params.append(status)
    submitter_user_id = community_clean_text(submitter_user_id, 32)
    if submitter_user_id:
        clauses.append("submitter_user_id = ?")
        params.append(submitter_user_id)
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    guild_names = community_guild_name_map()
    with closing(connect_db()) as connection:
        rows = connection.execute(
            f"""
            SELECT id, guild_id, quote_text, speaker, source_text, context_text,
                   category, status, submitter_user_id, submitter_name, submitter_email, created_at,
                   reviewed_at, reviewed_by, review_notes, last_posted_at
            FROM community_quotes
            {where}
            ORDER BY id DESC
            LIMIT ?
            """,
            (*params, int(limit)),
        ).fetchall()
    with closing(connect_db()) as connection:
        totals = quote_vote_totals(connection, [row["id"] for row in rows])
        user_votes = {}
        voter_id = community_clean_text(session.get("sdac_discord_user_id"), 32) if has_request_context() else ""
        if voter_id and rows:
            placeholders = ",".join("?" for _ in rows)
            vote_rows = connection.execute(
                f"SELECT quote_id, vote FROM community_quote_votes WHERE user_id = ? AND quote_id IN ({placeholders})",
                (voter_id, *[int(row["id"]) for row in rows]),
            ).fetchall()
            user_votes = {int(vote_row["quote_id"]): int(vote_row["vote"]) for vote_row in vote_rows}
    safety_findings = community_safety_findings("quote", [row["id"] for row in rows])
    output = []
    for row in rows:
        item = dict(row)
        item["guild_name"] = guild_names.get(str(row["guild_id"]), str(row["guild_id"]))
        item.update(totals.get(int(row["id"]), {"score": 0, "vote_count": 0}))
        item["my_vote"] = user_votes.get(int(row["id"]), 0)
        item["safety_findings"] = safety_findings.get(str(row["id"]), [])
        output.append(item)
    return output


def save_community_quote():
    quote_text = community_clean_text(request.form.get("quote_text"), 1000)
    speaker = community_clean_text(request.form.get("speaker"), 160)
    if not quote_text or not speaker:
        raise ValueError("The quote and the person who said it are required.")
    server_options = guild_options(load_config(), public_only=True)
    valid_guilds = {str(option["id"]) for option in server_options}
    guild_id = community_clean_text(request.form.get("guild_id"), 32)
    if guild_id not in valid_guilds:
        raise ValueError("Choose one of the available servers before submitting this quote.")
    submitter_name = community_clean_text(request.form.get("submitter_name"), 120)
    if not submitter_name:
        submitter_name = community_clean_text(current_account_username(), 120)
    submitter_user_id = community_clean_text(session.get("sdac_discord_user_id"), 32)
    submitter_email_raw = community_clean_text(request.form.get("submitter_email"), 180)
    account = dashboard_user(current_account_username()) if is_account_logged_in() else None
    verified_email = (
        extract_email_address(account["email"])
        if account and int(account["email_verified"] or 0) and int(account["notify_email"] or 0)
        else ""
    )
    if submitter_email_raw and submitter_email_raw.casefold() != verified_email.casefold():
        raise ValueError("Verify this email in your account and enable email notifications before using it.")
    submitter_email = verified_email
    source_text = community_clean_text(request.form.get("source_text"), 200)
    context_text = community_clean_text(request.form.get("context_text"), 500)
    category = normalized_quote_category(request.form.get("category"))
    normalized_hash = quote_fingerprint(quote_text, speaker)
    findings = screen_content(quote_text, speaker, source_text, context_text)
    initial_status = safety_status(findings)
    now = utc_now_iso()
    with database() as connection:
        duplicate = find_duplicate_quote(connection, guild_id, normalized_hash)
        if duplicate:
            raise ValueError(
                f"That quote is already in the {duplicate['status']} queue as quote #{duplicate['id']}."
            )
        cursor = connection.execute("""
            INSERT INTO community_quotes (
                guild_id, quote_text, speaker, status,
                submitter_user_id, submitter_name, submitter_email, source_text, context_text,
                category, normalized_hash, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            guild_id,
            quote_text,
            speaker,
            initial_status,
            submitter_user_id,
            submitter_name,
            submitter_email,
            source_text,
            context_text,
            category,
            normalized_hash,
            now,
            now,
        ))
        quote_id = int(cursor.lastrowid)
        record_safety_findings(connection, "quote", quote_id, guild_id, findings)
        return connection.execute(
            "SELECT * FROM community_quotes WHERE id = ?",
            (quote_id,),
        ).fetchone()


@app.route("/quotes", methods=["GET", "POST"])
def community_quotes():
    notice = request.args.get("notice", "")
    error = request.args.get("error") == "1"
    config_data = load_config()
    server_options = guild_options(config_data, public_only=True)
    selected_guild_id = default_community_guild_id(server_options)
    selected_guild_name = next(
        (option["name"] for option in server_options if str(option["id"]) == selected_guild_id),
        "",
    )
    submitter_user_id = community_clean_text(session.get("sdac_discord_user_id"), 32)
    if request.method == "POST":
        require_csrf_token()
        try:
            require_public_form_protection("community_quote")
            submitted_quote = save_community_quote()
            quote_id = int(submitted_quote["id"])
            guild_id = str(submitted_quote["guild_id"])
            quote_text = submitted_quote["quote_text"]
            speaker = submitted_quote["speaker"]
            submitter_name = submitted_quote["submitter_name"]
            preview = quote_text.replace("\n", " ").strip()
            if len(preview) > 300:
                preview = preview[:297] + "..."
            submitter_label = submitter_name or "Website visitor"
            send_admin_notification(
                "community_quote_submitted",
                (
                    f"A new quote needs review: **{preview}**\n"
                    f"Speaker: **{speaker}**\n"
                    f"Submitted by: {submitter_label}\n"
                    f"Website review: {community_quote_admin_review_url()}\n"
                    "Discord review: `/sana` -> Quotes -> Approval Queue"
                ),
                guild_id=guild_id,
                throttle_key=f"community_quote_submitted:{quote_id}",
                throttle_seconds=0,
            )
            email_sent, dm_sent, delivery_failures = send_quote_submitter_notifications(
                submitted_quote,
                "submitted",
            )
            delivery_notice = f" Private updates: {email_sent} email(s), {dm_sent} Discord DM(s) sent."
            if delivery_failures:
                delivery_notice += " " + delivery_failures[0]
            return redirect(url_for(
                "community_quotes",
                guild_id=guild_id,
                notice=f"Quote #{quote_id} was submitted for admin approval." + delivery_notice,
            ))
        except ValueError as exc:
            return redirect(url_for(
                "community_quotes",
                guild_id=request.form.get("guild_id") or selected_guild_id,
                notice=str(exc),
                error=1,
            ))
    notification_account = (
        dashboard_user(current_account_username())
        if is_account_logged_in()
        else None
    )
    verified_notification_email = (
        extract_email_address(notification_account["email"])
        if notification_account
        and int(notification_account["email_verified"] or 0)
        and int(notification_account["notify_email"] or 0)
        else ""
    )
    return render_template_string(
        COMMUNITY_QUOTES_HTML,
        csrf_token=get_csrf_token(),
        error=error,
        guild_options=server_options,
        notice=notice,
        quotes=community_quote_rows(selected_guild_id, "approved"),
        selected_guild_id=selected_guild_id,
        selected_guild_name=selected_guild_name,
        can_submit=bool(server_options),
        quote_categories=QUOTE_CATEGORIES,
        turnstile_site_key=TURNSTILE_SITE_KEY,
        account_logged_in=is_account_logged_in(),
        verified_notification_email=verified_notification_email,
        my_quotes=community_quote_rows(
            selected_guild_id,
            "all",
            limit=25,
            submitter_user_id=submitter_user_id,
        ) if submitter_user_id else [],
    )


@app.post("/quotes/<int:quote_id>/vote")
def vote_community_quote(quote_id):
    require_csrf_token()
    voter_id = community_clean_text(session.get("sdac_discord_user_id"), 32)
    if not voter_id:
        return redirect(url_for("account_login", next=request.referrer or url_for("community_quotes")))
    try:
        vote = int(request.form.get("vote") or 0)
    except (TypeError, ValueError):
        vote = 0
    if vote not in {-1, 1}:
        abort(400, "Vote must be -1 or 1.")
    now = utc_now_iso()
    with database() as connection:
        quote = connection.execute("SELECT id, submitter_user_id, status FROM community_quotes WHERE id = ?", (quote_id,)).fetchone()
        if not quote or quote["status"] != "approved":
            abort(404)
        if str(quote["submitter_user_id"] or "") == voter_id:
            abort(400, "You cannot vote on your own quote.")
        existing = connection.execute("SELECT vote FROM community_quote_votes WHERE quote_id = ? AND user_id = ?", (quote_id, voter_id)).fetchone()
        if existing and int(existing["vote"]) == vote:
            connection.execute("DELETE FROM community_quote_votes WHERE quote_id = ? AND user_id = ?", (quote_id, voter_id))
        elif existing:
            connection.execute("UPDATE community_quote_votes SET vote = ?, updated_at = ? WHERE quote_id = ? AND user_id = ?", (vote, now, quote_id, voter_id))
        else:
            connection.execute("INSERT INTO community_quote_votes (quote_id, user_id, vote, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (quote_id, voter_id, vote, now, now))
    destination = request.form.get("next") or url_for("community_quotes")
    return redirect(destination if destination.startswith("/") and not destination.startswith("//") else url_for("community_quotes"))


@app.route("/admin/quotes", methods=["GET", "POST"])
def admin_quote_submissions():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    selected_status = community_clean_text(request.args.get("status"), 20).casefold() or "pending"
    if selected_status not in {"pending", "quarantined", "approved", "rejected", "withdrawn", "all"}:
        selected_status = "pending"
    config_data = load_config()
    server_options = guild_options(config_data, minimum_role="moderator")
    allowed_guild_ids = {str(option["id"]) for option in server_options}
    selected_guild_id = community_clean_text(
        request.args.get("guild_id") or request.form.get("guild_id"), 32
    )
    if selected_guild_id not in allowed_guild_ids:
        selected_guild_id = ""
    if request.method == "POST":
        require_csrf_token()
        action = community_clean_text(request.form.get("action"), 20).casefold()
        raw_quote_id = community_clean_text(request.form.get("quote_id"), 20)
        if action not in {"approve", "reject", "delete", "post_now"} or not raw_quote_id.isdigit():
            return redirect(url_for("admin_quote_submissions", notice="Invalid quote action.", error=1, status=selected_status))
        quote_id = int(raw_quote_id)
        actor_id, actor = web_actor()
        with database() as connection:
            row = connection.execute("SELECT * FROM community_quotes WHERE id = ?", (quote_id,)).fetchone()
            if not row or str(row["guild_id"]) not in allowed_guild_ids:
                abort(404)
            if action == "delete":
                connection.execute("DELETE FROM community_quotes WHERE id = ?", (quote_id,))
                message = f"Quote #{quote_id} deleted."
            elif action == "post_now":
                if row["status"] != "approved":
                    message = "Only approved quotes can be posted."
                else:
                    channel_id = str((config_data.get("guilds") or {}).get(str(row["guild_id"]), {}).get("quote_channel") or "")
                    posted = post_discord_channel_message(
                        channel_id,
                        f"**Community Quote**\n{quote_display_text(row)}",
                    )
                    message = "Quote posted to Discord." if posted else "Quote could not be posted. Check the quote channel and bot permissions."
            else:
                quote_text = community_clean_text(request.form.get("quote_text"), 1000)
                speaker = community_clean_text(request.form.get("speaker"), 160)
                if not quote_text or not speaker:
                    return redirect(url_for("admin_quote_submissions", notice="Quote and speaker are required.", error=1, status=selected_status))
                normalized_hash = quote_fingerprint(quote_text, speaker)
                duplicate = find_duplicate_quote(connection, row["guild_id"], normalized_hash, exclude_id=quote_id)
                if duplicate:
                    return redirect(url_for("admin_quote_submissions", notice=f"Duplicate of quote #{duplicate['id']}.", error=1, status=selected_status))
                new_status = "approved" if action == "approve" else "rejected"
                review_notes = community_clean_text(request.form.get("review_notes"), 500)
                now = utc_now_iso()
                connection.execute(
                    """
                    UPDATE community_quotes
                    SET quote_text = ?, speaker = ?, source_text = ?, context_text = ?,
                        category = ?, normalized_hash = ?, status = ?, reviewed_at = ?,
                        reviewed_by = ?, review_notes = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        quote_text,
                        speaker,
                        community_clean_text(request.form.get("source_text"), 200),
                        community_clean_text(request.form.get("context_text"), 500),
                        normalized_quote_category(request.form.get("category")),
                        normalized_hash,
                        new_status,
                        now,
                        actor,
                        review_notes,
                        now,
                        quote_id,
                    ),
                )
                row = connection.execute("SELECT * FROM community_quotes WHERE id = ?", (quote_id,)).fetchone()
                message = f"Quote #{quote_id} {new_status}."
            add_admin_audit_log(
                connection,
                row["guild_id"],
                f"community_quote_{action}",
                actor_id,
                actor,
                "community_quote",
                quote_id,
                message,
            )
        if action in {"approve", "reject"}:
            email_sent, dm_sent, delivery_failures = send_quote_submitter_notifications(
                row,
                new_status,
                review_notes,
            )
            message += f" Submitter updates: {email_sent} email(s), {dm_sent} Discord DM(s)."
            if delivery_failures:
                message += " " + delivery_failures[0]
            if action == "approve":
                queue_webhook_event(
                    "quote.approved",
                    row["guild_id"],
                    {"id": quote_id, "status": "approved"},
                )
            with database() as inbox_connection:
                create_inbox_notification(
                    inbox_connection,
                    row["submitter_user_id"],
                    f"Quote #{quote_id} {new_status}",
                    review_notes or f"Your quote was {new_status} by a moderator.",
                    "submission",
                    url_for("community_quotes", guild_id=row["guild_id"]) + "#my-quotes",
                )
        return redirect(url_for("admin_quote_submissions", notice=message, status=selected_status, guild_id=selected_guild_id))
    return admin_tool_shell(
        "Quote Moderation",
        "Review, edit, reject, delete, or immediately post community quotes.",
        QUOTE_APPROVAL_BODY,
        quotes=community_quote_rows(
            selected_guild_id,
            selected_status,
            allowed_guild_ids=allowed_guild_ids,
        ),
        selected_status=selected_status,
        selected_guild_id=selected_guild_id,
        status_options=["pending", "quarantined", "approved", "rejected", "withdrawn", "all"],
        guild_options=server_options,
        quote_categories=QUOTE_CATEGORIES,
    )


@app.route("/events", methods=["GET", "POST"])
def community_events():
    return community_page("event")


@app.route("/meetups", methods=["GET", "POST"])
def community_meetups():
    return community_page("meetup")


@app.route("/calendar/<post_type>/<int:post_id>.ics")
def community_calendar_ics(post_type, post_id):
    if post_type not in {"event", "meetup"}:
        abort(404)
    with closing(connect_db()) as connection:
        row = connection.execute(
            "SELECT * FROM community_posts WHERE id = ? AND post_type = ? AND status = 'approved'",
            (post_id, post_type),
        ).fetchone()
    public_guild_ids = {str(option["id"]) for option in guild_options(load_config(), public_only=True)}
    if not row or str(row["guild_id"] or "") not in public_guild_ids:
        abort(404)
    try:
        starts = datetime.fromisoformat(str(row["starts_at"]).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        abort(404)
    if starts.tzinfo is None:
        starts = starts.replace(tzinfo=timezone.utc)
    starts = starts.astimezone(timezone.utc)
    try:
        ends = datetime.fromisoformat(str(row["ends_at"]).replace("Z", "+00:00")) if row["ends_at"] else starts + timedelta(hours=1)
    except (TypeError, ValueError):
        ends = starts + timedelta(hours=1)
    if ends.tzinfo is None:
        ends = ends.replace(tzinfo=timezone.utc)
    ends = ends.astimezone(timezone.utc)
    if ends <= starts:
        ends = starts + timedelta(hours=1)

    def ics_escape(value):
        text_value = str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
        return text_value.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "")

    description = str(row["description"] or "")
    if row["location"]:
        description += f"\nWhere: {row['location']}"
    event = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Sana-Chan//Community Calendar//EN",
        "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
        f"UID:sdac-{post_type}-{post_id}-{row['guild_id']}@sanachan.bot.nu",
        f"DTSTAMP:{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{starts.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTEND:{ends.strftime('%Y%m%dT%H%M%SZ')}",
        f"SUMMARY:{ics_escape(row['title'])}",
        f"DESCRIPTION:{ics_escape(description)}",
        f"LOCATION:{ics_escape(row['location'])}",
        f"URL:{url_for('community_events' if post_type == 'event' else 'community_meetups', guild_id=row['guild_id'], _external=True)}",
        "END:VEVENT", "END:VCALENDAR", "",
    ])
    return Response(event, mimetype="text/calendar", headers={"Content-Disposition": f"attachment; filename=sana-{post_type}-{post_id}.ics"})


@app.route("/admin/community-submissions", methods=["GET", "POST"])
def admin_community_submissions():
    if is_admin_logged_in():
        if not has_admin_role("moderator"):
            abort(403)
    else:
        login_response = require_admin_login("moderator")
        if login_response:
            return login_response
    selected_status = request.args.get("status", "pending").strip().lower() or "pending"
    selected_type = request.args.get("post_type", "all").strip().lower() or "all"
    if selected_status not in {"pending", "quarantined", "approved", "rejected", "withdrawn", "all"}:
        selected_status = "pending"
    if selected_type not in {"event", "meetup", "all"}:
        selected_type = "all"
    if request.method == "POST":
        require_csrf_token()
        actor_id, actor = web_actor()
        action = request.form.get("action", "").strip().lower()
        post_id = int(request.form.get("post_id") or 0)
        review_preset = community_clean_text(request.form.get("review_preset"), 120)
        review_notes = community_clean_text(request.form.get("review_notes"), 500)
        if review_preset and review_preset in COMMUNITY_REPORT_REASON_PRESETS:
            review_notes = (review_preset + (f": {review_notes}" if review_notes else ""))[:500]
        is_featured = 1 if request.form.get("is_featured") == "1" else 0
        if action not in {"approve", "reject", "post_rsvp_role", "delete", "resend_email"}:
            return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="Unknown action.", error=1, status=selected_status, post_type=selected_type))
        reaction_role_id = community_clean_text(request.form.get("reaction_role_id"), 32)
        if action == "post_rsvp_role" or (action == "approve" and reaction_role_id):
            if action == "post_rsvp_role" and not reaction_role_id:
                return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="Choose an RSVP role first.", error=1, status=selected_status, post_type=selected_type))
            with closing(connect_db()) as lookup_connection:
                lookup_post = lookup_connection.execute(
                    "SELECT * FROM community_posts WHERE id = ?", (post_id,)
                ).fetchone()
            if not lookup_post:
                return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="Community submission not found.", error=1, status=selected_status, post_type=selected_type))
            if action == "post_rsvp_role" and lookup_post["status"] != "approved":
                return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="Approve the listing before creating its RSVP role post.", error=1, status=selected_status, post_type=selected_type))
            if not configured_notification_rows(community_notification_event_key(lookup_post["post_type"]), lookup_post["guild_id"]):
                return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="Configure a Discord announcement channel in /sana -> Events before adding an RSVP reaction role.", error=1, status=selected_status, post_type=selected_type))
            eligible_roles = community_rsvp_assignable_roles(lookup_post["guild_id"])
            if not any(role["id"] == reaction_role_id for role in eligible_roles):
                return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="That RSVP role is unavailable or cannot be assigned by Sana. Refresh the page and choose another role.", error=1, status=selected_status, post_type=selected_type))
        role_panel_rows_to_remove = []
        notification_event_key = ""
        notification_message = ""
        notification_guild_id = ""
        with database() as connection:
            row = connection.execute("SELECT * FROM community_posts WHERE id = ?", (post_id,)).fetchone()
            if not row:
                return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="Community submission not found.", error=1, status=selected_status, post_type=selected_type))
            if action == "resend_email":
                message = "Community submission email and DM resent."
            elif action == "post_rsvp_role":
                if row["status"] != "approved":
                    return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice="Approve the listing before creating its RSVP role post.", error=1, status=selected_status, post_type=selected_type))
                message = "Creating the RSVP role post."
            elif action == "delete":
                role_panel_rows_to_remove = connection.execute(
                    "SELECT message_id,channel_id FROM community_post_reaction_role_panels WHERE post_id = ?",
                    (post_id,),
                ).fetchall()
                connection.execute("DELETE FROM community_post_reaction_role_panels WHERE post_id = ?", (post_id,))
                connection.execute("DELETE FROM community_announcement_repeats WHERE post_id = ?", (post_id,))
                connection.execute("DELETE FROM community_post_announcement_preferences WHERE post_id = ?", (post_id,))
                connection.execute("DELETE FROM community_posts WHERE id = ?", (post_id,))
                message = "Community submission deleted."
            else:
                new_status = "approved" if action == "approve" else "rejected"
                now = utc_now_iso()
                connection.execute(
                    """
                    UPDATE community_posts
                    SET status = ?, reviewed_at = ?, reviewed_by = ?, review_notes = ?, is_featured = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (new_status, now, actor, review_notes, is_featured, now, post_id),
                )
                if new_status != "approved":
                    role_panel_rows_to_remove = connection.execute(
                        "SELECT message_id,channel_id FROM community_post_reaction_role_panels WHERE post_id = ?",
                        (post_id,),
                    ).fetchall()
                    connection.execute("DELETE FROM community_post_reaction_role_panels WHERE post_id = ?", (post_id,))
                    connection.execute(
                        "UPDATE community_announcement_repeats SET status='cancelled',updated_at=? WHERE post_id=? AND status IN ('queued','sending')",
                        (now, post_id),
                    )
                message = f"Community submission {new_status}."
                if new_status == "approved":
                    notification_event_key = community_notification_event_key(row["post_type"])
                    notification_guild_id = row["guild_id"]
                    endpoint = "community_events" if row["post_type"] == "event" else "community_meetups"
                    notification_message = community_discord_notification_message(row, url_for(endpoint, _external=True))
            add_admin_audit_log(
                connection,
                row["guild_id"],
                f"community_{action}",
                actor_id,
                actor,
                "community_post",
                post_id,
                f"{action.title()} {row['post_type']} submission #{post_id}: {row['title']}",
            )
        if action == "resend_email":
            email_sent, email_failed = send_community_submission_emails(row, "manual resend")
            dm_sent, dm_failed = send_community_admin_dms(row)
            message += f" {email_sent} email(s) sent. {dm_sent} Discord DM(s) sent."
            if email_failed:
                message += " " + email_failed[0]
            if dm_failed:
                message += " " + dm_failed[0]
        if role_panel_rows_to_remove:
            for panel_row in role_panel_rows_to_remove:
                deleted_panel, delete_error = delete_discord_message(panel_row["channel_id"], panel_row["message_id"])
                if not deleted_panel:
                    message += f" Could not remove linked RSVP role message: {delete_error}"
                with database() as cleanup_connection:
                    ensure_reaction_role_schema(cleanup_connection)
                    cleanup_connection.execute("DELETE FROM reaction_role_options WHERE message_id = ?", (str(panel_row["message_id"]),))
                    cleanup_connection.execute("DELETE FROM reaction_role_panels WHERE message_id = ?", (str(panel_row["message_id"]),))
        if notification_event_key and notification_message:
            sent = send_community_notification(
                notification_event_key,
                notification_message,
                post_id,
                guild_id=notification_guild_id,
                throttle_key=f"{notification_event_key}:{post_id}",
            )
            if sent:
                message += f" Posted to {sent} Discord channel(s)."
            queue_webhook_event(
                "community.approved",
                notification_guild_id,
                {
                    "id": post_id,
                    "type": row["post_type"],
                    "status": "approved",
                },
            )
        if action in {"approve", "post_rsvp_role"} and reaction_role_id:
            role_panel_count, role_panel_error = publish_community_rsvp_role_panels(row, reaction_role_id, actor_id)
            if role_panel_count:
                message += f" Posted {role_panel_count} RSVP reaction-role panel(s)."
            if role_panel_error:
                message += f" RSVP reaction-role notice: {role_panel_error}"
        if action in {"approve", "reject"}:
            with database() as inbox_connection:
                create_inbox_notification(
                    inbox_connection,
                    row["submitter_user_id"],
                    f"{row['post_type'].title()} #{post_id} {new_status}",
                    review_notes or f"Your {row['post_type']} was {new_status} by a moderator.",
                    "submission",
                    url_for("community_events" if row["post_type"] == "event" else "community_meetups", guild_id=row["guild_id"]),
                )
        return redirect(url_for("admin_community_submissions", key=ADMIN_KEY, notice=message, status=selected_status, post_type=selected_type))
    posts = community_post_rows(selected_type, selected_status)
    role_options_by_guild = {}
    for post in posts:
        guild_id = str(post.get("guild_id") or "")
        if post.get("status") in {"pending", "quarantined", "approved"} and guild_id and guild_id not in role_options_by_guild:
            role_options_by_guild[guild_id] = community_rsvp_assignable_roles(guild_id)
        post["reaction_role_options"] = role_options_by_guild.get(guild_id, [])
    with closing(connect_db()) as connection:
        for post in posts:
            preference = connection.execute(
                "SELECT repeat_times_json FROM community_post_announcement_preferences WHERE post_id = ?",
                (int(post["id"]),),
            ).fetchone()
            try:
                reminder_values = json.loads(preference["repeat_times_json"] or "[]") if preference else []
            except (TypeError, json.JSONDecodeError):
                reminder_values = []
            labels = []
            for reminder in reminder_values[:5]:
                try:
                    parsed = datetime.fromisoformat(str(reminder))
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    labels.append(parsed.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
                except (TypeError, ValueError):
                    continue
            post["repeat_times_label"] = ", ".join(labels)
    return admin_tool_shell(
        "Events And Meetups",
        "Review community event and meetup submissions before they become public.",
        COMMUNITY_APPROVAL_BODY,
        posts=posts,
        selected_status=selected_status,
        selected_type=selected_type,
        status_options=["pending", "quarantined", "approved", "rejected", "withdrawn", "all"],
        reason_presets=COMMUNITY_REPORT_REASON_PRESETS,
    )


@app.route("/admin/live-status")
def admin_live_status():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    config_data = load_config()
    scheduled_rows = scheduled_game_dashboard_rows(config_data, limit=8)
    return admin_tool_shell(
        "Live Status",
        "One place for bot, dashboard, OAuth, database, jobs, releases, and scheduler health.",
        LIVE_STATUS_BODY,
        status_items=dashboard_live_status_items(config_data),
        scheduled_rows=scheduled_rows,
    )


OPERATIONS_DASHBOARD_BODY = """
<section class="panel"><h2>Queue Health</h2><div class="grid">{% for item in queue_cards %}<article class="card"><h3>{{ item.label }}</h3><p class="metric">{{ item.count }}</p><p class="muted">Oldest: {{ item.oldest or 'None' }}</p></article>{% endfor %}</div></section>
<section class="panel"><h2>Runtime</h2><table><tbody><tr><th>Open safety flags</th><td>{{ safety_count }}</td></tr><tr><th>Failed notifications</th><td>{{ failed_notifications }}</td></tr><tr><th>Failed webhooks</th><td>{{ failed_webhooks }}</td></tr><tr><th>Scheduler leases</th><td>{{ lease_count }}</td></tr><tr><th>Stored media</th><td>{{ media_size }}</td></tr><tr><th>Latest database backup</th><td>{{ latest_backup }}</td></tr></tbody></table></section>
<section class="panel"><h2>Outbound Webhooks</h2><p class="muted">Approved community items generate signed, idempotent JSON POST requests through a durable retry queue. URLs must use public HTTPS.</p><form method="post" class="stack"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="action" value="create"><label>Server<select name="guild_id"><option value="">All servers</option>{% for guild in guild_options %}<option value="{{ guild.id }}">{{ guild.name }}</option>{% endfor %}</select></label><label>HTTPS URL<input name="event_url" type="url" required placeholder="https://example.com/sdac-webhook"></label><label>Secret<input name="secret" required minlength="16" autocomplete="new-password"></label><label>Events<input name="events" value="quote.approved,community.approved,webhook.test" placeholder="Comma-separated event names or *"></label><button type="submit">Add Webhook</button></form><table><thead><tr><th scope="col">ID</th><th scope="col">Destination</th><th scope="col">Health</th><th scope="col">Actions</th></tr></thead><tbody>{% for hook in webhooks %}<tr><td>#{{ hook.id }}</td><td>{{ hook.guild_id or 'All servers' }}<br>{{ hook.event_url }}<br><span class="muted">{{ hook.events_json }}</span></td><td>{{ 'Enabled' if hook.enabled else 'Disabled' }} · {{ hook.consecutive_failures }} failure(s)<br><span class="muted">{{ hook.disabled_reason or ('Last success: ' + hook.last_success_at if hook.last_success_at else 'No successful delivery yet') }}</span></td><td><form method="post" class="stack"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="webhook_id" value="{{ hook.id }}"><input name="secret" minlength="16" placeholder="New secret for rotation"><button name="action" value="test" type="submit">Send Test</button><button name="action" value="rotate" type="submit">Rotate Secret / Re-enable</button><button name="action" value="delete" type="submit" onclick="return confirm('Delete this webhook?')">Delete</button></form></td></tr>{% else %}<tr><td colspan="4" class="muted">No webhooks configured.</td></tr>{% endfor %}</tbody></table></section>
<section class="panel"><h2>Webhook Outbox</h2><table><thead><tr><th scope="col">Event</th><th scope="col">Status</th><th scope="col">Attempts</th><th scope="col">Error</th><th scope="col"></th></tr></thead><tbody>{% for item in outbox %}<tr><td>{{ item.event_key }}<br><code>{{ item.event_id }}</code></td><td>{{ item.status }}</td><td>{{ item.attempt_count }}</td><td>{{ item.last_error }}</td><td>{% if item.status in ['dead','retry'] %}<form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="action" value="replay"><input type="hidden" name="outbox_id" value="{{ item.id }}"><button>Replay</button></form>{% endif %}</td></tr>{% else %}<tr><td colspan="5" class="muted">No webhook events yet.</td></tr>{% endfor %}</tbody></table></section>
"""


PROFESSIONAL_LIST_BODY = """
<section class="panel"><h2>{{ heading }}</h2><p class="muted">{{ guidance }}</p>{% if form_kind %}<form method="post" class="stack"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="action" value="create">{% if form_kind == 'support' %}<label>Subject<input name="subject" maxlength="160" required></label><label>Message<textarea name="message" maxlength="4000" required></textarea></label>{% elif form_kind == 'appeal' %}<label>Submission type<select name="entity_type"><option value="media">Media</option><option value="quote">Quote</option><option value="post">Event / meetup</option></select></label><label>Submission ID<input name="entity_id" inputmode="numeric" required></label><label>Why should this decision be reviewed?<textarea name="reason" maxlength="3000" required></textarea></label>{% endif %}<button type="submit">Submit</button></form>{% endif %}<div class="stack">{% for row in rows %}<article class="card"><h3>#{{ row.id }} · {{ row.title or row.subject or row.entity_type }}</h3><p>{{ row.body or row.message or row.reason }}</p><p class="muted">{{ row.status.title() }} · {{ row.created_at }}{% if row.assigned_to %} · Assigned to {{ row.assigned_to }}{% endif %}</p>{% if admin_actions %}<form method="post" class="actions"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="record_id" value="{{ row.id }}"><input type="hidden" name="record_type" value="{{ row.record_type }}"><input name="assigned_to" placeholder="Assign moderator" value="{{ row.assigned_to or '' }}"><button name="action" value="assign" type="submit">Assign</button><button name="action" value="resolve" type="submit">Resolve</button></form>{% endif %}</article>{% else %}<p class="muted">Nothing here yet.</p>{% endfor %}</div></section>
"""


@app.route("/notifications", methods=["GET", "POST"])
def notification_inbox():
    user_id = community_clean_text(session.get("sdac_discord_user_id"), 32)
    if not user_id:
        return redirect(url_for("account_login", next=request.full_path))
    with database() as connection:
        if request.method == "POST":
            require_csrf_token()
            notification_id = int(request.form.get("notification_id") or 0)
            if notification_id:
                connection.execute("UPDATE user_notifications SET is_read=1 WHERE id=? AND user_id=?", (notification_id, user_id))
            else:
                connection.execute("UPDATE user_notifications SET is_read=1 WHERE user_id=?", (user_id,))
            return redirect(url_for("notification_inbox"))
        rows = [dict(row) for row in connection.execute("SELECT id,title,body,category,action_url,is_read,created_at FROM user_notifications WHERE user_id=? ORDER BY id DESC LIMIT 100", (user_id,)).fetchall()]
    return render_template_string("""<!doctype html><html><head><title>Notifications</title>{{ pwa|safe }}</head><body><main><h1>Notifications</h1><p><a href="{{ url_for('account_home') }}">Account</a></p><form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><button>Mark all read</button></form>{% for row in rows %}<article class="sdac-card"><h2>{{ row.title }}</h2><p>{{ row.body }}</p><p class="sdac-muted">{{ row.category }} · {{ row.created_at }} · {{ 'Read' if row.is_read else 'New' }}</p>{% if row.action_url %}<a href="{{ row.action_url }}">Open</a>{% endif %}{% if not row.is_read %}<form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="notification_id" value="{{ row.id }}"><button>Mark read</button></form>{% endif %}</article>{% else %}<p>No notifications yet.</p>{% endfor %}</main></body></html>""", rows=rows, csrf_token=get_csrf_token(), pwa=PWA_HEAD_HTML)


@app.route("/account/privacy", methods=["GET", "POST"])
def account_privacy_center():
    user_id = community_clean_text(session.get("sdac_discord_user_id"), 32)
    if not user_id:
        return redirect(url_for("account_login", next=request.full_path))
    with database() as connection:
        if request.method == "POST":
            require_csrf_token()
            action = community_clean_text(request.form.get("action"), 30)
            if action == "export":
                response = jsonify(privacy_export(connection, user_id))
                response.headers["Content-Disposition"] = "attachment; filename=sdac-privacy-export.json"
                return response
            if action == "delete":
                existing = connection.execute("SELECT id FROM privacy_requests WHERE user_id=? AND request_type='delete' AND status='pending'", (user_id,)).fetchone()
                if not existing:
                    connection.execute("INSERT INTO privacy_requests (user_id,request_type,status,details,created_at) VALUES (?,'delete','pending','User-requested account and personal-data deletion',?)", (user_id, utc_now_iso()))
                return redirect(url_for("account_privacy_center", notice="Deletion request submitted."))
            abort(400)
        requests = connection.execute("SELECT * FROM privacy_requests WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()
    return render_template_string("""<!doctype html><html><head><title>Privacy Center</title>{{ pwa|safe }}</head><body><main><h1>Privacy Center</h1><p>Download a machine-readable copy of your SDAC data or request deletion. A moderator must verify destructive requests before processing.</p>{% if request.args.get('notice') %}<p>{{ request.args.get('notice') }}</p>{% endif %}<form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><button name="action" value="export">Download my data</button><button name="action" value="delete" onclick="return confirm('Request deletion of your account data?')">Request deletion</button></form><h2>Requests</h2>{% for row in requests %}<p>#{{ row.id }} {{ row.request_type }} — {{ row.status }} · {{ row.created_at }}</p>{% else %}<p>No privacy requests.</p>{% endfor %}</main></body></html>""", requests=requests, csrf_token=get_csrf_token(), pwa=PWA_HEAD_HTML)


@app.route("/support", methods=["GET", "POST"])
def support_center():
    user_id = community_clean_text(session.get("sdac_discord_user_id"), 32)
    if not user_id:
        return redirect(url_for("account_login", next=request.full_path))
    with database() as connection:
        if request.method == "POST":
            require_csrf_token()
            subject = community_clean_text(request.form.get("subject"), 160)
            message = community_clean_text(request.form.get("message"), 4000)
            if not subject or not message:
                abort(400, "Subject and message are required.")
            now = utc_now_iso()
            connection.execute("INSERT INTO support_tickets (user_id,guild_id,subject,message,status,priority,created_at,updated_at) VALUES (?,?,?,?,'open','normal',?,?)", (user_id, community_clean_text(session.get("sdac_selected_guild_id"), 32), subject, message, now, now))
            return redirect(url_for("support_center"))
        rows = [dict(row) for row in connection.execute("SELECT id,subject,message,status,assigned_to,created_at FROM support_tickets WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()]
    return admin_tool_shell("Support", "Create and track requests without exposing private details publicly.", PROFESSIONAL_LIST_BODY, heading="My Support Tickets", guidance="Include enough detail to reproduce the issue, but never include passwords or bot tokens.", form_kind="support", rows=rows, admin_actions=False)


@app.route("/appeals", methods=["GET", "POST"])
def moderation_appeals():
    user_id = community_clean_text(session.get("sdac_discord_user_id"), 32)
    if not user_id:
        return redirect(url_for("account_login", next=request.full_path))
    with database() as connection:
        if request.method == "POST":
            require_csrf_token()
            entity_type = community_clean_text(request.form.get("entity_type"), 20)
            entity_id = community_clean_text(request.form.get("entity_id"), 30)
            reason = community_clean_text(request.form.get("reason"), 3000)
            if entity_type not in {"media", "quote", "post"} or not entity_id.isdigit() or not reason:
                abort(400, "Choose a valid submission and explain the appeal.")
            now = utc_now_iso()
            connection.execute("INSERT INTO moderation_appeals (user_id,guild_id,entity_type,entity_id,reason,status,created_at,updated_at) VALUES (?,?,?,?,?,'open',?,?)", (user_id, community_clean_text(session.get("sdac_selected_guild_id"), 32), entity_type, entity_id, reason, now, now))
            return redirect(url_for("moderation_appeals"))
        rows = [dict(row) for row in connection.execute("SELECT id,entity_type,entity_id,reason,status,reviewed_by,created_at FROM moderation_appeals WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall()]
    return admin_tool_shell("Appeals", "Request a second review of a moderation decision.", PROFESSIONAL_LIST_BODY, heading="My Appeals", guidance="Appeals are reviewed by a moderator other than the original reviewer when possible.", form_kind="appeal", rows=rows, admin_actions=False)


@app.route("/admin/cases", methods=["GET", "POST"])
def admin_case_management():
    login_response = require_admin_login("moderator")
    if login_response:
        return login_response
    if request.method == "POST":
        require_csrf_token()
        record_type = community_clean_text(request.form.get("record_type"), 20)
        record_id = int(request.form.get("record_id") or 0)
        action = community_clean_text(request.form.get("action"), 20)
        assigned_to = community_clean_text(request.form.get("assigned_to"), 120)
        table = "support_tickets" if record_type == "support" else "moderation_appeals" if record_type == "appeal" else ""
        if not table or not record_id:
            abort(400)
        with database() as connection:
            case_row = connection.execute(f"SELECT * FROM {table} WHERE id=?", (record_id,)).fetchone()
            if not case_row:
                abort(404)
            if action == "assign":
                assignment_column = "assigned_to" if table == "support_tickets" else "reviewed_by"
                connection.execute(f"UPDATE {table} SET {assignment_column}=?,updated_at=? WHERE id=?", (assigned_to, utc_now_iso(), record_id))
                connection.execute(
                    """INSERT INTO moderation_assignments (entity_type,entity_id,assigned_to,status,created_at,updated_at)
                       VALUES (?,?,?,'assigned',?,?)
                       ON CONFLICT(entity_type,entity_id) DO UPDATE SET assigned_to=excluded.assigned_to,status='assigned',updated_at=excluded.updated_at""",
                    (record_type, str(record_id), assigned_to, utc_now_iso(), utc_now_iso()),
                )
                add_admin_audit_log(connection, case_row["guild_id"], "case_assigned", session.get("sdac_discord_user_id", ""), current_account_username() or "moderator", record_type, record_id, f"Assigned to {assigned_to or 'unassigned'}")
            elif action == "resolve":
                existing_owner = case_row["assigned_to"] if table == "support_tickets" else case_row["reviewed_by"]
                if not existing_owner:
                    abort(400, "Assign this case before resolving it.")
                if table == "support_tickets":
                    connection.execute("UPDATE support_tickets SET status='resolved',resolved_at=?,updated_at=? WHERE id=?", (utc_now_iso(), utc_now_iso(), record_id))
                else:
                    connection.execute("UPDATE moderation_appeals SET status='resolved',updated_at=? WHERE id=?", (utc_now_iso(), record_id))
                connection.execute("UPDATE moderation_assignments SET status='resolved',updated_at=? WHERE entity_type=? AND entity_id=?", (utc_now_iso(), record_type, str(record_id)))
                add_admin_audit_log(connection, case_row["guild_id"], "case_resolved", session.get("sdac_discord_user_id", ""), current_account_username() or "moderator", record_type, record_id, f"Resolved by {existing_owner}")
            else:
                abort(400)
        return redirect(url_for("admin_case_management"))
    with closing(connect_db()) as connection:
        support = [dict(row) | {"record_type": "support", "title": row["subject"], "body": row["message"]} for row in connection.execute("SELECT * FROM support_tickets WHERE status!='resolved' ORDER BY priority DESC,id").fetchall()]
        appeals = [dict(row) | {"record_type": "appeal", "title": f"{row['entity_type']} #{row['entity_id']}", "body": row["reason"], "assigned_to": row["reviewed_by"]} for row in connection.execute("SELECT * FROM moderation_appeals WHERE status!='resolved' ORDER BY id").fetchall()]
    return admin_tool_shell("Case Management", "Assign, escalate, and resolve support tickets and moderation appeals.", PROFESSIONAL_LIST_BODY, heading="Open Cases", guidance="Assign an owner before changing a case outcome. All decisions remain auditable.", form_kind="", rows=support + appeals, admin_actions=True)


@app.route("/admin/recovery-validation", methods=["GET", "POST"])
def admin_recovery_validation():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    result = None
    if request.method == "POST":
        require_csrf_token()
        started = time.perf_counter()
        passed, backup_path, message = run_manual_restore_test()
        duration = round(time.perf_counter() - started, 3)
        backup_age = max(0, time.time() - backup_path.stat().st_mtime) if backup_path and backup_path.exists() else 0
        with database() as connection:
            record_service_metric(connection, "recovery_time_seconds", duration, "seconds", details={"passed": bool(passed)})
            record_service_metric(connection, "recovery_point_age_seconds", backup_age, "seconds", details={"backup": backup_path.name if backup_path else ""})
        result = {"passed": passed, "message": message, "rto": duration, "rpo": round(backup_age, 1)}
    return admin_tool_shell("Recovery Validation", "Restore a recent backup into an isolated validation database and measure recovery objectives.", """<section class='panel'><h2>Disaster Recovery Drill</h2><p>Target: RTO under 15 minutes and RPO under 24 hours.</p><form method='post'><input type='hidden' name='csrf_token' value='{{ csrf_token }}'><button>Run isolated restore validation</button></form>{% if result %}<p class='{{ '' if result.passed else 'danger' }}'>{{ result.message }}</p><p>Measured RTO: {{ result.rto }} seconds · RPO: {{ result.rpo }} seconds</p>{% endif %}</section>""", result=result)


@app.get("/api/v1/openapi.json")
def public_openapi():
    return jsonify(openapi_document(request.url_root.rstrip("/")))


@app.get("/api/docs")
def public_api_docs():
    return render_template_string("""<!doctype html><html><head><title>SDAC API</title>{{ pwa|safe }}</head><body><main><h1>Sana-Chan Public API</h1><p>Versioned, read-only access to approved public community data. Maximum 100 records per request.</p><ul><li><a href='/api/v1/quotes'>GET /api/v1/quotes</a></li><li><a href='/api/v1/community'>GET /api/v1/community</a></li><li><a href='/api/v1/openapi.json'>OpenAPI 3.1 document</a></li><li><a href='/status'>Service status</a></li></ul><h2>Webhook verification</h2><p>Compute HMAC-SHA256 over the raw request body using the configured secret and compare it to <code>X-SDAC-Signature-256</code>. Use <code>Idempotency-Key</code> to ignore duplicate deliveries.</p></main></body></html>""", pwa=PWA_HEAD_HTML)


@app.get("/status")
def public_service_status():
    with closing(connect_db()) as connection:
        failed_webhooks = connection.execute("SELECT COUNT(*) FROM webhook_outbox WHERE status='dead'").fetchone()[0]
        pending = connection.execute("SELECT COUNT(*) FROM webhook_outbox WHERE status IN ('pending','retry')").fetchone()[0]
        open_cases = connection.execute("SELECT (SELECT COUNT(*) FROM support_tickets WHERE status!='resolved') + (SELECT COUNT(*) FROM moderation_appeals WHERE status!='resolved')").fetchone()[0]
    backups = recent_database_backups()
    state = "operational" if int(failed_webhooks or 0) == 0 else "degraded"
    payload = {"status": state, "checked_at": utc_now_iso(), "components": {"dashboard": "operational", "database": "operational", "webhook_queue": "operational" if not failed_webhooks else "degraded", "backups": "operational" if backups else "needs_attention"}, "queue": {"webhooks": int(pending or 0), "open_cases": int(open_cases or 0)}}
    if "application/json" in request.headers.get("Accept", "") or request.args.get("format") == "json":
        return jsonify(payload)
    return render_template_string("""<!doctype html><html><head><title>SDAC Status</title>{{ pwa|safe }}</head><body><main><h1>Service Status: {{ payload.status.title() }}</h1><p>Last checked {{ payload.checked_at }}</p>{% for name,state in payload.components.items() %}<article class='sdac-card'><h2>{{ name.replace('_',' ').title() }}</h2><p>{{ state.replace('_',' ').title() }}</p></article>{% endfor %}</main></body></html>""", payload=payload, pwa=PWA_HEAD_HTML)


def queue_webhook_event(event_key, guild_id, payload):
    with database() as connection:
        enqueue_webhook(connection, event_key, guild_id, payload)
    threading.Thread(
        target=process_webhook_outbox,
        args=(connect_db,),
        daemon=True,
        name=f"sdac-webhook-{event_key}",
    ).start()


@app.route("/admin/operations", methods=["GET", "POST"])
def admin_operations_dashboard():
    login_response = require_admin_login("bot_owner")
    if login_response:
        return login_response
    if request.method == "POST":
        require_csrf_token()
        action = community_clean_text(request.form.get("action"), 20)
        with database() as connection:
            if action == "create":
                event_url = community_clean_text(request.form.get("event_url"), 500)
                secret = community_clean_text(request.form.get("secret"), 300)
                guild_id = community_clean_text(request.form.get("guild_id"), 32)
                events = [item.strip() for item in community_clean_text(request.form.get("events"), 500).split(",") if item.strip()]
                if not event_url.startswith("https://") or len(secret) < 16:
                    abort(400, "A public HTTPS URL and a secret of at least 16 characters are required.")
                now = utc_now_iso()
                connection.execute("INSERT INTO webhook_subscriptions (guild_id,event_url,secret,events_json,enabled,created_at,updated_at) VALUES (?,?,?,?,1,?,?)", (guild_id, event_url, secret, json.dumps(events), now, now))
            elif action == "delete":
                webhook_id = int(request.form.get("webhook_id") or 0)
                connection.execute("DELETE FROM webhook_subscriptions WHERE id = ?", (webhook_id,))
            elif action == "rotate":
                webhook_id = int(request.form.get("webhook_id") or 0)
                secret = community_clean_text(request.form.get("secret"), 300)
                if len(secret) < 16:
                    abort(400, "A new secret of at least 16 characters is required.")
                connection.execute("UPDATE webhook_subscriptions SET secret=?,enabled=1,consecutive_failures=0,disabled_reason='',updated_at=? WHERE id=?", (secret, utc_now_iso(), webhook_id))
            elif action == "test":
                webhook_id = int(request.form.get("webhook_id") or 0)
                hook = connection.execute("SELECT guild_id FROM webhook_subscriptions WHERE id=?", (webhook_id,)).fetchone()
                if not hook:
                    abort(404)
                enqueue_webhook(connection, "webhook.test", hook["guild_id"], {"status": "test", "subscription_id": webhook_id})
            elif action == "replay":
                outbox_id = int(request.form.get("outbox_id") or 0)
                connection.execute("UPDATE webhook_outbox SET status='pending',attempt_count=0,next_attempt_at=?,last_error='',updated_at=? WHERE id=?", (utc_now_iso(), utc_now_iso(), outbox_id))
            else:
                abort(400, "Unknown webhook action.")
        if action in {"test", "replay"}:
            threading.Thread(target=process_webhook_outbox, args=(connect_db,), daemon=True, name="sdac-webhook-manual").start()
        return redirect(url_for("admin_operations_dashboard"))
    with closing(connect_db()) as connection:
        queue_cards = []
        for table, label in (("submissions", "Media"), ("community_quotes", "Quotes"), ("community_posts", "Events / meetups")):
            row = connection.execute(f"SELECT COUNT(*) AS count, MIN(COALESCE(created_at, '')) AS oldest FROM {table} WHERE status IN ('pending','quarantined')").fetchone()
            queue_cards.append({"label": label, "count": int(row["count"] or 0), "oldest": row["oldest"] or ""})
        safety_count = connection.execute("SELECT COUNT(*) FROM content_safety_flags WHERE status = 'open'").fetchone()[0]
        failed_notifications = connection.execute("SELECT COUNT(*) FROM notification_deliveries WHERE status = 'failed'").fetchone()[0]
        failed_webhooks = connection.execute("SELECT COUNT(*) FROM webhook_deliveries WHERE status = 'failed'").fetchone()[0]
        lease_count = connection.execute("SELECT COUNT(*) FROM scheduler_leases WHERE expires_at > ?", (utc_now_iso(),)).fetchone()[0]
        media_size_rows = connection.execute("SELECT media_sizes FROM submissions").fetchall()
        media_bytes = sum(
            int(value)
            for media_row in media_size_rows
            for value in split_values(media_row["media_sizes"])
            if str(value).isdigit()
        )
        webhooks = connection.execute("SELECT id,guild_id,event_url,events_json,enabled,consecutive_failures,last_success_at,disabled_reason FROM webhook_subscriptions ORDER BY id DESC").fetchall()
        outbox = connection.execute("SELECT id,event_id,event_key,status,attempt_count,last_error,created_at FROM webhook_outbox ORDER BY id DESC LIMIT 50").fetchall()
    backups = recent_database_backups()
    return admin_tool_shell("Operations Dashboard", "Live queue, safety, delivery, scheduler, storage, and backup visibility.", OPERATIONS_DASHBOARD_BODY, queue_cards=queue_cards, safety_count=safety_count, failed_notifications=failed_notifications, failed_webhooks=failed_webhooks, lease_count=lease_count, media_size=format_bytes(int(media_bytes or 0)), latest_backup=backups[0]["modified"] if backups else "No backup found", webhooks=webhooks, outbox=outbox, guild_options=guild_options(load_config()), csrf_token=get_csrf_token())


@app.get("/api/v1/quotes")
def public_quotes_api():
    guild_id = community_clean_text(request.args.get("guild_id"), 32)
    public_ids = {str(option["id"]) for option in guild_options(load_config(), public_only=True)}
    if guild_id and guild_id not in public_ids:
        abort(404)
    try:
        limit = max(1, min(100, int(request.args.get("limit") or 50)))
    except (TypeError, ValueError):
        abort(400, "limit must be a number")
    rows = community_quote_rows(guild_id, "approved", limit=limit, allowed_guild_ids=public_ids)
    return jsonify({"data": [{key: row.get(key) for key in ("id", "guild_id", "guild_name", "quote_text", "speaker", "source_text", "context_text", "category", "score", "vote_count", "created_at")} for row in rows], "count": len(rows)})


@app.get("/api/v1/community")
def public_community_api():
    guild_id = community_clean_text(request.args.get("guild_id"), 32)
    public_ids = {str(option["id"]) for option in guild_options(load_config(), public_only=True)}
    if guild_id and guild_id not in public_ids:
        abort(404)
    post_type = community_clean_text(request.args.get("type"), 20)
    if post_type not in {"", "event", "meetup"}:
        abort(400, "type must be event or meetup")
    try:
        limit = max(1, min(100, int(request.args.get("limit") or 50)))
    except (TypeError, ValueError):
        abort(400, "limit must be a number")
    rows = community_post_rows(post_type or "all", "approved", limit=limit, when="all", guild_id=guild_id, allowed_guild_ids=public_ids)
    public_keys = ("id", "guild_id", "guild_name", "post_type", "category", "title", "description", "location", "starts_at", "ends_at", "host_name", "contact_url", "tags", "is_featured", "rsvp_count", "created_at")
    return jsonify({"data": [{key: row.get(key) for key in public_keys} for row in rows], "count": len(rows)})


@app.route("/admin/scheduled-games")
def admin_scheduled_games_page():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    config_data = load_config()
    return admin_tool_shell(
        "Scheduled Games",
        "Inspect queued and running guessing schedules before they surprise the server.",
        SCHEDULED_GAMES_BODY,
        rows=scheduled_game_dashboard_rows(config_data),
    )


@app.route("/admin/backup-exports")
def admin_backup_exports():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    return admin_tool_shell(
        "Backup Exports",
        "Download data exports, support metadata, and recent database backups.",
        BACKUP_EXPORTS_BODY,
        backups=backup_download_rows(),
    )


@app.route("/admin/support-manifest.json")
def admin_export_support_manifest():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    config_data = load_config()
    manifest = {
        "generated_at": utc_now_iso(),
        "dashboard_url": configured_public_url(),
        "release": release_status(),
        "database": {"path": str(DB_FILE), "size_bytes": DB_FILE.stat().st_size if DB_FILE.exists() else 0},
        "bot_status": read_bot_status(),
        "live_status": dashboard_live_status_items(config_data),
        "scheduled_games": scheduled_game_dashboard_rows(config_data, limit=25),
    }
    return Response(
        json.dumps(manifest, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=sana-support-manifest.json"},
    )


@app.route("/admin/health")
def admin_health():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    media_stats = media_directory_stats()
    config_data = load_config()
    setup_rows = build_onboarding_rows(config_data)
    production_health = production_health_report(config_data)
    bot_status = read_bot_status()
    maybe_notify_stale_bot(bot_status)
    with closing(connect_db()) as connection:
        schema_row = connection.execute("""
            SELECT version, updated_at
            FROM schema_version
            WHERE id = 1
        """).fetchone()
        payload = {
            "ok": True,
            "service": "sdac-dashboard",
            "dashboard_instance_id": DASHBOARD_INSTANCE_ID,
            "schema_version": schema_row["version"] if schema_row else None,
            "schema_updated_at": schema_row["updated_at"] if schema_row else None,
            "expected_schema_version": SCHEMA_VERSION,
            "uptime_seconds": int(
                (datetime.now(timezone.utc) - APP_STARTED_AT).total_seconds()
            ),
            "db_size_bytes": DB_FILE.stat().st_size if DB_FILE.exists() else 0,
            "media_size_bytes": media_stats["bytes"],
            "media_file_count": media_stats["files"],
            "bot_status": bot_status,
            "setup_health": {
                row["id"]: row["health_score"]
                for row in setup_rows
            },
            "storage_forecast": [
                {
                    "guild_id": row["guild_id"],
                    "current": row["current"],
                    "limit": row["limit"],
                    "average": row["average"],
                    "forecast": row["forecast"],
                }
                for row in storage_forecast_rows(config_data)
            ],
            "release_status": release_status(),
            "production_health": {
                "score": production_health["score"],
                "max_score": production_health["max_score"],
            },
            "submissions": connection.execute(
                "SELECT COUNT(*) FROM submissions"
            ).fetchone()[0],
            "active_games": connection.execute("""
                SELECT COUNT(*)
                FROM guess_games
                WHERE status = 'active'
            """).fetchone()[0],
            "rate_limit_events": connection.execute("""
                SELECT COUNT(*)
                FROM rate_limit_events
            """).fetchone()[0],
            "cache_entries": len(PUBLIC_PAGE_CACHE),
            "login_rate_limit_entries": len(LOGIN_ATTEMPTS),
        }
    return jsonify(payload)


@app.route("/export/submissions.csv")
def export_submissions():
    login_response = require_admin_login()
    if login_response:
        return login_response
    config_data = load_config()
    scope_sql, scope_params = admin_scope_filter("guild_id", config_data)
    where_sql = f"WHERE {scope_sql}" if scope_sql else ""
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT id, guild_id, user_id, username, category, stars,
                   status, media_sizes, media_metadata_json,
                   created_at, submitted_at
            FROM submissions
            {where_sql}
            ORDER BY created_at DESC, id DESC
        """, scope_params).fetchall()
    return csv_response(
        "sdac-submissions.csv",
        rows,
        [
            "id",
            "guild_id",
            "user_id",
            "username",
            "category",
            "stars",
            "status",
            "media_sizes",
            "media_metadata_json",
            "created_at",
            "submitted_at",
        ],
    )


@app.route("/export/guessing.csv")
def export_guessing():
    login_response = require_admin_login()
    if login_response:
        return login_response
    config_data = load_config()
    scope_sql, scope_params = admin_scope_filter("guild_id", config_data)
    where_sql = f"WHERE {scope_sql}" if scope_sql else ""
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT guild_id, channel_id, user_id, username, month, points,
                   updated_at
            FROM guess_points
            {where_sql}
            ORDER BY month DESC, points DESC
        """, scope_params).fetchall()
    return csv_response(
        "sdac-guessing.csv",
        rows,
        ["guild_id", "channel_id", "user_id", "username", "month", "points", "updated_at"],
    )


@app.route("/export/monthly-report.csv")
def export_monthly_report():
    login_response = require_admin_login("admin")
    if login_response:
        return login_response

    config_data = load_config()
    options = guild_options(config_data)
    valid_ids = {option["id"] for option in options}
    requested_guild_id = request.args.get("guild_id", "").strip()
    guild_id = requested_guild_id if requested_guild_id in valid_ids else None
    month = request.args.get("month", current_month_key()).strip()
    report = monthly_report_data(month, guild_id)
    rows = []
    for label, value in report["totals"].items():
        rows.append({
            "section": "summary",
            "rank": "",
            "guild_id": guild_id or "all",
            "label": label,
            "user": "",
            "category": "",
            "value": value,
            "submission_id": "",
            "month": report["month"],
        })
    for rank, row in enumerate(report["top_submissions"], start=1):
        rows.append({
            "section": "top_submission",
            "rank": rank,
            "guild_id": row["guild_id"],
            "label": "votes",
            "user": row["username"],
            "category": row["category"] or "Uncategorized",
            "value": row["stars"],
            "submission_id": row["id"],
            "month": report["month"],
        })
    for rank, row in enumerate(report["top_guessers"], start=1):
        rows.append({
            "section": "top_guesser",
            "rank": rank,
            "guild_id": row["guild_id"],
            "label": "points",
            "user": row["username"],
            "category": "",
            "value": row["points"],
            "submission_id": "",
            "month": report["month"],
        })
    return csv_response(
        f"sdac-monthly-report-{report['month']}.csv",
        rows,
        [
            "section",
            "rank",
            "guild_id",
            "label",
            "user",
            "category",
            "value",
            "submission_id",
            "month",
        ],
    )


@app.route("/export/audit.csv")
def export_audit():
    login_response = require_admin_login()
    if login_response:
        return login_response
    config_data = load_config()
    scope_sql, scope_params = admin_scope_filter(
        "guild_id",
        config_data,
        include_global=True,
    )
    where_sql = f"WHERE {scope_sql}" if scope_sql else ""
    with closing(connect_db()) as connection:
        rows = connection.execute(f"""
            SELECT guild_id, action, actor_user_id, actor_username,
                   target_type, target_id, details, created_at
            FROM (
                SELECT id AS sort_id, guild_id, action, actor_user_id, actor_username,
                       target_type, target_id, details, created_at
                FROM admin_audit_log
                UNION ALL
                SELECT id AS sort_id, guild_id, 'moderation_' || action AS action,
                       actor_user_id, actor_username,
                       'submission' AS target_type,
                       CAST(submission_id AS TEXT) AS target_id,
                       details, created_at
                FROM moderation_history
                UNION ALL
                SELECT id AS sort_id, guild_id, 'rate_limit_' || bucket AS action,
                       user_id AS actor_user_id, username AS actor_username,
                       action AS target_type,
                       CAST(retry_after_seconds AS TEXT) AS target_id,
                       details, created_at
                FROM rate_limit_events
            )
            {where_sql}
            ORDER BY created_at DESC, sort_id DESC
        """, scope_params).fetchall()
    return csv_response(
        "sdac-audit.csv",
        rows,
        ["guild_id", "action", "actor_user_id", "actor_username", "target_type", "target_id", "details", "created_at"],
    )


@app.route("/admin/backup/<path:name>")
def download_backup(name):
    login_response = require_admin_login()
    if login_response:
        return login_response

    backup_name = Path(name).name
    if backup_name != name or not re.match(r"^sdac-[A-Za-z0-9_.-]+\.db$", backup_name):
        abort(404)
    backup_path = (BACKUP_DIR / backup_name).resolve()
    try:
        backup_path.relative_to(BACKUP_DIR.resolve())
    except ValueError:
        abort(404)
    if not backup_path.is_file():
        abort(404)

    actor_id, actor_name = web_actor()
    with database() as connection:
        add_admin_audit_log(
            connection,
            None,
            "database_backup_download",
            actor_id,
            actor_name,
            "backup",
            backup_name,
            "Backup downloaded from dashboard.",
        )
    return send_from_directory(
        BACKUP_DIR,
        backup_name,
        as_attachment=True,
        download_name=backup_name,
    )



@app.route("/app/login/complete")
def app_login_complete():
    if not is_account_logged_in():
        return redirect(url_for("account_login", next=request.full_path))
    config_data = load_config()
    username = current_account_username()
    role = current_account_role()
    login_role = role
    scope_ids = current_account_allowed_guild_ids(config_data)
    ticket = create_app_login_ticket(
        username,
        role,
        login_role,
        scope_ids,
        session.get("sdac_discord_user_id") or "",
    )
    deep_link = app_login_deep_link(ticket)
    return render_template_string(
        APP_LOGIN_COMPLETE_HTML,
        deep_link=deep_link,
        deep_link_json=json.dumps(deep_link),
    )


@app.route("/api/app/claim-login", methods=["POST", "OPTIONS"])
def api_app_claim_login():
    if request.method == "OPTIONS":
        return app_json_response({})
    payload = request.get_json(silent=True) or {}
    ticket_payload, error = load_app_login_ticket(payload.get("ticket") or request.values.get("ticket"))
    if error:
        return app_json_response({"ok": False, "error": error}, 400)
    ok, message = apply_app_login_ticket(ticket_payload)
    if not ok:
        return app_json_response({"ok": False, "error": message}, 403)
    return app_json_response({"ok": True, "message": message})

@app.route("/app")
def app_home():
    app_marker = (
        request.args.get("sana_app") == "1"
        or request.args.get("sdac_app") == "1"
        or session.get("sana_native_app") == "1"
        or session.get("sdac_native_app") == "1"
    )
    if app_marker:
        session["sana_native_app"] = "1"
        session["sdac_native_app"] = "1"
    marker_args = {"sana_app": "1"} if app_marker else {}
    if is_admin_logged_in():
        return redirect(url_for("admin_staff_home", key=ADMIN_KEY, **marker_args))
    if is_account_logged_in():
        return redirect(url_for("account_home", **marker_args))
    return redirect(url_for("index", **marker_args))


@app.route("/manifest.webmanifest")
def pwa_manifest():
    manifest = {
        "name": "Sana-Chan Bot and App",
        "short_name": "Sana-Chan",
        "description": "Sana-Chan submissions, games, moderation, and server tools.",
        "start_url": url_for("app_home"),
        "scope": "/",
        "display": "standalone",
        "display_override": ["window-controls-overlay", "standalone", "browser"],
        "background_color": "#0f172a",
        "theme_color": dashboard_theme().get("primary", "#4f46e5"),
        "orientation": "any",
        "categories": ["social", "utilities", "entertainment"],
        "icons": [
            {
                "src": url_for("pwa_icon", _external=False),
                "sizes": "any",
                "type": "image/svg+xml",
                "purpose": "any maskable",
            }
        ],
        "shortcuts": [
            {"name": "Submissions", "url": url_for("index"), "description": "Open Sana-Chan submissions."},
            {"name": "My Account", "url": url_for("account_home"), "description": "Open your Sana-Chan account."},
            {"name": "Guessing", "url": url_for("guessing_leaderboard"), "description": "Open guessing leaderboards."},
        ],
    }
    return Response(
        json.dumps(manifest, indent=2) + "\n",
        mimetype="application/manifest+json",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.route("/app-icon.svg")
def pwa_icon():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4f46e5"/><stop offset="1" stop-color="#06b6d4"/></linearGradient></defs>
<rect width="512" height="512" rx="96" fill="url(#g)"/>
<path d="M126 174c0-31 25-56 56-56h148c31 0 56 25 56 56v164c0 31-25 56-56 56H182c-31 0-56-25-56-56V174Z" fill="#0f172a" opacity=".92"/>
<path d="M176 194h160v44H176v-44Zm0 70h116v44H176v-44Zm0 70h160v44H176v-44Z" fill="#f8fafc"/>
<circle cx="342" cy="286" r="34" fill="#f59e0b"/>
</svg>"""
    return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/sw.js")
def pwa_service_worker():
    script = """
// Sana's app helper only makes "Install app" work. It does not handle page
// loads: the browser loads every page itself, exactly like a normal website.
// (Handling page loads here broke filtering in some desktop browsers, where
// blockers stopped the helper's requests.) It also deletes anything older
// versions of this helper saved.
self.addEventListener('install', () => {
  self.skipWaiting();
});
self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});
""".strip() + "\n"
    return Response(
        script,
        mimetype="application/javascript",
        headers={
            "Cache-Control": "public, max-age=300",
            "Service-Worker-Allowed": "/",
        },
    )

@app.route("/thumbnail/<path:filename>")
def serve_thumbnail(filename):
    resolved_path = (MEDIA_DIR / filename).resolve()
    try:
        resolved_path.relative_to(MEDIA_DIR)
    except ValueError:
        abort(404)
    if not resolved_path.is_file():
        abort(404)
    if get_media_type(resolved_path.name) != "image" or resolved_path.suffix.lower() == ".gif":
        return send_from_directory(MEDIA_DIR, filename)
    thumbnail_path = create_media_thumbnail(resolved_path, resolved_path.name)
    thumbnail_relative = media_relative_path(thumbnail_path) if thumbnail_path else None
    if thumbnail_relative and (MEDIA_DIR / thumbnail_relative).is_file():
        response = send_from_directory(MEDIA_DIR, thumbnail_relative)
        response.headers["Cache-Control"] = "public, max-age=604800"
        return response
    return send_from_directory(MEDIA_DIR, filename)


@app.route("/media/<path:filename>")
def serve_media(filename):
    resolved_path = (MEDIA_DIR / filename).resolve()
    try:
        resolved_path.relative_to(MEDIA_DIR)
    except ValueError:
        abort(404)
    if not resolved_path.is_file():
        abort(404)
    response = send_from_directory(MEDIA_DIR, filename)
    response.headers["Cache-Control"] = "public, max-age=604800"
    return response


@app.post("/admin/submission/<int:submission_id>/status")
def set_submission_status(submission_id):
    login_response = require_admin_login()
    if login_response:
        return login_response
    require_csrf_token()

    new_status = request.form.get("new_status", "").strip()
    if new_status not in {"posted", "needs_review"}:
        abort(400)

    selected_category = request.args.get("category", "").strip()
    selected_status = request.args.get("status", "").strip()
    selected_server_id = request.args.get("guild_id", "all").strip()
    page = positive_page(request.args.get("page"))
    redirect_values = {
        "key": ADMIN_KEY,
        "category": selected_category,
        "guild_id": selected_server_id or "all",
        "status": selected_status,
        "page": page,
    }

    actor_id, actor = web_actor()
    with database() as connection:
        row = connection.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
        if not row:
            return redirect(url_for(
                "index",
                notice="Submission not found.",
                error=1,
                **redirect_values,
            ))
        if not can_admin_access_guild(row["guild_id"], load_config()):
            abort(403)
        if row["status"] not in {"posted", "needs_review"}:
            return redirect(url_for(
                "index",
                notice="Pending submissions must be handled from the Discord approval queue.",
                error=1,
                **redirect_values,
            ))
        connection.execute("""
            UPDATE submissions
            SET status = ?
            WHERE id = ?
        """, (new_status, submission_id))
        connection.execute("""
            INSERT INTO moderation_history (
                guild_id, submission_id, action, actor_user_id,
                actor_username, details, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            row["guild_id"],
            row["id"],
            "status",
            actor_id,
            actor,
            f"Set status to {new_status}",
            utc_now_iso(),
        ))
        add_admin_audit_log(
            connection,
            row["guild_id"],
            "set_submission_status_dashboard",
            actor_id,
            actor,
            "submission",
            row["id"],
            f"Set status to {new_status}.",
        )
    clear_runtime_caches()
    return redirect(url_for(
        "index",
        notice=f"Submission marked {new_status}.",
        **redirect_values,
    ))


@app.post("/admin/submission/<int:submission_id>/quarantine")
def quarantine_submission(submission_id):
    login_response = require_admin_login("admin")
    if login_response:
        return login_response
    require_csrf_token()

    redirect_values = {
        "key": ADMIN_KEY,
        "category": request.args.get("category", "").strip(),
        "guild_id": request.args.get("guild_id", "all").strip() or "all",
        "status": request.args.get("status", "").strip(),
        "q": request.args.get("q", "").strip(),
        "page": positive_page(request.args.get("page")),
    }
    with closing(connect_db()) as connection:
        row = connection.execute(
            "SELECT guild_id FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
    if not row:
        return redirect(url_for(
            "index",
            notice="Submission not found.",
            error=1,
            **redirect_values,
        ))
    if not can_admin_access_guild(row["guild_id"], load_config(), "admin"):
        abort(403)
    actor_id, actor_name = web_actor()
    reason = request.form.get("reason", "Manual dashboard quarantine")
    if two_admin_approval_enabled(load_config()):
        return approval_required_redirect(
            "quarantine_submission",
            "submission",
            submission_id,
            {"submission_id": submission_id, "reason": reason},
            actor_id,
            actor_name,
            guild_id=row["guild_id"],
            endpoint="admin_approvals",
        )
    ok, message = quarantine_submission_media(
        submission_id,
        reason,
        actor_id,
        actor_name,
    )
    return redirect(url_for(
        "index",
        notice=message,
        error=0 if ok else 1,
        **redirect_values,
    ))


@app.post("/delete/<int:submission_id>")
def delete_submission(submission_id):
    login_response = require_admin_login()
    if login_response:
        return login_response
    require_csrf_token()

    selected_category = request.args.get("category", "").strip()
    selected_status = request.args.get("status", "").strip()
    selected_server_id = request.args.get("guild_id", "all").strip()
    page = positive_page(request.args.get("page"))

    with closing(connect_db()) as connection:
        row = connection.execute(
            "SELECT * FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()

    redirect_values = {
        "key": ADMIN_KEY,
        "category": selected_category,
        "guild_id": selected_server_id or "all",
        "status": selected_status,
        "page": page,
    }
    if not row:
        return redirect(url_for(
            "index",
            notice="Submission not found.",
            error=1,
            **redirect_values,
        ))
    if not can_admin_access_guild(row["guild_id"], load_config()):
        abort(403)
    actor_id, actor = web_actor()
    if two_admin_approval_enabled(load_config()):
        return approval_required_redirect(
            "delete_submission",
            "submission",
            submission_id,
            {"submission_id": submission_id},
            actor_id,
            actor,
            guild_id=row["guild_id"],
            endpoint="index",
            route_values=redirect_values,
        )

    ok, message = remove_submission_from_dashboard(submission_id, actor_id, actor)
    return redirect(url_for(
        "index",
        notice=message,
        error=0 if ok else 1,
        **redirect_values,
    ))


from dashboard_reaction_roles import create_reaction_roles_blueprint
from dashboard_event_log import create_event_log_blueprint
from dashboard_site_editor import create_site_editor_blueprint, get_published_page_copy
from dashboard_custom_pages import create_custom_pages_blueprint, menu_links as custom_page_menu_links
from dashboard_levels import create_levels_blueprint, default_fetch_mee6


def levels_discord_api(method, path):
    """A small Discord API call for the Levels page: channel and role lists, and
    giving or taking away one member's level role."""
    if not TOKEN:
        return None, "Sana's bot token is not set for the website"
    api_request = Request(
        f"https://discord.com/api/v10{path}",
        # Discord wants a length on PUT, even an empty one
        data=b"" if method in {"PUT", "POST", "PATCH"} else None,
        method=method,
        headers={"Authorization": f"Bot {TOKEN}", "User-Agent": "Sana-Dashboard/4.0",
                 "X-Audit-Log-Reason": "Sana level roles"},
    )
    try:
        with urlopen(api_request, timeout=10) as response:
            raw = response.read().decode("utf-8")
            return (json.loads(raw) if raw else {}), ""
    except HTTPError as error:
        return None, f"Discord returned HTTP {error.code}"
    except (URLError, TimeoutError, OSError, ValueError) as error:
        return None, f"could not reach Discord: {error}"

app.register_blueprint(create_password_reset_blueprint({
    "ADMIN_KEY": ADMIN_KEY,
    "database": lambda: database(),
    "get_csrf_token": lambda: get_csrf_token(),
    "require_csrf_token": lambda: require_csrf_token(),
    "send_email": lambda recipient, subject, body, related_type="", related_id="": send_sana_email(
        recipient, subject, body, related_type=related_type, related_id=related_id,
    ),
    "email_configured": lambda: smtp_email_status()["configured"],
    "public_url": lambda: configured_public_url(),
    "generate_password_hash": lambda password: generate_password_hash(password),
    "add_admin_audit_log": lambda *args, **kwargs: add_admin_audit_log(*args, **kwargs),
    "remote_address": lambda: public_remote_address(),
}))

app.register_blueprint(create_event_log_blueprint({
    "ADMIN_KEY": ADMIN_KEY,
    "require_admin_login": lambda role="moderator": require_admin_login(role),
    "load_config": lambda: load_config(),
    "guild_options": lambda *args, **kwargs: guild_options(*args, **kwargs),
    "database": lambda: database(),
    "admin_tool_shell": lambda *args, **kwargs: admin_tool_shell(*args, **kwargs),
    "retention_days": lambda config_data: (config_data.get("limits") or {}).get("audit_retention_days", 365),
    "require_csrf_token": lambda: require_csrf_token(),
    "current_discord_user_id": lambda: current_account_discord_user_id(),
}))


def current_account_discord_user_id():
    """The signed-in account's Discord user ID: from a Discord login, or linked to the account."""
    discord_id = str(session.get("sdac_discord_user_id") or "").strip()
    if discord_id.isdigit():
        return discord_id
    username = current_account_username().strip() if is_account_logged_in() else ""
    if not username:
        return ""
    with database() as connection:
        row = connection.execute(
            "SELECT discord_user_id FROM dashboard_admin_users WHERE lower(username) = lower(?)",
            (username,),
        ).fetchone()
    value = str(row["discord_user_id"] or "").strip() if row else ""
    return value if value.isdigit() else ""


app.register_blueprint(create_reaction_roles_blueprint({
    "TOKEN": TOKEN,
    "ADMIN_KEY": ADMIN_KEY,
    "require_admin_login": require_admin_login,
    "load_config": load_config,
    "guild_options": guild_options,
    "can_access": lambda guild_id: can_admin_access_guild(guild_id, minimum_role="moderator"),
    "require_csrf_token": require_csrf_token,
    "database": database,
    "add_admin_audit_log": add_admin_audit_log,
    "web_actor": web_actor,
    "utc_now_iso": utc_now_iso,
    "admin_tool_shell": admin_tool_shell,
    "published_page_copy": lambda guild_id, page_key, field, default="": get_published_page_copy(
        database, guild_id, page_key, field, default,
    ),
}))

app.register_blueprint(create_levels_blueprint({
    "ADMIN_KEY": ADMIN_KEY,
    "require_admin_login": lambda role="admin": require_admin_login(role),
    "load_config": lambda: load_config(),
    "save_config": lambda data: save_config(data),
    "guild_options": lambda *args, **kwargs: guild_options(*args, **kwargs),
    "can_access": lambda guild_id, minimum_role="admin": can_admin_access_guild(guild_id, minimum_role=minimum_role),
    "require_csrf_token": lambda: require_csrf_token(),
    "database": lambda: database(),
    "add_admin_audit_log": lambda *args, **kwargs: add_admin_audit_log(*args, **kwargs),
    "web_actor": lambda: web_actor(),
    "utc_now_iso": lambda: utc_now_iso(),
    "admin_tool_shell": lambda *args, **kwargs: admin_tool_shell(*args, **kwargs),
    "discord_api": lambda method, path: levels_discord_api(method, path),
    "public_url": lambda: configured_public_url(),
    "fetch_mee6": lambda guild_id: default_fetch_mee6(guild_id),
}))

app.register_blueprint(create_site_editor_blueprint({
    "ADMIN_KEY": ADMIN_KEY,
    "is_admin_logged_in": is_admin_logged_in,
    "require_admin_login": require_admin_login,
    "load_config": load_config,
    "guild_options": guild_options,
    "can_access": lambda guild_id: can_admin_access_guild(guild_id, minimum_role="moderator"),
    "can_edit_html": lambda guild_id: can_admin_access_guild(guild_id, minimum_role="admin"),
    "require_csrf_token": require_csrf_token,
    "database": database,
    "add_admin_audit_log": add_admin_audit_log,
    "web_actor": web_actor,
    "utc_now_iso": utc_now_iso,
    "admin_tool_shell": admin_tool_shell,
}))

app.register_blueprint(create_custom_pages_blueprint({
    "is_full_access": lambda: is_bot_owner_username(signed_in_username()),
    "is_signed_in": lambda: bool(signed_in_username()),
    "is_staff": is_admin_logged_in,
    "require_login": lambda: None if signed_in_username() else redirect(url_for("account_login", next=request.full_path)),
    "require_csrf_token": require_csrf_token,
    "database": database,
    "add_admin_audit_log": add_admin_audit_log,
    "web_actor": web_actor,
    "utc_now_iso": utc_now_iso,
    "admin_tool_shell": admin_tool_shell,
    "files_dir": lambda: MEDIA_DIR / "custom_pages",
    "public_url": lambda: configured_public_url(prefer_request=True),
}))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)


