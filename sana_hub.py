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
import secrets
from datetime import date, datetime, timezone

from database_backend import once_per_database
from sana_plugins import PLUGINS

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
    "message": "Someone sends a message",
    "edit": "Someone edits a message",
    "delete": "Someone deletes a message",
    "reaction": "Someone adds a reaction",
    "button": "Someone presses a button Sana posted",
    "gain_role": "A member gets a role",
    "lose_role": "A member loses a role",
    "voice_join": "A member joins a voice channel",
    "voice_leave": "A member leaves a voice channel",
    "thread": "Someone starts a thread",
    "join": "A member joins",
    "leave": "A member leaves",
}
# Which triggers come with a message, and which happen in a channel.
WITH_MESSAGE = ("keyword", "message", "edit", "delete", "reaction", "button")
IN_CHANNEL = ("command", *WITH_MESSAGE, "voice_join", "voice_leave", "thread")
ROLE_TRIGGERS = ("gain_role", "lose_role")
ATTACHMENTS = {"": "Anything", "image": "A picture", "video": "A video", "audio": "A sound", "text": "A text file"}
REPLIES = {"": "Doesn't matter", "yes": "Only replies", "no": "Never replies"}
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
    "reply": "Reply to the message",
    "thread": "Start a thread from the message",
    "repost": "Repost the message in another channel",
    "pin": "Pin the message",
    "delete": "Delete the message",
    "unreact": "Take the reaction away",
    "thread_message": "Send a message in the thread",
    "thread_add": "Add members to the thread",
    "coins_add": "Give coins (needs Economy)",
    "coins_take": "Take coins (needs Economy)",
    "xp_add": "Give XP (needs Levels)",
    "xp_take": "Take XP (needs Levels)",
}
# What an action needs: a message, a reaction or a thread to act on.
ON_MESSAGE = ("react", "reply", "thread", "repost", "pin", "delete")
AMOUNTS = ("coins_add", "coins_take", "xp_add", "xp_take")
TEXTS = ("message", "embed", "dm", "reply", "thread_message")
# Actions that can have a button for the "presses a button" trigger.
WITH_BUTTON = ("message", "embed", "reply", "thread_message")
VARIABLES = ("{user}", "{user_name}", "{user.id}", "{server}", "{server.id}", "{channel}", "{channel.name}", "{member_count}")

COMMAND_NAME = re.compile(r"^[a-z0-9_-]{1,32}$")
MAX_TEXT = 1800
MAX_COOLDOWN = 364 * 86400

# Names custom commands can't take: Sana's own commands, plus the ones kept
# for her setup. tests/test_sana_hub.py checks none of the bot's is missing.
RESERVED_COMMANDS = frozenset({
    "sana", "sanachan", "sdac", "submit", "mysubmissions", "guess", "hint", "createevent",
    "createmeetup", "eventlog", "modalerts", "modlog", "rank", "leaderboard", "xp", "rankcolor",
    "mod", "achievements", "repairpermissions", "commands", "admincommands", "setup",
}) | {name.split()[0] for item in PLUGINS.values() for name in item.commands}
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
        if trigger not in WITH_MESSAGE and trigger not in ("command", "thread") and not action["channel_id"]:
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
    elif kind in ON_MESSAGE:
        if trigger not in WITH_MESSAGE or (trigger == "delete" and kind != "repost"):
            raise ValueError(f"{label}: there's no message to do that to with this trigger.")
        if kind == "react":
            action["emoji"] = str(raw.get("emoji") or "").strip()[:200]
            if not action["emoji"]:
                raise ValueError(f"{label}: choose an emoji.")
        elif kind == "repost":
            action["channel_id"] = _digits(raw.get("channel_id"))
            if not action["channel_id"]:
                raise ValueError(f"{label}: choose the channel to repost it in.")
        elif kind == "reply":
            action["text"] = text
            if not text:
                raise ValueError(f"{label}: write what Sana should say.")
        elif kind == "thread":
            action["title"] = str(raw.get("title") or "").strip()[:100]
            action["text"] = text
            if not action["title"]:
                raise ValueError(f"{label}: give the thread a name, in Title.")
    elif kind == "unreact":
        if trigger != "reaction":
            raise ValueError(f"{label}: this only works when someone adds a reaction.")
    elif kind in ("thread_message", "thread_add"):
        if trigger != "thread":
            raise ValueError(f"{label}: this only works when someone starts a thread.")
        action["text"] = text
        if kind == "thread_add":
            action["user_ids"] = re.findall(r"\d{15,21}", text)[:10]
            if not action["user_ids"]:
                raise ValueError(f"{label}: write the members' Discord user IDs in Text.")
        elif not text:
            raise ValueError(f"{label}: write what Sana should say.")
    else:
        if trigger == "leave":
            raise ValueError(f"{label}: someone who has left can't get or lose coins or XP.")
        try:
            action["amount"] = int(raw.get("amount") or 0)
        except (TypeError, ValueError):
            raise ValueError(f"{label}: the amount must be a whole number.") from None
        if not 1 <= action["amount"] <= 1000000:
            raise ValueError(f"{label}: the amount must be 1 to 1,000,000.")
    button = " ".join(str(raw.get("button") or "").split())[:80]
    if button and kind in WITH_BUTTON:
        action["button"] = button
    return action


def _lines(value):
    return list(dict.fromkeys(filter(None, (" ".join(line.split())[:200] for line in str(value or "").splitlines()))))[:50]


def _ids(values):
    return list(dict.fromkeys(filter(None, map(_digits, values or []))))


def _clean_conditions(raw, trigger):
    """The "only if" part. Only what this trigger can check is kept."""
    found = {}
    if trigger in IN_CHANNEL:
        found.update(channel_ids=_ids(raw.get("channel_ids")), skip_channel_ids=_ids(raw.get("skip_channel_ids")))
    found.update(role_ids=_ids(raw.get("role_ids")), all_role_ids=_ids(raw.get("all_role_ids")), skip_role_ids=_ids(raw.get("skip_role_ids")),
                 user_ids=re.findall(r"\d{15,21}", str(raw.get("user_ids") or ""))[:50])
    if trigger in WITH_MESSAGE:
        found.update(words=_lines(raw.get("words")), skip_words=_lines(raw.get("skip_words")), exact_words=bool(raw.get("exact_words")),
                     attachment=raw.get("attachment") if raw.get("attachment") in ATTACHMENTS else "",
                     reply=raw.get("reply") if raw.get("reply") in REPLIES else "")
    if trigger == "reaction":
        found["emojis"] = str(raw.get("emojis") or "").split()[:10]
        try:
            found["reactions"] = max(0, min(1000, int(raw.get("reactions") or 0)))
        except (TypeError, ValueError):
            raise ValueError("The number of reactions must be a whole number.") from None
    if trigger in ROLE_TRIGGERS:
        found["trigger_role_ids"] = _ids(raw.get("trigger_role_ids"))
    if trigger == "button":
        found["button"] = str(raw.get("button_from") or "")
        if not re.fullmatch(r"\d+:\d+", found["button"]):
            raise ValueError("Choose the button. Make it first, with an action that sends a message with a button.")
    return found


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
    definition.update(_clean_conditions(raw, trigger))
    try:
        cooldown = int(raw.get("cooldown") or 0)
    except (TypeError, ValueError):
        raise ValueError("The wait between uses must be a number of seconds.") from None
    definition["cooldown"] = max(0, min(MAX_COOLDOWN, cooldown))
    definition["cooldown_for"] = "server" if raw.get("cooldown_for") == "server" else "member"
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


def attachment_kind(content_type, filename=""):
    """image, video, audio or text, from what Discord says about a file."""
    kind = str(content_type or "").split("/")[0]
    if kind in ("image", "video", "audio", "text"):
        return kind
    ending = str(filename or "").rsplit(".", 1)[-1].lower()
    for name, endings in (("image", "png jpg jpeg gif webp"), ("video", "mp4 mov webm mkv"), ("audio", "mp3 wav ogg flac m4a"), ("text", "txt md log csv json")):
        if ending in endings.split():
            return name
    return ""


def message_allowed(definition, content, attachments=(), is_reply=False):
    """Whether a message passes an automation's own conditions. attachments are
    kinds from attachment_kind()."""
    text = " ".join(str(content or "").casefold().split())
    says = lambda phrase: phrase_matches({"phrase": phrase, "match": "exact" if definition.get("exact_words") else "contains"}, text)
    if definition.get("words") and not any(map(says, definition["words"])):
        return False
    if any(phrase_matches({"phrase": phrase}, text) for phrase in definition.get("skip_words") or []):
        return False
    if definition.get("attachment") and definition["attachment"] not in attachments:
        return False
    return not definition.get("reply") or (definition["reply"] == "yes") == bool(is_reply)


def pick_text(text):
    """One of the texts, when there is a line with only --- between them."""
    parts = [part.strip() for part in re.split(r"(?m)^\s*---\s*$", str(text or "")) if part.strip()]
    return secrets.choice(parts) if parts else ""


def button_choices(items):
    """[(value, label)] of every button Bot Maker can listen to."""
    return [(f"{item['id']}:{index}", f"{action['button']} ({item['name']})") for item in items
            for index, action in enumerate(item["definition"].get("actions") or []) if action.get("button")]


def copy_item(connection, guild_id, guild_config, item, created_by=""):
    """The same thing again under another name, switched off."""
    name = f"{item['name'][:25]}{'-copy' if item['trigger_type'] == 'command' else ' copy'}"
    taken = {other["name"] for other in list_items(connection, guild_id)}
    number, wanted = 2, name
    while wanted in taken:
        wanted, number = f"{name}{number}", number + 1
    save_item(connection, guild_id, guild_config, {**item["definition"], "trigger": item["trigger_type"], "name": wanted,
              **{key: "\n".join(item["definition"].get(key) or []) for key in ("words", "skip_words", "user_ids")},
              "emojis": " ".join(item["definition"].get("emojis") or []), "button_from": item["definition"].get("button", "")}, created_by=created_by)
    copied = next(other for other in list_items(connection, guild_id) if other["name"] == wanted)
    set_item_enabled(connection, guild_id, copied["id"], False)
    return wanted


def fill_variables(text, values):
    """Put the values in for {user} and so on, in one pass so a member's name
    can't bring in another variable."""
    return re.sub(r"\{([\w.]+)\}", lambda found: str(values.get(found.group(1), found.group(0))), str(text or ""))
