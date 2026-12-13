"""Problems the Discord bot runs into, kept so staff can see them on the
website's Bot health page (/admin/bot-health).

The bot records:

- "permission": Discord refused something because the bot lacks a
  permission (posting a submission, deleting a message, a command).
- "repost": a submission could not be posted to its channel for another
  reason (Discord error, file too large, channel gone).
- "rate_limit": Discord asked the bot to slow down (HTTP 429).
- "error": a command failed for another reason.

The same problem seen again within REPEAT_WINDOW_MINUTES only raises its
count, so a broken channel does not flood the list. Problems older than
KEEP_DAYS are removed. Staff can mark a problem fixed; it comes back as a new
entry if it happens again.
"""

import logging
from datetime import datetime, timedelta, timezone

from database_backend import once_per_database


KINDS = {
    "permission": "Missing permission",
    "repost": "Repost failed",
    "rate_limit": "Discord rate limit",
    "error": "Command error",
}
REPEAT_WINDOW_MINUTES = 10
KEEP_DAYS = 30
DETAIL_LIMIT = 600


def _now():
    return datetime.now(timezone.utc)


def _iso(moment):
    return moment.isoformat(timespec="seconds")


@once_per_database("bot_health")
def ensure_bot_health_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS bot_problems (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT DEFAULT '',
            channel_id TEXT DEFAULT '',
            kind TEXT NOT NULL,
            action TEXT DEFAULT '',
            details TEXT DEFAULT '',
            count INTEGER DEFAULT 1,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            resolved_at TEXT DEFAULT '',
            resolved_by TEXT DEFAULT ''
        )
    """)
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_bot_problems_last_seen ON bot_problems (last_seen)"
    )


def record_problem(connection, kind, *, guild_id="", channel_id="", action="", details="", now=None):
    """Store one problem, or count it again if the same one is still open
    and was seen within REPEAT_WINDOW_MINUTES."""
    kind = kind if kind in KINDS else "error"
    now = now or _now()
    stamp = _iso(now)
    guild_id = str(guild_id or "")
    channel_id = str(channel_id or "")
    action = str(action or "")[:80]
    details = " ".join(str(details or "").split())[:DETAIL_LIMIT]
    ensure_bot_health_schema(connection)
    recent = connection.execute(
        """
        SELECT id FROM bot_problems
        WHERE kind = ? AND guild_id = ? AND channel_id = ? AND action = ? AND details = ?
          AND resolved_at = '' AND last_seen >= ?
        ORDER BY id DESC LIMIT 1
        """,
        (kind, guild_id, channel_id, action, details, _iso(now - timedelta(minutes=REPEAT_WINDOW_MINUTES))),
    ).fetchone()
    if recent:
        connection.execute(
            "UPDATE bot_problems SET count = count + 1, last_seen = ? WHERE id = ?",
            (stamp, recent[0]),
        )
        return recent[0]
    connection.execute(
        "DELETE FROM bot_problems WHERE last_seen < ?",
        (_iso(now - timedelta(days=KEEP_DAYS)),),
    )
    cursor = connection.execute(
        """
        INSERT INTO bot_problems (guild_id, channel_id, kind, action, details, count, first_seen, last_seen)
        VALUES (?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (guild_id, channel_id, kind, action, details, stamp, stamp),
    )
    return cursor.lastrowid


def safe_record(database, kind, **fields):
    """record_problem for the bot: never lets a logging failure break the
    thing that was being done. `database` is a context manager factory."""
    try:
        with database() as connection:
            record_problem(connection, kind, **fields)
    except Exception as error:  # pragma: no cover - last-resort guard
        print(f"Could not record bot problem ({kind}): {error}", flush=True)


def resolve_problem(connection, problem_id, resolved_by, now=None):
    ensure_bot_health_schema(connection)
    connection.execute(
        "UPDATE bot_problems SET resolved_at = ?, resolved_by = ? WHERE id = ? AND resolved_at = ''",
        (_iso(now or _now()), str(resolved_by or "")[:80], int(problem_id)),
    )


def problem_rows(connection, guild_ids=None, include_resolved=False, limit=200):
    """Newest first. guild_ids limits the list to those servers (problems with
    no server, like global rate limits, are only shown when guild_ids is None)."""
    ensure_bot_health_schema(connection)
    clauses, params = [], []
    if not include_resolved:
        clauses.append("resolved_at = ''")
    if guild_ids is not None:
        ids = [str(item) for item in guild_ids]
        if not ids:
            return []
        clauses.append("guild_id IN (" + ",".join("?" for _ in ids) + ")")
        params.extend(ids)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = connection.execute(
        f"SELECT id, guild_id, channel_id, kind, action, details, count, first_seen, last_seen, resolved_at, resolved_by "
        f"FROM bot_problems {where} ORDER BY last_seen DESC, id DESC LIMIT ?",
        (*params, int(limit)),
    ).fetchall()
    keys = ("id", "guild_id", "channel_id", "kind", "action", "details", "count",
            "first_seen", "last_seen", "resolved_at", "resolved_by")
    return [dict(zip(keys, tuple(row))) for row in rows]


def summary(rows, now=None):
    """Open problem counts per kind, for the last day and the last week."""
    now = now or _now()
    day = _iso(now - timedelta(days=1))
    week = _iso(now - timedelta(days=7))
    result = {kind: {"day": 0, "week": 0} for kind in KINDS}
    for row in rows:
        if row["resolved_at"]:
            continue
        entry = result.setdefault(row["kind"], {"day": 0, "week": 0})
        if row["last_seen"] >= week:
            entry["week"] += int(row["count"] or 1)
        if row["last_seen"] >= day:
            entry["day"] += int(row["count"] or 1)
    return result


def classify_discord_error(error):
    """'permission' for Discord's 403 Forbidden, otherwise 'repost'."""
    status = getattr(error, "status", None)
    if status == 403 or type(error).__name__ == "Forbidden":
        return "permission"
    return "repost"


class RateLimitLogHandler(logging.Handler):
    """Watches discord.py's own log ("We are being rate limited ...") and
    records each rate limit as a problem."""

    def __init__(self, database):
        super().__init__(level=logging.WARNING)
        self.database = database

    def emit(self, record):
        try:
            message = record.getMessage()
        except Exception:
            return
        if "rate limit" not in message.lower():
            return
        safe_record(self.database, "rate_limit", action="discord", details=message)


def watch_discord_rate_limits(database):
    """Attach RateLimitLogHandler to discord.py's HTTP logger (once)."""
    logger = logging.getLogger("discord.http")
    if not any(isinstance(handler, RateLimitLogHandler) for handler in logger.handlers):
        logger.addHandler(RateLimitLogHandler(database))
    if logger.level == logging.NOTSET or logger.level > logging.WARNING:
        logger.setLevel(logging.WARNING)
