"""Sana-Chan settings, stored in the database.

Server settings used to live only in config.json, which the bot and the
website both rewrote in full: two saves close together lost one of them, and
the bot kept an old copy in memory that overwrote website changes. Settings
now live in two tables (see database_schema.py):

- app_settings:   one row per top-level setting ("limits", "offsite_backup", ...)
- guild_settings: one row per server setting (guild_id + key, e.g. "categories")

Saving only writes the settings that changed since they were loaded, and
merges with changes another process made in the meantime, so the bot and the
website no longer overwrite each other.

config.json is still written after every change as a read-only copy, so the
backup, recovery and support scripts that read it keep working. Editing it has
no effect; use the website or the slash commands. On the first start after
updating, an existing config.json is imported once.

Command line (run from the app folder):
    python settings_store.py export [--db sdac.db]          print settings as JSON
    python settings_store.py import FILE [--db sdac.db]     replace settings from a JSON file
"""

import copy
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

IMPORTED_KEY = "_settings_imported_from"
VERSION_KEY = "_settings_version"
EMPTY_GUILD_KEY = "_present"
COPY_NOTE_KEY = "_note"
COPY_NOTE = (
    "Read-only copy of Sana-Chan's settings, rewritten after every change. "
    "Settings are stored in the database: change them on the website or with "
    "slash commands. Edits to this file are ignored."
)
_MISSING = object()


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


class SettingsDict(dict):
    """A settings dictionary that remembers what it looked like when loaded."""

    snapshot = None


def ensure_settings_tables(connection):
    """The settings tables can be needed before the rest of the database is
    set up (the bot loads settings while it starts). Their definitions come
    from database_schema.py."""
    from database_schema import CORE_TABLES

    for table_name, create_sql in CORE_TABLES:
        if table_name in {"app_settings", "guild_settings"}:
            connection.execute(create_sql)


def _row_value(row, key, index):
    try:
        return row[key]
    except (TypeError, IndexError, KeyError):
        return row[index]


def _flatten(data):
    flat = {}
    for key, value in (data or {}).items():
        if key == "guilds" or str(key).startswith("_"):
            continue
        flat[("app", str(key))] = value
    for guild_id, guild_config in ((data or {}).get("guilds") or {}).items():
        if not isinstance(guild_config, dict) or not guild_config:
            flat[("guild", str(guild_id), EMPTY_GUILD_KEY)] = True
            continue
        for key, value in guild_config.items():
            flat[("guild", str(guild_id), str(key))] = value
    return flat


def _unflatten(flat):
    data = {"guilds": {}}
    for path, value in flat.items():
        if path[0] == "app":
            data[path[1]] = value
        else:
            guild = data["guilds"].setdefault(path[1], {})
            if path[2] != EMPTY_GUILD_KEY:
                guild[path[2]] = value
    return data


def _read_flat(connection):
    flat = {}
    for row in connection.execute("SELECT key, value_json FROM app_settings").fetchall():
        key = _row_value(row, "key", 0)
        if str(key).startswith("_"):
            continue
        flat[("app", key)] = json.loads(_row_value(row, "value_json", 1))
    for row in connection.execute(
        "SELECT guild_id, key, value_json FROM guild_settings ORDER BY guild_id, key"
    ).fetchall():
        flat[("guild", _row_value(row, "guild_id", 0), _row_value(row, "key", 1))] = json.loads(
            _row_value(row, "value_json", 2)
        )
    return flat


def _write_path(connection, path, value, now):
    if path[0] == "app":
        if value is _MISSING:
            connection.execute("DELETE FROM app_settings WHERE key = ?", (path[1],))
        else:
            connection.execute("""
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = excluded.updated_at
            """, (path[1], json.dumps(value), now))
        return
    if value is _MISSING:
        connection.execute(
            "DELETE FROM guild_settings WHERE guild_id = ? AND key = ?",
            (path[1], path[2]),
        )
    else:
        connection.execute("""
            INSERT INTO guild_settings (guild_id, key, value_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(guild_id, key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_at = excluded.updated_at
        """, (path[1], path[2], json.dumps(value), now))


def merge_changes(base, ours, theirs):
    """Three-way merge: keep our changes, keep their changes, ours wins a clash."""
    if ours == base:
        return theirs
    if theirs == base or theirs == ours:
        return ours
    if isinstance(base, dict) and isinstance(ours, dict) and isinstance(theirs, dict):
        merged = {}
        for key in list(ours) + [key for key in theirs if key not in ours] + [key for key in base if key not in ours and key not in theirs]:
            if key in merged:
                continue
            value = merge_changes(base.get(key, _MISSING), ours.get(key, _MISSING), theirs.get(key, _MISSING))
            if value is not _MISSING:
                merged[key] = value
        return merged
    return ours


def _begin(connection):
    if isinstance(connection, sqlite3.Connection) and not connection.in_transaction:
        connection.execute("BEGIN IMMEDIATE")


def _bump_version(connection, now):
    row = connection.execute(
        "SELECT value_json FROM app_settings WHERE key = ?", (VERSION_KEY,)
    ).fetchone()
    version = int(json.loads(_row_value(row, "value_json", 0))) + 1 if row else 1
    connection.execute("""
        INSERT INTO app_settings (key, value_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
    """, (VERSION_KEY, json.dumps(version), now))


def settings_version(connection):
    ensure_settings_tables(connection)
    row = connection.execute(
        "SELECT value_json FROM app_settings WHERE key = ?", (VERSION_KEY,)
    ).fetchone()
    return int(json.loads(_row_value(row, "value_json", 0))) if row else 0


def settings_were_imported(connection):
    row = connection.execute(
        "SELECT 1 FROM app_settings WHERE key = ?", (IMPORTED_KEY,)
    ).fetchone()
    return row is not None


def _strip_notes(data):
    return {key: value for key, value in (data or {}).items() if not str(key).startswith("_")}


def import_settings_file_once(connection, config_file):
    """Copy an existing config.json into the database the first time only.

    Returns True when settings were imported.
    """
    ensure_settings_tables(connection)
    if settings_were_imported(connection):
        return False
    _begin(connection)
    if settings_were_imported(connection):
        return False
    imported = False
    source = ""
    path = Path(config_file) if config_file else None
    if path is not None and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            now = utc_now_iso()
            for flat_path, value in _flatten(_strip_notes(data)).items():
                _write_path(connection, flat_path, value, now)
            _bump_version(connection, now)
            imported = True
            source = str(path)
    connection.execute("""
        INSERT INTO app_settings (key, value_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO NOTHING
    """, (IMPORTED_KEY, json.dumps(source or "none"), utc_now_iso()))
    return imported


def read_settings(connection):
    ensure_settings_tables(connection)
    return _unflatten(_read_flat(connection))


def has_settings(connection):
    ensure_settings_tables(connection)
    return bool(_read_flat(connection))


def load_settings(connection, config_file=None):
    """Settings as a SettingsDict; imports config.json the first time."""
    import_settings_file_once(connection, config_file)
    data = SettingsDict(read_settings(connection))
    data.snapshot = copy.deepcopy(_flatten(data))
    return data


def _pending_writes(data, theirs):
    """(path, value) pairs needed to store `data` on top of `theirs`."""
    ours = _flatten(data)
    base = getattr(data, "snapshot", None)
    replace_all = base is None
    if replace_all:
        base = theirs
    writes = []
    for path in list(dict.fromkeys(list(ours) + list(theirs) + list(base))):
        our_value = ours.get(path, _MISSING)
        their_value = theirs.get(path, _MISSING)
        if replace_all:
            merged = our_value
        else:
            merged = merge_changes(base.get(path, _MISSING), our_value, their_value)
        if merged is _MISSING and their_value is _MISSING:
            continue
        if merged is not _MISSING and their_value is not _MISSING and merged == their_value:
            continue
        writes.append((path, merged))
    # an emptied guild keeps existing as long as `data` still lists it
    for guild_id, guild_config in ((data or {}).get("guilds") or {}).items():
        if isinstance(guild_config, dict) and guild_config:
            path = ("guild", str(guild_id), EMPTY_GUILD_KEY)
            if path in theirs and not any(write[0] == path for write in writes):
                writes.append((path, _MISSING))
    return writes


def save_settings(connection, data):
    """Write only what changed since `data` was loaded, merged with changes
    saved elsewhere in the meantime. A plain dict (not loaded with
    load_settings) replaces the stored settings. Returns True if anything was
    written.

    When nothing changed, no write lock is taken, so saving unchanged
    settings never waits on (or blocks) other database work."""
    ensure_settings_tables(connection)
    changed = bool(_pending_writes(data, _read_flat(connection)))
    if changed:
        _begin(connection)
        writes = _pending_writes(data, _read_flat(connection))
        now = utc_now_iso()
        for path, value in writes:
            _write_path(connection, path, value, now)
        changed = bool(writes)
        if changed:
            _bump_version(connection, now)
    if isinstance(data, SettingsDict):
        fresh = _unflatten(_read_flat(connection))
        refresh_in_place(data, fresh)
        data.snapshot = copy.deepcopy(_flatten(data))
    return changed


def refresh_in_place(target, fresh):
    """Update `target` to match `fresh` without replacing nested dicts and
    lists, so code holding a reference to part of it sees the new values."""
    for key in [key for key in target if key not in fresh]:
        del target[key]
    for key, value in fresh.items():
        current = target.get(key, _MISSING)
        if isinstance(current, dict) and isinstance(value, dict):
            refresh_in_place(current, value)
        elif isinstance(current, list) and isinstance(value, list):
            current[:] = copy.deepcopy(value)
        else:
            target[key] = copy.deepcopy(value)
    return target


def mark_saved(data):
    """Treat the current contents of `data` as what is stored."""
    if isinstance(data, SettingsDict):
        data.snapshot = copy.deepcopy(_flatten(data))


def has_unsaved_changes(data):
    snapshot = getattr(data, "snapshot", None)
    return snapshot is not None and _flatten(data) != snapshot


def write_settings_copy(data, config_file):
    """Write the read-only config.json copy (atomically)."""
    if not config_file:
        return
    path = Path(config_file)
    payload = {COPY_NOTE_KEY: COPY_NOTE}
    payload.update(_strip_notes(data))
    text = json.dumps(payload, indent=4) + "\n"
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(prefix=".config-", suffix=".json", dir=str(path.parent))
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
        os.replace(temp_name, path)
    except OSError:
        try:
            os.unlink(temp_name)
        except (OSError, UnboundLocalError):
            pass


def replace_settings_from_file(connection, path):
    """Replace all stored settings with a JSON file (backup restore, CLI)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Settings file must contain a JSON object.")
    return save_settings(connection, _strip_notes(data))


def _main(argv):
    import argparse

    parser = argparse.ArgumentParser(description="Export or import Sana-Chan settings.")
    parser.add_argument("command", choices=("export", "import"))
    parser.add_argument("file", nargs="?", default="")
    parser.add_argument("--db", default=os.getenv("SDAC_DB_FILE", str(Path(__file__).resolve().parent / "sdac.db")))
    args = parser.parse_args(argv)

    from database_backend import connect_database

    connection = connect_database(Path(args.db), timeout=30)
    try:
        if args.command == "export":
            print(json.dumps(read_settings(connection), indent=4))
            return 0
        if not args.file:
            parser.error("import needs the settings file to read")
        changed = replace_settings_from_file(connection, args.file)
        connection.commit()
        print("Settings imported." if changed else "Settings already matched that file.")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    import sys

    raise SystemExit(_main(sys.argv[1:]))
