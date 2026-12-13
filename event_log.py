"""Discord server event log for Sana (message, member, moderation and server changes).

The bot registers listeners with ``register_event_log_listeners``. Every event is
saved in the ``discord_event_log`` table, pruned after ``audit_retention_days``,
shown on the admin dashboard's Event Log page and, when a server has set one with
``/eventlog``, posted to that server's log channel.

Who did it (moderator, reason) comes from Discord's audit log, which needs the
bot's View Audit Log permission. Without it the event is still recorded, with an
unknown actor.
"""

import asyncio
import csv
import io
from datetime import datetime, timedelta, timezone

from database_backend import once_per_database

EVENT_LOG_CONFIG_KEY = "event_log_channel"
MAX_TEXT_LENGTH = 4000
AUDIT_LOOKUP_SECONDS = 20
AUDIT_RETRY_DELAYS = (1.5, 3.0, 5.0)

EVENT_LABELS = {
    "message_edit": "Message edited",
    "message_delete": "Message deleted",
    "message_bulk_delete": "Messages bulk deleted",
    "member_join": "Member joined",
    "member_leave": "Member left",
    "member_kick": "Member kicked",
    "member_ban": "Member banned",
    "member_unban": "Member unbanned",
    "member_timeout": "Member timed out",
    "member_timeout_removed": "Timeout removed",
    "member_nickname": "Nickname changed",
    "member_roles": "Member roles changed",
    "channel_create": "Channel created",
    "channel_delete": "Channel deleted",
    "channel_update": "Channel updated",
    "role_create": "Role created",
    "role_delete": "Role deleted",
    "role_update": "Role updated",
    "invite_create": "Invite created",
    "invite_delete": "Invite deleted",
}

EVENT_GROUPS = {
    "messages": ("message_edit", "message_delete", "message_bulk_delete"),
    "members": ("member_join", "member_leave", "member_nickname", "member_roles"),
    "moderation": (
        "member_kick", "member_ban", "member_unban",
        "member_timeout", "member_timeout_removed",
    ),
    "server": (
        "channel_create", "channel_delete", "channel_update",
        "role_create", "role_delete", "role_update",
        "invite_create", "invite_delete",
    ),
}

EVENT_COLORS = {
    "messages": 0x7C9CFF,
    "members": 0x4CAF7A,
    "moderation": 0xE0564F,
    "server": 0xE0A84F,
}

EVENT_COLUMNS = (
    "id", "guild_id", "event_type", "channel_id", "channel_name",
    "target_id", "target_name", "actor_id", "actor_name", "message_id",
    "before_text", "after_text", "reason", "details", "created_at",
)

CSV_COLUMNS = (
    "created_at", "guild_id", "event_type", "event_label", "channel_id",
    "channel_name", "target_id", "target_name", "actor_id", "actor_name",
    "message_id", "before_text", "after_text", "reason", "details",
)

MEMBERS_INTENT_WARNING = (
    "WARNING: Discord has not allowed the Server Members intent for this bot. "
    "Sana is running without it, so joins, leaves, kicks, nickname, role and "
    "timeout changes will not be recorded in the event log. Turn on "
    "'Server Members Intent' under Bot > Privileged Gateway Intents in the "
    "Discord Developer Portal, then restart Sana."
)


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def event_group(event_type):
    for group, members in EVENT_GROUPS.items():
        if event_type in members:
            return group
    return "server"


def event_label(event_type):
    return EVENT_LABELS.get(event_type, (event_type or "event").replace("_", " ").capitalize())


def clip(value, limit=MAX_TEXT_LENGTH):
    if value is None:
        return ""
    text = str(value)
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


@once_per_database("event_log")
def ensure_event_log_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS discord_event_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            channel_id TEXT NOT NULL DEFAULT '',
            channel_name TEXT NOT NULL DEFAULT '',
            target_id TEXT NOT NULL DEFAULT '',
            target_name TEXT NOT NULL DEFAULT '',
            actor_id TEXT NOT NULL DEFAULT '',
            actor_name TEXT NOT NULL DEFAULT '',
            message_id TEXT NOT NULL DEFAULT '',
            before_text TEXT NOT NULL DEFAULT '',
            after_text TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_discord_event_log_guild_created
        ON discord_event_log (guild_id, created_at, id)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_discord_event_log_type
        ON discord_event_log (event_type, guild_id)
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_discord_event_log_created
        ON discord_event_log (created_at)
    """)


def record_event(connection, guild_id, event_type, *, channel_id="", channel_name="",
                 target_id="", target_name="", actor_id="", actor_name="",
                 message_id="", before_text="", after_text="", reason="",
                 details="", created_at=None):
    """Insert one event row and return it as a dict."""
    row = {
        "guild_id": str(guild_id),
        "event_type": event_type,
        "channel_id": str(channel_id or ""),
        "channel_name": clip(channel_name, 200),
        "target_id": str(target_id or ""),
        "target_name": clip(target_name, 200),
        "actor_id": str(actor_id or ""),
        "actor_name": clip(actor_name, 200),
        "message_id": str(message_id or ""),
        "before_text": clip(before_text),
        "after_text": clip(after_text),
        "reason": clip(reason, 1000),
        "details": clip(details),
        "created_at": created_at or utc_now_iso(),
    }
    columns = list(row)
    connection.execute(
        f"INSERT INTO discord_event_log ({', '.join(columns)}) "
        f"VALUES ({', '.join('?' for _ in columns)})",
        [row[column] for column in columns],
    )
    return row


def prune_event_log(connection, retention_days, now=None):
    """Delete events older than retention_days. 0 or less keeps everything."""
    try:
        days = int(retention_days or 0)
    except (TypeError, ValueError):
        days = 0
    if days <= 0:
        return 0
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=days)).isoformat()
    cursor = connection.execute(
        "DELETE FROM discord_event_log WHERE created_at < ?",
        (cutoff,),
    )
    return cursor.rowcount or 0


def build_event_filters(*, guild_ids=None, guild_id="", event_type="", group="",
                        groups=(), search="", actor="", target="", channel="",
                        date_from="", date_to="", role="", role_change=""):
    """Return (where_sql, parameters) for the event-log page and CSV export.

    guild_ids limits results to the servers the viewer may see; an empty list
    matches nothing, None means no limit. groups is any mix of EVENT_GROUPS
    keys (for example messages + members + server, but not moderation); group
    is the older single-category form and is added to groups. No categories
    means all of them.

    role finds member role changes naming that role (any part of the name, any
    case). role_change narrows it to "added" or "removed"; without it, roles
    being created, renamed or deleted with that name are found too.
    """
    where = []
    parameters = []
    if guild_ids is not None:
        allowed = [str(item) for item in guild_ids]
        if not allowed:
            return " WHERE 1 = 0", []
        where.append(f"guild_id IN ({', '.join('?' for _ in allowed)})")
        parameters.extend(allowed)
    if guild_id:
        where.append("guild_id = ?")
        parameters.append(str(guild_id))
    selected_groups = [key for key in EVENT_GROUPS if key in set(groups or ()) | {group}]
    if event_type:
        where.append("event_type = ?")
        parameters.append(event_type)
    elif selected_groups and len(selected_groups) < len(EVENT_GROUPS):
        types = [item for key in selected_groups for item in EVENT_GROUPS[key]]
        where.append(f"event_type IN ({', '.join('?' for _ in types)})")
        parameters.extend(types)
    if search:
        like = f"%{search}%"
        where.append(
            "(before_text LIKE ? OR after_text LIKE ? OR details LIKE ? "
            "OR reason LIKE ? OR target_name LIKE ? OR actor_name LIKE ? "
            "OR channel_name LIKE ? OR target_id LIKE ? OR actor_id LIKE ? "
            "OR message_id LIKE ?)"
        )
        parameters.extend([like] * 10)
    if actor:
        like = f"%{actor}%"
        where.append("(actor_id LIKE ? OR actor_name LIKE ?)")
        parameters.extend([like, like])
    if target:
        like = f"%{target}%"
        where.append("(target_id LIKE ? OR target_name LIKE ?)")
        parameters.extend([like, like])
    if role:
        needle = role.lower()
        # details reads "Added: a, b; Removed: c, d" (either part may be missing).
        added_part = (
            "CASE WHEN instr(details, '; Removed: ') > 0 "
            "THEN substr(details, 1, instr(details, '; Removed: ')) ELSE details END"
        )
        added = f"(details LIKE 'Added: %' AND instr(lower({added_part}), ?) > 0)"
        removed = (
            "(instr(details, 'Removed: ') > 0 "
            "AND instr(lower(substr(details, instr(details, 'Removed: '))), ?) > 0)"
        )
        if role_change == "added":
            where.append(f"(event_type = 'member_roles' AND {added})")
            parameters.append(needle)
        elif role_change == "removed":
            where.append(f"(event_type = 'member_roles' AND {removed})")
            parameters.append(needle)
        else:
            where.append(
                f"((event_type = 'member_roles' AND ({added} OR {removed})) "
                "OR (event_type IN ('role_create', 'role_update', 'role_delete') "
                "AND (instr(lower(target_name), ?) > 0 OR instr(lower(before_text), ?) > 0 "
                "OR instr(lower(after_text), ?) > 0)))"
            )
            parameters.extend([needle] * 5)
    if channel:
        like = f"%{channel}%"
        where.append("(channel_id LIKE ? OR channel_name LIKE ?)")
        parameters.extend([like, like])
    if date_from:
        where.append("created_at >= ?")
        parameters.append(f"{date_from}T00:00:00")
    if date_to:
        try:
            next_day = (datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        except ValueError:
            next_day = ""
        if next_day:
            where.append("created_at < ?")
            parameters.append(f"{next_day}T00:00:00")
    return (" WHERE " + " AND ".join(where)) if where else "", parameters


# Sort choices for the event-log page: key -> (label, ORDER BY). Names sort
# A to Z with blanks last, newest first within each person.
SORT_ORDERS = {
    "newest": ("Newest first", "created_at DESC, id DESC"),
    "oldest": ("Oldest first", "created_at ASC, id ASC"),
    "actor": ("Who did it (A to Z)",
              "actor_name = '' ASC, actor_name COLLATE NOCASE ASC, actor_id ASC, created_at DESC, id DESC"),
    "target": ("Who was affected (A to Z)",
               "target_name = '' ASC, target_name COLLATE NOCASE ASC, target_id ASC, created_at DESC, id DESC"),
}


def order_by(sort):
    return SORT_ORDERS.get(sort, SORT_ORDERS["newest"])[1]


def query_events(connection, where_sql, parameters, *, page=1, page_size=25, sort="newest"):
    total = connection.execute(
        f"SELECT COUNT(*) FROM discord_event_log{where_sql}", parameters,
    ).fetchone()[0]
    total_pages = max(1, -(-total // page_size))
    page = min(max(1, int(page)), total_pages)
    rows = connection.execute(
        f"SELECT * FROM discord_event_log{where_sql} "
        f"ORDER BY {order_by(sort)} LIMIT ? OFFSET ?",
        list(parameters) + [page_size, (page - 1) * page_size],
    ).fetchall()
    return [dict(row) for row in rows], total, page, total_pages


def iter_all_events(connection, where_sql, parameters, batch_size=1000, sort="newest"):
    offset = 0
    while True:
        rows = connection.execute(
            f"SELECT * FROM discord_event_log{where_sql} "
            f"ORDER BY {order_by(sort)} LIMIT ? OFFSET ?",
            list(parameters) + [batch_size, offset],
        ).fetchall()
        if not rows:
            return
        for row in rows:
            yield dict(row)
        offset += batch_size


def roles_in_events(connection, where_sql, parameters, scan=5000):
    """Role names that were added or removed in the newest `scan` role changes,
    for the Role filter's suggestions, most often changed first."""
    extra = "event_type = 'member_roles' AND details != ''"
    where = f"{where_sql} AND {extra}" if where_sql else f" WHERE {extra}"
    counts = {}
    for row in connection.execute(
        f"SELECT details FROM discord_event_log{where} ORDER BY created_at DESC LIMIT ?",
        list(parameters) + [scan],
    ):
        for part in str(row["details"]).split("; "):
            for prefix in ("Added: ", "Removed: "):
                if part.startswith(prefix):
                    for name in part[len(prefix):].split(", "):
                        name = name.strip()
                        if name:
                            counts[name] = counts.get(name, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0].lower()))


def people_in_events(connection, where_sql, parameters, column, limit=300):
    """Distinct names in actor_name or target_name for the filter suggestions,
    with how many events each has, busiest first."""
    if column not in {"actor_name", "target_name"}:
        raise ValueError(column)
    extra = f"{column} != ''"
    where = f"{where_sql} AND {extra}" if where_sql else f" WHERE {extra}"
    found = connection.execute(
        f"SELECT {column} AS name, COUNT(*) AS events FROM discord_event_log{where} "
        f"GROUP BY {column} ORDER BY events DESC, {column} COLLATE NOCASE LIMIT ?",
        list(parameters) + [limit],
    ).fetchall()
    return [(row["name"], row["events"]) for row in found]


def csv_safe(value):
    """Stop spreadsheet apps from running cell text as a formula."""
    text = "" if value is None else str(value)
    if text and text[0] in "=+-@\t\r":
        return "'" + text
    return text


def events_to_csv(rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        values = dict(row)
        values["event_label"] = event_label(values.get("event_type"))
        writer.writerow([csv_safe(values.get(column, "")) for column in CSV_COLUMNS])
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Discord side
# ---------------------------------------------------------------------------

def display_user(user):
    if user is None:
        return ""
    name = getattr(user, "name", "") or ""
    discriminator = getattr(user, "discriminator", "0") or "0"
    if discriminator not in {"0", "0000"}:
        name = f"{name}#{discriminator}"
    global_name = getattr(user, "global_name", None)
    if global_name and global_name != name:
        return f"{global_name} ({name})"
    return name


def describe_attachments(message):
    attachments = getattr(message, "attachments", None) or []
    if not attachments:
        return ""
    names = ", ".join(getattr(item, "filename", "file") for item in attachments[:10])
    return f"Attachments: {names}"


def describe_overwrite_change(before, after):
    try:
        if before.overwrites != after.overwrites:
            return "permission overrides changed"
    except Exception:
        pass
    return ""


def describe_channel_changes(before, after):
    changes = []
    for attribute, label in (
        ("name", "name"),
        ("topic", "topic"),
        ("nsfw", "NSFW"),
        ("slowmode_delay", "slowmode"),
        ("bitrate", "bitrate"),
        ("user_limit", "user limit"),
    ):
        old = getattr(before, attribute, None)
        new = getattr(after, attribute, None)
        if old != new:
            changes.append((label, old, new))
    old_category = getattr(getattr(before, "category", None), "name", None)
    new_category = getattr(getattr(after, "category", None), "name", None)
    if old_category != new_category:
        changes.append(("category", old_category, new_category))
    overwrite_note = describe_overwrite_change(before, after)
    return changes, overwrite_note


def describe_role_changes(before, after):
    changes = []
    for attribute, label in (
        ("name", "name"),
        ("hoist", "shown separately"),
        ("mentionable", "mentionable"),
    ):
        old = getattr(before, attribute, None)
        new = getattr(after, attribute, None)
        if old != new:
            changes.append((label, old, new))
    old_color = str(getattr(before, "color", ""))
    new_color = str(getattr(after, "color", ""))
    if old_color != new_color:
        changes.append(("color", old_color, new_color))
    old_permissions = getattr(getattr(before, "permissions", None), "value", None)
    new_permissions = getattr(getattr(after, "permissions", None), "value", None)
    if old_permissions != new_permissions and before is not None:
        added, removed = permission_difference(before.permissions, after.permissions)
        detail = []
        if added:
            detail.append("+" + ", +".join(added))
        if removed:
            detail.append("-" + ", -".join(removed))
        changes.append(("permissions", "", " ".join(detail) or "changed"))
    return changes


def permission_difference(before, after):
    added, removed = [], []
    try:
        for (name, old_value), (_, new_value) in zip(iter(before), iter(after)):
            if old_value != new_value:
                (added if new_value else removed).append(name)
    except Exception:
        pass
    return added, removed


def changes_as_text(changes):
    before_lines = [f"{label}: {old}" for label, old, _ in changes if old not in (None, "")]
    after_lines = [f"{label}: {new}" for label, _, new in changes if new not in (None, "")]
    return "\n".join(before_lines), "\n".join(after_lines)


class EventLogger:
    """Records Discord events. deps keys:

    database: context manager returning a DB connection (commits on exit)
    get_guild_config: callable(guild_id, create=False) -> dict or None
    capture_exception: optional callable(error)
    """

    def __init__(self, bot, deps):
        self.bot = bot
        self.deps = deps
        self.members_intent = bool(getattr(bot.intents, "members", False))

    # -- helpers ---------------------------------------------------------

    def log_error(self, error, where):
        print(f"Event log error in {where}: {error}", flush=True)
        capture = self.deps.get("capture_exception")
        if capture:
            try:
                capture(error)
            except Exception:
                pass

    def log_channel_id(self, guild_id):
        try:
            guild_config = self.deps["get_guild_config"](guild_id, create=False) or {}
        except TypeError:
            guild_config = self.deps["get_guild_config"](guild_id) or {}
        value = guild_config.get(EVENT_LOG_CONFIG_KEY)
        return str(value) if value else ""

    def is_log_channel(self, guild_id, channel_id):
        log_channel = self.log_channel_id(guild_id)
        return bool(log_channel) and log_channel == str(channel_id)

    async def find_audit_entry(self, guild, action_name, target_id, *, seconds=AUDIT_LOOKUP_SECONDS, retry=True):
        """Find the most recent audit-log entry for target_id. Returns (user, reason) or (None, "").

        Discord often sends the change itself a moment before it writes the
        audit-log entry, so when nothing matches yet the lookup tries again after
        each of AUDIT_RETRY_DELAYS (unless retry is False)."""
        import discord

        action = getattr(discord.AuditLogAction, action_name, None)
        if guild is None or action is None:
            return None, ""
        me = getattr(guild, "me", None)
        permissions = getattr(me, "guild_permissions", None)
        if permissions is not None and not permissions.view_audit_log:
            self.note_missing_audit_permission(guild)
            return None, ""
        delays = AUDIT_RETRY_DELAYS if retry else ()
        for attempt in range(len(delays) + 1):
            if attempt:
                await asyncio.sleep(delays[attempt - 1])
            cutoff = datetime.now(timezone.utc) - timedelta(seconds=seconds)
            try:
                async for entry in guild.audit_logs(limit=6, action=action):
                    if entry.created_at < cutoff:
                        break
                    entry_target = getattr(entry, "target", None)
                    if target_id is None or str(getattr(entry_target, "id", "")) == str(target_id):
                        return entry.user, entry.reason or ""
            except discord.Forbidden:
                self.note_missing_audit_permission(guild)
                return None, ""
            except discord.HTTPException:
                return None, ""
            except Exception as error:
                self.log_error(error, "audit lookup")
                return None, ""
        return None, ""

    def note_missing_audit_permission(self, guild):
        """Show the missing View Audit Log permission on the Bot Health page."""
        try:
            from sana_bot_health import safe_record

            safe_record(
                self.deps["database"], "permission",
                guild_id=str(getattr(guild, "id", "")),
                action="read the audit log",
                details="Sana-Chan needs the View Audit Log permission to show who made each change in the event log.",
            )
        except Exception as error:
            self.log_error(error, "noting missing audit permission")

    def service_enabled(self, guild_id):
        """The server's "Event log" switch on the website's Services page."""
        try:
            guild_config = self.deps["get_guild_config"](guild_id, create=False) or {}
        except TypeError:
            guild_config = self.deps["get_guild_config"](guild_id) or {}
        if guild_config.get("bot_access_disabled"):
            return False
        return bool((guild_config.get("features") or {}).get("event_log", True))

    async def save(self, guild, event_type, **fields):
        if guild is None or not self.service_enabled(guild.id):
            return None
        try:
            with self.deps["database"]() as connection:
                ensure_event_log_schema(connection)
                row = record_event(connection, guild.id, event_type, **fields)
        except Exception as error:
            self.log_error(error, f"saving {event_type}")
            return None
        await self.post_to_log_channel(guild, row)
        await self.send_alerts(guild, row)
        return row

    async def send_alerts(self, guild, row):
        """DM moderators who opted in to this kind of event (see mod_alerts.py)."""
        from mod_alerts import send_mod_alerts

        try:
            await send_mod_alerts(guild, row, self.deps["database"], log_error=self.log_error)
        except Exception as error:
            self.log_error(error, "sending moderator alerts")

    async def post_to_log_channel(self, guild, row):
        channel_id = self.log_channel_id(guild.id)
        if not channel_id:
            return
        import discord

        channel = guild.get_channel(int(channel_id)) if channel_id.isdigit() else None
        if channel is None:
            return
        me = getattr(guild, "me", None)
        if me is not None:
            permissions = channel.permissions_for(me)
            if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
                return
        try:
            await channel.send(embed=build_event_embed(discord, row), allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as error:
            self.log_error(error, "posting to log channel")

    # -- message events ----------------------------------------------------

    async def on_raw_message_edit(self, payload):
        if payload.guild_id is None:
            return
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None or self.is_log_channel(guild.id, payload.channel_id):
            return
        data = payload.data or {}
        author = data.get("author") or {}
        if author.get("bot"):
            return
        if "content" not in data:
            return  # embed-only updates (link previews) are not edits
        before = payload.cached_message
        before_text = before.content if before is not None else ""
        after_text = data.get("content") or ""
        if before is not None and before_text == after_text:
            return
        channel = guild.get_channel_or_thread(payload.channel_id)
        await self.save(
            guild, "message_edit",
            channel_id=payload.channel_id,
            channel_name=getattr(channel, "name", ""),
            target_id=author.get("id", ""),
            target_name=author.get("global_name") or author.get("username", ""),
            actor_id=author.get("id", ""),
            actor_name=author.get("global_name") or author.get("username", ""),
            message_id=payload.message_id,
            before_text=before_text if before is not None else "",
            after_text=after_text,
            details="" if before is not None else "Original text was not in Sana's message cache.",
        )

    async def on_raw_message_delete(self, payload):
        if payload.guild_id is None:
            return
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None or self.is_log_channel(guild.id, payload.channel_id):
            return
        message = payload.cached_message
        if message is not None and message.author.bot:
            return
        channel = guild.get_channel_or_thread(payload.channel_id)
        author = message.author if message is not None else None
        actor, reason = None, ""
        if author is not None:
            actor, reason = await self.find_audit_entry(guild, "message_delete", author.id, seconds=60, retry=False)
        details = []
        if message is None:
            details.append("Message was not in Sana's message cache; content unknown.")
        else:
            attachments = describe_attachments(message)
            if attachments:
                details.append(attachments)
        await self.save(
            guild, "message_delete",
            channel_id=payload.channel_id,
            channel_name=getattr(channel, "name", ""),
            target_id=getattr(author, "id", ""),
            target_name=display_user(author),
            actor_id=getattr(actor, "id", "") if actor else getattr(author, "id", ""),
            actor_name=display_user(actor) if actor else display_user(author),
            message_id=payload.message_id,
            before_text=message.content if message is not None else "",
            reason=reason,
            details=" ".join(details),
        )

    async def on_raw_bulk_message_delete(self, payload):
        if payload.guild_id is None:
            return
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None or self.is_log_channel(guild.id, payload.channel_id):
            return
        channel = guild.get_channel_or_thread(payload.channel_id)
        cached = sorted(payload.cached_messages or [], key=lambda item: item.created_at)
        lines = [
            f"[{message.created_at:%Y-%m-%d %H:%M}] {display_user(message.author)}: {message.content}"
            for message in cached
            if not message.author.bot
        ]
        actor, reason = await self.find_audit_entry(guild, "message_bulk_delete", payload.channel_id, seconds=60)
        await self.save(
            guild, "message_bulk_delete",
            channel_id=payload.channel_id,
            channel_name=getattr(channel, "name", ""),
            actor_id=getattr(actor, "id", ""),
            actor_name=display_user(actor),
            before_text="\n".join(lines),
            reason=reason,
            details=(
                f"{len(payload.message_ids)} message(s) deleted; "
                f"{len(cached)} were in Sana's cache."
            ),
        )

    # -- member events -----------------------------------------------------

    async def on_member_join(self, member):
        created = getattr(member, "created_at", None)
        details = f"Account created {created:%Y-%m-%d}." if created else ""
        await self.save(
            member.guild, "member_join",
            target_id=member.id, target_name=display_user(member),
            details=details,
        )

    async def on_member_remove(self, member):
        guild = member.guild
        actor, reason = await self.find_audit_entry(guild, "kick", member.id)
        if actor is not None:
            await self.save(
                guild, "member_kick",
                target_id=member.id, target_name=display_user(member),
                actor_id=actor.id, actor_name=display_user(actor), reason=reason,
            )
            return
        banned_by, _ = await self.find_audit_entry(guild, "ban", member.id)
        if banned_by is not None:
            return  # on_member_ban records it
        roles = [role.name for role in getattr(member, "roles", [])[1:]]
        await self.save(
            guild, "member_leave",
            target_id=member.id, target_name=display_user(member),
            details=("Roles: " + ", ".join(roles)) if roles else "",
        )

    async def on_member_ban(self, guild, user):
        actor, reason = await self.find_audit_entry(guild, "ban", user.id)
        await self.save(
            guild, "member_ban",
            target_id=user.id, target_name=display_user(user),
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            reason=reason,
        )

    async def on_member_unban(self, guild, user):
        actor, reason = await self.find_audit_entry(guild, "unban", user.id)
        await self.save(
            guild, "member_unban",
            target_id=user.id, target_name=display_user(user),
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            reason=reason,
        )

    async def on_member_update(self, before, after):
        guild = after.guild
        if before.nick != after.nick:
            actor, reason = await self.find_audit_entry(guild, "member_update", after.id)
            await self.save(
                guild, "member_nickname",
                target_id=after.id, target_name=display_user(after),
                actor_id=getattr(actor, "id", "") or after.id,
                actor_name=display_user(actor) if actor else display_user(after),
                before_text=before.nick or "", after_text=after.nick or "",
                reason=reason,
            )
        before_timeout = getattr(before, "timed_out_until", None)
        after_timeout = getattr(after, "timed_out_until", None)
        if before_timeout != after_timeout:
            now = datetime.now(timezone.utc)
            active = after_timeout is not None and after_timeout > now
            was_active = before_timeout is not None and before_timeout > now
            if active or was_active:
                actor, reason = await self.find_audit_entry(guild, "member_update", after.id)
                await self.save(
                    guild, "member_timeout" if active else "member_timeout_removed",
                    target_id=after.id, target_name=display_user(after),
                    actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
                    before_text=before_timeout.isoformat() if before_timeout else "",
                    after_text=after_timeout.isoformat() if active else "",
                    reason=reason,
                    details=f"Timed out until {after_timeout:%Y-%m-%d %H:%M} UTC." if active else "",
                )
        before_roles = {role.id: role for role in before.roles}
        after_roles = {role.id: role for role in after.roles}
        if set(before_roles) != set(after_roles):
            added = [after_roles[key].name for key in after_roles if key not in before_roles]
            removed = [before_roles[key].name for key in before_roles if key not in after_roles]
            actor, reason = await self.find_audit_entry(guild, "member_role_update", after.id)
            parts = []
            if added:
                parts.append("Added: " + ", ".join(added))
            if removed:
                parts.append("Removed: " + ", ".join(removed))
            await self.save(
                guild, "member_roles",
                target_id=after.id, target_name=display_user(after),
                actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
                before_text=", ".join(role.name for role in before.roles[1:]),
                after_text=", ".join(role.name for role in after.roles[1:]),
                reason=reason,
                details="; ".join(parts),
            )

    # -- server structure --------------------------------------------------

    async def on_guild_channel_create(self, channel):
        actor, reason = await self.find_audit_entry(channel.guild, "channel_create", channel.id)
        await self.save(
            channel.guild, "channel_create",
            channel_id=channel.id, channel_name=channel.name,
            target_id=channel.id, target_name=channel.name,
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            reason=reason, details=f"Type: {getattr(channel, 'type', '')}",
        )

    async def on_guild_channel_delete(self, channel):
        actor, reason = await self.find_audit_entry(channel.guild, "channel_delete", channel.id)
        await self.save(
            channel.guild, "channel_delete",
            channel_id=channel.id, channel_name=channel.name,
            target_id=channel.id, target_name=channel.name,
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            reason=reason, details=f"Type: {getattr(channel, 'type', '')}",
        )

    async def on_guild_channel_update(self, before, after):
        changes, overwrite_note = describe_channel_changes(before, after)
        if not changes and not overwrite_note:
            return
        action = "overwrite_update" if overwrite_note and not changes else "channel_update"
        actor, reason = await self.find_audit_entry(after.guild, action, after.id)
        before_text, after_text = changes_as_text(changes)
        await self.save(
            after.guild, "channel_update",
            channel_id=after.id, channel_name=after.name,
            target_id=after.id, target_name=after.name,
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            before_text=before_text, after_text=after_text,
            reason=reason, details=overwrite_note,
        )

    async def on_guild_role_create(self, role):
        actor, reason = await self.find_audit_entry(role.guild, "role_create", role.id)
        await self.save(
            role.guild, "role_create",
            target_id=role.id, target_name=role.name,
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            reason=reason,
        )

    async def on_guild_role_delete(self, role):
        actor, reason = await self.find_audit_entry(role.guild, "role_delete", role.id)
        await self.save(
            role.guild, "role_delete",
            target_id=role.id, target_name=role.name,
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            reason=reason,
        )

    async def on_guild_role_update(self, before, after):
        changes = describe_role_changes(before, after)
        if not changes:
            return  # position-only shifts happen whenever another role moves
        actor, reason = await self.find_audit_entry(after.guild, "role_update", after.id)
        before_text, after_text = changes_as_text(changes)
        await self.save(
            after.guild, "role_update",
            target_id=after.id, target_name=after.name,
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            before_text=before_text, after_text=after_text, reason=reason,
        )

    async def on_invite_create(self, invite):
        guild = invite.guild if hasattr(invite.guild, "id") else None
        if guild is None:
            return
        guild = self.bot.get_guild(guild.id) or guild
        channel = getattr(invite, "channel", None)
        max_uses = invite.max_uses or "unlimited"
        max_age = f"{invite.max_age // 3600}h" if invite.max_age else "never"
        await self.save(
            guild, "invite_create",
            channel_id=getattr(channel, "id", ""), channel_name=getattr(channel, "name", ""),
            target_id=invite.code, target_name=f"discord.gg/{invite.code}",
            actor_id=getattr(invite.inviter, "id", ""), actor_name=display_user(invite.inviter),
            details=f"Max uses: {max_uses}; expires: {max_age}; temporary: {bool(invite.temporary)}",
        )

    async def on_invite_delete(self, invite):
        guild = invite.guild if hasattr(invite.guild, "id") else None
        if guild is None:
            return
        guild = self.bot.get_guild(guild.id) or guild
        channel = getattr(invite, "channel", None)
        actor, reason = await self.find_audit_entry(guild, "invite_delete", None)
        await self.save(
            guild, "invite_delete",
            channel_id=getattr(channel, "id", ""), channel_name=getattr(channel, "name", ""),
            target_id=invite.code, target_name=f"discord.gg/{invite.code}",
            actor_id=getattr(actor, "id", ""), actor_name=display_user(actor),
            reason=reason,
        )


LISTENER_NAMES = (
    "on_raw_message_edit",
    "on_raw_message_delete",
    "on_raw_bulk_message_delete",
    "on_member_join",
    "on_member_remove",
    "on_member_ban",
    "on_member_unban",
    "on_member_update",
    "on_guild_channel_create",
    "on_guild_channel_delete",
    "on_guild_channel_update",
    "on_guild_role_create",
    "on_guild_role_delete",
    "on_guild_role_update",
    "on_invite_create",
    "on_invite_delete",
)


def register_event_log_listeners(bot, deps):
    """Attach the event-log listeners with bot.add_listener (keeps existing @bot.event handlers)."""
    logger = EventLogger(bot, deps)
    for name in LISTENER_NAMES:
        bot.add_listener(getattr(logger, name), name)
    return logger


def build_event_embed(discord, row):
    event_type = row.get("event_type", "")
    embed = discord.Embed(
        title=event_label(event_type),
        color=EVENT_COLORS.get(event_group(event_type), 0x7C9CFF),
        timestamp=datetime.fromisoformat(row["created_at"]) if row.get("created_at") else None,
    )
    if row.get("target_name") or row.get("target_id"):
        target = row.get("target_name") or row.get("target_id")
        if row.get("target_id", "").isdigit() and event_group(event_type) in {"members", "moderation", "messages"}:
            target = f"<@{row['target_id']}> ({target})"
        embed.add_field(name="Who", value=clip(target, 1024), inline=True)
    if row.get("actor_name") and row.get("actor_id") != row.get("target_id"):
        embed.add_field(name="By", value=clip(row["actor_name"], 1024), inline=True)
    if row.get("channel_id") and event_group(event_type) == "messages":
        embed.add_field(name="Channel", value=f"<#{row['channel_id']}>", inline=True)
    if row.get("before_text"):
        embed.add_field(name="Before", value=clip(row["before_text"], 1024), inline=False)
    if row.get("after_text"):
        embed.add_field(name="After", value=clip(row["after_text"], 1024), inline=False)
    if row.get("reason"):
        embed.add_field(name="Reason", value=clip(row["reason"], 1024), inline=False)
    if row.get("details"):
        embed.description = clip(row["details"], 2000)
    footer = []
    if row.get("target_id"):
        footer.append(f"ID {row['target_id']}")
    if row.get("message_id"):
        footer.append(f"Message {row['message_id']}")
    if footer:
        embed.set_footer(text=" · ".join(footer))
    return embed


# ---------------------------------------------------------------------------
# Startup: try with the Server Members intent, fall back without it
# ---------------------------------------------------------------------------

def disable_members_intent(client):
    import discord

    state = client._connection
    state._intents.members = False
    state._chunk_guilds = False
    state.member_cache_flags = discord.MemberCacheFlags.from_intents(state._intents)


async def start_with_members_fallback(client, token, *, warn=print):
    """Start the bot. If Discord refuses the Server Members intent, log a warning
    and keep running without it instead of crashing.

    Returns True when the members intent is active, False after the fallback
    (only once the client stops)."""
    import discord

    async with client:
        try:
            await client.start(token)
            return True
        except discord.PrivilegedIntentsRequired:
            if not client.intents.members:
                raise
            warn(MEMBERS_INTENT_WARNING)
            disable_members_intent(client)
            if hasattr(client, "event_logger"):
                client.event_logger.members_intent = False
            client.members_intent_refused = True
            await client.connect(reconnect=True)
            return False


def members_intent_status(client):
    if getattr(client, "members_intent_refused", False):
        return False
    return bool(getattr(client.intents, "members", False))


# -- filling in missing names from Discord's audit log ----------------------

# Discord keeps audit-log entries for 45 days, so older events can't be filled in.
BACKFILL_MAX_AGE_DAYS = 45
# An event and its audit-log entry are matched when they are this close in time.
BACKFILL_MATCH_SECONDS = 120
# At most this many pages of 100 entries are read for each kind of change.
BACKFILL_MAX_PAGES = 10
# Event type -> (Discord audit-log action types, which event field is the entry's target).
BACKFILL_ACTIONS = {
    "member_roles": ((25,), "target_id"),
    "member_nickname": ((24,), "target_id"),
    "member_timeout": ((24,), "target_id"),
    "member_timeout_removed": ((24,), "target_id"),
    "member_ban": ((22,), "target_id"),
    "member_unban": ((23,), "target_id"),
    "channel_create": ((10,), "target_id"),
    "channel_update": ((11, 13, 14, 15), "target_id"),
    "channel_delete": ((12,), "target_id"),
    "role_create": ((30,), "target_id"),
    "role_update": ((31,), "target_id"),
    "role_delete": ((32,), "target_id"),
    "message_bulk_delete": ((73,), "channel_id"),
}
DISCORD_EPOCH_MS = 1420070400000


class AuditLogUnavailable(Exception):
    """Discord would not hand over a server's audit log (message says why)."""


def snowflake_time(snowflake):
    return datetime.fromtimestamp(((int(snowflake) >> 22) + DISCORD_EPOCH_MS) / 1000, tz=timezone.utc)


def parse_event_time(value):
    try:
        moment = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def audit_user_name(user):
    from types import SimpleNamespace

    if not user:
        return ""
    return display_user(SimpleNamespace(
        name=user.get("username", ""),
        discriminator=user.get("discriminator", "0"),
        global_name=user.get("global_name"),
    ))


def rows_missing_actor(connection, guild_id, now=None):
    """Events in guild_id from the last BACKFILL_MAX_AGE_DAYS that don't say
    who did them. Old nickname changes count too when they were put down to
    the member themselves, because that was only a guess."""
    ensure_event_log_schema(connection)
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=BACKFILL_MAX_AGE_DAYS)).isoformat()
    types = list(BACKFILL_ACTIONS)
    found = connection.execute(
        f"SELECT id, event_type, target_id, channel_id, actor_id, created_at FROM discord_event_log "
        f"WHERE guild_id = ? AND event_type IN ({', '.join('?' for _ in types)}) AND created_at >= ? "
        "AND (actor_name = '' OR (event_type = 'member_nickname' AND actor_id = target_id))",
        [str(guild_id), *types, cutoff],
    ).fetchall()
    return [dict(row) for row in found]


def read_audit_entries(fetch_page, guild_id, action_type, oldest):
    """Every entry of one action type newer than `oldest`, as
    (time, target_id, user_id, reason) tuples, plus a user id -> name map.
    fetch_page(guild_id, action_type, before) returns Discord's audit-log JSON."""
    entries, names, before = [], {}, None
    for _ in range(BACKFILL_MAX_PAGES):
        data = fetch_page(guild_id, action_type, before) or {}
        for user in data.get("users") or []:
            names[str(user.get("id", ""))] = audit_user_name(user)
        page = data.get("audit_log_entries") or []
        for entry in page:
            entries.append((
                snowflake_time(entry["id"]),
                str(entry.get("target_id") or ""),
                str(entry.get("user_id") or ""),
                entry.get("reason") or "",
            ))
        if len(page) < 100 or snowflake_time(page[-1]["id"]) < oldest:
            break
        before = page[-1]["id"]
    return entries, names


def fill_missing_actors(connection, guild_id, fetch_page, now=None):
    """Look up who made older changes that the event log saved without a name.

    Each event is matched to the audit-log entry for the same member, channel
    or role closest in time (within BACKFILL_MATCH_SECONDS). Returns
    {"checked": events looked at, "filled": events given a name}. Raises
    AuditLogUnavailable when Discord refuses."""
    rows = rows_missing_actor(connection, guild_id, now=now)
    if not rows:
        return {"checked": 0, "filled": 0}
    window = timedelta(seconds=BACKFILL_MATCH_SECONDS)
    by_action = {}
    for row in rows:
        row["when"] = parse_event_time(row["created_at"])
        if row["when"] is None:
            continue
        for action_type in BACKFILL_ACTIONS[row["event_type"]][0]:
            by_action.setdefault(action_type, []).append(row)
    entries, names = [], {}
    for action_type, action_rows in sorted(by_action.items()):
        oldest = min(row["when"] for row in action_rows) - window
        found, found_names = read_audit_entries(fetch_page, guild_id, action_type, oldest)
        entries.extend((action_type, *entry) for entry in found)
        names.update(found_names)
    filled = 0
    for row in rows:
        if row.get("when") is None:
            continue
        action_types, target_field = BACKFILL_ACTIONS[row["event_type"]]
        target = str(row.get(target_field) or "")
        best = None
        for action_type, moment, entry_target, user_id, reason in entries:
            if action_type not in action_types or entry_target != target or not user_id:
                continue
            gap = abs(moment - row["when"])
            if gap <= window and (best is None or gap < best[0]):
                best = (gap, user_id, reason)
        if best is None:
            continue
        _, user_id, reason = best
        connection.execute(
            "UPDATE discord_event_log SET actor_id = ?, actor_name = ?, "
            "reason = CASE WHEN reason = '' THEN ? ELSE reason END WHERE id = ?",
            (user_id, clip(names.get(user_id) or user_id, 200), clip(reason, 1000), row["id"]),
        )
        filled += 1
    return {"checked": len(rows), "filled": filled}


__all__ = [
    "EVENT_LABELS",
    "EVENT_GROUPS",
    "EVENT_LOG_CONFIG_KEY",
    "MEMBERS_INTENT_WARNING",
    "EventLogger",
    "build_event_embed",
    "build_event_filters",
    "ensure_event_log_schema",
    "event_group",
    "event_label",
    "events_to_csv",
    "fill_missing_actors",
    "AuditLogUnavailable",
    "iter_all_events",
    "members_intent_status",
    "prune_event_log",
    "people_in_events",
    "query_events",
    "roles_in_events",
    "record_event",
    "register_event_log_listeners",
    "start_with_members_fallback",
]
