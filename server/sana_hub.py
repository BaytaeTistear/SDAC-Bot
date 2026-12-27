"""Shared rules for the Sana-Chan hub (/admin/sana): Premium, Bot Maker, the
leaderboard address and Sana's status. The website and the bot both use this.

Premium is granted per server by someone with Full Site Access; there are no
payments. It is stored in the server's settings under ``premium`` and only
raises the limits in LIMITS.

Bot Maker items live in ``bot_maker_items``: a trigger (a slash command, a
phrase in chat, a member joining or leaving) and the actions Sana then takes.
"""

import json
import re
from datetime import date, datetime, timezone

from database_backend import once_per_database

# -- premium ---------------------------------------------------------------

# key: (label, limit without Premium, limit with Premium)
LIMITS = {
    "commands": ("Custom slash commands", 10, 80),
    "automations": ("Automations", 5, 50),
    "actions": ("Actions in each command or automation", 3, 10),
}


def today_utc():
    return datetime.now(timezone.utc).date()


def premium_status(guild_config, today=None):
    """{"active", "until", "expired", "note"} for a server."""
    premium = (guild_config or {}).get("premium")
    premium = premium if isinstance(premium, dict) else {}
    until = str(premium.get("until") or "")
    expired = False
    if until:
        try:
            # The end date itself still counts.
            expired = date.fromisoformat(until) < (today or today_utc())
        except ValueError:
            expired = True
    enabled = bool(premium.get("enabled"))
    return {
        "active": enabled and not expired,
        "until": until,
        "expired": enabled and expired,
        "note": str(premium.get("note") or ""),
    }


def limit_for(guild_config, key):
    _label, free, premium = LIMITS[key]
    return premium if premium_status(guild_config)["active"] else free


# -- Sana's status ---------------------------------------------------------

STATUSES = {"online": "Online", "idle": "Idle", "dnd": "Do Not Disturb", "invisible": "Invisible"}
ACTIVITIES = {
    "": "No activity", "playing": "Playing", "listening": "Listening to", "watching": "Watching",
    "competing": "Competing in", "streaming": "Streaming", "custom": "Custom text",
}


def clean_presence(status, activity, text, url=""):
    """Sana's status and activity as stored in settings. Raises ValueError."""
    status = str(status or "").strip()
    activity = str(activity or "").strip()
    text = " ".join(str(text or "").split())[:128]
    url = str(url or "").strip()
    if status not in STATUSES or activity not in ACTIVITIES:
        raise ValueError("Choose a status and an activity from the lists.")
    if activity and not text:
        raise ValueError("Write the activity text, or choose No activity.")
    if activity == "streaming":
        if not re.match(r"^https://(www\.)?(twitch\.tv|youtube\.com)/\S+$", url):
            raise ValueError("Streaming needs a https://twitch.tv/ or https://www.youtube.com/ link.")
    else:
        url = ""
    return {"status": status, "activity": activity, "text": text if activity else "", "url": url}


# -- leaderboard address ---------------------------------------------------

def clean_leaderboard_slug(value):
    """The name in /levels/<name>, or "" for none. Raises ValueError."""
    slug = str(value or "").strip().casefold()
    if not slug:
        return ""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,38}[a-z0-9]", slug) or slug.isdigit():
        raise ValueError("The address needs 3 to 40 letters, numbers or hyphens, and can't be only numbers.")
    return slug


def clean_invite(value):
    """A Discord invite link, or "" for none. Raises ValueError."""
    invite = str(value or "").strip()
    if invite and not re.fullmatch(r"https://(discord\.gg|discord\.com/invite)/[A-Za-z0-9-]{2,60}", invite):
        raise ValueError("The join link must look like https://discord.gg/yourserver.")
    return invite


def guild_for_slug(config_data, slug):
    """The server ID using this leaderboard address, or ""."""
    slug = str(slug or "").casefold()
    if not slug:
        return ""
    for guild_id, guild_config in ((config_data or {}).get("guilds") or {}).items():
        if (guild_config or {}).get("leaderboard_slug") == slug:
            return str(guild_id)
    return ""


# -- Bot Maker -------------------------------------------------------------

TRIGGERS = {
    "command": "Someone uses a slash command",
    "keyword": "Someone says a phrase",
    "join": "A member joins",
    "leave": "A member leaves",
}
MATCHES = {
    "contains": "Anywhere in the message",
    "exact": "The whole message",
    "starts": "At the start",
}
ACTIONS = {
    "message": "Send a message",
    "embed": "Send an embed",
    "dm": "Send a DM to the member",
    "add_role": "Give a role",
    "remove_role": "Take a role away",
    "react": "React to the message",
}
VARIABLES = ("{user}", "{user_name}", "{server}", "{channel}", "{member_count}")

COMMAND_NAME = re.compile(r"^[a-z0-9_-]{1,32}$")
MAX_TEXT = 1800
MAX_COOLDOWN = 86400

# Names custom commands can't take: Sana's own commands, plus the ones kept
# for her setup. tests/test_sana_hub.py checks none of the bot's is missing.
RESERVED_COMMANDS = frozenset({
    "sana", "sanachan", "sdac", "submit", "mysubmissions", "guess", "hint", "createevent",
    "createmeetup", "eventlog", "modalerts", "modlog", "rank", "leaderboard", "xp", "rankcolor",
    "mod", "achievements", "commands", "admincommands", "setup",
})
ROLE_ACTIONS = ("add_role", "remove_role")
# Administrator, Kick, Ban, Manage Channels, Manage Server, Manage Messages,
# Mention Everyone, Manage Nicknames, Manage Roles, Manage Webhooks, Manage
# Expressions and Time Out Members: never handed out by an automation.
DANGEROUS_ROLE_BITS = sum(1 << bit for bit in (1, 2, 3, 4, 5, 13, 17, 27, 28, 29, 30, 40))


@once_per_database("bot_maker")
def ensure_bot_maker_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS bot_maker_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT NOT NULL,
            trigger_type TEXT NOT NULL,
            name TEXT NOT NULL,
            definition TEXT NOT NULL DEFAULT '{}',
            enabled INTEGER NOT NULL DEFAULT 1,
            use_count INTEGER NOT NULL DEFAULT 0,
            created_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_bot_maker_items_guild
        ON bot_maker_items (guild_id, id)
    """)


def _digits(value):
    value = str(value or "").strip()
    return value if value.isdigit() and len(value) <= 21 else ""


def _clean_action(raw, trigger, number):
    kind = str(raw.get("type") or "")
    label = f"Action {number}"
    if kind not in ACTIONS:
        raise ValueError(f"{label}: choose what Sana should do.")
    text = str(raw.get("text") or "").strip()
    if len(text) > MAX_TEXT:
        raise ValueError(f"{label}: keep the text under {MAX_TEXT} characters.")
    action = {"type": kind}
    if kind in ("message", "embed"):
        action["channel_id"] = _digits(raw.get("channel_id"))
        if trigger in ("join", "leave") and not action["channel_id"]:
            raise ValueError(f"{label}: choose the channel to post in.")
        action["text"] = text
        if kind == "embed":
            action["title"] = str(raw.get("title") or "").strip()[:200]
            color = str(raw.get("color") or "").strip()
            action["color"] = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#c0265a"
        if not text and not action.get("title"):
            raise ValueError(f"{label}: write what Sana should say.")
    elif kind == "dm":
        if trigger == "leave":
            raise ValueError(f"{label}: Sana can't DM someone who has left.")
        if not text:
            raise ValueError(f"{label}: write what Sana should say.")
        action["text"] = text
    elif kind in ROLE_ACTIONS:
        if trigger == "leave":
            raise ValueError(f"{label}: someone who has left can't be given or lose a role.")
        action["role_id"] = _digits(raw.get("role_id"))
        if not action["role_id"]:
            raise ValueError(f"{label}: choose a role.")
    else:
        if trigger != "keyword":
            raise ValueError(f"{label}: reacting only works when someone says a phrase.")
        action["emoji"] = str(raw.get("emoji") or "").strip()[:80]
        if not action["emoji"]:
            raise ValueError(f"{label}: choose an emoji.")
    return action


def clean_item(raw, max_actions):
    """Check one Bot Maker item from the form. Returns (name, trigger, definition);
    raises ValueError with a message for the person filling in the form."""
    trigger = str(raw.get("trigger") or "")
    if trigger not in TRIGGERS:
        raise ValueError("Choose what starts it.")
    definition = {}
    if trigger == "command":
        name = str(raw.get("name") or "").strip().lstrip("/").casefold()
        if not COMMAND_NAME.match(name):
            raise ValueError("Command names can only use lowercase letters, numbers, hyphens and underscores (up to 32).")
        if name in RESERVED_COMMANDS:
            raise ValueError(f"/{name} is one of Sana's own commands. Pick another name.")
        definition["description"] = " ".join(str(raw.get("description") or "").split())[:100] or "Custom command"
        definition["private"] = bool(raw.get("private"))
    else:
        name = " ".join(str(raw.get("name") or "").split())[:60]
        if not name:
            raise ValueError("Give the automation a name.")
    if trigger == "keyword":
        phrase = " ".join(str(raw.get("phrase") or "").split())
        if len(phrase) < 2 or len(phrase) > 100:
            raise ValueError("The phrase must be 2 to 100 characters.")
        definition["phrase"] = phrase
        match = str(raw.get("match") or "")
        definition["match"] = match if match in MATCHES else "contains"
    if trigger in ("command", "keyword"):
        definition["channel_ids"] = list(dict.fromkeys(filter(None, map(_digits, raw.get("channel_ids") or []))))
        definition["role_ids"] = list(dict.fromkeys(filter(None, map(_digits, raw.get("role_ids") or []))))
        try:
            cooldown = int(raw.get("cooldown") or 0)
        except (TypeError, ValueError):
            raise ValueError("The wait between uses must be a number of seconds.") from None
        definition["cooldown"] = max(0, min(MAX_COOLDOWN, cooldown))
    actions = [_clean_action(action, trigger, number) for number, action in enumerate(raw.get("actions") or [], start=1)]
    if not actions:
        raise ValueError("Add at least one action.")
    if len(actions) > max_actions:
        raise ValueError(f"This server can use up to {max_actions} actions in each one.")
    definition["actions"] = actions
    return name, trigger, definition


def limit_key(trigger):
    return "commands" if trigger == "command" else "automations"


def _item(row):
    item = dict(row)
    try:
        definition = json.loads(item.pop("definition") or "{}")
    except ValueError:
        definition = {}
    item["definition"] = definition if isinstance(definition, dict) else {}
    item["enabled"] = bool(item["enabled"])
    return item


def list_items(connection, guild_id=None):
    """Every Bot Maker item (of one server), oldest first."""
    ensure_bot_maker_schema(connection)
    if guild_id is None:
        rows = connection.execute("SELECT * FROM bot_maker_items ORDER BY id").fetchall()
    else:
        rows = connection.execute(
            "SELECT * FROM bot_maker_items WHERE guild_id = ? ORDER BY id", (str(guild_id),),
        ).fetchall()
    return [_item(row) for row in rows]


def get_item(connection, guild_id, item_id):
    return next((item for item in list_items(connection, guild_id) if str(item["id"]) == str(item_id)), None)


def mark_running(items, guild_config):
    """Set item["running"]: turned on, and within the server's limit. When
    Premium ends the oldest ones keep running and the rest wait."""
    room = {key: limit_for(guild_config, key) for key in ("commands", "automations")}
    for item in items:
        key = limit_key(item["trigger_type"])
        item["running"] = item["enabled"] and room[key] > 0
        item["over_limit"] = item["enabled"] and room[key] <= 0
        if item["running"]:
            room[key] -= 1
    return items


def save_item(connection, guild_id, guild_config, raw, item_id=None, created_by=""):
    """Check and save an item from the form. Raises ValueError."""
    ensure_bot_maker_schema(connection)
    name, trigger, definition = clean_item(raw, limit_for(guild_config, "actions"))
    others = [item for item in list_items(connection, guild_id) if str(item["id"]) != str(item_id or "")]
    if trigger == "command":
        if any(item["trigger_type"] == "command" and item["name"] == name for item in others):
            raise ValueError(f"This server already has a /{name} command.")
        if name == str((guild_config or {}).get("command_alias") or ""):
            raise ValueError(f"/{name} already opens Sana's control center on this server.")
    key = limit_key(trigger)
    limit = limit_for(guild_config, key)
    if sum(limit_key(item["trigger_type"]) == key for item in others) >= limit:
        raise ValueError(f"This server has reached its limit of {limit} {'custom commands' if key == 'commands' else 'automations'}.")
    now = datetime.now(timezone.utc).isoformat()
    stored = json.dumps(definition)
    if item_id:
        connection.execute(
            "UPDATE bot_maker_items SET trigger_type = ?, name = ?, definition = ?, updated_at = ? "
            "WHERE id = ? AND guild_id = ?",
            (trigger, name, stored, now, int(item_id), str(guild_id)),
        )
    else:
        connection.execute(
            "INSERT INTO bot_maker_items (guild_id, trigger_type, name, definition, created_by, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(guild_id), trigger, name, stored, str(created_by or ""), now, now),
        )
    return name, trigger


def set_item_enabled(connection, guild_id, item_id, enabled):
    connection.execute(
        "UPDATE bot_maker_items SET enabled = ?, updated_at = ? WHERE id = ? AND guild_id = ?",
        (1 if enabled else 0, datetime.now(timezone.utc).isoformat(), int(item_id), str(guild_id)),
    )


def delete_item(connection, guild_id, item_id):
    connection.execute("DELETE FROM bot_maker_items WHERE id = ? AND guild_id = ?", (int(item_id), str(guild_id)))


def count_use(connection, item_id):
    connection.execute("UPDATE bot_maker_items SET use_count = use_count + 1 WHERE id = ?", (int(item_id),))


def phrase_matches(definition, content):
    """Whether a chat message sets off a phrase. Whole words, any capitals."""
    phrase = " ".join(str(definition.get("phrase") or "").casefold().split())
    text = " ".join(str(content or "").casefold().split())
    if not phrase or not text:
        return False
    match = definition.get("match")
    if match == "exact":
        return text == phrase
    pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
    return bool(re.match(pattern, text) if match == "starts" else re.search(pattern, text))


def fill_variables(text, values):
    """Put the values in for {user} and so on, in one pass so a member's name
    can't bring in another variable."""
    return re.sub(r"\{(\w+)\}", lambda found: str(values.get(found.group(1), found.group(0))), str(text or ""))
