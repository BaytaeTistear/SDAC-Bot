from datetime import datetime, timezone
import json
import sqlite3



DATABASE_SCHEMA_VERSION = 38
GOOGLE_PLAY_REVIEW_PASSWORD_HASH = "scrypt:32768:8:1$tpr2C1Lx7O3szQ0T$0f9b5ee8f0d5caaecaf4d69667ea93aff95365decc7108fd955590df4ef07c17680a64610805821aef23fcb86171de70c4bc0f577501ca920bb6b5bb80a4426b"


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def table_exists(connection, table_name):
    row = connection.execute("""
        SELECT 1
        FROM sqlite_master
        WHERE type = 'table' AND name = ?
        LIMIT 1
    """, (table_name,)).fetchone()
    return row is not None


def ensure_column(connection, table_name, column_name, definition):
    if not table_exists(connection, table_name):
        return
    existing = {
        row["name"]
        for row in connection.execute(
            f"PRAGMA table_info({table_name})"
        ).fetchall()
    }
    if column_name not in existing:
        try:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"
            )
        except sqlite3.OperationalError as error:
            if "duplicate column name" not in str(error).casefold():
                raise


def ensure_schema_version_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            version INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)


def current_schema_version(connection):
    ensure_schema_version_table(connection)
    row = connection.execute("""
        SELECT version
        FROM schema_version
        WHERE id = 1
    """).fetchone()
    return int(row["version"]) if row else 0


def set_schema_version(connection, version):
    connection.execute("""
        INSERT INTO schema_version (id, version, updated_at)
        VALUES (1, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            version = excluded.version,
            updated_at = excluded.updated_at
    """, (version, utc_now_iso()))


def migration_3_media_metadata_and_rate_limits(connection):
    ensure_column(connection, "submissions", "media_sizes", "TEXT")
    ensure_column(connection, "submissions", "media_metadata_json", "TEXT")
    ensure_column(connection, "monthly_submission_top", "media_sizes", "TEXT")
    ensure_column(
        connection,
        "monthly_submission_top",
        "media_metadata_json",
        "TEXT",
    )
    ensure_column(connection, "guess_games", "media_size", "INTEGER DEFAULT 0")
    ensure_column(connection, "guess_games", "media_metadata_json", "TEXT")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS rate_limit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            user_id TEXT,
            username TEXT,
            bucket TEXT,
            action TEXT,
            retry_after_seconds INTEGER DEFAULT 0,
            details TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_rate_limit_events_created
        ON rate_limit_events (created_at, id)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_rate_limit_events_bucket
        ON rate_limit_events (guild_id, bucket, created_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_rate_limit_events_guild_created
        ON rate_limit_events (guild_id, created_at, id)
    """)


def migration_4_restore_test_runs(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS restore_test_runs (
            run_key TEXT PRIMARY KEY,
            backup_name TEXT,
            status TEXT,
            details TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_restore_test_runs_created
        ON restore_test_runs (created_at)
    """)


def migration_5_reports_aliases_and_hints(connection):
    ensure_column(connection, "guess_games", "answer_aliases_json", "TEXT")
    ensure_column(connection, "guess_games", "hints_json", "TEXT")
    ensure_column(connection, "guess_games", "hint_level", "INTEGER DEFAULT 0")
    ensure_column(connection, "guess_games", "next_hint_at", "TEXT")
    ensure_column(connection, "guess_games", "auto_hint_minutes", "INTEGER DEFAULT 0")
    ensure_column(connection, "guess_games", "hint_category", "TEXT")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS submission_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER,
            guild_id TEXT,
            reporter_name TEXT,
            reason TEXT,
            status TEXT DEFAULT 'open',
            admin_notes TEXT,
            created_at TEXT,
            resolved_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_submission_reports_status
        ON submission_reports (status, created_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_submission_reports_submission
        ON submission_reports (submission_id)
    """)


def migration_6_guess_library(connection):
    ensure_column(connection, "guess_games", "library_item_id", "INTEGER")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS guess_library_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            title TEXT,
            answer TEXT,
            answer_display TEXT,
            answer_aliases_json TEXT,
            prompt_text TEXT,
            category TEXT,
            hint_text TEXT,
            auto_hint_minutes INTEGER DEFAULT 0,
            media_path TEXT,
            media_name TEXT,
            media_type TEXT,
            media_size INTEGER DEFAULT 0,
            media_metadata_json TEXT,
            status TEXT DEFAULT 'active',
            times_used INTEGER DEFAULT 0,
            last_used_at TEXT,
            created_by TEXT,
            created_at TEXT,
            updated_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_guess_library_items_guild_status
        ON guess_library_items (guild_id, status, id)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_guess_library_items_last_used
        ON guess_library_items (guild_id, status, last_used_at)
    """)


def migration_7_operations_tables(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_admin_users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'moderator',
            disabled INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT,
            last_login_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_admin_users_role
        ON dashboard_admin_users (role, disabled)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS setup_test_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            actor_user_id TEXT,
            actor_username TEXT,
            status TEXT,
            summary TEXT,
            details_json TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_setup_test_runs_guild_created
        ON setup_test_runs (guild_id, created_at)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS admin_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            event_key TEXT,
            channel_id TEXT,
            enabled INTEGER DEFAULT 1,
            created_at TEXT,
            updated_at TEXT,
            UNIQUE (guild_id, event_key)
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_admin_notifications_guild_event
        ON admin_notifications (guild_id, event_key, enabled)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS game_seasons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            name TEXT,
            starts_at TEXT,
            ends_at TEXT,
            status TEXT DEFAULT 'active',
            winner_user_id TEXT,
            winner_username TEXT,
            winner_points INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_game_seasons_guild_status
        ON game_seasons (guild_id, status, starts_at, ends_at)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS backup_integrity (
            backup_name TEXT PRIMARY KEY,
            sha256 TEXT,
            size_bytes INTEGER DEFAULT 0,
            restore_status TEXT,
            restore_details TEXT,
            checked_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_backup_integrity_checked
        ON backup_integrity (checked_at)
    """)


def migration_8_multi_server_and_answer_history(connection):
    ensure_column(connection, "dashboard_admin_users", "guild_ids_json", "TEXT")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS guess_answer_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            channel_id TEXT,
            game_id INTEGER,
            library_item_id INTEGER,
            answer TEXT,
            answer_display TEXT,
            category TEXT,
            source TEXT,
            started_by TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_guess_answer_history_guild_answer
        ON guess_answer_history (guild_id, answer, created_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_guess_answer_history_library
        ON guess_answer_history (library_item_id, created_at)
    """)


def migration_9_production_operations(connection):
    ensure_column(connection, "guess_library_items", "difficulty", "TEXT")
    ensure_column(
        connection,
        "guess_library_items",
        "reuse_cooldown_days",
        "INTEGER DEFAULT 0",
    )

    connection.execute("""
        CREATE TABLE IF NOT EXISTS support_bundles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            actor_user_id TEXT,
            actor_username TEXT,
            summary TEXT,
            details_json TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_support_bundles_created
        ON support_bundles (created_at, guild_id)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS content_moderation_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            user_id TEXT,
            username TEXT,
            category TEXT,
            reason TEXT,
            action TEXT,
            details TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_content_moderation_events_guild_created
        ON content_moderation_events (guild_id, created_at)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS offsite_backup_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            provider TEXT,
            destination TEXT,
            status TEXT,
            details TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_offsite_backup_runs_created
        ON offsite_backup_runs (created_at, status)
    """)


def migration_10_jobs_duplicates_and_privacy(connection):
    ensure_column(connection, "submissions", "media_hashes", "TEXT")
    ensure_column(connection, "submissions", "spam_score", "INTEGER DEFAULT 0")
    ensure_column(connection, "submissions", "spam_reasons_json", "TEXT")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS background_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_type TEXT,
            guild_id TEXT,
            status TEXT DEFAULT 'queued',
            requested_by TEXT,
            requested_by_name TEXT,
            payload_json TEXT,
            result_json TEXT,
            error TEXT,
            created_at TEXT,
            started_at TEXT,
            finished_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_background_jobs_status_created
        ON background_jobs (status, created_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_background_jobs_guild_created
        ON background_jobs (guild_id, created_at)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS media_fingerprints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            media_hash TEXT,
            guild_id TEXT,
            submission_id INTEGER,
            media_path TEXT,
            media_name TEXT,
            size_bytes INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_media_fingerprints_guild_hash
        ON media_fingerprints (guild_id, media_hash)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS privacy_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            user_id TEXT,
            action TEXT,
            actor_user_id TEXT,
            actor_username TEXT,
            details_json TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_privacy_actions_guild_user_created
        ON privacy_actions (guild_id, user_id, created_at)
    """)


def migration_11_operations_safety_tables(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS pending_admin_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            action_type TEXT,
            target_type TEXT,
            target_id TEXT,
            payload_json TEXT,
            requested_by TEXT,
            requested_by_name TEXT,
            approved_by TEXT,
            approved_by_name TEXT,
            status TEXT DEFAULT 'pending',
            result_text TEXT,
            created_at TEXT,
            approved_at TEXT,
            completed_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_pending_admin_actions_status_created
        ON pending_admin_actions (status, created_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_pending_admin_actions_guild_status
        ON pending_admin_actions (guild_id, status, created_at)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS media_quarantine (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            submission_id INTEGER,
            original_path TEXT,
            quarantine_path TEXT,
            media_name TEXT,
            reason TEXT,
            status TEXT DEFAULT 'quarantined',
            actor_user_id TEXT,
            actor_username TEXT,
            created_at TEXT,
            resolved_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_media_quarantine_status_created
        ON media_quarantine (status, created_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_media_quarantine_submission
        ON media_quarantine (submission_id, status)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS monthly_digest_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            month TEXT,
            status TEXT,
            details_json TEXT,
            posted_at TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_monthly_digest_runs_guild_month
        ON monthly_digest_runs (guild_id, month, created_at)
    """)


def migration_12_schedules_achievements_and_archives(connection):
    ensure_column(connection, "guess_library_items", "tags_json", "TEXT")
    ensure_column(connection, "guess_library_items", "pack_name", "TEXT")
    ensure_column(connection, "guess_library_items", "enabled", "INTEGER DEFAULT 1")
    ensure_column(connection, "guess_library_items", "notes", "TEXT")

    connection.execute("""
        CREATE TABLE IF NOT EXISTS scheduled_games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            channel_id TEXT,
            library_item_id INTEGER DEFAULT 0,
            category TEXT,
            random_item INTEGER DEFAULT 0,
            starts_at TEXT,
            close_after_minutes INTEGER DEFAULT 0,
            scale_hint_timing INTEGER DEFAULT 1,
            status TEXT DEFAULT 'queued',
            game_id INTEGER,
            created_by TEXT,
            created_by_name TEXT,
            created_at TEXT,
            updated_at TEXT,
            last_error TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_scheduled_games_due
        ON scheduled_games (status, starts_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_scheduled_games_guild_status
        ON scheduled_games (guild_id, status, starts_at)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS user_streaks (
            guild_id TEXT,
            user_id TEXT,
            username TEXT,
            current_guess_streak INTEGER DEFAULT 0,
            best_guess_streak INTEGER DEFAULT 0,
            last_correct_game_id INTEGER,
            updated_at TEXT,
            PRIMARY KEY (guild_id, user_id)
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_user_streaks_best
        ON user_streaks (guild_id, best_guess_streak)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS user_achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            user_id TEXT,
            username TEXT,
            achievement_key TEXT,
            label TEXT,
            details TEXT,
            month TEXT,
            awarded_at TEXT,
            UNIQUE (guild_id, user_id, achievement_key, month)
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_user_achievements_user
        ON user_achievements (guild_id, user_id, awarded_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_user_achievements_key
        ON user_achievements (guild_id, achievement_key, month)
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS backup_archives (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            archive_type TEXT,
            file_path TEXT,
            size_bytes INTEGER DEFAULT 0,
            sha256 TEXT,
            destination TEXT,
            status TEXT DEFAULT 'created',
            details TEXT,
            created_by TEXT,
            created_by_name TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_backup_archives_created
        ON backup_archives (guild_id, created_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_backup_archives_status
        ON backup_archives (status, created_at)
    """)


def migration_13_dashboard_accounts(connection):
    ensure_column(connection, "dashboard_admin_users", "email", "TEXT")
    ensure_column(connection, "dashboard_admin_users", "display_name", "TEXT")
    ensure_column(
        connection,
        "dashboard_admin_users",
        "email_verified",
        "INTEGER DEFAULT 0",
    )
    ensure_column(connection, "dashboard_admin_users", "created_ip", "TEXT")
    ensure_column(connection, "dashboard_admin_users", "approved_by", "TEXT")
    ensure_column(connection, "dashboard_admin_users", "approved_at", "TEXT")
    ensure_column(connection, "dashboard_admin_users", "notes", "TEXT")
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_admin_users_email
        ON dashboard_admin_users (email, disabled)
    """)


def migration_14_dashboard_account_discord_id(connection):
    ensure_column(connection, "dashboard_admin_users", "discord_user_id", "TEXT")
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_admin_users_discord_id
        ON dashboard_admin_users (discord_user_id, disabled)
    """)


def migration_15_user_restrictions(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS user_restrictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT DEFAULT '',
            user_id TEXT NOT NULL,
            username TEXT,
            lock_games INTEGER DEFAULT 0,
            lock_submissions INTEGER DEFAULT 0,
            reason TEXT,
            active INTEGER DEFAULT 1,
            created_by TEXT,
            created_by_name TEXT,
            created_at TEXT,
            updated_at TEXT
        )
    """)
    connection.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_user_restrictions_guild_user
        ON user_restrictions (guild_id, user_id)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_user_restrictions_active_scope
        ON user_restrictions (active, guild_id, user_id)
    """)


def migration_16_dashboard_access_and_bot_owners(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_user_server_access (
            username TEXT NOT NULL,
            guild_id TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            source TEXT DEFAULT 'manual',
            verified_at TEXT,
            updated_at TEXT,
            PRIMARY KEY (username, guild_id)
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_user_server_access_guild
        ON dashboard_user_server_access (guild_id, role)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_bot_owners (
            username TEXT PRIMARY KEY,
            source TEXT DEFAULT 'manual',
            created_at TEXT,
            updated_at TEXT
        )
    """)
    legacy_users = connection.execute("""
        SELECT users.username, users.role, users.guild_ids_json, users.updated_at,
               CASE WHEN owners.username IS NOT NULL THEN 1 ELSE 0 END AS is_bot_owner
        FROM dashboard_admin_users AS users
        LEFT JOIN dashboard_bot_owners AS owners
          ON lower(owners.username) = lower(users.username)
    """).fetchall()
    for user in legacy_users:
        try:
            guild_ids = json.loads(user["guild_ids_json"] or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(guild_ids, list):
            continue
        role = "bot_owner" if user["is_bot_owner"] else user["role"]
        for guild_id in guild_ids:
            guild_id = str(guild_id or "").strip()
            if not guild_id:
                continue
            connection.execute("""
                INSERT OR IGNORE INTO dashboard_user_server_access (
                    username, guild_id, role, source, verified_at, updated_at
                )
                VALUES (?, ?, ?, 'legacy', ?, ?)
            """, (
                user["username"], guild_id, role,
                user["updated_at"], user["updated_at"],
            ))


def migration_17_dashboard_auth_codes(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_account_auth_codes (
            code TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            guild_id TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_by TEXT,
            created_at TEXT,
            expires_at TEXT,
            used_at TEXT,
            used_by TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_account_auth_codes_user
        ON dashboard_account_auth_codes (username, expires_at, used_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_account_auth_codes_guild
        ON dashboard_account_auth_codes (guild_id, expires_at, used_at)
    """)


def migration_18_google_play_test_account(connection):
    now = utc_now_iso()
    connection.execute("""
        INSERT OR IGNORE INTO dashboard_admin_users (
            username, email, display_name, password_hash, role, disabled,
            created_at, updated_at, guild_ids_json, approved_by, approved_at, notes
        )
        VALUES (
            'default', '', 'Default', ?, 'not_added', 0,
            ?, ?, '[]', 'google-play-review-seed', ?,
            'Permanent low-access Google Play review account.'
        )
    """, (GOOGLE_PLAY_REVIEW_PASSWORD_HASH, now, now, now))



def migration_19_admin_audit_log(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS admin_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT,
            action TEXT,
            actor_user_id TEXT,
            actor_username TEXT,
            target_type TEXT,
            target_id TEXT,
            details TEXT,
            created_at TEXT
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_admin_audit_log_created
        ON admin_audit_log (created_at, id)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_admin_audit_log_action
        ON admin_audit_log (action, guild_id)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_admin_audit_log_guild_created
        ON admin_audit_log (guild_id, created_at, id)
    """)
def migration_20_scheduled_hint_scaling_toggle(connection):
    ensure_column(connection, "scheduled_games", "scale_hint_timing", "INTEGER DEFAULT 1")


def migration_21_anime_profile_manga_sections(connection):
    ensure_column(connection, "anime_profiles", "manga_favorites", "TEXT")
    ensure_column(connection, "anime_profiles", "manga_reading", "TEXT")



def migration_22_anime_profile_xml_metadata(connection):
    ensure_column(connection, "anime_profiles", "mal_profile_url", "TEXT")
    ensure_column(connection, "anime_profiles", "anime_preview_images", "TEXT")
    ensure_column(connection, "anime_profiles", "manga_preview_images", "TEXT")


def migration_23_community_posts_per_server(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS community_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            starts_at TEXT NOT NULL DEFAULT '',
            ends_at TEXT NOT NULL DEFAULT '',
            host_name TEXT NOT NULL DEFAULT '',
            contact_url TEXT NOT NULL DEFAULT '',
            guild_id TEXT NOT NULL DEFAULT '',
            submitter_name TEXT NOT NULL DEFAULT '',
            submitter_contact TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            reviewed_at TEXT NOT NULL DEFAULT '',
            reviewed_by TEXT NOT NULL DEFAULT '',
            review_notes TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '',
            is_featured INTEGER NOT NULL DEFAULT 0
        )
    """)
    ensure_column(connection, "community_posts", "category", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "community_posts", "tags", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "community_posts", "is_featured", "INTEGER NOT NULL DEFAULT 0")
    connection.execute("UPDATE community_posts SET category = 'Events' WHERE category = '' AND post_type = 'event'")
    connection.execute("UPDATE community_posts SET category = 'Meetups' WHERE category = '' AND post_type = 'meetup'")
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_posts_guild_type_status
        ON community_posts (guild_id, post_type, status, starts_at)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_posts_status_created
        ON community_posts (status, created_at)
    """)


def migration_24_community_quotes(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS community_quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT NOT NULL,
            quote_text TEXT NOT NULL,
            speaker TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            submitter_user_id TEXT NOT NULL DEFAULT '',
            submitter_name TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            reviewed_at TEXT NOT NULL DEFAULT '',
            reviewed_by TEXT NOT NULL DEFAULT '',
            review_notes TEXT NOT NULL DEFAULT '',
            last_posted_at TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_quotes_guild_status
        ON community_quotes (guild_id, status, last_posted_at, id)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS community_quote_daily_runs (
            guild_id TEXT NOT NULL,
            run_date TEXT NOT NULL,
            quote_id INTEGER NOT NULL,
            channel_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (guild_id, run_date)
        )
    """)


def migration_25_security_quotes_and_scheduler_leases(connection):
    ensure_column(connection, "community_posts", "submitter_user_id", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "community_quotes", "source_text", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "community_quotes", "context_text", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "community_quotes", "category", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "community_quotes", "normalized_hash", "TEXT NOT NULL DEFAULT ''")
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_quotes_duplicate
        ON community_quotes (guild_id, normalized_hash, status)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS public_form_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bucket TEXT NOT NULL,
            remote_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_public_form_attempts_lookup
        ON public_form_attempts (bucket, remote_hash, created_at)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS scheduler_leases (
            lease_key TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            acquired_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS notification_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_key TEXT NOT NULL,
            guild_id TEXT NOT NULL DEFAULT '',
            channel_id TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            error_text TEXT NOT NULL DEFAULT '',
            response_message_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_notification_deliveries_recent
        ON notification_deliveries (created_at, event_key, guild_id)
    """)


def migration_26_quote_submitter_email(connection):
    ensure_column(
        connection,
        "community_quotes",
        "submitter_email",
        "TEXT NOT NULL DEFAULT ''",
    )


def migration_27_notification_preferences_and_retries(connection):
    ensure_column(connection, "dashboard_admin_users", "notify_email", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(connection, "dashboard_admin_users", "notify_discord", "INTEGER NOT NULL DEFAULT 1")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS email_verification_tokens (
            token_hash TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            email TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_email_verification_tokens_user
        ON email_verification_tokens (username, expires_at, used_at)
    """)
    ensure_column(connection, "notification_deliveries", "payload_text", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "notification_deliveries", "related_type", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "notification_deliveries", "related_id", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "notification_deliveries", "recipient", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "notification_deliveries", "retry_of_id", "INTEGER")
    ensure_column(connection, "notification_deliveries", "retry_count", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(connection, "email_delivery_log", "body_text", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "email_delivery_log", "retry_of_id", "INTEGER")
    ensure_column(connection, "email_delivery_log", "retry_count", "INTEGER NOT NULL DEFAULT 0")


def migration_28_community_extensions(connection):
    ensure_column(connection, "community_quote_daily_runs", "message_id", "TEXT NOT NULL DEFAULT ''")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS community_quote_votes (
            quote_id INTEGER NOT NULL,
            user_id TEXT NOT NULL,
            vote INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (quote_id, user_id)
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_quote_votes_score ON community_quote_votes (quote_id, vote)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_quote_daily_message ON community_quote_daily_runs (message_id)")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS submission_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            user_id TEXT NOT NULL DEFAULT '',
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_submission_revisions_entity ON submission_revisions (entity_type, entity_id, created_at)")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS content_safety_flags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            guild_id TEXT NOT NULL DEFAULT '',
            findings_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            created_at TEXT NOT NULL,
            resolved_at TEXT NOT NULL DEFAULT '',
            resolved_by TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_content_safety_open ON content_safety_flags (status, guild_id, created_at)")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS webhook_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT NOT NULL DEFAULT '',
            event_url TEXT NOT NULL,
            secret TEXT NOT NULL,
            events_json TEXT NOT NULL DEFAULT '[]',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS webhook_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subscription_id INTEGER NOT NULL,
            event_key TEXT NOT NULL,
            status TEXT NOT NULL,
            http_status INTEGER NOT NULL DEFAULT 0,
            error_text TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_webhook_deliveries_recent ON webhook_deliveries (created_at, status)")


def migration_29_professional_operations(connection):
    connection.execute("""CREATE TABLE IF NOT EXISTS user_notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'general',action_url TEXT NOT NULL DEFAULT '',is_read INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL)""")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_user_notifications_user ON user_notifications (user_id,is_read,created_at)")
    connection.execute("""CREATE TABLE IF NOT EXISTS webhook_outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,event_id TEXT NOT NULL UNIQUE,event_key TEXT NOT NULL,guild_id TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending',attempt_count INTEGER NOT NULL DEFAULT 0,
        next_attempt_at TEXT NOT NULL, last_error TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_webhook_outbox_due ON webhook_outbox (status,next_attempt_at)")
    ensure_column(connection, "webhook_subscriptions", "consecutive_failures", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(connection, "webhook_subscriptions", "last_success_at", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "webhook_subscriptions", "disabled_reason", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "webhook_deliveries", "idempotency_key", "TEXT NOT NULL DEFAULT ''")
    ensure_column(connection, "webhook_deliveries", "outbox_id", "INTEGER")
    connection.execute("""CREATE TABLE IF NOT EXISTS privacy_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT NOT NULL,request_type TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending',
        details TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,completed_at TEXT NOT NULL DEFAULT '')""")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_privacy_requests_user ON privacy_requests (user_id,status,created_at)")
    connection.execute("""CREATE TABLE IF NOT EXISTS support_tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT NOT NULL DEFAULT '',guild_id TEXT NOT NULL DEFAULT '',subject TEXT NOT NULL,
        message TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'open',priority TEXT NOT NULL DEFAULT 'normal',assigned_to TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,updated_at TEXT NOT NULL,resolved_at TEXT NOT NULL DEFAULT '')""")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_support_tickets_status ON support_tickets (status,priority,created_at)")
    connection.execute("""CREATE TABLE IF NOT EXISTS moderation_assignments (
        entity_type TEXT NOT NULL,entity_id TEXT NOT NULL,assigned_to TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'assigned',
        due_at TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(entity_type,entity_id))""")
    connection.execute("""CREATE TABLE IF NOT EXISTS moderation_appeals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT NOT NULL,guild_id TEXT NOT NULL DEFAULT '',entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,reason TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'open',review_notes TEXT NOT NULL DEFAULT '',
        reviewed_by TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_moderation_appeals_status ON moderation_appeals (status,guild_id,created_at)")
    connection.execute("""CREATE TABLE IF NOT EXISTS service_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,metric_key TEXT NOT NULL,metric_value REAL NOT NULL,unit TEXT NOT NULL DEFAULT 'count',
        guild_id TEXT NOT NULL DEFAULT '',details_json TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL)""")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_service_metrics_key ON service_metrics (metric_key,created_at)")
    connection.execute("""CREATE TABLE IF NOT EXISTS deployment_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,version TEXT NOT NULL,environment TEXT NOT NULL,status TEXT NOT NULL,commit_sha TEXT NOT NULL DEFAULT '',
        details TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,completed_at TEXT NOT NULL DEFAULT '')""")


def migration_30_myanimelist_account_connections(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_mal_connections (
            dashboard_username TEXT PRIMARY KEY,
            mal_user_id TEXT NOT NULL,
            mal_username TEXT NOT NULL,
            access_token_encrypted TEXT NOT NULL,
            refresh_token_encrypted TEXT NOT NULL DEFAULT '',
            token_type TEXT NOT NULL DEFAULT 'Bearer',
            expires_at TEXT NOT NULL,
            connected_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_sync_at TEXT NOT NULL DEFAULT '',
            last_sync_status TEXT NOT NULL DEFAULT '',
            last_sync_error TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_mal_connections_user
        ON dashboard_mal_connections (mal_user_id, updated_at)
    """)


def migration_31_anilist_account_connections(connection):
    ensure_column(connection, "anime_profiles", "anilist_profile_url", "TEXT")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_anilist_connections (
            dashboard_username TEXT PRIMARY KEY,
            anilist_user_id TEXT NOT NULL,
            anilist_username TEXT NOT NULL,
            access_token_encrypted TEXT NOT NULL,
            token_type TEXT NOT NULL DEFAULT 'Bearer',
            expires_at TEXT NOT NULL,
            connected_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_sync_at TEXT NOT NULL DEFAULT '',
            last_sync_status TEXT NOT NULL DEFAULT '',
            last_sync_error TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_dashboard_anilist_connections_user
        ON dashboard_anilist_connections (anilist_user_id, updated_at)
    """)


def migration_32_distinct_anime_profile_statuses(connection):
    for column in (
        "anime_completed",
        "anime_planned",
        "anime_on_hold",
        "manga_completed",
        "manga_planned",
        "manga_on_hold",
    ):
        ensure_column(connection, "anime_profiles", column, "TEXT")


def migration_33_separate_anime_provider_snapshots(connection):
    ensure_column(connection, "anime_profiles", "mal_profile_json", "TEXT")
    ensure_column(connection, "anime_profiles", "anilist_profile_json", "TEXT")


def migration_34_community_announcement_repeats(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS community_post_announcement_preferences (
            post_id INTEGER PRIMARY KEY,
            repeat_times_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS community_announcement_repeats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            guild_id TEXT NOT NULL DEFAULT '',
            channel_id TEXT NOT NULL DEFAULT '',
            scheduled_at TEXT NOT NULL,
            content TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            attempts INTEGER NOT NULL DEFAULT 0,
            sent_message_id TEXT NOT NULL DEFAULT '',
            last_error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(post_id, channel_id, scheduled_at)
        )
    """)
    ensure_column(connection, "community_announcement_repeats", "attempts", "INTEGER NOT NULL DEFAULT 0")
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_community_announcement_repeats_due
        ON community_announcement_repeats (status, scheduled_at)
    """)


def migration_35_discord_event_log(connection):
    from event_log import ensure_event_log_schema

    ensure_event_log_schema(connection)


def migration_36_password_reset_tokens(connection):
    from dashboard_password_reset import ensure_password_reset_schema

    ensure_password_reset_schema(connection)


def migration_37_site_owner_without_built_in_name(connection):
    """Stop treating the username "baytae" as the site owner on every install.

    Older versions added a "baytae" owner row to every database, so whoever
    signed up with that name got Full Site Access. The row is removed unless
    that account already exists. One existing owner account is then marked as
    the protected primary owner.
    """
    connection.execute("""
        CREATE TABLE IF NOT EXISTS dashboard_bot_owners (
            username TEXT PRIMARY KEY,
            source TEXT DEFAULT 'manual',
            created_at TEXT,
            updated_at TEXT
        )
    """)
    connection.execute("""
        DELETE FROM dashboard_bot_owners
        WHERE source = 'bootstrap'
          AND lower(username) NOT IN (
              SELECT lower(username)
              FROM dashboard_admin_users
              WHERE COALESCE(disabled, 0) = 0
          )
    """)
    has_primary = connection.execute("""
        SELECT 1 FROM dashboard_bot_owners WHERE source = 'primary' LIMIT 1
    """).fetchone()
    if has_primary:
        return
    candidate = connection.execute("""
        SELECT users.username
        FROM dashboard_bot_owners AS owners
        JOIN dashboard_admin_users AS users
          ON lower(users.username) = lower(owners.username)
        WHERE COALESCE(users.disabled, 0) = 0
        ORDER BY CASE WHEN owners.source = 'bootstrap' THEN 0 ELSE 1 END,
                 COALESCE(users.created_at, ''), users.username
        LIMIT 1
    """).fetchone()
    if not candidate:
        candidate = connection.execute("""
            SELECT username
            FROM dashboard_admin_users
            WHERE role = 'bot_owner' AND COALESCE(disabled, 0) = 0
            ORDER BY COALESCE(created_at, ''), username
            LIMIT 1
        """).fetchone()
    if not candidate:
        return
    now = utc_now_iso()
    connection.execute("""
        INSERT INTO dashboard_bot_owners (username, source, created_at, updated_at)
        VALUES (?, 'primary', ?, ?)
        ON CONFLICT(username) DO UPDATE SET source = 'primary', updated_at = excluded.updated_at
    """, (candidate["username"], now, now))


def migration_38_one_place_for_roles(connection):
    """Keep every role in one place.

    Server roles used to be stored three ways: per-server rows, a list of
    server IDs on each account (guild_ids_json) that all shared the account's
    one role, and copies kept in the signed-in session. Full Site Access was
    either an owners-table row or role = 'bot_owner' on the account.

    Now server roles are only dashboard_user_server_access rows, Full Site
    Access is only a dashboard_bot_owners row, and dashboard_admin_users.role
    is a summary (the highest role) that access checks never use.
    """
    from dashboard_admin_roles import summary_role

    now = utc_now_iso()
    # Full Site Access: every active role = 'bot_owner' account gets an owners row.
    connection.execute("""
        INSERT OR IGNORE INTO dashboard_bot_owners (username, source, created_at, updated_at)
        SELECT username, 'migrated', ?, ?
        FROM dashboard_admin_users
        WHERE role = 'bot_owner' AND COALESCE(disabled, 0) = 0
    """, (now, now))
    # Server lists saved on the account become per-server rows, then go away.
    copy_legacy_server_scopes(connection)
    connection.execute("""
        UPDATE dashboard_admin_users
        SET guild_ids_json = '[]'
        WHERE COALESCE(guild_ids_json, '') NOT IN ('', '[]')
    """)
    # Per-server "bot_owner" rows were copies of Full Site Access; per-server
    # roles stop at Server Owner.
    connection.execute("""
        DELETE FROM dashboard_user_server_access
        WHERE role = 'bot_owner'
          AND lower(username) IN (SELECT lower(username) FROM dashboard_bot_owners)
    """)
    connection.execute("""
        UPDATE dashboard_user_server_access SET role = 'owner' WHERE role = 'bot_owner'
    """)
    connection.execute("""
        DELETE FROM dashboard_user_server_access WHERE role = 'not_added'
    """)
    owners = {
        str(row["username"]).casefold()
        for row in connection.execute("SELECT username FROM dashboard_bot_owners").fetchall()
    }
    server_roles = {}
    for row in connection.execute("SELECT username, role FROM dashboard_user_server_access").fetchall():
        server_roles.setdefault(str(row["username"]).casefold(), []).append(row["role"])
    for row in connection.execute("SELECT username, role FROM dashboard_admin_users").fetchall():
        key = str(row["username"]).casefold()
        role = summary_role(key in owners, server_roles.get(key, []), row["role"])
        if role != row["role"]:
            connection.execute(
                "UPDATE dashboard_admin_users SET role = ? WHERE username = ?",
                (role, row["username"]),
            )


MIGRATIONS = (
    (3, migration_3_media_metadata_and_rate_limits),
    (4, migration_4_restore_test_runs),
    (5, migration_5_reports_aliases_and_hints),
    (6, migration_6_guess_library),
    (7, migration_7_operations_tables),
    (8, migration_8_multi_server_and_answer_history),
    (9, migration_9_production_operations),
    (10, migration_10_jobs_duplicates_and_privacy),
    (11, migration_11_operations_safety_tables),
    (12, migration_12_schedules_achievements_and_archives),
    (13, migration_13_dashboard_accounts),
    (14, migration_14_dashboard_account_discord_id),
    (15, migration_15_user_restrictions),
    (16, migration_16_dashboard_access_and_bot_owners),
    (17, migration_17_dashboard_auth_codes),
    (18, migration_18_google_play_test_account),
    (19, migration_19_admin_audit_log),
    (20, migration_20_scheduled_hint_scaling_toggle),
    (21, migration_21_anime_profile_manga_sections),
    (22, migration_22_anime_profile_xml_metadata),
    (23, migration_23_community_posts_per_server),
    (24, migration_24_community_quotes),
    (25, migration_25_security_quotes_and_scheduler_leases),
    (26, migration_26_quote_submitter_email),
    (27, migration_27_notification_preferences_and_retries),
    (28, migration_28_community_extensions),
    (29, migration_29_professional_operations),
    (30, migration_30_myanimelist_account_connections),
    (31, migration_31_anilist_account_connections),
    (32, migration_32_distinct_anime_profile_statuses),
    (33, migration_33_separate_anime_provider_snapshots),
    (34, migration_34_community_announcement_repeats),
    (35, migration_35_discord_event_log),
    (36, migration_36_password_reset_tokens),
    (37, migration_37_site_owner_without_built_in_name),
    (38, migration_38_one_place_for_roles),
)


def ensure_feature_module_tables(connection):
    """Tables owned by feature modules, kept next to their code."""
    from sana_bot_health import ensure_bot_health_schema
    from dashboard_custom_pages import ensure_custom_pages_schema
    from dashboard_password_reset import ensure_password_reset_schema
    from dashboard_site_editor import ensure_site_editor_schema
    from event_log import ensure_event_log_schema
    from levels import ensure_levels_schema
    from mod_alerts import ensure_mod_alert_schema
    from reaction_roles import ensure_reaction_role_schema

    # Each of these runs once per database per process (see
    # database_backend.once_per_database), so feature code can keep calling
    # them before using its tables at no cost.
    for ensure in (
        ensure_reaction_role_schema,
        ensure_event_log_schema,
        ensure_mod_alert_schema,
        ensure_levels_schema,
        ensure_password_reset_schema,
        ensure_site_editor_schema,
        ensure_custom_pages_schema,
        ensure_bot_health_schema,
    ):
        getattr(ensure, "__wrapped__", ensure)(connection)


def copy_legacy_server_scopes(connection):
    """Accounts saved with the old per-account server list get matching
    per-server access rows (INSERT OR IGNORE: existing rows are kept).
    Used once by migration 38."""
    rows = connection.execute("""
        SELECT username, role, guild_ids_json, updated_at
        FROM dashboard_admin_users
        WHERE COALESCE(guild_ids_json, '') NOT IN ('', '[]')
    """).fetchall()
    for row in rows:
        try:
            guild_ids = json.loads(row["guild_ids_json"] or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(guild_ids, list):
            continue
        for guild_id in guild_ids:
            guild_id = str(guild_id or "").strip()
            if not guild_id:
                continue
            connection.execute("""
                INSERT OR IGNORE INTO dashboard_user_server_access (
                    username, guild_id, role, source, verified_at, updated_at
                )
                VALUES (?, ?, ?, 'legacy', ?, ?)
            """, (row["username"], guild_id, row["role"], row["updated_at"], row["updated_at"]))


def repair_legacy_rows(connection):
    """Small data fixes that run on every start and only touch rows that need them."""
    connection.execute("""
        UPDATE submissions
        SET status = 'posted'
        WHERE status IS NULL OR status = ''
    """)


def apply_database_migrations(connection):
    """Build or update the whole database: every core table, column and index
    from database_schema.py, the feature modules' tables, the numbered upgrade
    steps below, and the small legacy data fixes."""
    from database_schema import ensure_database_schema

    ensure_database_schema(connection)
    ensure_feature_module_tables(connection)
    version = current_schema_version(connection)
    for target_version, migration in MIGRATIONS:
        if version >= target_version:
            continue
        migration(connection)
        set_schema_version(connection, target_version)
        version = target_version
    if version < DATABASE_SCHEMA_VERSION:
        set_schema_version(connection, DATABASE_SCHEMA_VERSION)
    repair_legacy_rows(connection)
    return DATABASE_SCHEMA_VERSION
