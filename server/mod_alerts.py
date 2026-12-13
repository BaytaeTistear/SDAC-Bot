"""Moderator alerts: moderators who opt in get a DM from Sana for the event-log
events they choose (bans, timeouts, kicks and so on).

Choices are saved per server and per moderator in ``mod_alert_subscriptions``.
Moderators pick them with ``/modalerts`` in Discord or on the website's Event Log
page. An alert is only sent while the person is still in the server and is still
a moderator there: they have a moderation permission in Discord, or a moderator
(or higher) role for that server on Sana's website.
"""

import json
from datetime import datetime, timezone

from database_backend import once_per_database

from event_log import EVENT_GROUPS, EVENT_LABELS, build_event_embed, event_label

ALERT_EVENT_TYPES = tuple(EVENT_LABELS)
SUGGESTED_ALERTS = EVENT_GROUPS["moderation"]
MODERATOR_PERMISSIONS = (
    "administrator", "manage_guild", "ban_members", "kick_members",
    "moderate_members", "manage_messages",
)
SITE_MODERATOR_ROLES = ("moderator", "admin", "owner", "bot_owner")
GROUP_TITLES = {
    "moderation": "Moderation",
    "members": "Members",
    "messages": "Messages",
    "server": "Channels, roles & invites",
}
EVENT_HINTS = {
    "member_ban": "Someone was banned",
    "member_unban": "A ban was lifted",
    "member_kick": "Someone was kicked",
    "member_timeout": "Someone was timed out",
    "member_timeout_removed": "A timeout was lifted early",
    "member_join": "Someone joined the server",
    "member_leave": "Someone left the server",
    "member_nickname": "A nickname changed",
    "member_roles": "Someone's roles changed",
    "message_edit": "A message was edited (can be a lot)",
    "message_delete": "A message was deleted (can be a lot)",
    "message_bulk_delete": "Many messages were deleted at once",
    "channel_create": "A channel was made",
    "channel_delete": "A channel was deleted",
    "channel_update": "A channel's settings changed",
    "role_create": "A role was made",
    "role_delete": "A role was deleted",
    "role_update": "A role's settings changed",
    "invite_create": "An invite link was made",
    "invite_delete": "An invite link was deleted",
}


def alert_groups():
    """[(group key, title, [(event type, label, hint), ...]), ...] with moderation first."""
    return [
        (group, GROUP_TITLES[group], [
            (event_type, event_label(event_type), EVENT_HINTS.get(event_type, ""))
            for event_type in EVENT_GROUPS[group]
        ])
        for group in ("moderation", "members", "messages", "server")
    ]


def clean_event_types(values):
    wanted = {str(value).strip() for value in values or ()}
    return [event_type for event_type in ALERT_EVENT_TYPES if event_type in wanted]


@once_per_database("mod_alerts")
def ensure_mod_alert_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS mod_alert_subscriptions (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            event_types TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (guild_id, user_id)
        )
    """)


def get_alert_choices(connection, guild_id, user_id):
    ensure_mod_alert_schema(connection)
    row = connection.execute(
        "SELECT event_types FROM mod_alert_subscriptions WHERE guild_id = ? AND user_id = ?",
        (str(guild_id), str(user_id)),
    ).fetchone()
    if not row:
        return []
    try:
        return clean_event_types(json.loads(row["event_types"] or "[]"))
    except (TypeError, ValueError):
        return []


def set_alert_choices(connection, guild_id, user_id, event_types):
    """Save one moderator's choices for one server. An empty list turns alerts off."""
    ensure_mod_alert_schema(connection)
    chosen = clean_event_types(event_types)
    connection.execute(
        "DELETE FROM mod_alert_subscriptions WHERE guild_id = ? AND user_id = ?",
        (str(guild_id), str(user_id)),
    )
    if chosen:
        connection.execute(
            "INSERT INTO mod_alert_subscriptions (guild_id, user_id, event_types, updated_at) VALUES (?, ?, ?, ?)",
            (str(guild_id), str(user_id), json.dumps(chosen), datetime.now(timezone.utc).isoformat()),
        )
    return chosen


def alert_subscribers(connection, guild_id, event_type):
    """Discord user IDs that chose this event type in this server."""
    ensure_mod_alert_schema(connection)
    users = []
    for row in connection.execute(
        "SELECT user_id, event_types FROM mod_alert_subscriptions WHERE guild_id = ?",
        (str(guild_id),),
    ).fetchall():
        try:
            chosen = json.loads(row["event_types"] or "[]")
        except (TypeError, ValueError):
            continue
        if event_type in chosen:
            users.append(str(row["user_id"]))
    return users


def site_moderator_ids(connection, guild_id):
    """Discord IDs of website accounts that are moderators (or higher) for this server."""
    placeholders = ", ".join("?" for _ in SITE_MODERATOR_ROLES)
    ids = set()
    queries = (
        (
            "SELECT users.discord_user_id AS discord_user_id "
            "FROM dashboard_user_server_access AS access "
            "JOIN dashboard_admin_users AS users ON lower(users.username) = lower(access.username) "
            f"WHERE access.guild_id = ? AND lower(access.role) IN ({placeholders}) "
            "AND COALESCE(users.disabled, 0) = 0 AND COALESCE(users.discord_user_id, '') != ''",
            (str(guild_id), *SITE_MODERATOR_ROLES),
        ),
        (
            "SELECT users.discord_user_id AS discord_user_id "
            "FROM dashboard_admin_users AS users "
            "JOIN dashboard_bot_owners AS owners ON lower(owners.username) = lower(users.username) "
            "WHERE COALESCE(users.disabled, 0) = 0 AND COALESCE(users.discord_user_id, '') != ''",
            (),
        ),
    )
    for sql, parameters in queries:
        try:
            for row in connection.execute(sql, parameters).fetchall():
                ids.add(str(row["discord_user_id"]).strip())
        except Exception:
            # The website's account tables may not exist on a bot-only install.
            continue
    return ids


def has_moderator_permission(member):
    permissions = getattr(member, "guild_permissions", None)
    return bool(permissions) and any(getattr(permissions, name, False) for name in MODERATOR_PERMISSIONS)


def can_get_alerts(member, site_moderators=()):
    if member is None or getattr(member, "bot", False):
        return False
    return has_moderator_permission(member) or str(member.id) in set(site_moderators)


def alert_embed(discord, guild, row):
    embed = build_event_embed(discord, row)
    embed.set_author(name=f"{getattr(guild, 'name', 'Server')} · moderator alert")
    footer = getattr(embed.footer, "text", "") or ""
    note = "Change or stop these with /modalerts in the server"
    embed.set_footer(text=f"{footer} · {note}" if footer else note)
    return embed


async def send_mod_alerts(guild, row, database, *, log_error=print):
    """DM every opted-in moderator who chose this event. Returns how many were sent."""
    import discord

    event_type = row.get("event_type", "")
    try:
        with database() as connection:
            user_ids = alert_subscribers(connection, guild.id, event_type)
            site_moderators = site_moderator_ids(connection, guild.id) if user_ids else set()
    except Exception as error:
        log_error(error, "reading moderator alerts")
        return 0
    sent = 0
    for user_id in user_ids:
        # Nobody needs a DM about something they did themselves.
        if user_id == str(row.get("actor_id") or ""):
            continue
        member = guild.get_member(int(user_id)) if user_id.isdigit() else None
        if not can_get_alerts(member, site_moderators):
            continue
        try:
            await member.send(embed=alert_embed(discord, guild, row), allowed_mentions=discord.AllowedMentions.none())
            sent += 1
        except discord.HTTPException:
            # Their DMs are closed, or Discord had a hiccup: skip this one.
            continue
    return sent
