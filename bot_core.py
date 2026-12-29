# Part of bot.py: settings and the database, backups and cleanup, guessing-game logic, media
# handling, submissions, polls and permission checks.
#
# This is not a module to import. bot.py runs it with load_bot_part() at the
# spot where this code used to be, inside bot.py's own namespace, so it uses
# bot.py's names (bot, tree, config, database and so on) directly, and other
# parts and tests see everything it defines as bot.<name>, exactly as before
# bot.py was split up.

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


def cleanup_old_config_backups():
    if not BACKUP_DIR.exists():
        return
    backups = sorted(
        BACKUP_DIR.glob("config-*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for backup_path in backups[BACKUP_KEEP_COUNT:]:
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


@contextmanager
def settings_database():
    # Settings are read while the bot starts, before database() is defined.
    connection = connect_database(DB_FILE, timeout=30)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def save_config(data):
    """Save settings to the database. Only settings changed since `data` was
    loaded are written, merged with changes the website made meanwhile."""
    with settings_database() as connection:
        changed = save_settings(connection, data)
    if changed:
        backup_config_file()
        write_settings_copy(data, CONFIG_FILE)


LEGACY_TOP_LEVEL_KEYS = ("submit_channel", "daily_top_channel", "approval_channel", "categories")


def load_config():
    with settings_database() as connection:
        data = load_settings(connection, CONFIG_FILE)

    if data == {"guilds": {}}:
        data.update(json.loads(json.dumps(DEFAULT_CONFIG)))
        save_config(data)
        return data

    changed = False
    if "guilds" not in data or (
        not data.get("guilds")
        and "legacy_guild_config" not in data
        and any(key in data for key in LEGACY_TOP_LEVEL_KEYS)
    ):
        legacy_config = {
            "submit_channel": data.get("submit_channel"),
            "daily_top_channel": data.get("daily_top_channel"),
            "daily_top_time_utc": data.get(
                "daily_top_time_utc",
                "00:00",
            ),
            "guild_name": data.get("guild_name", ""),
            "admin_role_ids": data.get("admin_role_ids") or [],
            "weekly_top_day": data.get("weekly_top_day", "sunday"),
            "guessing_channel": data.get("guessing_channel"),
            "game_summary_channel": data.get("game_summary_channel"),
            "error_channel": data.get("error_channel"),
            "approval_enabled": data.get("approval_enabled", False),
            "approval_channel": data.get("approval_channel"),
            "categories": data.get("categories") or {},
        }
        if any([
            legacy_config["submit_channel"],
            legacy_config["daily_top_channel"],
            legacy_config["approval_channel"],
            legacy_config["categories"],
        ]):
            data["legacy_guild_config"] = legacy_config
        data["guilds"] = {}
        changed = True
    if "limits" not in data:
        data["limits"] = dict(DEFAULT_CONFIG["limits"])
        changed = True
    if "offsite_backup" not in data:
        data["offsite_backup"] = dict(DEFAULT_CONFIG["offsite_backup"])
        changed = True

    for key, value in DEFAULT_CONFIG["limits"].items():
        if key not in data["limits"]:
            data["limits"][key] = value
            changed = True
    if fill_nested_defaults(
        data.setdefault("offsite_backup", {}),
        DEFAULT_CONFIG["offsite_backup"],
    ):
        changed = True

    if changed:
        save_config(data)
    return data


config = load_config()


def refresh_config_from_database():
    """Bring the bot's settings up to date with changes saved by the website.

    Skipped while the bot has a change of its own that is not saved yet."""
    if has_unsaved_changes(config):
        return False
    try:
        with settings_database() as connection:
            fresh = read_settings(connection)
    except Exception as error:
        print(f"Could not refresh settings from the database: {error}", flush=True)
        return False
    refresh_in_place(config, fresh)
    mark_saved(config)
    return True


def migrate_legacy_config():
    legacy_config = config.get("legacy_guild_config")
    if not legacy_config:
        return
    if len(bot.guilds) != 1:
        print(
            "Legacy configuration needs exactly one connected guild "
            "before it can be migrated."
        )
        return

    guild = bot.guilds[0]
    guild_config = get_guild_config(guild.id)
    guild_config.update(legacy_config)
    config.pop("legacy_guild_config", None)
    for key in (
        "guild_name",
        "admin_role_ids",
        "submit_channel",
        "daily_top_channel",
        "daily_top_time_utc",
        "weekly_top_day",
        "guessing_channel",
        "game_summary_channel",
        "error_channel",
        "timezone",
        "approval_enabled",
        "approval_channel",
        "categories",
    ):
        config.pop(key, None)
    save_config(config)

    with database() as connection:
        connection.execute("""
            UPDATE submissions
            SET guild_id = ?
            WHERE guild_id IS NULL OR guild_id = ''
        """, (str(guild.id),))
        connection.execute("""
            UPDATE category_history
            SET guild_id = ?
            WHERE guild_id IS NULL OR guild_id = ''
        """, (str(guild.id),))
    print(f"Migrated legacy configuration to guild {guild.id}.")


def get_guild_config(guild_id, create=True):
    if guild_id is None:
        return None

    guilds = config.setdefault("guilds", {})
    key = str(guild_id)
    if key not in guilds:
        if not create:
            return dict(DEFAULT_GUILD_CONFIG)
        guilds[key] = json.loads(json.dumps(DEFAULT_GUILD_CONFIG))
        save_config(config)

    guild_config = guilds[key]
    changed = False
    for setting, default in DEFAULT_GUILD_CONFIG.items():
        if setting not in guild_config:
            guild_config[setting] = json.loads(json.dumps(default))
            changed = True
        elif isinstance(default, dict) and isinstance(guild_config.get(setting), dict):
            if fill_nested_defaults(guild_config[setting], default):
                changed = True
    features = guild_config.setdefault("features", {})
    for feature, default in DEFAULT_FEATURES.items():
        if feature not in features:
            features[feature] = default
            changed = True
    if changed:
        save_config(config)
    return guild_config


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
    except sqlite3.Error as error:
        print(f"SQLite tuning skipped: {error}", flush=True)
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


def record_bot_problem(kind, **fields):
    """Note a problem for the website's Bot health page (see sana_bot_health.py)."""
    record_bot_problem_with(database, kind, **fields)


# Discord's "slow down" answers show on the Bot health page too.
watch_discord_rate_limits(database)


def active_user_restriction(connection, guild_id, user_id, scope):
    lock_column = "lock_games" if scope == "games" else "lock_submissions"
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


def user_lockout_message(row, scope):
    label = "guessing games" if scope == "games" else "submissions"
    reason = (row["reason"] or "").strip() if row else ""
    if reason:
        return f"You are locked out of SDAC {label}: {reason}"
    return f"You are locked out of SDAC {label}."


def initialize_database():
    # Every table, column and index is defined once in database_schema.py;
    # apply_database_migrations() builds or updates the database from it and
    # then runs the numbered upgrade steps.
    with database() as connection:
        apply_database_migrations(connection)


initialize_database()
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def ensure_directory_writable(path):
    path.mkdir(parents=True, exist_ok=True)
    probe_path = path / ".sdac-write-test"
    probe_path.write_text("ok", encoding="utf-8")
    try:
        probe_path.unlink()
    except OSError:
        pass


def startup_health_check():
    issues = []

    if not TOKEN:
        issues.append("DISCORD_TOKEN is missing.")

    for directory in (MEDIA_DIR, BACKUP_DIR):
        try:
            ensure_directory_writable(directory)
        except OSError as error:
            issues.append(f"{directory} is not writable: {error}")

    try:
        with database() as connection:
            table_names = {
                row["name"]
                for row in connection.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                """).fetchall()
            }
            missing_tables = sorted(REQUIRED_TABLES - table_names)
            if missing_tables:
                issues.append(
                    "Database is missing tables: "
                    + ", ".join(missing_tables)
                )
            version_row = connection.execute("""
                SELECT version
                FROM schema_version
                WHERE id = 1
            """).fetchone()
            if not version_row or version_row["version"] < SCHEMA_VERSION:
                issues.append(
                    f"Database schema version is below {SCHEMA_VERSION}."
                )
    except sqlite3.Error as error:
        issues.append(f"Database check failed: {error}")

    if issues:
        raise RuntimeError(
            "Startup health check failed: " + " ".join(issues)
        )

    print(
        "Startup health check passed: "
        f"schema v{SCHEMA_VERSION}, database={DB_FILE}, media={MEDIA_DIR}",
        flush=True,
    )


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def acquire_scheduler_lease(lease_key, duration_seconds=300, now=None):
    now = now or datetime.now(timezone.utc)
    acquired_at = now.isoformat()
    expires_at = (now + timedelta(seconds=max(30, int(duration_seconds)))).isoformat()
    with database() as connection:
        connection.execute(
            """
            INSERT INTO scheduler_leases (lease_key, owner_id, acquired_at, expires_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (lease_key) DO UPDATE SET
                owner_id = excluded.owner_id,
                acquired_at = excluded.acquired_at,
                expires_at = excluded.expires_at
            WHERE scheduler_leases.expires_at <= excluded.acquired_at
               OR scheduler_leases.owner_id = excluded.owner_id
            """,
            (str(lease_key)[:180], BOT_INSTANCE_ID, acquired_at, expires_at),
        )
        lease = connection.execute(
            """
            SELECT owner_id, acquired_at
            FROM scheduler_leases
            WHERE lease_key = ?
            """,
            (str(lease_key)[:180],),
        ).fetchone()
    return bool(
        lease
        and lease["owner_id"] == BOT_INSTANCE_ID
        and lease["acquired_at"] == acquired_at
    )


async def run_with_retries(operation, attempts=3, base_delay_seconds=0.5):
    last_error = None
    for attempt in range(max(1, int(attempts))):
        try:
            return await operation()
        except Exception as error:
            last_error = error
            if attempt + 1 >= max(1, int(attempts)):
                raise
            await asyncio.sleep(float(base_delay_seconds) * (2 ** attempt))
    raise last_error


def utc_now_display():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def clean_category_name(category):
    normalized = re.sub(
        r"[^a-z0-9_-]+",
        "",
        str(category or "").casefold().replace(" ", ""),
    )
    return normalized[:80]


def normalize_guess(value):
    cleaned = re.sub(r"[^\w\s]", " ", value.casefold())
    cleaned = re.sub(r"[_\s]+", " ", cleaned)
    return cleaned.strip()


def feature_enabled(guild_config, feature):
    if (guild_config or {}).get("bot_access_disabled"):
        return False
    features = (guild_config or {}).get("features") or {}
    return bool(features.get(feature, DEFAULT_FEATURES.get(feature, True)))


def emergency_pause_message(guild_config):
    if not (guild_config or {}).get("emergency_paused"):
        return ""
    reason = (guild_config or {}).get("emergency_reason") or "No reason provided."
    return f"Sana-Chan is paused for this server. Reason: {reason}"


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


def record_guess_answer_history(
    connection,
    guild_id,
    channel_id,
    game_id,
    library_item_id,
    normalized_answer,
    answer_display,
    category,
    source,
    started_by,
):
    connection.execute("""
        INSERT INTO guess_answer_history (
            guild_id, channel_id, game_id, library_item_id, answer,
            answer_display, category, source, started_by, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(guild_id),
        str(channel_id),
        game_id,
        library_item_id,
        normalized_answer,
        answer_display,
        category or "",
        source,
        str(started_by),
        utc_now_iso(),
    ))


def answer_alias_matches(game, normalized_guess):
    aliases = []
    try:
        aliases = json.loads(game["answer_aliases_json"] or "[]")
    except (TypeError, json.JSONDecodeError):
        aliases = []
    valid_answers = {
        alias.get("normalized", "")
        for alias in aliases
        if alias.get("normalized")
    }
    if game["answer"]:
        valid_answers.add(game["answer"])
    return normalized_guess in valid_answers


def answer_words(answer):
    return re.findall(r"[\w]+", answer or "")


def first_answer_letter(answer):
    for character in answer or "":
        if character.isalnum():
            return character.upper()
    return "?"


def build_game_hints(answer, category="", custom_hint=""):
    hints = []
    category = (category or "").strip()
    if category:
        hints.append(f"Category: {category}")
    words = answer_words(answer)
    if words:
        hints.append(f"Word count: {len(words)}")
    hints.append(f"First letter: {first_answer_letter(answer)}")
    custom_hint = (custom_hint or "").strip()
    if custom_hint:
        hints.append(f"Admin hint: {custom_hint}")

    deduped = []
    seen = set()
    for hint in hints:
        key = hint.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(hint)
    return deduped


def next_hint_time(minutes):
    try:
        minutes = int(minutes or 0)
    except (TypeError, ValueError):
        minutes = 0
    if minutes <= 0:
        return None
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def scaled_auto_hint_minutes(auto_hint_minutes, hints, next_question_at=None, now=None):
    try:
        auto_hint_minutes = int(auto_hint_minutes or 0)
    except (TypeError, ValueError):
        auto_hint_minutes = 0
    if auto_hint_minutes <= 0:
        return 0
    hint_count = len([hint for hint in (hints or []) if str(hint).strip()])
    if hint_count <= 0 or next_question_at is None:
        return auto_hint_minutes
    if now is None:
        now = datetime.now(timezone.utc)
    if isinstance(next_question_at, datetime):
        next_time = next_question_at
    else:
        next_time = parse_database_datetime(next_question_at)
    if next_time is None:
        return auto_hint_minutes
    available_seconds = int((next_time - now).total_seconds())
    if available_seconds <= 0:
        return auto_hint_minutes
    phases = hint_count + 1
    scaled_minutes = max(1, available_seconds // 60 // phases)
    return min(auto_hint_minutes, int(scaled_minutes))


def scheduled_hint_deadline(next_scheduled_start_at=None, close_after_minutes=0, now=None):
    if next_scheduled_start_at:
        return next_scheduled_start_at
    try:
        close_after_minutes = int(close_after_minutes or 0)
    except (TypeError, ValueError):
        close_after_minutes = 0
    if close_after_minutes <= 0:
        return None
    if now is None:
        now = datetime.now(timezone.utc)
    return now + timedelta(minutes=close_after_minutes)


def format_hint_text_for_display(hint):
    lines = []
    for line in str(hint or "").splitlines():
        line = re.sub(r"\s*\|\s*", " ", line).strip()
        line = re.sub(r"[ \t]{2,}", " ", line)
        if line:
            lines.append(line)
    return "\n".join(lines)


def append_hint_text(existing_text, hint):
    existing_text = format_hint_text_for_display(existing_text)
    hint = format_hint_text_for_display(hint)
    if not existing_text:
        return hint
    if not hint:
        return existing_text
    return existing_text + "\n" + hint

def game_hint_counts(game):
    try:
        hints = json.loads(game["hints_json"] or "[]")
    except (KeyError, TypeError, ValueError):
        hints = []
    hints = [str(hint).strip() for hint in hints if str(hint).strip()]
    try:
        hint_level = int(game["hint_level"] or 0)
    except (KeyError, TypeError, ValueError):
        hint_level = 0
    return max(0, min(hint_level, len(hints))), len(hints)


def guess_points_allowed(game):
    revealed_count, total_count = game_hint_counts(game)
    return not (total_count > 0 and revealed_count >= total_count)


def guess_points_for_correct_answer(game, prior_correct_count):
    if not guess_points_allowed(game):
        return 0
    try:
        prior_correct_count = int(prior_correct_count or 0)
    except (TypeError, ValueError):
        prior_correct_count = 0
    return 2 if prior_correct_count <= 0 else 1


def reveal_next_hint_for_game(connection, game):
    try:
        hints = json.loads(game["hints_json"] or "[]")
    except (TypeError, json.JSONDecodeError):
        hints = []
    hint_level = int(game["hint_level"] or 0)
    if hint_level >= len(hints):
        return None

    hint = str(hints[hint_level]).strip()
    if not hint:
        return None

    new_level = hint_level + 1
    auto_minutes = int(game["auto_hint_minutes"] or 0)
    next_at = None
    if auto_minutes > 0 and new_level < len(hints):
        next_at = (
            datetime.now(timezone.utc) + timedelta(minutes=auto_minutes)
        ).isoformat()

    connection.execute("""
        UPDATE guess_games
        SET hint_text = ?,
            hint_revealed_at = COALESCE(hint_revealed_at, ?),
            hint_level = ?,
            next_hint_at = ?
        WHERE id = ?
    """, (
        append_hint_text(game["hint_text"], hint),
        utc_now_iso(),
        new_level,
        next_at,
        game["id"],
    ))
    return hint


def get_guild_timezone(guild_config):
    timezone_name = (
        (guild_config or {}).get("timezone")
        or DEFAULT_GUILD_CONFIG["timezone"]
    )
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo(DEFAULT_GUILD_CONFIG["timezone"])


def guild_now(guild_config):
    return datetime.now(get_guild_timezone(guild_config))


def parse_database_datetime(value):
    if not value:
        return datetime.now(timezone.utc)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def current_month_key(guild_config=None):
    return guild_now(guild_config).strftime("%Y-%m")


def previous_month_key(now=None):
    now = now or datetime.now(timezone.utc)
    first_of_month = now.replace(day=1)
    previous_month = first_of_month - timedelta(days=1)
    return previous_month.strftime("%Y-%m")


def normalize_weekday(value):
    value = (value or "").casefold().strip()
    if value in WEEKDAY_NAMES:
        return value
    return None


def weekly_top_day_index(guild_config):
    day = normalize_weekday(guild_config.get("weekly_top_day"))
    if day is None:
        day = DEFAULT_GUILD_CONFIG["weekly_top_day"]
    return WEEKDAY_NAMES.index(day)


def weekly_run_key(now):
    return f"weekly:{now.strftime('%G-W%V')}"


def safe_backup_label(label):
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", label).strip("-") or "backup"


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


def latest_database_backup():
    if not BACKUP_DIR.exists():
        return None
    backups = sorted(
        BACKUP_DIR.glob("sdac-*.db"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return backups[0] if backups else None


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
    return backup_path, True, "Backup created."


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


def restore_test_has_run(run_key):
    with database() as connection:
        row = connection.execute("""
            SELECT 1
            FROM restore_test_runs
            WHERE run_key = ?
            LIMIT 1
        """, (run_key,)).fetchone()
    return row is not None


def run_restore_test(run_key):
    backup_path = latest_database_backup()
    passed, details = validate_database_backup(backup_path)
    status = "passed" if passed else "failed"
    record_restore_test_run(run_key, backup_path, status, details)
    return passed, backup_path, details


def create_daily_database_backup():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        backup_path, created, message = create_database_backup(f"daily-{today}")
    except (OSError, sqlite3.Error) as error:
        print(f"Daily database backup failed: {error}", flush=True)
        return None, False, str(error)
    if created:
        with database() as connection:
            add_admin_audit_log(
                connection,
                None,
                "database_backup_daily",
                "system",
                "system",
                "backup",
                backup_path.name,
                message,
            )
    return backup_path, created, message



def table_has_column(connection, table_name, column_name):
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    if not exists:
        return False
    return column_name in {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table_name})")
    }


def rows_for_guild_export(connection, table_name, guild_id):
    if not table_has_column(connection, table_name, "guild_id"):
        return []
    columns = [
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table_name})")
    ]
    order_column = "id" if "id" in columns else columns[0]
    rows = connection.execute(
        f'SELECT * FROM "{table_name}" WHERE guild_id = ? ORDER BY "{order_column}"',
        (str(guild_id),),
    ).fetchall()
    return [{key: row[key] for key in row.keys()} for row in rows]


def create_guild_backup_archive(guild_id, actor_id="", actor_name=""):
    guild_id = str(guild_id)
    guild_config = get_guild_config(guild_id, create=False)
    backup = {
        **DEFAULT_GUILD_EXTERNAL_BACKUP,
        **(guild_config.get("external_backup") or {}),
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    archive_dir = BACKUP_DIR / "archives" / guild_id
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = archive_dir / f"sdac-guild-{guild_id}-{stamp}.zip"
    manifest = {
        "guild_id": guild_id,
        "guild_name": guild_config.get("guild_name", ""),
        "created_at": utc_now_iso(),
        "created_by": str(actor_id or ""),
        "created_by_name": str(actor_name or ""),
        "include_media": bool(backup.get("include_media", True)),
        "include_database_export": bool(
            backup.get("include_database_export", True)
        ),
        "tables": {},
        "media_files": 0,
    }
    with zipfile.ZipFile(
        archive_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
    ) as archive:
        archive.writestr(
            "guild-config.json",
            json.dumps({
                "format": "sdac-guild-config-v1",
                "guild_id": guild_id,
                "guild_config": guild_config,
            }, indent=2) + "\n",
        )
        if backup.get("include_database_export", True):
            export = {}
            with database() as connection:
                for table_name in BACKUP_EXPORT_TABLES:
                    rows = rows_for_guild_export(connection, table_name, guild_id)
                    if rows:
                        export[table_name] = rows
                        manifest["tables"][table_name] = len(rows)
            archive.writestr(
                "database-guild-export.json",
                json.dumps(export, indent=2, default=str) + "\n",
            )
        if backup.get("include_media", True):
            media_root = MEDIA_DIR.resolve()
            guild_media_dir = (media_root / guild_id).resolve()
            try:
                guild_media_dir.relative_to(media_root)
            except ValueError:
                guild_media_dir = media_root / "__invalid__"
            if guild_media_dir.is_dir():
                for media_path in guild_media_dir.rglob("*"):
                    if not media_path.is_file():
                        continue
                    try:
                        relative = media_path.resolve().relative_to(media_root)
                    except (OSError, ValueError):
                        continue
                    archive.write(media_path, f"media/{relative.as_posix()}")
                    manifest["media_files"] += 1
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")

    sha256 = file_sha256(archive_path)
    size_bytes = archive_path.stat().st_size
    with database() as connection:
        cursor = connection.execute("""
            INSERT INTO backup_archives (
                guild_id, archive_type, file_path, size_bytes, sha256,
                destination, status, details, created_by, created_by_name,
                created_at
            )
            VALUES (?, 'guild_zip', ?, ?, ?, ?, 'created', ?, ?, ?, ?)
        """, (
            guild_id,
            str(archive_path),
            int(size_bytes),
            sha256,
            backup.get("remote") or "",
            f"Created zip archive with {manifest['media_files']} media file(s).",
            str(actor_id or ""),
            str(actor_name or ""),
            utc_now_iso(),
        ))
        archive_id = cursor.lastrowid
    return {
        "id": archive_id,
        "path": archive_path,
        "sha256": sha256,
        "size": size_bytes,
        "manifest": manifest,
    }


async def upload_archive_with_rclone(archive_info, remote):
    remote = (remote or "").strip().rstrip("/")
    if not remote:
        return False, "No rclone remote is configured."
    if shutil.which("rclone") is None:
        return False, (
            "rclone is not installed. Run "
            "`sudo bash scripts/install_backup_prereqs.sh` on the server."
        )
    archive_path = Path(archive_info["path"])
    destination = f"{remote}/archives"
    process = await asyncio.create_subprocess_exec(
        "rclone",
        "copy",
        str(archive_path),
        destination,
        "--transfers",
        os.getenv("SDAC_RCLONE_TRANSFERS", "4"),
        "--checkers",
        os.getenv("SDAC_RCLONE_CHECKERS", "8"),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    output = (stderr or stdout or b"").decode("utf-8", errors="replace").strip()
    guild_id = str(archive_info["manifest"]["guild_id"])
    status = "uploaded" if process.returncode == 0 else "failed"
    details = (
        f"Uploaded archive to {destination}."
        if process.returncode == 0
        else f"rclone failed: {output[-500:]}"
    )
    with database() as connection:
        connection.execute("""
            UPDATE backup_archives
            SET status = ?, destination = ?, details = ?
            WHERE id = ?
        """, (status, destination, details, archive_info["id"]))
        connection.execute("""
            INSERT INTO offsite_backup_runs (
                provider, destination, status, details, created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            "rclone",
            f"guild:{guild_id}:{destination}",
            "success" if process.returncode == 0 else "failed",
            details,
            utc_now_iso(),
        ))
    return process.returncode == 0, details


def referenced_media_paths(connection):
    paths = set()
    for row in connection.execute("""
        SELECT media_paths, file_paths
        FROM submissions
    """):
        for value in split_values(row["media_paths"] or row["file_paths"]):
            try:
                paths.add(Path(value).resolve())
            except OSError:
                pass
    for row in connection.execute("""
        SELECT media_path
        FROM guess_games
        WHERE media_path IS NOT NULL AND media_path != ''
    """):
        try:
            paths.add(Path(row["media_path"]).resolve())
        except OSError:
            pass
    for row in connection.execute("""
        SELECT media_path
        FROM guess_library_items
        WHERE media_path IS NOT NULL AND media_path != ''
    """):
        try:
            paths.add(Path(row["media_path"]).resolve())
        except OSError:
            pass
    return paths


def cleanup_orphaned_media(connection):
    if not config["limits"].get("orphan_media_cleanup_enabled", True):
        return 0
    if not MEDIA_DIR.exists():
        return 0
    media_root = MEDIA_DIR.resolve()
    referenced = referenced_media_paths(connection)
    removed = 0
    for file_path in media_root.rglob("*"):
        if not file_path.is_file():
            continue
        try:
            resolved = file_path.resolve()
            resolved.relative_to(media_root)
        except (OSError, ValueError):
            continue
        if resolved in referenced:
            continue
        try:
            resolved.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def parse_iso_datetime(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def guild_backup_safe_for_pruning(guild_config):
    backup = guild_config.get("external_backup") or {}
    return bool(
        backup.get("enabled")
        and backup.get("remote")
        and backup.get("public_base_url")
        and backup.get("last_status") == "success"
        and backup.get("last_success_at")
    )


def delete_original_files_keep_thumbnails(paths):
    removed = 0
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
                removed += 1
            except OSError:
                pass
    return removed


def cleanup_old_local_originals(connection):
    retention_days = configured_limit("local_original_retention_days", 30)
    if retention_days <= 0:
        return 0
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=retention_days)
    ).isoformat()
    removed = 0
    guilds = config.get("guilds") or {}
    for guild_id, guild_config in guilds.items():
        if not guild_backup_safe_for_pruning(guild_config):
            continue
        rows = connection.execute("""
            SELECT id, media_paths, file_paths
            FROM submissions
            WHERE guild_id = ?
              AND status IN ('posted', 'removed')
              AND COALESCE(created_at, submitted_at, '') < ?
        """, (str(guild_id), cutoff)).fetchall()
        for row in rows:
            removed += delete_original_files_keep_thumbnails(
                split_values(row["media_paths"] or row["file_paths"])
            )
        game_rows = connection.execute("""
            SELECT media_path
            FROM guess_games
            WHERE guild_id = ?
              AND status != 'active'
              AND COALESCE(started_at, '') < ?
        """, (str(guild_id), cutoff)).fetchall()
        for row in game_rows:
            removed += delete_original_files_keep_thumbnails([row["media_path"]])
    return removed


async def cleanup_background_data():
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    pending_hours = config["limits"].get(
        "pending_submission_retention_hours",
        48,
    )
    audit_days = config["limits"].get("audit_retention_days", 365)
    rate_limit_days = config["limits"].get("rate_limit_retention_days", 30)
    pending_cutoff = (now - timedelta(hours=pending_hours)).isoformat()
    audit_cutoff = (now - timedelta(days=audit_days)).isoformat()
    rate_limit_cutoff = (now - timedelta(days=rate_limit_days)).isoformat()

    with database() as connection:
        pending_rows = connection.execute("""
            SELECT *
            FROM submissions
            WHERE status = 'pending'
              AND COALESCE(created_at, submitted_at, '') < ?
        """, (pending_cutoff,)).fetchall()
    removed_pending_rows = []
    for row in pending_rows:
        deleted, delete_error = await delete_discord_message(
            row["approval_channel_id"],
            row["approval_message_id"],
        )
        if not deleted:
            await send_error_notification(
                row["guild_id"],
                (
                    f"Stale pending submission `{row['id']}` could not be "
                    f"cleaned up because its approval message could not be "
                    f"deleted: `{delete_error}`"
                ),
                "repost_delete_failed",
            )
            continue
        with database() as connection:
            cursor = connection.execute(
                "DELETE FROM submissions WHERE id = ? AND status = 'pending'",
                (row["id"],),
            )
            if not cursor.rowcount:
                continue
            connection.execute(
                "DELETE FROM media_fingerprints WHERE submission_id = ?",
                (row["id"],),
            )
            connection.execute(
                "DELETE FROM submission_reports WHERE submission_id = ?",
                (row["id"],),
            )
        cleanup_files(split_values(row["media_paths"] or row["file_paths"]))
        removed_pending_rows.append(row)

    with database() as connection:
        connection.execute("""
            DELETE FROM guess_cooldowns
            WHERE timeout_until IS NOT NULL AND timeout_until < ?
        """, (now_iso,))
        if audit_days:
            connection.execute("""
                DELETE FROM admin_audit_log
                WHERE created_at IS NOT NULL AND created_at < ?
            """, (audit_cutoff,))
            ensure_event_log_schema(connection)
            prune_event_log(connection, audit_days, now=now)
            connection.execute("""
                DELETE FROM moderation_history
                WHERE created_at IS NOT NULL AND created_at < ?
            """, (audit_cutoff,))
            connection.execute("""
                DELETE FROM setup_test_runs
                WHERE created_at IS NOT NULL AND created_at < ?
            """, (audit_cutoff,))
            connection.execute("""
                DELETE FROM restore_test_runs
                WHERE created_at IS NOT NULL AND created_at < ?
            """, (audit_cutoff,))
            connection.execute("""
                DELETE FROM submission_reports
                WHERE created_at IS NOT NULL
                  AND created_at < ?
                  AND status IN ('closed', 'dismissed', 'resolved')
            """, (audit_cutoff,))
        if rate_limit_days:
            connection.execute("""
                DELETE FROM rate_limit_events
                WHERE created_at IS NOT NULL AND created_at < ?
            """, (rate_limit_cutoff,))
        connection.execute("DELETE FROM user_notifications WHERE is_read=1 AND created_at < ?", ((now - timedelta(days=180)).isoformat(),))
        connection.execute("DELETE FROM webhook_deliveries WHERE created_at < ?", ((now - timedelta(days=90)).isoformat(),))
        connection.execute("DELETE FROM service_metrics WHERE created_at < ?", ((now - timedelta(days=395)).isoformat(),))
        removed_media = cleanup_orphaned_media(connection)
        removed_originals = cleanup_old_local_originals(connection)
        if removed_pending_rows or removed_media or removed_originals:
            add_admin_audit_log(
                connection,
                None,
                "background_cleanup",
                "system",
                "system",
                "cleanup",
                "",
                (
                    f"Removed {len(removed_pending_rows)} stale pending submission(s), "
                    f"{removed_media} orphan media file(s), and "
                    f"{removed_originals} backed-up local original(s)."
                ),
            )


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


def is_allowed_file(filename):
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def get_media_type(filename):
    extension = Path(filename).suffix.lower()
    if extension in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
        return "image"
    if extension in {".mp4", ".mov", ".webm", ".mkv"}:
        return "video"
    if extension in {".mp3", ".wav", ".ogg", ".flac", ".m4a"}:
        return "audio"
    return "unknown"


def lifecycle_limit(name, default):
    return configured_limit(name, default)


def thumbnail_path_for_media(path):
    try:
        relative_path = Path(path).resolve().relative_to(MEDIA_DIR.resolve())
    except (OSError, ValueError):
        return None
    if relative_path.parts and relative_path.parts[0] == "_thumbs":
        return None
    return (MEDIA_DIR / "_thumbs" / relative_path).with_suffix(".webp")


def media_relative_path(stored_path):
    if not stored_path:
        return ""
    try:
        path = Path(stored_path)
        resolved = path.resolve()
        media_root = MEDIA_DIR.resolve()
        try:
            return resolved.relative_to(media_root).as_posix()
        except ValueError:
            pass
        text = str(stored_path).replace("\\", "/").lstrip("/")
        if text.startswith("media/"):
            return text.split("media/", 1)[1]
        return text
    except (OSError, ValueError):
        return ""


def maybe_compress_image(path, filename):
    if not config["limits"].get("image_compression_enabled", False):
        return False
    if get_media_type(filename) != "image":
        return False
    if Path(filename).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        return False
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return False
    quality = max(40, min(95, lifecycle_limit("image_compression_quality", 85)))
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


def create_media_thumbnail(path, filename):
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
    max_dimension = max(160, min(2048, lifecycle_limit("thumbnail_max_dimension", 640)))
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


def generate_missing_thumbnails(limit=500):
    generated = 0
    if not config["limits"].get("thumbnail_pregeneration_enabled", True):
        return generated
    with database() as connection:
        rows = connection.execute("""
            SELECT media_paths, file_paths, media_names
            FROM submissions
            WHERE status != 'removed'
              AND COALESCE(media_paths, file_paths, '') != ''
            ORDER BY id DESC
            LIMIT ?
        """, (int(limit),)).fetchall()
    for row in rows:
        paths = split_values(row["media_paths"] or row["file_paths"])
        names = split_values(row["media_names"])
        for index, raw_path in enumerate(paths):
            if generated >= limit:
                return generated
            name = names[index] if index < len(names) else Path(raw_path).name
            if get_media_type(name) != "image" or Path(name).suffix.lower() == ".gif":
                continue
            relative_path = media_relative_path(raw_path)
            path = (MEDIA_DIR / relative_path) if relative_path else Path(raw_path)
            thumb_path = thumbnail_path_for_media(path)
            if not path.is_file() or thumb_path is None or thumb_path.is_file():
                continue
            if create_media_thumbnail(path, name):
                generated += 1
    return generated


def run_light_database_maintenance():
    if using_postgres() or not config["limits"].get("database_maintenance_enabled", True):
        return "Skipped."
    try:
        with connect_db() as connection:
            connection.execute("PRAGMA wal_checkpoint(PASSIVE)")
            connection.execute("ANALYZE")
            connection.commit()
    except sqlite3.Error as error:
        return f"Skipped: {error}"
    return "SQLite WAL checkpoint and ANALYZE completed."


def format_bytes(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def directory_size(path):
    total = 0
    if not path.exists():
        return 0
    for item in path.rglob("*"):
        if not item.is_file():
            continue
        try:
            total += item.stat().st_size
        except OSError:
            pass
    return total


def storage_warning_lines():
    lines = []
    media_limit = configured_limit("media_warning_bytes", 0)
    database_limit = configured_limit("database_warning_bytes", 0)
    media_size = directory_size(MEDIA_DIR)
    database_size = DB_FILE.stat().st_size if DB_FILE.exists() else 0

    if media_limit and media_size >= media_limit:
        lines.append(
            f"Media folder is {format_bytes(media_size)} "
            f"(warning at {format_bytes(media_limit)})."
        )
    if database_limit and database_size >= database_limit:
        lines.append(
            f"Database is {format_bytes(database_size)} "
            f"(warning at {format_bytes(database_limit)})."
        )
    for guild_id, guild_config in sorted((config.get("guilds") or {}).items()):
        limit = guild_storage_limit(guild_config)
        if not limit:
            limit = configured_limit("guild_storage_limit_bytes", 0)
        if not limit:
            continue
        used = guild_media_size(guild_id)
        if used >= limit * 0.8:
            guild_name = (
                guild_config.get("brand_name")
                or guild_config.get("guild_name")
                or f"Discord {guild_id}"
            )
            lines.append(
                f"{guild_name} media storage is {format_bytes(used)} / "
                f"{format_bytes(limit)} ({(used / limit) * 100:.1f}%)."
            )
    return lines


def probe_media_duration(path):
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        duration = float(result.stdout.strip())
    except ValueError:
        return None
    if duration <= 0:
        return None
    return round(duration, 2)


def attachment_metadata(attachment, path):
    media_type = get_media_type(attachment.filename)
    try:
        size = Path(path).stat().st_size
    except OSError:
        size = int(attachment.size or 0)
    metadata = {
        "filename": attachment.filename,
        "media_type": media_type,
        "size": int(size or 0),
        "size_label": format_bytes(int(size or 0)),
        "content_type": getattr(attachment, "content_type", "") or "",
        "duration_seconds": None,
        "thumbnail_path": create_media_thumbnail(path, attachment.filename),
    }
    if media_type in {"audio", "video"}:
        metadata["duration_seconds"] = probe_media_duration(path)
    return metadata


def stored_media_metadata(filename, path, content_type=""):
    try:
        size = Path(path).stat().st_size
    except OSError:
        size = 0
    media_type = get_media_type(filename)
    metadata = {
        "filename": filename,
        "media_type": media_type,
        "size": int(size or 0),
        "size_label": format_bytes(int(size or 0)),
        "content_type": content_type or "",
        "duration_seconds": None,
        "thumbnail_path": create_media_thumbnail(path, filename),
    }
    if media_type in {"audio", "video"}:
        metadata["duration_seconds"] = probe_media_duration(path)
    return metadata


def split_values(raw_value):
    if not raw_value:
        return []
    return [value for value in raw_value.split(";") if value]


def file_sha256(path):
    digest = hashlib.sha256()
    try:
        with Path(path).open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return ""
    return digest.hexdigest()


def dynamic_placeholders(values):
    return ",".join("?" for _ in values)


def configured_moderation_int(guild_config, key, fallback):
    moderation = guild_config.get("moderation") or {}
    limits = config.get("limits") or {}
    try:
        value = moderation.get(key, limits.get(key, fallback))
        return int(value)
    except (TypeError, ValueError):
        return int(fallback)


def submission_spam_signal(connection, guild_id, user_id, guild_config, media_hashes, source_message):
    moderation = guild_config.get("moderation") or {}
    unique_hashes = sorted({item for item in media_hashes if item})
    score = 0
    reasons = []

    if unique_hashes and moderation.get("duplicate_requires_approval", True):
        placeholders = dynamic_placeholders(unique_hashes)
        duplicate_rows = connection.execute(f"""
            SELECT media_hash, submission_id, media_name
            FROM media_fingerprints
            WHERE guild_id = ?
              AND media_hash IN ({placeholders})
            LIMIT 5
        """, [str(guild_id)] + unique_hashes).fetchall()
        if duplicate_rows:
            score += 40
            duplicate_ids = sorted({
                str(row["submission_id"])
                for row in duplicate_rows
                if row["submission_id"] is not None
            })
            if duplicate_ids:
                reasons.append(
                    "duplicate media seen in submission(s) "
                    + ", ".join(duplicate_ids[:3])
                )
            else:
                reasons.append("duplicate media fingerprint")

    burst_count = configured_moderation_int(
        guild_config,
        "spam_burst_count",
        5,
    )
    burst_window = configured_moderation_int(
        guild_config,
        "spam_burst_window_minutes",
        10,
    )
    if burst_count > 0 and burst_window > 0:
        cutoff = (
            datetime.now(timezone.utc) - timedelta(minutes=burst_window)
        ).isoformat()
        recent_count = connection.execute("""
            SELECT COUNT(*)
            FROM submissions
            WHERE guild_id = ?
              AND user_id = ?
              AND COALESCE(created_at, submitted_at, '') >= ?
              AND status != 'removed'
        """, (str(guild_id), str(user_id), cutoff)).fetchone()[0]
        if recent_count >= burst_count:
            score += 25
            reasons.append(
                f"{recent_count} recent submission(s) in {burst_window} minutes"
            )

    created_at = getattr(source_message.author, "created_at", None)
    if created_at and moderation.get("require_approval_for_new_users"):
        account_age = datetime.now(timezone.utc) - created_at
        new_user_days = configured_moderation_int(
            guild_config,
            "new_user_days",
            7,
        )
        if account_age < timedelta(days=max(1, new_user_days)):
            score += 15
            reasons.append(f"account newer than {new_user_days} day(s)")

    return score, reasons


def register_media_fingerprints(connection, guild_id, submission_id, paths, names, hashes, sizes):
    now = utc_now_iso()
    for index, media_hash in enumerate(hashes):
        if not media_hash:
            continue
        try:
            size_bytes = int(sizes[index]) if index < len(sizes) else 0
        except (TypeError, ValueError):
            size_bytes = 0
        connection.execute("""
            INSERT INTO media_fingerprints (
                media_hash, guild_id, submission_id, media_path,
                media_name, size_bytes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            media_hash,
            str(guild_id),
            submission_id,
            paths[index] if index < len(paths) else "",
            names[index] if index < len(names) else "",
            size_bytes,
            now,
        ))


def get_voters(raw_value):
    if not raw_value:
        return set()
    return {value for value in raw_value.split(",") if value}


def save_voters(voters):
    return ",".join(sorted(voters))


def cleanup_files(paths):
    for raw_path in paths:
        path = Path(raw_path)
        try:
            resolved = path.resolve()
            resolved.relative_to(MEDIA_DIR.resolve())
            if resolved.is_file():
                resolved.unlink()
            thumb_path = thumbnail_path_for_media(resolved)
            if thumb_path and thumb_path.is_file():
                thumb_path.unlink()
        except (OSError, ValueError):
            continue


def make_discord_files(row):
    paths = split_values(row["media_paths"] or row["file_paths"])
    names = split_values(row["media_names"])
    files = []
    for index, raw_path in enumerate(paths):
        path = Path(raw_path)
        if not path.is_file():
            raise FileNotFoundError(f"Missing media file: {path.name}")
        filename = names[index] if index < len(names) else path.name
        files.append(discord.File(path, filename=filename))
    return files


async def send_submission_message(channel, content, row, view):
    files = make_discord_files(row)
    try:
        try:
            return await channel.send(
                content=content,
                files=files,
                view=view,
            )
        except discord.HTTPException as error:
            kind = classify_discord_error(error)
            record_bot_problem(
                kind,
                guild_id=getattr(getattr(channel, "guild", None), "id", "") or (row["guild_id"] if "guild_id" in row.keys() else ""),
                channel_id=getattr(channel, "id", ""),
                action="post submission",
                details=(
                    "Needs View Channel, Send Messages and Attach Files here. " if kind == "permission" else ""
                ) + f"Discord said: {error}",
            )
            if kind != "permission":
                raise
            channel_name = getattr(channel, "mention", None) or getattr(
                channel, "name", "the configured destination"
            )
            raise SubmissionPermissionError(
                "Discord denied posting this submission to "
                f"{channel_name}. Check the bot's effective channel permissions "
                "there, including View Channel, Send Messages, and Attach Files. "
                f"Discord returned: {error}"
            ) from error
    finally:
        for file in files:
            file.close()


class SubmissionPermissionError(Exception):
    """A channel permission failure while publishing a media submission."""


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


def log_admin_action(
    guild_id,
    action,
    actor_user_id,
    actor_username,
    target_type="",
    target_id="",
    details="",
):
    with database() as connection:
        add_admin_audit_log(
            connection,
            guild_id,
            action,
            actor_user_id,
            actor_username,
            target_type,
            target_id,
            details,
        )


def audit_interaction(
    interaction,
    action,
    target_type="",
    target_id="",
    details="",
):
    log_admin_action(
        interaction.guild_id,
        action,
        interaction.user.id,
        interaction.user,
        target_type,
        target_id,
        details,
    )


def record_rate_limit_event(
    guild_id,
    user_id,
    username,
    bucket,
    action,
    retry_after_seconds,
    details="",
):
    with database() as connection:
        connection.execute("""
            INSERT INTO rate_limit_events (
                guild_id, user_id, username, bucket, action,
                retry_after_seconds, details, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(guild_id) if guild_id is not None else "",
            str(user_id) if user_id is not None else "",
            str(username) if username is not None else "",
            bucket,
            action,
            int(retry_after_seconds),
            details,
            utc_now_iso(),
        ))


def record_content_moderation_event(
    guild_id,
    user_id,
    username,
    category,
    reason,
    action,
    details="",
):
    with database() as connection:
        connection.execute("""
            INSERT INTO content_moderation_events (
                guild_id, user_id, username, category, reason, action,
                details, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(guild_id) if guild_id is not None else "",
            str(user_id) if user_id is not None else "",
            str(username) if username is not None else "",
            category or "",
            reason,
            action,
            details,
            utc_now_iso(),
        ))


def guild_limits(guild_config):
    return (guild_config or {}).get("limits") or {}


def guild_moderation(guild_config):
    return (guild_config or {}).get("moderation") or {}


def guild_game_settings(guild_config):
    return (guild_config or {}).get("game_settings") or {}


def configured_guild_limit(guild_config, guild_key, global_key, default=0):
    try:
        guild_value = int(guild_limits(guild_config).get(guild_key) or 0)
    except (TypeError, ValueError):
        guild_value = 0
    if guild_value > 0:
        return guild_value
    return configured_limit(global_key, default)


def guild_monthly_submission_limit(guild_config):
    return configured_guild_limit(
        guild_config,
        "monthly_submission_limit",
        "monthly_submission_limit_per_guild",
        0,
    )


def guild_active_game_limit(guild_config):
    return configured_guild_limit(
        guild_config,
        "active_game_limit",
        "active_game_limit_per_guild",
        0,
    )


def guild_storage_limit(guild_config):
    return configured_guild_limit(
        guild_config,
        "storage_limit_bytes",
        "guild_storage_limit_bytes",
        0,
    )


def guild_max_file_bytes(guild_config):
    return configured_guild_limit(
        guild_config,
        "max_file_bytes",
        "max_file_bytes",
        25 * 1024 * 1024,
    )


def guild_max_total_bytes(guild_config):
    return configured_guild_limit(
        guild_config,
        "max_total_bytes",
        "max_total_bytes",
        50 * 1024 * 1024,
    )


def guild_media_size(guild_id):
    root = MEDIA_DIR / str(guild_id)
    total = 0
    if not root.exists():
        return 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        try:
            total += path.stat().st_size
        except OSError:
            pass
    return total


def submission_guidance_lines(guild_id, guild_config):
    moderation = guild_moderation(guild_config)
    allowed_types = moderation.get("allowed_media_types") or [
        "image",
        "video",
        "audio",
    ]
    storage_limit = guild_storage_limit(guild_config)
    storage_used = guild_media_size(guild_id)
    lines = [
        f"Accepted media: `{', '.join(allowed_types)}`.",
        f"Max per file: `{format_bytes(guild_max_file_bytes(guild_config))}`.",
        f"Max per submission: `{format_bytes(guild_max_total_bytes(guild_config))}`.",
        "Files per submission: `1-5`.",
    ]
    if storage_limit:
        remaining = max(0, storage_limit - storage_used)
        percent = (storage_used / storage_limit) * 100 if storage_limit else 0
        lines.append(
            f"Server storage: `{format_bytes(storage_used)} / "
            f"{format_bytes(storage_limit)}` ({percent:.1f}%, "
            f"{format_bytes(remaining)} free)."
        )
    if config["limits"].get("image_compression_enabled", False):
        lines.append(
            "Large JPEG/PNG/WebP images may be compressed after upload."
        )
    retention_days = configured_limit("local_original_retention_days", 30)
    if retention_days > 0 and guild_backup_safe_for_pruning(guild_config):
        lines.append(
            f"Older originals may move to remote storage after {retention_days} day(s)."
        )
    return lines


def submission_channel_notice_content(guild_id, guild_config):
    guidance = "\n".join(
        f"- {line}"
        for line in submission_guidance_lines(
            guild_id,
            guild_config,
        )
    )
    return (
        "**Sana-Chan Submission Channel**\n"
        "This channel is kept clean for guided submissions.\n\n"
        "- Use `/submit` to start.\n"
        "- Choose a category when Sana asks.\n"
        "- Send your media/text only after Sana asks for it.\n"
        "- Regular chat or stray messages in this channel will be removed.\n"
        "- After a submission is posted, Sana removes the original upload message here.\n\n"
        f"{guidance}"
    ).strip()


async def delete_submission_channel_notice(guild_config):
    previous_channel_id = guild_config.get("submit_channel_notice_channel")
    previous_message_id = guild_config.get("submit_channel_notice_message")
    try:
        previous_channel_int = int(previous_channel_id)
        previous_message_int = int(previous_message_id)
    except (TypeError, ValueError):
        previous_channel_int = None
        previous_message_int = None
    if previous_channel_int and previous_message_int:
        previous_channel = bot.get_channel(previous_channel_int)
        if previous_channel is None:
            try:
                previous_channel = await bot.fetch_channel(previous_channel_int)
            except (TypeError, ValueError, discord.HTTPException):
                previous_channel = None
        if previous_channel is not None:
            try:
                previous_message = await previous_channel.fetch_message(
                    previous_message_int
                )
                await previous_message.delete()
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass
    guild_config["submit_channel_notice_channel"] = None
    guild_config["submit_channel_notice_message"] = None
    save_config(config)


async def send_submission_channel_notice(guild_id, channel, guild_config):
    guild_config = guild_config or get_guild_config(guild_id)
    await delete_submission_channel_notice(guild_config)
    try:
        notice = await channel.send(submission_channel_notice_content(guild_id, guild_config))
    except discord.Forbidden:
        guild_config["submit_channel_notice_channel"] = None
        guild_config["submit_channel_notice_message"] = None
        save_config(config)
        return (
            "Sana could not post the channel instructions. Give the bot "
            "**View Channel** and **Send Messages** in the submit channel."
        )
    except discord.HTTPException as error:
        guild_config["submit_channel_notice_channel"] = None
        guild_config["submit_channel_notice_message"] = None
        save_config(config)
        return f"Sana could not post the channel instructions: `{error}`"

    guild_config["submit_channel_notice_channel"] = channel.id
    guild_config["submit_channel_notice_message"] = notice.id
    save_config(config)
    return "Sana posted the submission-channel instructions."


def is_configured_submission_channel(message):
    if message.guild is None:
        return False
    guild_config = get_guild_config(message.guild.id, create=False)
    submit_channel_id = guild_config.get("submit_channel")
    return bool(submit_channel_id and str(message.channel.id) == str(submit_channel_id))


def message_is_active_submission_payload(message):
    if message.guild is None:
        return False
    session_key = f"{message.guild.id}:{message.author.id}"
    return session_key in active_submission_sessions


def current_month_submission_count(connection, guild_id, guild_config):
    month = current_month_key(guild_config)
    row = connection.execute("""
        SELECT COUNT(*)
        FROM submissions
        WHERE guild_id = ?
          AND substr(COALESCE(created_at, submitted_at, ''), 1, 7) = ?
    """, (str(guild_id), month)).fetchone()
    return int(row[0] or 0)


def active_game_count(connection, guild_id):
    row = connection.execute("""
        SELECT COUNT(*)
        FROM guess_games
        WHERE guild_id = ? AND status = 'active'
    """, (str(guild_id),)).fetchone()
    return int(row[0] or 0)


def parse_scheduled_start_time(raw_value, guild_config):
    value = (raw_value or "").strip()
    if not value:
        raise ValueError("Start time is required.")
    timezone_info = get_guild_timezone(guild_config)
    for candidate in (value, value.replace(" ", "T", 1)):
        try:
            parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone_info)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            pass
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %I:%M%p", "%Y-%m-%d %I:%M %p"):
        try:
            parsed = datetime.strptime(value, fmt)
            return parsed.replace(tzinfo=timezone_info).astimezone(timezone.utc)
        except ValueError:
            pass
    raise ValueError(
        "Use `YYYY-MM-DD HH:MM` in the server timezone or an ISO timestamp."
    )


def parse_library_item_selection(raw_value, max_items=500):
    value = str(raw_value or "").strip()
    if not value or value == "0":
        return []

    item_ids = []
    seen = set()
    tokens = [token.strip() for token in value.replace("\n", ",").split(",")]
    if any(not token for token in tokens):
        raise ValueError(
            "Use item IDs like `301`, `301-486`, or `301,305,320-350`."
        )

    for token in tokens:
        range_match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
        if range_match:
            start_id = int(range_match.group(1))
            end_id = int(range_match.group(2))
            if start_id <= 0 or end_id <= 0 or end_id < start_id:
                raise ValueError(
                    "Library item ranges must use positive IDs from low to high, such as `301-486`."
                )
            values = range(start_id, end_id + 1)
        elif token.isdigit() and int(token) > 0:
            values = (int(token),)
        else:
            raise ValueError(
                "Use item IDs like `301`, `301-486`, or `301,305,320-350`."
            )

        for item_id in values:
            if item_id in seen:
                continue
            seen.add(item_id)
            item_ids.append(item_id)
            if len(item_ids) > int(max_items):
                raise ValueError(
                    f"Choose at most {int(max_items)} library items at a time."
                )
    return item_ids


def select_library_item_for_game(
    connection,
    guild_id,
    item_id=0,
    item_ids=None,
    category="",
    random_item=False,
    reuse_cooldown_days=0,
):
    guild_id = str(guild_id)
    selected_ids = []
    for raw_item_id in item_ids or []:
        try:
            selected_id = int(raw_item_id)
        except (TypeError, ValueError):
            continue
        if selected_id > 0 and selected_id not in selected_ids:
            selected_ids.append(selected_id)

    if not selected_ids and int(item_id or 0) > 0:
        return connection.execute("""
            SELECT *
            FROM guess_library_items
            WHERE id = ?
              AND guild_id = ?
              AND status = 'active'
              AND (enabled IS NULL OR enabled != 0)
            LIMIT 1
        """, (int(item_id), guild_id)).fetchone()

    where = [
        "guild_id = ?",
        "status = 'active'",
        "(enabled IS NULL OR enabled != 0)",
        "media_path IS NOT NULL",
        "media_path != ''",
    ]
    parameters = [guild_id]
    if selected_ids:
        where.append(
            "id IN (" + ",".join("?" for _ in selected_ids) + ")"
        )
        parameters.extend(selected_ids)
    category_filter = (category or "").strip()
    if category_filter:
        where.append("LOWER(category) = LOWER(?)")
        parameters.append(category_filter)
    if reuse_cooldown_days > 0:
        where.append("(last_used_at IS NULL OR last_used_at = '' OR last_used_at < ?)")
        parameters.append(
            (
                datetime.now(timezone.utc) - timedelta(days=reuse_cooldown_days)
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
    return connection.execute(f"""
        SELECT *
        FROM guess_library_items
        WHERE {" AND ".join(where)}
        ORDER BY {order_sql}
        LIMIT 1
    """, parameters).fetchone()


async def start_library_game_item(
    guild,
    channel,
    item,
    starter_user_id,
    starter_username,
    source="library",
    scheduled_id=None,
    next_scheduled_start_at=None,
    close_after_minutes=0,
    scale_hint_timing=True,
):
    guild_config = get_guild_config(guild.id, create=False)
    if emergency_pause_message(guild_config):
        raise RuntimeError("Sana-Chan is paused for this server.")
    if not feature_enabled(guild_config, "guessing_games"):
        raise RuntimeError("Guessing games are disabled for this server.")

    bot_member = guild.me
    if bot_member is None and bot.user is not None:
        bot_member = guild.get_member(bot.user.id)
    if bot_member is None:
        raise RuntimeError("The bot could not verify its channel permissions.")
    permissions = channel.permissions_for(bot_member)
    if not (
        permissions.view_channel
        and permissions.send_messages
        and permissions.attach_files
    ):
        raise RuntimeError(
            "The bot needs View Channel, Send Messages, and Attach Files."
        )

    try:
        answer_aliases = json.loads(item["answer_aliases_json"] or "[]")
    except (TypeError, json.JSONDecodeError):
        answer_aliases = []
    if not answer_aliases:
        answer_aliases = parse_answer_aliases(
            item["answer_display"] or item["answer"]
        )
    if not answer_aliases:
        raise RuntimeError(f"Library item {item['id']} does not have an answer.")

    answer_display = item["answer_display"] or answer_aliases[0]["display"]
    normalized_answer = item["answer"] or answer_aliases[0]["normalized"]
    media_name = item["media_name"] or Path(item["media_path"] or "").name
    if not media_name or not is_allowed_file(media_name):
        raise RuntimeError(f"Library item {item['id']} does not have valid media.")

    source_path = Path(item["media_path"] or "")
    if not source_path.is_absolute():
        source_path = BASE_DIR / source_path
    source_path = source_path.resolve()
    source_path.relative_to(MEDIA_DIR.resolve())
    if not source_path.is_file():
        raise RuntimeError(f"Library item {item['id']} is missing its media file.")

    media_size = source_path.stat().st_size
    if media_size > guild_max_file_bytes(guild_config):
        raise RuntimeError(f"Library item {item['id']} exceeds the file limit.")
    storage_limit = guild_storage_limit(guild_config)
    if storage_limit and guild_media_size(guild.id) + media_size > storage_limit:
        raise RuntimeError("This server has reached its media storage limit.")

    game_settings = guild_game_settings(guild_config)
    with database() as connection:
        limit = guild_active_game_limit(guild_config)
        active_same_channel = connection.execute("""
            SELECT 1
            FROM guess_games
            WHERE guild_id = ? AND channel_id = ? AND status = 'active'
            LIMIT 1
        """, (str(guild.id), str(channel.id))).fetchone()
        if limit and active_game_count(connection, guild.id) >= limit and not active_same_channel:
            raise RuntimeError("This server has reached its active game limit.")
        recent_answer = answer_recently_used(
            connection,
            guild.id,
            normalized_answer,
            int(game_settings.get("reuse_cooldown_days") or 0),
        )
        if recent_answer:
            raise RuntimeError(
                f"That answer was used recently ({recent_answer['created_at']})."
            )

    replaced_game = await close_active_guess_game(guild.id, channel.id, "replaced")
    game_folder = MEDIA_DIR / str(guild.id) / "guess_games" / str(channel.id)
    game_folder.mkdir(parents=True, exist_ok=True)
    safe_name = Path(media_name).name.replace("\\", "_")
    unique_token = scheduled_id or int(time.time())
    media_path = game_folder / f"{int(time.time())}_{unique_token}_{safe_name}"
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
        auto_hint_minutes = int(item["auto_hint_minutes"] or 0)
        if auto_hint_minutes == 0:
            auto_hint_minutes = int(
                game_settings.get("default_auto_hint_minutes") or 0
            )
        generated_hints = build_game_hints(
            answer_display,
            item["category"] or "",
            item["hint_text"] or "",
        )
        if scale_hint_timing:
            auto_hint_minutes = scaled_auto_hint_minutes(
                auto_hint_minutes,
                generated_hints,
                next_question_at=scheduled_hint_deadline(
                    next_scheduled_start_at,
                    close_after_minutes=close_after_minutes,
                ),
            )
        game_lines = ["**Guessing Game Started**"]
        prompt_text = (item["prompt_text"] or "").strip()
        if prompt_text:
            game_lines.append(prompt_text)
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
                str(guild.id),
                str(channel.id),
                str(game_message.id),
                str(starter_user_id),
                str(starter_username),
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
                guild.id,
                channel.id,
                game_id,
                item["id"],
                normalized_answer,
                answer_display,
                item["category"] or "",
                source,
                starter_username,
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
                guild.id,
                "start_scheduled_library_game" if scheduled_id else "start_library_guess_game",
                starter_user_id,
                starter_username,
                "game",
                game_id,
                (
                    f"Channel {channel.id}; library item {item['id']}; "
                    f"scheduled={scheduled_id or 'no'}; replaced={bool(replaced_game)}."
                ),
            )
        return game_id, replaced_game
    except Exception:
        if game_message is not None:
            try:
                await game_message.delete()
            except discord.HTTPException:
                pass
        if game_id is not None:
            with database() as connection:
                connection.execute("DELETE FROM guess_games WHERE id = ?", (game_id,))
        cleanup_files([str(media_path)])
        raise
    finally:
        if discord_file is not None:
            discord_file.close()


def award_user_achievement(
    connection,
    guild_id,
    user_id,
    username,
    key,
    label,
    details,
    month="",
):
    existing = connection.execute("""
        SELECT 1
        FROM user_achievements
        WHERE guild_id = ?
          AND user_id = ?
          AND achievement_key = ?
          AND month = ?
        LIMIT 1
    """, (str(guild_id), str(user_id), key, month or "")).fetchone()
    if existing:
        return ""
    connection.execute("""
        INSERT INTO user_achievements (
            guild_id, user_id, username, achievement_key, label,
            details, month, awarded_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(guild_id),
        str(user_id),
        str(username),
        key,
        label,
        details,
        month or "",
        utc_now_iso(),
    ))
    return label


def record_guess_success_achievements(
    connection,
    guild_id,
    user_id,
    username,
    game_id,
    month,
):
    row = connection.execute("""
        SELECT *
        FROM user_streaks
        WHERE guild_id = ? AND user_id = ?
    """, (str(guild_id), str(user_id))).fetchone()
    if row and str(row["last_correct_game_id"] or "") == str(game_id):
        current_streak = int(row["current_guess_streak"] or 1)
        best_streak = int(row["best_guess_streak"] or current_streak)
    else:
        current_streak = int(row["current_guess_streak"] or 0) + 1 if row else 1
        best_streak = max(current_streak, int(row["best_guess_streak"] or 0) if row else 0)
    connection.execute("""
        INSERT INTO user_streaks (
            guild_id, user_id, username, current_guess_streak,
            best_guess_streak, last_correct_game_id, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (guild_id, user_id)
        DO UPDATE SET
            username = excluded.username,
            current_guess_streak = excluded.current_guess_streak,
            best_guess_streak = excluded.best_guess_streak,
            last_correct_game_id = excluded.last_correct_game_id,
            updated_at = excluded.updated_at
    """, (
        str(guild_id),
        str(user_id),
        str(username),
        current_streak,
        best_streak,
        int(game_id),
        utc_now_iso(),
    ))

    labels = []
    for key, label, details, award_month in (
        ("first_correct", "First Correct Guess", "Guessed a game correctly.", ""),
        ("streak_3", "Three-Guess Streak", "Reached a 3 correct-guess streak.", ""),
        ("streak_5", "Five-Guess Streak", "Reached a 5 correct-guess streak.", ""),
        ("streak_10", "Ten-Guess Streak", "Reached a 10 correct-guess streak.", ""),
    ):
        if key == "streak_3" and best_streak < 3:
            continue
        if key == "streak_5" and best_streak < 5:
            continue
        if key == "streak_10" and best_streak < 10:
            continue
        awarded = award_user_achievement(
            connection,
            guild_id,
            user_id,
            username,
            key,
            label,
            details,
            award_month,
        )
        if awarded:
            labels.append(awarded)

    total_points = connection.execute("""
        SELECT COALESCE(SUM(points), 0)
        FROM guess_points
        WHERE guild_id = ? AND user_id = ? AND month = ?
    """, (str(guild_id), str(user_id), month)).fetchone()[0]
    if int(total_points or 0) >= 10:
        awarded = award_user_achievement(
            connection,
            guild_id,
            user_id,
            username,
            "monthly_10_points",
            "Monthly 10 Points",
            f"Earned at least 10 guessing points in {month}.",
            month,
        )
        if awarded:
            labels.append(awarded)
    return labels


def blocked_word_match(text, blocked_words):
    normalized_text = (text or "").casefold()
    for word in blocked_words or []:
        word = str(word or "").strip().casefold()
        if word and word in normalized_text:
            return word
    return ""


def moderation_rejection(guild_config, message, category):
    moderation = guild_moderation(guild_config)
    blocked = blocked_word_match(
        message.content,
        moderation.get("blocked_words") or [],
    )
    if blocked:
        record_content_moderation_event(
            message.guild.id,
            message.author.id,
            message.author,
            category,
            "blocked_word",
            "rejected",
            f"Matched `{blocked}`.",
        )
        return "This submission contains a blocked word."

    allowed_types = set(moderation.get("allowed_media_types") or [])
    if allowed_types:
        bad_types = [
            attachment.filename
            for attachment in message.attachments
            if get_media_type(attachment.filename) not in allowed_types
        ]
        if bad_types:
            record_content_moderation_event(
                message.guild.id,
                message.author.id,
                message.author,
                category,
                "blocked_media_type",
                "rejected",
                ", ".join(bad_types),
            )
            return "One or more attachment media types are not allowed here."
    return ""


def submission_needs_moderation_approval(guild_config, message):
    moderation = guild_moderation(guild_config)
    if moderation.get("spoiler_requires_approval"):
        if any(str(attachment.filename or "").startswith("SPOILER_") for attachment in message.attachments):
            return True, "Spoiler media requires approval."
    if moderation.get("require_approval_for_new_users"):
        try:
            new_user_days = int(moderation.get("new_user_days") or 7)
        except (TypeError, ValueError):
            new_user_days = 7
        created_at = getattr(message.author, "created_at", None)
        if created_at:
            age = datetime.now(timezone.utc) - created_at
            if age.days < new_user_days:
                return True, f"Account is newer than {new_user_days} day(s)."
    return False, ""


def answer_recently_used(connection, guild_id, normalized_answer, cooldown_days):
    try:
        cooldown_days = int(cooldown_days or 0)
    except (TypeError, ValueError):
        cooldown_days = 0
    if cooldown_days <= 0:
        return None
    cutoff = (datetime.now(timezone.utc) - timedelta(days=cooldown_days)).isoformat()
    return connection.execute("""
        SELECT answer_display, category, created_at
        FROM guess_answer_history
        WHERE guild_id = ?
          AND answer = ?
          AND created_at >= ?
        ORDER BY created_at DESC, id DESC
        LIMIT 1
    """, (str(guild_id), normalized_answer, cutoff)).fetchone()


def support_bundle_payload(guild_id=None):
    config_guilds = config.get("guilds", {})
    selected_guild = config_guilds.get(str(guild_id), {}) if guild_id else None
    with database() as connection:
        payload = {
            "created_at": utc_now_iso(),
            "schema_version": SCHEMA_VERSION,
            "database_backend": "postgresql" if using_postgres() else "sqlite",
            "db_file": str(DB_FILE),
            "media_dir": str(MEDIA_DIR),
            "guild_count": len(config_guilds),
            "selected_guild_id": str(guild_id) if guild_id else "",
            "selected_guild_configured": bool(selected_guild),
            "submissions": connection.execute(
                "SELECT COUNT(*) FROM submissions"
            ).fetchone()[0],
            "active_games": connection.execute("""
                SELECT COUNT(*)
                FROM guess_games
                WHERE status = 'active'
            """).fetchone()[0],
            "rate_limit_events": connection.execute(
                "SELECT COUNT(*) FROM rate_limit_events"
            ).fetchone()[0],
        }
    if selected_guild:
        payload["selected_guild"] = {
            "name": selected_guild.get("guild_name") or selected_guild.get("brand_name") or "",
            "categories": len(selected_guild.get("categories") or {}),
            "features": selected_guild.get("features") or {},
            "limits": selected_guild.get("limits") or {},
            "public_stats_enabled": selected_guild.get("public_stats_enabled", True),
        }
    return payload


def configured_limit(name, default):
    try:
        value = int(config["limits"].get(name, default))
    except (TypeError, ValueError):
        return default
    return max(0, value)


def command_cooldown_message(bucket, guild_id, user_id, seconds):
    if seconds <= 0:
        return None, 0
    now = time.time()
    key = f"{bucket}:{guild_id}:{user_id}"
    last_seen = command_cooldowns.get(key, 0)
    elapsed = now - last_seen
    if elapsed < seconds:
        remaining = max(1, int(seconds - elapsed))
        return f"Slow down a little. Try again in {remaining}s.", remaining
    command_cooldowns[key] = now
    return None, 0


def add_moderation_history(
    connection,
    row,
    action,
    actor_user_id,
    actor_username,
    details="",
):
    connection.execute("""
        INSERT INTO moderation_history (
            guild_id, submission_id, action, actor_user_id,
            actor_username, details, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        row["guild_id"],
        row["id"],
        action,
        str(actor_user_id),
        str(actor_username),
        details,
        utc_now_iso(),
    ))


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


def poll_vote_counts(connection, poll_id):
    rows = connection.execute("""
        SELECT option_index, COUNT(*) AS total
        FROM poll_votes
        WHERE poll_id = ?
        GROUP BY option_index
    """, (poll_id,)).fetchall()
    return {int(row["option_index"]): int(row["total"] or 0) for row in rows}


def poll_results_text(options, counts):
    total = sum(counts.values())
    lines = []
    for index, option in enumerate(options):
        votes = counts.get(index, 0)
        percent = round((votes / total) * 100) if total else 0
        lines.append(f"{index + 1}. {option} - {votes} vote(s), {percent}%")
    lines.append(f"Total votes: {total}")
    return "\n".join(lines)


def poll_embed(poll_id, question, options, counts=None, status="active"):
    counts = counts or {}
    embed = discord.Embed(
        title=f"Poll #{poll_id}: {question}",
        description=(
            "Vote with `/votepoll poll_id option_number`.\n\n"
            + poll_results_text(options, counts)
        ),
        color=0x5865F2 if status == "active" else 0x6B7280,
    )
    embed.set_footer(text=f"Status: {status}")
    return embed


def community_announcement_for_message(connection, message_id):
    return connection.execute(
        """
        SELECT *
        FROM community_post_announcements
        WHERE message_id = ?
        LIMIT 1
        """,
        (str(message_id),),
    ).fetchone()


async def poll_payload_username(payload):
    guild = bot.get_guild(payload.guild_id) if payload.guild_id else None
    if guild:
        member = guild.get_member(payload.user_id)
        if member:
            return str(member)
        try:
            member = await guild.fetch_member(payload.user_id)
            return str(member)
        except discord.HTTPException:
            pass
    user = bot.get_user(payload.user_id)
    if user:
        return str(user)
    try:
        user = await bot.fetch_user(payload.user_id)
        return str(user)
    except discord.HTTPException:
        return str(payload.user_id)


async def record_community_rsvp_poll_vote(payload, added=True):
    with database() as connection:
        announcement = community_announcement_for_message(connection, payload.message_id)
        if not announcement:
            return False
        answer_id = str(payload.answer_id)
        going_answer_id = str(announcement["going_answer_id"] or "")
        not_going_answer_id = str(announcement["not_going_answer_id"] or "")
        if answer_id and not_going_answer_id and answer_id == not_going_answer_id:
            connection.execute(
                "DELETE FROM community_post_rsvps WHERE post_id = ? AND user_id = ?",
                (announcement["post_id"], str(payload.user_id)),
            )
            return True
        if not added:
            if not going_answer_id or answer_id == going_answer_id:
                connection.execute(
                    "DELETE FROM community_post_rsvps WHERE post_id = ? AND user_id = ?",
                    (announcement["post_id"], str(payload.user_id)),
                )
            return True
        if going_answer_id and answer_id != going_answer_id:
            return False
        now = utc_now_iso()
        username = await poll_payload_username(payload)
        connection.execute(
            """
            INSERT INTO community_post_rsvps (
                post_id, guild_id, user_id, username, status, source_message_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'going', ?, ?, ?)
            ON CONFLICT(post_id, user_id) DO UPDATE SET
                username = excluded.username,
                status = 'going',
                source_message_id = excluded.source_message_id,
                updated_at = excluded.updated_at
            """,
            (
                announcement["post_id"],
                str(payload.guild_id or announcement["guild_id"] or ""),
                str(payload.user_id),
                username[:120],
                str(payload.message_id),
                now,
                now,
            ),
        )
        return True


def admin_only(interaction):
    if not interaction.guild:
        return False
    if interaction.user.guild_permissions.administrator:
        return True

    guild_config = get_guild_config(interaction.guild_id, create=False)
    allowed_role_ids = {
        str(role_id)
        for role_id in guild_config.get("admin_role_ids", [])
        if str(role_id).strip()
    }
    if not allowed_role_ids:
        return False
    return any(str(role.id) in allowed_role_ids for role in interaction.user.roles)


def application_owner_ids(client):
    application = getattr(client, "application", None)
    if application is None:
        return set()
    owner_ids = set()
    owner = getattr(application, "owner", None)
    if owner is not None and getattr(owner, "id", None):
        owner_ids.add(str(owner.id))
    team = getattr(application, "team", None)
    for member in getattr(team, "members", None) or []:
        if getattr(member, "id", None):
            owner_ids.add(str(member.id))
    return owner_ids


def discord_user_is_site_owner(discord_user_id):
    discord_user_id = str(discord_user_id or "").strip()
    if not discord_user_id:
        return False
    try:
        with closing(connect_db()) as connection:
            row = connection.execute("""
                SELECT 1
                FROM dashboard_admin_users AS users
                JOIN dashboard_bot_owners AS owners
                  ON lower(owners.username) = lower(users.username)
                WHERE users.discord_user_id = ?
                  AND COALESCE(users.disabled, 0) = 0
                LIMIT 1
            """, (discord_user_id,)).fetchone()
            return row is not None
    except sqlite3.Error:
        return False


def bot_owner_only(interaction):
    """Bot-owner commands are for the bot application's owner (or team) and for
    Full Site Access accounts linked to the Discord user, never a fixed username."""
    user_id = str(getattr(interaction.user, "id", "") or "")
    if not user_id:
        return False
    if user_id in application_owner_ids(interaction.client):
        return True
    return discord_user_is_site_owner(user_id)


async def require_admin(interaction):
    if admin_only(interaction):
        seconds = configured_limit("admin_action_cooldown_seconds", 1)
        message, remaining = command_cooldown_message(
            "admin_action",
            interaction.guild_id,
            interaction.user.id,
            seconds,
        )
        if message:
            record_rate_limit_event(
                interaction.guild_id,
                interaction.user.id,
                interaction.user,
                "admin_action",
                (
                    interaction.command.name
                    if getattr(interaction, "command", None)
                    else "unknown"
                ),
                remaining,
                "Admin command cooldown.",
            )
            await interaction.response.send_message(message, ephemeral=True)
            return False
        return True
    command_name = (
        interaction.command.name
        if getattr(interaction, "command", None)
        else "unknown"
    )
    log_admin_action(
        interaction.guild_id,
        "admin_command_denied",
        interaction.user.id,
        interaction.user,
        "command",
        command_name,
        "Non-admin attempted an admin-only command.",
    )
    await interaction.response.send_message(
        "Only admins can use this command.",
        ephemeral=True,
    )
    return False


async def category_autocomplete(interaction, current):
    guild_config = get_guild_config(interaction.guild_id, create=False)
    categories = guild_config.get("categories", {}) if guild_config else {}
    current = clean_category_name(current)
    return [
        app_commands.Choice(name=name, value=name)
        for name in sorted(categories)
        if current in name
    ][:25]


def channel_display(channel_id):
    return f"<#{channel_id}>" if channel_id else "Not set"


def bot_invite_url():
    client_id = (
        os.getenv("SDAC_BOT_CLIENT_ID")
        or os.getenv("DISCORD_CLIENT_ID")
        or (str(bot.user.id) if bot.user else "")
    )
    if not client_id:
        return ""
    permissions = bot_invite_permissions()
    return (
        "https://discord.com/api/oauth2/authorize"
        f"?client_id={client_id}"
        f"&permissions={permissions}"
        "&scope=bot%20applications.commands"
    )


def settings_lines(guild_config):
    timezone_name = guild_config.get("timezone", DEFAULT_GUILD_CONFIG["timezone"])
    timeout_seconds = config["limits"].get("wrong_guess_timeout_seconds", 600)
    timeout_minutes = max(1, round(timeout_seconds / 60))
    weekly_day = guild_config.get(
        "weekly_top_day",
        DEFAULT_GUILD_CONFIG["weekly_top_day"],
    ).title()
    brand_name = guild_config.get("brand_name") or guild_config.get("guild_name") or "Sana-Chan"
    setup_preset = guild_config.get("setup_preset") or "custom"
    lines = [
        "**Sana-Chan Settings**",
        f"Brand name: `{brand_name}`",
        f"Brand accent: `{guild_config.get('brand_accent') or '#7c9cff'}`",
        f"Setup preset: `{setup_preset}`",
        f"Submit channel: {channel_display(guild_config.get('submit_channel'))}",
        f"Weekly top channel: {channel_display(guild_config.get('daily_top_channel'))}",
        f"Weekly top day: `{weekly_day}`",
        f"Weekly top time: `{guild_config['daily_top_time_utc']}` `{timezone_name}`",
        f"Timezone: `{timezone_name}`",
        f"Approval: {'Enabled' if guild_config['approval_enabled'] else 'Disabled'}",
        f"Approval channel: {channel_display(guild_config.get('approval_channel'))}",
        f"Guessing channel: {channel_display(guild_config.get('guessing_channel'))}",
        f"Game summary channel: {channel_display(guild_config.get('game_summary_channel'))}",
        f"Error channel: {channel_display(guild_config.get('error_channel'))}",
        f"Admin roles: `{len(guild_config.get('admin_role_ids', []))}`",
        (
            "Emergency pause: `Enabled`"
            if guild_config.get("emergency_paused")
            else "Emergency pause: `Disabled`"
        ),
        f"Wrong guess timeout: `{timeout_minutes}` minute(s)",
        f"Categories: `{len(guild_config.get('categories', {}))}`",
        "",
        "**Features:**",
    ]
    features = guild_config.get("features") or {}
    for feature, label in FEATURE_LABELS.items():
        enabled = features.get(feature, DEFAULT_FEATURES[feature])
        lines.append(f"- {label}: `{'Enabled' if enabled else 'Disabled'}`")
    lines.append("")
    categories = guild_config.get("categories", {})
    if not categories:
        lines.append("No categories are set.")
    else:
        lines.append("**Categories:**")
        for category, channel_id in sorted(categories.items()):
            lines.append(f"- `{category}` -> {channel_display(channel_id)}")
    return lines


def submission_content(row):
    return (
        f"Category: **{row['category'].upper()}**\n"
        f"Submitted by: <@{row['user_id']}>\n"
        f"Submitted: {utc_now_display()}\n\n"
        f"{row['message_text'] or ''}"
    )


REQUIRED_BOT_PERMISSIONS = (
    ("view_channel", "View Channel"),
    ("send_messages", "Send Messages"),
    ("attach_files", "Attach Files"),
    ("read_message_history", "Read Message History"),
)
OPTIONAL_BOT_PERMISSIONS = (
    ("manage_messages", "Manage Messages"),
)


def configured_channel_ids(guild_config):
    channel_ids = []
    for key in (
        "submit_channel",
        "daily_top_channel",
        "game_summary_channel",
        "error_channel",
        "approval_channel",
    ):
        channel_id = guild_config.get(key)
        if channel_id:
            channel_ids.append(channel_id)
    channel_ids.extend((guild_config.get("categories") or {}).values())

    deduped = []
    seen = set()
    for channel_id in channel_ids:
        if str(channel_id) in seen:
            continue
        seen.add(str(channel_id))
        deduped.append(channel_id)
    return deduped


async def resolve_guild_channel(guild, channel_id):
    try:
        channel_id = int(channel_id)
    except (TypeError, ValueError):
        return None
    channel = guild.get_channel(channel_id)
    if channel is not None:
        return channel
    try:
        channel = await bot.fetch_channel(channel_id)
    except discord.HTTPException:
        return None
    if getattr(channel, "guild", None) and channel.guild.id == guild.id:
        return channel
    return None


def bot_permission_summary(guild, channel):
    bot_member = guild.me
    if bot_member is None and bot.user is not None:
        bot_member = guild.get_member(bot.user.id)
    if bot_member is None:
        return "Bot member was not found in this server."

    permissions = channel.permissions_for(bot_member)
    missing_required = [
        label
        for attribute, label in REQUIRED_BOT_PERMISSIONS
        if not getattr(permissions, attribute, False)
    ]
    missing_optional = [
        label
        for attribute, label in OPTIONAL_BOT_PERMISSIONS
        if not getattr(permissions, attribute, False)
    ]
    if missing_required:
        return "Missing required: " + ", ".join(missing_required)
    if missing_optional:
        return "Usable, recommended: " + ", ".join(missing_optional)
    return "OK"


CHANNEL_PURPOSES = {
    "submit_channel": "Submit channel",
    "daily_top_channel": "Weekly channel",
    "game_summary_channel": "Game summary channel",
    "error_channel": "Error channel",
    "approval_channel": "Approval channel",
}
CHANNEL_CHECK_HELP = (
    "To check again, use `/sana`, then Moderation, then Permission Check. "
    "The same check is on the website: "
)


def channel_purpose_text(guild_config, channel_id):
    """What a server uses a channel for, such as "Submit channel, Category cats"."""
    channel_id = str(channel_id)
    found = [label for key, label in CHANNEL_PURPOSES.items() if str(guild_config.get(key) or "") == channel_id]
    found.extend(f"Category {name}" for name, value in (guild_config.get("categories") or {}).items() if str(value) == channel_id)
    if len(found) > 4:
        found = found[:4] + [f"{len(found) - 4} more"]
    return ", ".join(found)[:200] or "This channel"


async def missing_channel_reason(guild, channel_id):
    """Why Sana can't use a channel: "gone", "hidden", or "" when Discord
    didn't give a clear answer, so a short outage isn't reported as a problem."""
    try:
        channel = await bot.fetch_channel(int(channel_id))
    except (TypeError, ValueError, discord.NotFound):
        return "gone"
    except discord.Forbidden:
        return "hidden"
    except discord.HTTPException:
        return ""
    return "" if getattr(getattr(channel, "guild", None), "id", None) == guild.id else "gone"


async def channel_check_lines(guild, guild_config, problems_only=False):
    """One line for each channel the server set up, saying what it is for,
    what is wrong and how to fix it."""
    lines = []
    for channel_id in configured_channel_ids(guild_config):
        purpose = channel_purpose_text(guild_config, channel_id)
        channel = await resolve_guild_channel(guild, channel_id)
        if channel is not None:
            summary = bot_permission_summary(guild, channel)
            if summary != "OK" or not problems_only:
                lines.append(f"- **{purpose}** ({channel.mention}): {summary}")
            continue
        reason = await missing_channel_reason(guild, channel_id)
        if reason == "gone":
            lines.append(f"- **{purpose}**: channel `{channel_id}` was deleted or isn't in this server. Choose another one.")
        elif reason == "hidden":
            lines.append(f"- **{purpose}** (<#{channel_id}>, ID `{channel_id}`): Sana can't see it. Give her View Channel there, or choose another one.")
        elif not problems_only:
            lines.append(f"- **{purpose}** (`{channel_id}`): Discord didn't answer. Try again in a minute.")
    return lines


def channel_check_text(guild, heading, lines, limit=1900):
    """The check as one Discord message, always keeping the help at the end."""
    footer = f"\n\n{CHANNEL_CHECK_HELP}<{DASHBOARD_BASE_URL}/admin/bot-access?guild_id={guild.id}>"
    text = heading
    for index, line in enumerate(lines):
        more = f"\n- and {len(lines) - index} more"
        if len(text) + len(line) + len(more) + len(footer) + 1 > limit:
            text += more
            break
        text += "\n" + line
    return text + footer


async def permission_check_message(guild, guild_config):
    lines = await channel_check_lines(guild, guild_config)
    return channel_check_text(guild, "**Sana-Chan Permission Check**", lines or ["No channels are set up yet."])
