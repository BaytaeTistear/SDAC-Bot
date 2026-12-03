"""Every core Sana-Chan database table and index, in one place.

The bot, the website, the installer and the upgrade steps all build the
database from this file through ensure_database_schema(). To change a table,
edit it here: new tables are created, and new columns are added to existing
databases automatically on the next start. Data changes (filling in or
moving existing rows) belong in database_migrations.py as numbered steps.

A few feature modules keep their own tables next to their code:
reaction_roles.py, event_log.py, dashboard_password_reset.py and
dashboard_site_editor.py.
"""

import sqlite3


CORE_TABLES = (
    ("admin_audit_log", """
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
    """),
    ("admin_notifications", """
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
    """),
    ("anime_profiles", """
    CREATE TABLE IF NOT EXISTS anime_profiles (
        guild_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        username TEXT,
        favorites TEXT,
        watching TEXT,
        manga_favorites TEXT,
        manga_reading TEXT,
        mal_profile_url TEXT,
        anilist_profile_url TEXT,
        anime_preview_images TEXT,
        manga_preview_images TEXT,
        anime_completed TEXT,
        anime_planned TEXT,
        anime_on_hold TEXT,
        manga_completed TEXT,
        manga_planned TEXT,
        manga_on_hold TEXT,
        mal_profile_json TEXT,
        anilist_profile_json TEXT,
        updated_at TEXT,
        PRIMARY KEY (guild_id, user_id)
    )
    """),
    ("app_settings", """
    CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value_json TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("background_jobs", """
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
    """),
    ("backup_archives", """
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
    """),
    ("backup_integrity", """
    CREATE TABLE IF NOT EXISTS backup_integrity (
        backup_name TEXT PRIMARY KEY,
        sha256 TEXT,
        size_bytes INTEGER DEFAULT 0,
        restore_status TEXT,
        restore_details TEXT,
        checked_at TEXT
    )
    """),
    ("category_history", """
    CREATE TABLE IF NOT EXISTS category_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        action TEXT,
        category TEXT,
        channel_id TEXT,
        admin_user_id TEXT,
        admin_username TEXT,
        created_at TEXT
    )
    """),
    ("community_announcement_repeats", """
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
    """),
    ("community_post_announcement_preferences", """
    CREATE TABLE IF NOT EXISTS community_post_announcement_preferences (
        post_id INTEGER PRIMARY KEY,
        repeat_times_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
    )
    """),
    ("community_post_announcements", """
    CREATE TABLE IF NOT EXISTS community_post_announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        guild_id TEXT NOT NULL DEFAULT '',
        channel_id TEXT NOT NULL DEFAULT '',
        message_id TEXT NOT NULL UNIQUE,
        poll_question TEXT NOT NULL DEFAULT '',
        going_answer_id TEXT NOT NULL DEFAULT '',
        not_going_answer_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """),
    ("community_post_reaction_role_panels", """
    CREATE TABLE IF NOT EXISTS community_post_reaction_role_panels (
        post_id INTEGER NOT NULL,
        message_id TEXT PRIMARY KEY,
        guild_id TEXT NOT NULL DEFAULT '',
        channel_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("community_post_rsvps", """
    CREATE TABLE IF NOT EXISTS community_post_rsvps (
        post_id INTEGER NOT NULL,
        guild_id TEXT NOT NULL DEFAULT '',
        user_id TEXT NOT NULL,
        username TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'going',
        source_message_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (post_id, user_id)
    )
    """),
    ("community_posts", """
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
        is_featured INTEGER NOT NULL DEFAULT 0,
        submitter_user_id TEXT NOT NULL DEFAULT ''
    )
    """),
    ("community_quote_daily_runs", """
    CREATE TABLE IF NOT EXISTS community_quote_daily_runs (
        guild_id TEXT NOT NULL,
        run_date TEXT NOT NULL,
        quote_id INTEGER NOT NULL,
        channel_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        message_id TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (guild_id, run_date)
    )
    """),
    ("community_quote_votes", """
    CREATE TABLE IF NOT EXISTS community_quote_votes (
        quote_id INTEGER NOT NULL,
        user_id TEXT NOT NULL,
        vote INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (quote_id, user_id)
    )
    """),
    ("community_quotes", """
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
        last_posted_at TEXT NOT NULL DEFAULT '',
        source_text TEXT NOT NULL DEFAULT '',
        context_text TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT '',
        normalized_hash TEXT NOT NULL DEFAULT '',
        submitter_email TEXT NOT NULL DEFAULT ''
    )
    """),
    ("content_moderation_events", """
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
    """),
    ("content_safety_flags", """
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
    """),
    ("daily_guess_runs", """
    CREATE TABLE IF NOT EXISTS daily_guess_runs (
        guild_id TEXT,
        channel_id TEXT,
        run_date TEXT,
        created_at TEXT,
        PRIMARY KEY (guild_id, channel_id, run_date)
    )
    """),
    ("daily_runs", """
    CREATE TABLE IF NOT EXISTS daily_runs (
        guild_id TEXT,
        run_date TEXT,
        created_at TEXT,
        PRIMARY KEY (guild_id, run_date)
    )
    """),
    ("dashboard_account_auth_codes", """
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
    """),
    ("dashboard_admin_users", """
    CREATE TABLE IF NOT EXISTS dashboard_admin_users (
        username TEXT PRIMARY KEY,
        email TEXT,
        display_name TEXT,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'moderator',
        disabled INTEGER DEFAULT 0,
        email_verified INTEGER DEFAULT 0,
        notify_email INTEGER NOT NULL DEFAULT 0,
        notify_discord INTEGER NOT NULL DEFAULT 1,
        discord_user_id TEXT,
        created_ip TEXT,
        approved_by TEXT,
        approved_at TEXT,
        notes TEXT,
        created_at TEXT,
        updated_at TEXT,
        last_login_at TEXT,
        guild_ids_json TEXT,
        password_changed_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("dashboard_anilist_connections", """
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
    """),
    ("dashboard_bot_owners", """
    CREATE TABLE IF NOT EXISTS dashboard_bot_owners (
        username TEXT PRIMARY KEY,
        source TEXT DEFAULT 'manual',
        created_at TEXT,
        updated_at TEXT
    )
    """),
    ("dashboard_invite_uses", """
    CREATE TABLE IF NOT EXISTS dashboard_invite_uses (
        code TEXT NOT NULL,
        username TEXT NOT NULL,
        used_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (code, username)
    )
    """),
    ("dashboard_invites", """
    CREATE TABLE IF NOT EXISTS dashboard_invites (
        code TEXT PRIMARY KEY,
        guild_id TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        created_by TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT '',
        expires_at TEXT NOT NULL DEFAULT '',
        max_uses INTEGER NOT NULL DEFAULT 0,
        uses INTEGER NOT NULL DEFAULT 0,
        revoked_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("dashboard_mal_connections", """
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
    """),
    ("dashboard_oauth_states", """
    CREATE TABLE IF NOT EXISTS dashboard_oauth_states (
        state TEXT PRIMARY KEY,
        next_url TEXT,
        created_at REAL NOT NULL,
        expires_at REAL NOT NULL
    )
    """),
    ("dashboard_user_server_access", """
    CREATE TABLE IF NOT EXISTS dashboard_user_server_access (
        username TEXT NOT NULL,
        guild_id TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        source TEXT DEFAULT 'manual',
        verified_at TEXT,
        updated_at TEXT,
        PRIMARY KEY (username, guild_id)
    )
    """),
    ("deployment_records", """
    CREATE TABLE IF NOT EXISTS deployment_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        version TEXT NOT NULL,
        environment TEXT NOT NULL,
        status TEXT NOT NULL,
        commit_sha TEXT NOT NULL DEFAULT '',
        details TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        completed_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("email_delivery_log", """
    CREATE TABLE IF NOT EXISTS email_delivery_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        related_type TEXT NOT NULL DEFAULT '',
        related_id TEXT NOT NULL DEFAULT '',
        guild_id TEXT NOT NULL DEFAULT '',
        recipient TEXT NOT NULL DEFAULT '',
        subject TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        body_text TEXT NOT NULL DEFAULT '',
        retry_of_id INTEGER,
        retry_count INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """),
    ("email_verification_tokens", """
    CREATE TABLE IF NOT EXISTS email_verification_tokens (
        token_hash TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        email TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        used_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("game_seasons", """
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
    """),
    ("guild_settings", """
    CREATE TABLE IF NOT EXISTS guild_settings (
        guild_id TEXT NOT NULL,
        key TEXT NOT NULL,
        value_json TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (guild_id, key)
    )
    """),
    ("guess_answer_history", """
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
    """),
    ("guess_cooldowns", """
    CREATE TABLE IF NOT EXISTS guess_cooldowns (
        guild_id TEXT,
        channel_id TEXT,
        user_id TEXT,
        timeout_until TEXT,
        PRIMARY KEY (guild_id, channel_id, user_id)
    )
    """),
    ("guess_correct_guesses", """
    CREATE TABLE IF NOT EXISTS guess_correct_guesses (
        game_id INTEGER,
        guild_id TEXT,
        channel_id TEXT,
        user_id TEXT,
        username TEXT,
        guessed_at TEXT,
        PRIMARY KEY (game_id, user_id)
    )
    """),
    ("guess_games", """
    CREATE TABLE IF NOT EXISTS guess_games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        channel_id TEXT,
        message_id TEXT,
        starter_user_id TEXT,
        starter_username TEXT,
        answer TEXT,
        answer_display TEXT,
        prompt_text TEXT,
        media_path TEXT,
        media_name TEXT,
        media_type TEXT,
        media_size INTEGER DEFAULT 0,
        media_metadata_json TEXT,
        hint_text TEXT,
        hint_revealed_at TEXT,
        answer_aliases_json TEXT,
        hints_json TEXT,
        hint_level INTEGER DEFAULT 0,
        next_hint_at TEXT,
        auto_hint_minutes INTEGER DEFAULT 0,
        hint_category TEXT,
        library_item_id INTEGER,
        status TEXT DEFAULT 'active',
        winner_user_id TEXT,
        winner_username TEXT,
        started_at TEXT,
        solved_at TEXT
    )
    """),
    ("guess_library_items", """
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
        tags_json TEXT,
        pack_name TEXT,
        enabled INTEGER DEFAULT 1,
        notes TEXT,
        created_by TEXT,
        created_at TEXT,
        updated_at TEXT,
        difficulty TEXT,
        reuse_cooldown_days INTEGER DEFAULT 0
    )
    """),
    ("guess_points", """
    CREATE TABLE IF NOT EXISTS guess_points (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        channel_id TEXT,
        user_id TEXT,
        username TEXT,
        month TEXT,
        points INTEGER DEFAULT 0,
        updated_at TEXT,
        UNIQUE (guild_id, channel_id, user_id, month)
    )
    """),
    ("media_fingerprints", """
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
    """),
    ("media_quarantine", """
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
    """),
    ("moderation_appeals", """
    CREATE TABLE IF NOT EXISTS moderation_appeals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        guild_id TEXT NOT NULL DEFAULT '',
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        reason TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        review_notes TEXT NOT NULL DEFAULT '',
        reviewed_by TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """),
    ("moderation_assignments", """
    CREATE TABLE IF NOT EXISTS moderation_assignments (
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        assigned_to TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'assigned',
        due_at TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY(entity_type,entity_id)
    )
    """),
    ("moderation_history", """
    CREATE TABLE IF NOT EXISTS moderation_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        submission_id INTEGER,
        action TEXT,
        actor_user_id TEXT,
        actor_username TEXT,
        details TEXT,
        created_at TEXT
    )
    """),
    ("monthly_digest_runs", """
    CREATE TABLE IF NOT EXISTS monthly_digest_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        month TEXT,
        status TEXT,
        details_json TEXT,
        posted_at TEXT,
        created_at TEXT
    )
    """),
    ("monthly_guess_runs", """
    CREATE TABLE IF NOT EXISTS monthly_guess_runs (
        guild_id TEXT,
        channel_id TEXT,
        month TEXT,
        created_at TEXT,
        PRIMARY KEY (guild_id, channel_id, month)
    )
    """),
    ("monthly_submission_top", """
    CREATE TABLE IF NOT EXISTS monthly_submission_top (
        month TEXT,
        category TEXT,
        rank INTEGER,
        submission_id INTEGER,
        guild_id TEXT,
        original_message_id TEXT,
        repost_message_id TEXT,
        repost_channel_id TEXT,
        user_id TEXT,
        username TEXT,
        message_text TEXT,
        file_paths TEXT,
        media_paths TEXT,
        media_names TEXT,
        media_types TEXT,
        media_sizes TEXT,
        media_metadata_json TEXT,
        stars INTEGER DEFAULT 0,
        voters TEXT DEFAULT '',
        submitted_at TEXT,
        created_at TEXT,
        captured_at TEXT,
        PRIMARY KEY (month, category, rank)
    )
    """),
    ("notification_deliveries", """
    CREATE TABLE IF NOT EXISTS notification_deliveries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_key TEXT NOT NULL,
        guild_id TEXT NOT NULL DEFAULT '',
        channel_id TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL,
        error_text TEXT NOT NULL DEFAULT '',
        response_message_id TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        payload_text TEXT NOT NULL DEFAULT '',
        related_type TEXT NOT NULL DEFAULT '',
        related_id TEXT NOT NULL DEFAULT '',
        recipient TEXT NOT NULL DEFAULT '',
        retry_of_id INTEGER,
        retry_count INTEGER NOT NULL DEFAULT 0
    )
    """),
    ("offsite_backup_runs", """
    CREATE TABLE IF NOT EXISTS offsite_backup_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        provider TEXT,
        destination TEXT,
        status TEXT,
        details TEXT,
        created_at TEXT
    )
    """),
    ("pending_admin_actions", """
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
    """),
    ("poll_votes", """
    CREATE TABLE IF NOT EXISTS poll_votes (
        poll_id INTEGER,
        user_id TEXT,
        username TEXT,
        option_index INTEGER,
        created_at TEXT,
        updated_at TEXT,
        PRIMARY KEY (poll_id, user_id)
    )
    """),
    ("polls", """
    CREATE TABLE IF NOT EXISTS polls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        channel_id TEXT,
        message_id TEXT,
        question TEXT NOT NULL,
        options_json TEXT NOT NULL,
        status TEXT DEFAULT 'active',
        created_by TEXT,
        created_by_name TEXT,
        created_at TEXT,
        closes_at TEXT
    )
    """),
    ("privacy_actions", """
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
    """),
    ("privacy_requests", """
    CREATE TABLE IF NOT EXISTS privacy_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        request_type TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        details TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        completed_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("public_form_attempts", """
    CREATE TABLE IF NOT EXISTS public_form_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bucket TEXT NOT NULL,
        remote_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """),
    ("rate_limit_events", """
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
    """),
    ("restore_test_runs", """
    CREATE TABLE IF NOT EXISTS restore_test_runs (
        run_key TEXT PRIMARY KEY,
        backup_name TEXT,
        status TEXT,
        details TEXT,
        created_at TEXT
    )
    """),
    ("scheduled_games", """
    CREATE TABLE IF NOT EXISTS scheduled_games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        channel_id TEXT,
        library_item_id INTEGER DEFAULT 0,
        category TEXT,
        random_item INTEGER DEFAULT 0,
        starts_at TEXT,
        close_after_minutes INTEGER DEFAULT 0,
        status TEXT DEFAULT 'queued',
        game_id INTEGER,
        created_by TEXT,
        created_by_name TEXT,
        created_at TEXT,
        updated_at TEXT,
        last_error TEXT,
        scale_hint_timing INTEGER DEFAULT 1
    )
    """),
    ("scheduler_leases", """
    CREATE TABLE IF NOT EXISTS scheduler_leases (
        lease_key TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL,
        acquired_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    )
    """),
    ("schema_version", """
    CREATE TABLE IF NOT EXISTS schema_version (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        version INTEGER NOT NULL,
        updated_at TEXT NOT NULL
    )
    """),
    ("service_metrics", """
    CREATE TABLE IF NOT EXISTS service_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        metric_key TEXT NOT NULL,
        metric_value REAL NOT NULL,
        unit TEXT NOT NULL DEFAULT 'count',
        guild_id TEXT NOT NULL DEFAULT '',
        details_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """),
    ("setup_test_runs", """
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
    """),
    ("submission_reports", """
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
    """),
    ("submission_revisions", """
    CREATE TABLE IF NOT EXISTS submission_revisions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        user_id TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """),
    ("submissions", """
    CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        original_message_id TEXT,
        repost_message_id TEXT,
        repost_channel_id TEXT,
        approval_message_id TEXT,
        approval_channel_id TEXT,
        user_id TEXT,
        username TEXT,
        category TEXT,
        message_text TEXT,
        file_paths TEXT,
        media_paths TEXT,
        media_names TEXT,
        media_types TEXT,
        media_sizes TEXT,
        media_metadata_json TEXT,
        stars INTEGER DEFAULT 0,
        voters TEXT DEFAULT '',
        status TEXT DEFAULT 'posted',
        submitted_at TEXT,
        created_at TEXT,
        approved_at TEXT,
        daily_posted_at TEXT,
        media_hashes TEXT,
        spam_score INTEGER DEFAULT 0,
        spam_reasons_json TEXT
    )
    """),
    ("support_bundles", """
    CREATE TABLE IF NOT EXISTS support_bundles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT,
        actor_user_id TEXT,
        actor_username TEXT,
        summary TEXT,
        details_json TEXT,
        created_at TEXT
    )
    """),
    ("support_tickets", """
    CREATE TABLE IF NOT EXISTS support_tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL DEFAULT '',
        guild_id TEXT NOT NULL DEFAULT '',
        subject TEXT NOT NULL,
        message TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        priority TEXT NOT NULL DEFAULT 'normal',
        assigned_to TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        resolved_at TEXT NOT NULL DEFAULT ''
    )
    """),
    ("user_achievements", """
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
    """),
    ("user_notifications", """
    CREATE TABLE IF NOT EXISTS user_notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'general',
        action_url TEXT NOT NULL DEFAULT '',
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """),
    ("user_restrictions", """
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
    """),
    ("user_streaks", """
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
    """),
    ("webhook_deliveries", """
    CREATE TABLE IF NOT EXISTS webhook_deliveries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subscription_id INTEGER NOT NULL,
        event_key TEXT NOT NULL,
        status TEXT NOT NULL,
        http_status INTEGER NOT NULL DEFAULT 0,
        error_text TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        idempotency_key TEXT NOT NULL DEFAULT '',
        outbox_id INTEGER
    )
    """),
    ("webhook_outbox", """
    CREATE TABLE IF NOT EXISTS webhook_outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        event_key TEXT NOT NULL,
        guild_id TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        attempt_count INTEGER NOT NULL DEFAULT 0,
        next_attempt_at TEXT NOT NULL,
        last_error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """),
    ("webhook_subscriptions", """
    CREATE TABLE IF NOT EXISTS webhook_subscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id TEXT NOT NULL DEFAULT '',
        event_url TEXT NOT NULL,
        secret TEXT NOT NULL,
        events_json TEXT NOT NULL DEFAULT '[]',
        enabled INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        consecutive_failures INTEGER NOT NULL DEFAULT 0,
        last_success_at TEXT NOT NULL DEFAULT '',
        disabled_reason TEXT NOT NULL DEFAULT ''
    )
    """),
)

CORE_INDEXES = (
    """CREATE INDEX IF NOT EXISTS idx_admin_audit_log_action ON admin_audit_log (action, guild_id)""",
    """CREATE INDEX IF NOT EXISTS idx_admin_audit_log_created ON admin_audit_log (created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_admin_audit_log_guild_created ON admin_audit_log (guild_id, created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_admin_notifications_guild_event ON admin_notifications (guild_id, event_key, enabled)""",
    """CREATE INDEX IF NOT EXISTS idx_anime_profiles_updated ON anime_profiles (guild_id, updated_at)""",
    """CREATE INDEX IF NOT EXISTS idx_background_jobs_guild_created ON background_jobs (guild_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_background_jobs_status_created ON background_jobs (status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_backup_archives_created ON backup_archives (guild_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_backup_archives_status ON backup_archives (status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_backup_integrity_checked ON backup_integrity (checked_at)""",
    """CREATE INDEX IF NOT EXISTS idx_community_announcement_repeats_due ON community_announcement_repeats (status, scheduled_at)""",
    """CREATE INDEX IF NOT EXISTS idx_community_post_announcements_message ON community_post_announcements (message_id)""",
    """CREATE INDEX IF NOT EXISTS idx_community_post_announcements_post ON community_post_announcements (post_id, guild_id)""",
    """CREATE INDEX IF NOT EXISTS idx_community_post_rsvps_post_status ON community_post_rsvps (post_id, status, updated_at)""",
    """CREATE INDEX IF NOT EXISTS idx_community_posts_category_status ON community_posts (category, status, starts_at)""",
    """CREATE INDEX IF NOT EXISTS idx_community_posts_guild_type_status ON community_posts (guild_id, post_type, status, starts_at)""",
    """CREATE INDEX IF NOT EXISTS idx_community_posts_status_created ON community_posts (status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_community_posts_tags_status ON community_posts (tags, status, starts_at)""",
    """CREATE INDEX IF NOT EXISTS idx_community_posts_type_status ON community_posts (post_type, status, starts_at)""",
    """CREATE INDEX IF NOT EXISTS idx_quote_daily_message ON community_quote_daily_runs (message_id)""",
    """CREATE INDEX IF NOT EXISTS idx_quote_votes_score ON community_quote_votes (quote_id, vote)""",
    """CREATE INDEX IF NOT EXISTS idx_community_quotes_duplicate ON community_quotes (guild_id, normalized_hash, status)""",
    """CREATE INDEX IF NOT EXISTS idx_community_quotes_guild_status ON community_quotes (guild_id, status, last_posted_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_content_moderation_events_guild_created ON content_moderation_events (guild_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_content_safety_open ON content_safety_flags (status, guild_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_account_auth_codes_guild ON dashboard_account_auth_codes (guild_id, expires_at, used_at)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_account_auth_codes_user ON dashboard_account_auth_codes (username, expires_at, used_at)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_invites_guild ON dashboard_invites (guild_id, revoked_at)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_admin_users_discord_id ON dashboard_admin_users (discord_user_id, disabled)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_admin_users_email ON dashboard_admin_users (email, disabled)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_admin_users_role ON dashboard_admin_users (role, disabled)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_anilist_connections_user ON dashboard_anilist_connections (anilist_user_id, updated_at)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_mal_connections_user ON dashboard_mal_connections (mal_user_id, updated_at)""",
    """CREATE INDEX IF NOT EXISTS idx_dashboard_user_server_access_guild ON dashboard_user_server_access (guild_id, role)""",
    """CREATE INDEX IF NOT EXISTS idx_email_verification_tokens_user ON email_verification_tokens (username, expires_at, used_at)""",
    """CREATE INDEX IF NOT EXISTS idx_game_seasons_guild_status ON game_seasons (guild_id, status, starts_at, ends_at)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_answer_history_guild_answer ON guess_answer_history (guild_id, answer, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_answer_history_library ON guess_answer_history (library_item_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_cooldowns_timeout ON guess_cooldowns (timeout_until)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_games_active ON guess_games (guild_id, channel_id, status)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_games_guild_status ON guess_games (guild_id, status, started_at)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_library_items_guild_status ON guess_library_items (guild_id, status, id)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_library_items_last_used ON guess_library_items (guild_id, status, last_used_at)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_points_global_month ON guess_points (month, user_id, points)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_points_guild_user_month ON guess_points (guild_id, user_id, month)""",
    """CREATE INDEX IF NOT EXISTS idx_guess_points_month ON guess_points (guild_id, channel_id, month, points)""",
    """CREATE INDEX IF NOT EXISTS idx_media_fingerprints_guild_hash ON media_fingerprints (guild_id, media_hash)""",
    """CREATE INDEX IF NOT EXISTS idx_media_quarantine_guild_status ON media_quarantine (guild_id, status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_media_quarantine_status_created ON media_quarantine (status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_media_quarantine_submission ON media_quarantine (submission_id, status)""",
    """CREATE INDEX IF NOT EXISTS idx_moderation_appeals_status ON moderation_appeals (status,guild_id,created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_moderation_history_guild_created ON moderation_history (guild_id, created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_monthly_digest_runs_guild_month ON monthly_digest_runs (guild_id, month, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_monthly_submission_top_month ON monthly_submission_top (month, category, rank)""",
    """CREATE INDEX IF NOT EXISTS idx_notification_deliveries_recent ON notification_deliveries (created_at, event_key, guild_id)""",
    """CREATE INDEX IF NOT EXISTS idx_offsite_backup_runs_created ON offsite_backup_runs (created_at, status)""",
    """CREATE INDEX IF NOT EXISTS idx_pending_admin_actions_guild_status ON pending_admin_actions (guild_id, status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_pending_admin_actions_status_created ON pending_admin_actions (status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_poll_votes_poll ON poll_votes (poll_id, option_index)""",
    """CREATE INDEX IF NOT EXISTS idx_polls_guild_status ON polls (guild_id, status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_privacy_actions_guild_user_created ON privacy_actions (guild_id, user_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_privacy_requests_user ON privacy_requests (user_id,status,created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_public_form_attempts_lookup ON public_form_attempts (bucket, remote_hash, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_rate_limit_events_bucket ON rate_limit_events (guild_id, bucket, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_rate_limit_events_created ON rate_limit_events (created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_rate_limit_events_guild_created ON rate_limit_events (guild_id, created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_restore_test_runs_created ON restore_test_runs (created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_scheduled_games_due ON scheduled_games (status, starts_at)""",
    """CREATE INDEX IF NOT EXISTS idx_scheduled_games_guild_status ON scheduled_games (guild_id, status, starts_at)""",
    """CREATE INDEX IF NOT EXISTS idx_service_metrics_key ON service_metrics (metric_key,created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_setup_test_runs_guild_created ON setup_test_runs (guild_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_setup_test_runs_guild_created_id ON setup_test_runs (guild_id, created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_submission_reports_guild_status_created ON submission_reports (guild_id, status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_submission_reports_status ON submission_reports (status, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_submission_reports_submission ON submission_reports (submission_id)""",
    """CREATE INDEX IF NOT EXISTS idx_submission_revisions_entity ON submission_revisions (entity_type, entity_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_created ON submissions (created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_gallery ON submissions (guild_id, status, category, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_guild_category ON submissions (guild_id, category, status)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_guild_status_created_id ON submissions (guild_id, status, created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_repost ON submissions (repost_message_id)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_search ON submissions (guild_id, status, username, message_text, category)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_status_created ON submissions (status, created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_user_created ON submissions (guild_id, user_id, created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_submissions_user_status_created ON submissions (user_id, status, created_at, id)""",
    """CREATE INDEX IF NOT EXISTS idx_support_bundles_created ON support_bundles (created_at, guild_id)""",
    """CREATE INDEX IF NOT EXISTS idx_support_tickets_status ON support_tickets (status,priority,created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_user_achievements_key ON user_achievements (guild_id, achievement_key, month)""",
    """CREATE INDEX IF NOT EXISTS idx_user_achievements_user ON user_achievements (guild_id, user_id, awarded_at)""",
    """CREATE INDEX IF NOT EXISTS idx_user_notifications_user ON user_notifications (user_id,is_read,created_at)""",
    """CREATE INDEX IF NOT EXISTS idx_user_restrictions_active_scope ON user_restrictions (active, guild_id, user_id)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS idx_user_restrictions_guild_user ON user_restrictions (guild_id, user_id)""",
    """CREATE INDEX IF NOT EXISTS idx_user_streaks_best ON user_streaks (guild_id, best_guess_streak)""",
    """CREATE INDEX IF NOT EXISTS idx_webhook_deliveries_recent ON webhook_deliveries (created_at, status)""",
    """CREATE INDEX IF NOT EXISTS idx_webhook_outbox_due ON webhook_outbox (status,next_attempt_at)""",
)


# Defaults SQLite cannot use when adding a column to an existing table.
_NON_CONSTANT_DEFAULTS = {"CURRENT_TIMESTAMP", "CURRENT_DATE", "CURRENT_TIME"}
_EXPECTED_COLUMNS = None


def expected_columns():
    """Column name -> ALTER TABLE ADD COLUMN definition, for every core table.

    Worked out from CORE_TABLES with an in-memory SQLite database, so the
    column list is never written down twice.
    """
    global _EXPECTED_COLUMNS
    if _EXPECTED_COLUMNS is not None:
        return _EXPECTED_COLUMNS
    memory = sqlite3.connect(":memory:")
    try:
        for _, create_sql in CORE_TABLES:
            memory.execute(create_sql)
        result = {}
        for table_name, _ in CORE_TABLES:
            columns = []
            for _, column, column_type, not_null, default, primary_key in memory.execute(
                f"PRAGMA table_info({table_name})"
            ):
                if primary_key:
                    continue
                definition = column_type or "TEXT"
                if default is not None and str(default).upper() not in _NON_CONSTANT_DEFAULTS:
                    if not_null:
                        definition += " NOT NULL"
                    definition += f" DEFAULT {default}"
                columns.append((column, definition))
            result[table_name] = tuple(columns)
    finally:
        memory.close()
    _EXPECTED_COLUMNS = result
    return result


def _existing_columns(connection, table_name):
    return {
        row["name"] if hasattr(row, "keys") else row[1]
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }


def ensure_database_schema(connection):
    """Create missing core tables, add missing columns, then create indexes.

    Safe to run on every start: it never drops or rewrites anything.
    """
    for _, create_sql in CORE_TABLES:
        connection.execute(create_sql)
    for table_name, columns in expected_columns().items():
        existing = _existing_columns(connection, table_name)
        for column, definition in columns:
            if column in existing:
                continue
            try:
                connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column} {definition}")
            except sqlite3.OperationalError as error:
                if "duplicate column name" not in str(error).casefold():
                    raise
    for index_sql in CORE_INDEXES:
        connection.execute(index_sql)
