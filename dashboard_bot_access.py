"""The website's Bot access page (/admin/bot-access).

Reads, live from Discord, what Sana-Chan can actually do in a server: her
roles, her server-wide permissions, her permissions in every channel the
server has set up for her, and whether each role she hands out (level
rewards, reaction roles, Member of the Week) sits below her highest role, as
Discord requires.

Discord's permission rules are worked out here from the raw API data
(base permissions from roles, then channel overwrites for @everyone, roles
and the member), so the page needs nothing from the running bot.

The route keeps the endpoint name admin_bot_access.
"""

import re
from contextlib import closing

from flask import request

from sana_plugins import PLUGINS

PERMISSIONS = {
    "administrator": (3, "Administrator"),
    "create_instant_invite": (0, "Create Invite"),
    "manage_channels": (4, "Manage Channels"),
    "manage_guild": (5, "Manage Server"),
    "connect": (20, "Connect"),
    "move_members": (24, "Move Members"),
    "view_audit_log": (7, "View Audit Log"),
    "view_channel": (10, "View Channel"),
    "send_messages": (11, "Send Messages"),
    "manage_messages": (13, "Manage Messages"),
    "embed_links": (14, "Embed Links"),
    "attach_files": (15, "Attach Files"),
    "read_message_history": (16, "Read Message History"),
    "external_emojis": (18, "Use External Emojis"),
    "add_reactions": (6, "Add Reactions"),
    "kick_members": (1, "Kick Members"),
    "ban_members": (2, "Ban Members"),
    "moderate_members": (40, "Time Out Members"),
    "change_nickname": (26, "Change Nickname"),
    "manage_roles": (28, "Manage Roles"),
    "manage_expressions": (30, "Manage Expressions"),
    "create_expressions": (43, "Create Expressions"),
    "send_messages_in_threads": (38, "Send Messages in Threads"),
}

# Server-wide permissions: (permission, needed for).
SERVER_PERMISSIONS = (
    ("view_audit_log", "Showing who made each change in the event log"),
    ("manage_roles", "Level rewards, reaction roles and Member of the Week"),
    ("manage_messages", "Tidying /submit messages and reaction-role panels"),
    ("change_nickname", "Showing her server nickname"),
    ("create_expressions", "Adding emoji from the Emojis page"),
    ("manage_expressions", "Renaming and deleting emoji from the Emojis page"),
    ("external_emojis", "Emoji from other servers in her messages"),
)
# Only checked on servers that use them, so nobody gives Sana more than she needs.
FEATURE_PERMISSIONS = {
    "moderator": (
        ("moderate_members", "Moderator: time outs"), ("kick_members", "Moderator: kicks"), ("ban_members", "Moderator: bans"),
    ),
    "honeypot": (("ban_members", "Honeypot: removing spam bots"),),
    **{key: tuple((name, item.label) for name in item.needs) for key, item in PLUGINS.items() if item.needs},
}
# In each channel set up for Sana: required, then recommended.
CHANNEL_REQUIRED = ("view_channel", "send_messages", "embed_links", "attach_files", "read_message_history")
CHANNEL_RECOMMENDED = ("add_reactions", "manage_messages")

# In a thread, Send Messages in Threads takes the place of Send Messages.
THREAD_REQUIRED = ("view_channel", "send_messages_in_threads", "embed_links", "attach_files", "read_message_history")

ALL_PERMISSIONS = (1 << 53) - 1
THREAD_TYPES = {10, 11, 12}  # announcement thread, public thread, private thread (forum posts are public threads)

# Why a channel set up for Sana isn't in the server's channel list, as found by
# asking Discord about it directly: state -> note.
LOOKUP_NOTES = {
    "gone": "Discord says this channel no longer exists. Pick a new one in the settings.",
    "hidden": "Sana can't see this channel at all: it's private and none of her roles are let in. Give her View Channel there.",
    "elsewhere": "This channel belongs to a different server. Pick one from this server in the settings.",
    "unknown": "Discord wouldn't say what happened to this channel.",
}


def bit(name):
    return 1 << PERMISSIONS[name][0]


def label(name):
    return PERMISSIONS[name][1]


def has(permissions, name):
    return bool(permissions & bit("administrator")) or bool(permissions & bit(name))


def base_permissions(guild_id, owner_id, roles, member_id, member_role_ids):
    """Discord's server-wide permissions for a member."""
    if str(owner_id) == str(member_id):
        return ALL_PERMISSIONS
    by_id = {str(role["id"]): role for role in roles}
    permissions = int((by_id.get(str(guild_id)) or {}).get("permissions", 0))
    for role_id in member_role_ids:
        role = by_id.get(str(role_id))
        if role:
            permissions |= int(role.get("permissions", 0))
    if permissions & bit("administrator"):
        return ALL_PERMISSIONS
    return permissions


def channel_permissions(base, channel, guild_id, member_id, member_role_ids):
    """Apply a channel's overwrites (@everyone, then roles, then the member)."""
    if base & bit("administrator"):
        return ALL_PERMISSIONS
    permissions = base
    overwrites = {str(item.get("id")): item for item in channel.get("permission_overwrites") or []}
    everyone = overwrites.get(str(guild_id))
    if everyone:
        permissions &= ~int(everyone.get("deny", 0))
        permissions |= int(everyone.get("allow", 0))
    allow = deny = 0
    for role_id in member_role_ids:
        item = overwrites.get(str(role_id))
        if item and int(item.get("type", 0)) == 0:
            allow |= int(item.get("allow", 0))
            deny |= int(item.get("deny", 0))
    permissions &= ~deny
    permissions |= allow
    mine = overwrites.get(str(member_id))
    if mine:
        permissions &= ~int(mine.get("deny", 0))
        permissions |= int(mine.get("allow", 0))
    if not permissions & bit("view_channel"):
        return 0
    return permissions


def pretty_key(key):
    return str(key).replace("_", " ").strip().capitalize()


def configured_channels(guild_config):
    """Every channel the server has set up for Sana, as {channel_id: [what for]}.

    Looks through the server's settings for anything named like a channel
    (submit_channel, event_log_channel, levels.announce_channel, ...) and the
    category channels."""
    found = {}

    def add(channel_id, purpose):
        value = str(channel_id or "").strip()
        if value.isdigit():
            found.setdefault(value, [])
            if purpose not in found[value]:
                found[value].append(purpose)

    def walk(value, path):
        if isinstance(value, dict):
            for key, inner in value.items():
                key_text = str(key)
                if path == ("categories",):
                    add(inner, f"Category: {key_text}")
                    continue
                if key_text.endswith("channel") or key_text.endswith("channel_id"):
                    if not isinstance(inner, (dict, list)):
                        name = " ".join(pretty_key(part) for part in (*path, key_text))
                        add(inner, name)
                        continue
                walk(inner, (*path, key_text))
        elif isinstance(value, list):
            for inner in value:
                walk(inner, path)

    walk(guild_config or {}, ())
    return found


def given_roles(guild_config, reaction_roles):
    """Roles Sana hands out, as {role_id: [what for]}."""
    roles = {}

    def add(role_id, purpose):
        value = str(role_id or "").strip()
        if value.isdigit():
            roles.setdefault(value, [])
            if purpose not in roles[value]:
                roles[value].append(purpose)

    levels = (guild_config or {}).get("levels") or {}
    for reward in levels.get("role_rewards") or []:
        if isinstance(reward, dict):
            add(reward.get("role_id"), f"Level {reward.get('level')} reward")
    add(levels.get("motw_role"), "Member of the Week")
    for role_id in ((guild_config or {}).get("welcome") or {}).get("role_ids") or []:
        add(role_id, "New members")
    for role_id, panel in reaction_roles:
        add(role_id, f"Reaction role: {panel}" if panel else "Reaction role")
    return roles


def check_channel(base, channel, parent, guild_id, bot_id, member_role_ids):
    """(missing, recommended, notes) for one channel, or for a thread by way of
    the channel it lives in."""
    notes = []
    if int(channel.get("type", 0)) in THREAD_TYPES:
        if parent is None:
            return [], [], ["Its parent channel couldn't be found."]
        permissions = channel_permissions(base, parent, guild_id, bot_id, member_role_ids)
        required = THREAD_REQUIRED
        kind = "forum post" if int(parent.get("type", 0)) == 15 else "thread"
        notes.append(f"A {kind} in #{parent.get('name', '')}; checked with that channel's permissions.")
        metadata = channel.get("thread_metadata") or {}
        if metadata.get("locked"):
            notes.append("It is locked, so only people with Manage Threads can post in it.")
        elif metadata.get("archived"):
            notes.append("It is archived; it reopens when someone posts in it.")
    else:
        permissions = channel_permissions(base, channel, guild_id, bot_id, member_role_ids)
        required = CHANNEL_REQUIRED
    missing = [label(name) for name in required if not has(permissions, name)]
    recommended = [label(name) for name in CHANNEL_RECOMMENDED if not has(permissions, name)]
    return missing, recommended, notes


def build_report(guild_id, guild, bot_member, bot_id, channels, guild_config, reaction_roles, lookups=None):
    """lookups: {channel_id: {"channel": data} or {"state": key of LOOKUP_NOTES}}
    for configured channels missing from the server's channel list (threads
    and forum posts never are in it)."""
    lookups = lookups or {}
    roles = guild.get("roles") or []
    by_id = {str(role["id"]): role for role in roles}
    member_role_ids = [str(value) for value in bot_member.get("roles") or []]
    base = base_permissions(guild_id, guild.get("owner_id"), roles, bot_id, member_role_ids)
    my_roles = sorted(
        (by_id[role_id] for role_id in member_role_ids if role_id in by_id),
        key=lambda role: -int(role.get("position", 0)),
    )
    top = max((int(role.get("position", 0)) for role in my_roles), default=0)
    top_name = my_roles[0]["name"] if my_roles else "@everyone"

    features = (guild_config or {}).get("features") or {}
    wanted = dict(SERVER_PERMISSIONS)
    for feature, permissions in FEATURE_PERMISSIONS.items():
        if features.get(feature):
            for name, why in permissions:
                wanted.setdefault(name, why)
    server = [{"name": label(name), "ok": has(base, name), "why": why} for name, why in wanted.items()]

    channel_map = {str(channel["id"]): channel for channel in channels}
    channel_rows = []
    for channel_id, purposes in configured_channels(guild_config).items():
        channel = channel_map.get(channel_id)
        if channel is None:
            found = lookups.get(channel_id) or {"state": "unknown"}
            channel = found.get("channel")
            if channel is None:
                state = found.get("state") if found.get("state") in LOOKUP_NOTES else "unknown"
                channel_rows.append({
                    "id": channel_id, "name": "", "purposes": purposes, "state": state,
                    "missing": [], "recommended": [], "notes": [LOOKUP_NOTES[state]],
                })
                continue
        parent = channel_map.get(str(channel.get("parent_id") or ""))
        missing, recommended, notes = check_channel(base, channel, parent, guild_id, bot_id, member_role_ids)
        state = "missing" if missing else ("recommended" if recommended else "ok")
        if parent is None and int(channel.get("type", 0)) in THREAD_TYPES:
            state = "unknown"
        channel_rows.append({
            "id": channel_id, "name": channel.get("name", ""), "purposes": purposes, "state": state,
            "missing": missing, "recommended": recommended, "notes": notes,
        })
    order = {"gone": 0, "hidden": 0, "elsewhere": 0, "unknown": 1, "missing": 1, "recommended": 2, "ok": 3}
    channel_rows.sort(key=lambda row: (order[row["state"]], row["name"].lower()))

    role_rows = []
    can_manage = has(base, "manage_roles")
    for role_id, purposes in given_roles(guild_config, reaction_roles).items():
        role = by_id.get(role_id)
        if role is None:
            state, note = "gone", "This role no longer exists in the server."
        elif role.get("managed"):
            state, note = "blocked", "Discord manages this role (a bot or booster role); nobody can hand it out."
        elif int(role.get("position", 0)) >= top:
            state, note = "blocked", f"It is above or level with Sana's highest role ({top_name}). Drag Sana's role above it."
        elif not can_manage:
            state, note = "blocked", "Sana needs the Manage Roles permission."
        else:
            state, note = "ok", ""
        role_rows.append({
            "id": role_id, "name": (role or {}).get("name", ""), "purposes": purposes,
            "state": state, "note": note, "position": int((role or {}).get("position", -1)),
        })
    role_rows.sort(key=lambda row: (row["state"] == "ok", -row["position"]))

    problems = (
        sum(1 for item in server if not item["ok"])
        + sum(1 for row in channel_rows if row["state"] not in {"ok", "recommended"})
        + sum(1 for row in role_rows if row["state"] != "ok")
    )
    return {
        "administrator": bool(base & bit("administrator")),
        "my_roles": [{"name": role.get("name", ""), "position": int(role.get("position", 0))} for role in my_roles],
        "top_name": top_name,
        "server": server,
        "channels": channel_rows,
        "roles": role_rows,
        "problems": problems,
    }


def fetch_report(discord_get, guild_id, guild_config, reaction_roles):
    """Returns (report, error)."""
    me, error = discord_get("/users/@me")
    if error or not isinstance(me, dict) or not me.get("id"):
        return None, error or "Discord did not say who Sana is."
    guild, error = discord_get(f"/guilds/{guild_id}")
    if error or not isinstance(guild, dict):
        return None, error or "Discord did not return the server."
    member, error = discord_get(f"/guilds/{guild_id}/members/{me['id']}")
    if error or not isinstance(member, dict):
        return None, error or "Sana is not a member of this server."
    channels, error = discord_get(f"/guilds/{guild_id}/channels")
    if error or not isinstance(channels, list):
        return None, error or "Discord did not return the channels."
    listed = {str(channel.get("id")) for channel in channels}
    lookups = {}
    for channel_id in configured_channels(guild_config):
        if channel_id not in listed:
            lookups[channel_id] = look_up_channel(discord_get, channel_id, str(guild_id))
    report = build_report(str(guild_id), guild, member, str(me["id"]), channels, guild_config,
                          reaction_roles, lookups)
    report["bot_name"] = member.get("nick") or me.get("global_name") or me.get("username") or "Sana-Chan"
    return report, ""


def look_up_channel(discord_get, channel_id, guild_id):
    """Ask Discord about one channel that isn't in the server's channel list."""
    data, error = discord_get(f"/channels/{channel_id}")
    if error:
        code = re.search(r"HTTP (\d{3})", str(error))
        status = code.group(1) if code else ""
        if status == "404":
            return {"state": "gone"}
        if status == "403":
            return {"state": "hidden"}
        return {"state": "unknown"}
    if not isinstance(data, dict):
        return {"state": "unknown"}
    if str(data.get("guild_id") or "") != guild_id:
        return {"state": "elsewhere"}
    return {"channel": data}


def reaction_role_rows(connection, guild_id):
    try:
        found = connection.execute(
            "SELECT o.role_id, p.title FROM reaction_role_options o "
            "JOIN reaction_role_panels p ON p.message_id = o.message_id WHERE p.guild_id = ?",
            (str(guild_id),),
        ).fetchall()
    except Exception:
        return []
    return [(str(row[0]), str(row[1] or "")) for row in found]


PAGE_TEMPLATE = """
<style>
.ba-filter { align-items: end; display: flex; flex-wrap: wrap; gap: 10px; margin: 0 0 14px; }
.ba-table-wrap { overflow-x: auto; }
.ba-ok { color: #146c43; font-weight: 600; }
.ba-bad { color: #b02a37; font-weight: 600; }
.ba-warn { color: #8a5300; font-weight: 600; }
html.sdac-dark .ba-ok { color: #75b798; }
html.sdac-dark .ba-bad { color: #ea868f; }
html.sdac-dark .ba-warn { color: #ffda6a; }
</style>

<form class="ba-filter" method="get" action="{{ url_for('admin_bot_access') }}">
  <label>Server
    <select name="guild_id">
      {% for option in options %}<option value="{{ option.id }}" {{ 'selected' if selected == option.id|string }}>{{ option.name }}</option>{% endfor %}
    </select>
  </label>
  <button type="submit" class="secondary">Check</button>
</form>

{% if error %}
  <p class="notice warning">Couldn't read this server from Discord: {{ error }}</p>
{% elif report %}
  {% if report.problems %}
    <p class="notice warning">{{ report.problems }} thing{{ '' if report.problems == 1 else 's' }} to fix below. Read live from Discord just now.</p>
  {% else %}
    <p class="notice success">Everything Sana needs is in place. Read live from Discord just now.</p>
  {% endif %}

  <section aria-labelledby="ba-roles-own">
    <h2 id="ba-roles-own">{{ report.bot_name }}'s roles</h2>
    {% if report.my_roles %}
      <p>{% for role in report.my_roles %}<strong>{{ role.name }}</strong>{% if not loop.last %}, {% endif %}{% endfor %}.
      Her highest role is <strong>{{ report.top_name }}</strong>; she can only hand out roles below it.</p>
    {% else %}
      <p>Sana has no roles here besides @everyone.</p>
    {% endif %}
    {% if report.administrator %}<p class="notice warning">One of Sana's roles has Administrator, so every permission check passes. It's safer to give her only what she needs.</p>{% endif %}
  </section>

  <section aria-labelledby="ba-server">
    <h2 id="ba-server">Server-wide permissions</h2>
    <div class="ba-table-wrap"><table>
      <thead><tr><th scope="col">Permission</th><th scope="col">State</th><th scope="col">Needed for</th></tr></thead>
      <tbody>{% for item in report.server %}<tr>
        <td>{{ item.name }}</td>
        <td>{% if item.ok %}<span class="ba-ok">Has it</span>{% else %}<span class="ba-bad">Missing</span>{% endif %}</td>
        <td>{{ item.why }}</td>
      </tr>{% endfor %}</tbody>
    </table></div>
    <p><small>To fix: Server Settings &rarr; Roles &rarr; {{ report.top_name }} &rarr; Permissions.</small></p>
  </section>

  <section aria-labelledby="ba-channels">
    <h2 id="ba-channels">Channels set up for Sana</h2>
    {% if report.channels %}
    <div class="ba-table-wrap"><table>
      <thead><tr><th scope="col">Channel</th><th scope="col">Used for</th><th scope="col">State</th></tr></thead>
      <tbody>{% for row in report.channels %}<tr>
        <td>{% if row.name %}#{{ row.name }}{% else %}<code>{{ row.id }}</code>{% endif %}</td>
        <td>{{ row.purposes|join(', ') }}</td>
        <td>
          {% if row.state in ['gone', 'hidden', 'elsewhere', 'unknown'] and not row.missing %}<span class="ba-bad">{{ {'gone': 'Channel deleted', 'hidden': "Sana can't see it", 'elsewhere': 'In another server', 'unknown': "Couldn't check"}[row.state] }}</span>
          {% elif row.state == 'missing' %}<span class="ba-bad">Missing: {{ row.missing|join(', ') }}</span>{% if row.recommended %}<br><small>Also recommended: {{ row.recommended|join(', ') }}</small>{% endif %}
          {% elif row.state == 'recommended' %}<span class="ba-warn">Works</span><br><small>Recommended: {{ row.recommended|join(', ') }}</small>
          {% else %}<span class="ba-ok">OK</span>{% endif %}
          {% for note in row.notes %}<br><small>{{ note }}</small>{% endfor %}
        </td>
      </tr>{% endfor %}</tbody>
    </table></div>
    {% else %}
      <p>No channels are set up for Sana in this server yet.</p>
    {% endif %}
  </section>

  <section aria-labelledby="ba-given">
    <h2 id="ba-given">Roles Sana hands out</h2>
    {% if report.roles %}
    <div class="ba-table-wrap"><table>
      <thead><tr><th scope="col">Role</th><th scope="col">Used for</th><th scope="col">State</th></tr></thead>
      <tbody>{% for row in report.roles %}<tr>
        <td>{% if row.name %}{{ row.name }}{% else %}<code>{{ row.id }}</code>{% endif %}</td>
        <td>{{ row.purposes|join(', ') }}</td>
        <td>{% if row.state == 'ok' %}<span class="ba-ok">OK</span>{% else %}<span class="ba-bad">{{ 'Role not found' if row.state == 'gone' else "Sana can't give this" }}</span><br><small>{{ row.note }}</small>{% endif %}</td>
      </tr>{% endfor %}</tbody>
    </table></div>
    {% else %}
      <p>Sana doesn't hand out any roles in this server (no level rewards, reaction roles or Member of the Week role).</p>
    {% endif %}
  </section>
{% endif %}
"""


def register_bot_access(app, deps):
    """deps: require_admin_login, load_config, guild_options, connect_db,
    admin_tool_shell, discord_get (callable(path) -> (data, error))."""

    def admin_bot_access():
        response = deps["require_admin_login"]("owner")
        if response:
            return response
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="owner")
        allowed = [str(option["id"]) for option in options]
        selected = str(request.args.get("guild_id") or (allowed[0] if allowed else ""))
        if selected not in allowed:
            selected = allowed[0] if allowed else ""
        report, error = None, ""
        if selected:
            guild_config = (config_data.get("guilds") or {}).get(selected) or {}
            with closing(deps["connect_db"]()) as connection:
                reaction_roles = reaction_role_rows(connection, selected)
            report, error = fetch_report(deps["discord_get"], selected, guild_config, reaction_roles)
        return deps["admin_tool_shell"](
            "Bot access",
            "What Sana-Chan can actually do in a server, read live from Discord.",
            PAGE_TEMPLATE,
            options=options,
            selected=selected,
            report=report,
            error=error,
        )

    app.add_url_rule("/admin/bot-access", "admin_bot_access", admin_bot_access)
