"""Moderator action log: moderators write down the actions they took (warnings,
timeouts, kicks, bans and so on), from Discord with ``/modlog`` or on the
website's Mod Actions page.

Both places use this module, so they share one table (``mod_actions``) and the
same check: before an action is saved, Sana looks for earlier actions of the
same kind on the same member in the same server, at any time. If there are
any, the moderator is shown them and asked to confirm before it is saved.
"""

from datetime import datetime, timezone

from database_backend import once_per_database

# key, label, past-tense verb used in sentences
ACTION_TYPES = (
    ("warning", "Warning", "warned"),
    ("timeout", "Timeout", "timed out"),
    ("kick", "Kick", "kicked"),
    ("ban", "Ban", "banned"),
    ("unban", "Unban", "unbanned"),
    ("timeout_removed", "Timeout removed", "had a timeout removed"),
    ("note", "Note", "given a note"),
)
ACTION_LABELS = {key: label for key, label, _verb in ACTION_TYPES}
ACTION_VERBS = {key: verb for key, _label, verb in ACTION_TYPES}
# Actions where a length makes sense (shown as an optional field).
ACTIONS_WITH_LENGTH = ("timeout", "ban")
# A note is only a remark, so a second note never needs a warning.
NOT_CHECKED_FOR_REPEATS = ("note",)

MAX_REASON = 1000
MAX_NAME = 100
MAX_LENGTH_TEXT = 60
SOURCES = ("discord", "website")


def action_label(action_type):
    return ACTION_LABELS.get(action_type, str(action_type or "").replace("_", " ").title())


def clean_action_type(value):
    value = str(value or "").strip().casefold()
    return value if value in ACTION_LABELS else ""


def clean_user_id(value):
    """A Discord user ID as text, or "" when it isn't one."""
    value = str(value or "").strip()
    if value.startswith("<@") and value.endswith(">"):
        value = value[2:-1].lstrip("!")
    return value if value.isdigit() and 15 <= len(value) <= 21 else ""


def clip(value, limit, one_line=True):
    text = " ".join(str(value or "").split()) if one_line else str(value or "").strip()
    return text[:limit]


@once_per_database("mod_actions")
def ensure_mod_actions_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS mod_actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            target_name TEXT NOT NULL DEFAULT '',
            action_type TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            length_text TEXT NOT NULL DEFAULT '',
            moderator_id TEXT NOT NULL DEFAULT '',
            moderator_name TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'discord',
            confirmed_repeat INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_mod_actions_target
        ON mod_actions (guild_id, target_id, action_type)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_mod_actions_guild_created
        ON mod_actions (guild_id, created_at, id)
    """)


def earlier_actions(connection, guild_id, target_id, action_type):
    """Earlier actions of this kind on this member in this server, newest first.
    Empty for kinds that are never checked for repeats (notes)."""
    ensure_mod_actions_schema(connection)
    if action_type in NOT_CHECKED_FOR_REPEATS:
        return []
    rows = connection.execute(
        "SELECT * FROM mod_actions WHERE guild_id = ? AND target_id = ? AND action_type = ? "
        "ORDER BY created_at DESC, id DESC",
        (str(guild_id), str(target_id), action_type),
    ).fetchall()
    return [dict(row) for row in rows]


def record_action(
    connection, guild_id, target_id, action_type, *, target_name="", reason="",
    length_text="", moderator_id="", moderator_name="", source="discord",
    confirmed_repeat=False, created_at=None,
):
    """Save one action. Returns the saved row as a dict.

    Callers check earlier_actions() first and pass confirmed_repeat=True once
    the moderator has said yes to the warning."""
    ensure_mod_actions_schema(connection)
    action_type = clean_action_type(action_type)
    target_id = clean_user_id(target_id)
    if not action_type:
        raise ValueError("Choose what kind of action it was.")
    if not target_id:
        raise ValueError("That isn't a Discord user ID.")
    row = {
        "guild_id": str(guild_id),
        "target_id": target_id,
        "target_name": clip(target_name, MAX_NAME),
        "action_type": action_type,
        "reason": clip(reason, MAX_REASON, one_line=False),
        "length_text": clip(length_text, MAX_LENGTH_TEXT) if action_type in ACTIONS_WITH_LENGTH else "",
        "moderator_id": str(moderator_id or ""),
        "moderator_name": clip(moderator_name, MAX_NAME),
        "source": source if source in SOURCES else "discord",
        "confirmed_repeat": 1 if confirmed_repeat else 0,
        "created_at": created_at or datetime.now(timezone.utc).isoformat(),
    }
    columns = ", ".join(row)
    placeholders = ", ".join("?" for _ in row)
    connection.execute(f"INSERT INTO mod_actions ({columns}) VALUES ({placeholders})", tuple(row.values()))
    return row


def list_actions(connection, guild_ids, *, guild_id="", target="", action_type="", limit=100):
    """Logged actions in these servers, newest first. `target` matches a user ID
    exactly or part of a name."""
    ensure_mod_actions_schema(connection)
    guild_ids = [str(value) for value in guild_ids if str(value)]
    if guild_id:
        guild_ids = [value for value in guild_ids if value == str(guild_id)]
    if not guild_ids:
        return []
    where = [f"guild_id IN ({', '.join('?' for _ in guild_ids)})"]
    parameters = list(guild_ids)
    if action_type:
        where.append("action_type = ?")
        parameters.append(action_type)
    target = str(target or "").strip()
    if target:
        where.append("(target_id = ? OR lower(target_name) LIKE ?)")
        parameters.extend([target, f"%{target.casefold()}%"])
    rows = connection.execute(
        f"SELECT * FROM mod_actions WHERE {' AND '.join(where)} ORDER BY created_at DESC, id DESC LIMIT ?",
        (*parameters, int(limit)),
    ).fetchall()
    return [dict(row) for row in rows]


def known_members(connection, guild_ids, limit=300):
    """(user ID, latest name) pairs for members who already have actions logged,
    so the website form can suggest them."""
    ensure_mod_actions_schema(connection)
    guild_ids = [str(value) for value in guild_ids if str(value)]
    if not guild_ids:
        return []
    rows = connection.execute(
        f"SELECT target_id, target_name, MAX(created_at) AS last_at FROM mod_actions "
        f"WHERE guild_id IN ({', '.join('?' for _ in guild_ids)}) AND target_name != '' "
        "GROUP BY target_id, target_name ORDER BY last_at DESC LIMIT ?",
        (*guild_ids, int(limit)),
    ).fetchall()
    seen, members = set(), []
    for row in rows:
        if row["target_id"] not in seen:
            seen.add(row["target_id"])
            members.append((row["target_id"], row["target_name"]))
    return members


def format_when(value):
    try:
        moment = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return str(value or "")
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def describe_action(row):
    """One line about a logged action, e.g. 'Timeout (1 day) by Baytae on 2026-12-01 10:00 UTC: spam'."""
    text = action_label(row.get("action_type"))
    if row.get("length_text"):
        text += f" ({row['length_text']})"
    if row.get("moderator_name"):
        text += f" by {row['moderator_name']}"
    text += f" on {format_when(row.get('created_at'))}"
    if row.get("reason"):
        reason = clip(row["reason"], 200)
        text += f": {reason}" + ("…" if len(reason) < len(" ".join(str(row["reason"]).split())) else "")
    return text


def repeat_warning(action_type, target_name, earlier, shown=5):
    """The warning shown before saving a repeat action: a heading and lines."""
    count = len(earlier)
    who = target_name or "This member"
    times = "once" if count == 1 else "twice" if count == 2 else f"{count} times"
    heading = f"{who} has already been {ACTION_VERBS.get(action_type, 'given this action')} {times}."
    lines = [describe_action(row) for row in earlier[:shown]]
    if count > shown:
        lines.append(f"…and {count - shown} more.")
    return heading, lines
