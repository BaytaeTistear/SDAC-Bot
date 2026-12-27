"""Shared rules and storage for the hub's Essentials pages: Welcome & Goodbye,
Welcome Channel, Moderator, Honeypot, Starboards and Achievements. The website
and the bot both use this.

A server's choices live in its settings (``welcome``, ``welcome_page``,
``moderator``, ``honeypot``, ``starboards``, ``achievements``). What happens
(infractions, starred messages, progress) lives in the tables below. Each
clean_... function takes a filled-in form and raises ValueError with a message
for the person who filled it in.
"""

import io
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

from database_backend import once_per_database

DEFAULT_COLOR = "#c0265a"
MAX_TEXT = 1800


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def digits(value):
    value = str(value or "").strip()
    return value if value.isdigit() and len(value) <= 21 else ""


def id_list(values):
    return list(dict.fromkeys(filter(None, map(digits, values or []))))


def one_line(value, limit):
    return " ".join(str(value or "").split())[:limit]


def clean_text(value, what, limit=MAX_TEXT):
    text = str(value or "").strip()
    if len(text) > limit:
        raise ValueError(f"{what}: keep it under {limit} characters.")
    return text


def clean_color(value):
    value = str(value or "").strip()
    return value if re.fullmatch(r"#[0-9a-fA-F]{6}", value) else DEFAULT_COLOR


def number(value, low, high, what):
    try:
        result = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a whole number.") from None
    if not low <= result <= high:
        raise ValueError(f"{what} must be {low} to {high}.")
    return result


def section(guild_config, key, defaults):
    """Stored settings on top of the defaults."""
    stored = (guild_config or {}).get(key)
    return {**defaults, **(stored if isinstance(stored, dict) else {})}


@once_per_database("sana_essentials")
def ensure_essentials_schema(connection):
    for statement in (
        """CREATE TABLE IF NOT EXISTS sana_images (
            guild_id TEXT NOT NULL, kind TEXT NOT NULL, image BLOB, updated_at TEXT NOT NULL,
            PRIMARY KEY (guild_id, kind))""",
        """CREATE TABLE IF NOT EXISTS sana_welcome_posts (
            guild_id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT '', channel_id TEXT NOT NULL DEFAULT '',
            message_id TEXT NOT NULL DEFAULT '', problem TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS mod_infractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id TEXT NOT NULL, user_id TEXT NOT NULL,
            username TEXT NOT NULL DEFAULT '', rule TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
            moderator_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS idx_mod_infractions_user ON mod_infractions (guild_id, user_id, created_at)",
        """CREATE TABLE IF NOT EXISTS mod_tempbans (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '',
            unban_at TEXT NOT NULL, PRIMARY KEY (guild_id, user_id))""",
        """CREATE TABLE IF NOT EXISTS starboard_posts (
            guild_id TEXT NOT NULL, board_id TEXT NOT NULL, message_id TEXT NOT NULL,
            channel_id TEXT NOT NULL DEFAULT '', post_id TEXT NOT NULL, post_channel_id TEXT NOT NULL,
            stars INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, PRIMARY KEY (board_id, message_id))""",
        """CREATE TABLE IF NOT EXISTS sana_achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id TEXT NOT NULL, name TEXT NOT NULL,
            definition TEXT NOT NULL DEFAULT '{}', enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS idx_sana_achievements_guild ON sana_achievements (guild_id, id)",
        """CREATE TABLE IF NOT EXISTS sana_achievement_progress (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, metric TEXT NOT NULL,
            amount INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (guild_id, user_id, metric))""",
        """CREATE TABLE IF NOT EXISTS sana_achievement_unlocks (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, achievement_id INTEGER NOT NULL,
            tier INTEGER NOT NULL, username TEXT NOT NULL DEFAULT '', unlocked_at TEXT NOT NULL,
            PRIMARY KEY (user_id, achievement_id, tier))""",
    ):
        connection.execute(statement)


# -- pictures --------------------------------------------------------------

CARD_SIZE = (900, 300)
BANNER_SIZE = (1200, 400)
IMAGE_SIZES = {"welcome_card": CARD_SIZE, "welcome_banner": BANNER_SIZE}
IMAGE_MAX_BYTES = 8 * 1024 * 1024
THEMES = {
    "sana": ("Sana rose", (192, 38, 90), (70, 18, 60)),
    "midnight": ("Midnight", (37, 52, 110), (14, 17, 38)),
    "sunset": ("Sunset", (232, 113, 72), (122, 36, 92)),
    "forest": ("Forest", (52, 128, 92), (14, 48, 48)),
    "ocean": ("Ocean", (36, 132, 168), (16, 42, 92)),
}


def prepare_image(raw, kind):
    """An uploaded picture cut to size, as JPEG bytes. Raises ValueError."""
    from PIL import Image, ImageOps

    if len(raw) > IMAGE_MAX_BYTES:
        raise ValueError("That picture is too big. Use one under 8 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as picture:
            if picture.width * picture.height > 40_000_000:
                raise ValueError("That picture has too many pixels. Use a smaller one.")
            picture = ImageOps.fit(ImageOps.exif_transpose(picture).convert("RGB"), IMAGE_SIZES[kind])
    except (OSError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("That file isn't a picture Sana can read. Use a PNG, JPEG or WebP.") from None
    output = io.BytesIO()
    picture.save(output, "JPEG", quality=88, optimize=True)
    return output.getvalue()


def save_image(connection, guild_id, kind, image):
    ensure_essentials_schema(connection)
    if image:
        connection.execute(
            "INSERT INTO sana_images (guild_id, kind, image, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (guild_id, kind) DO UPDATE SET image = excluded.image, updated_at = excluded.updated_at",
            (str(guild_id), kind, image, now_iso()))
    else:
        connection.execute("DELETE FROM sana_images WHERE guild_id = ? AND kind = ?", (str(guild_id), kind))


def load_image(connection, guild_id, kind):
    ensure_essentials_schema(connection)
    row = connection.execute(
        "SELECT image FROM sana_images WHERE guild_id = ? AND kind = ?", (str(guild_id), kind)).fetchone()
    return bytes(row["image"]) if row and row["image"] else None


def _backdrop(size, theme, background):
    from PIL import Image, ImageOps

    if background:
        try:
            picture = ImageOps.fit(Image.open(io.BytesIO(background)).convert("RGB"), size)
            return Image.blend(picture, Image.new("RGB", size, (12, 12, 18)), 0.45)
        except Exception:
            pass
    _label, light, dark = THEMES.get(theme, THEMES["sana"])
    return Image.composite(
        Image.new("RGB", size, dark), Image.new("RGB", size, light),
        Image.linear_gradient("L").rotate(90).resize(size))


def _centred(draw, text, font, box_width, left, top, fill):
    from levels import _fit_text

    text = _fit_text(draw, text, font, box_width)
    draw.text((left + (box_width - draw.textlength(text, font=font)) / 2, top), text, font=font, fill=fill)


def render_welcome_card(title, subtitle, avatar=None, theme="sana", background=None):
    """The picture under a welcome message (PNG bytes)."""
    from PIL import Image, ImageDraw, ImageOps

    from levels import _card_font

    card = _backdrop(CARD_SIZE, theme, background)
    size, top = 140, 24
    left = (CARD_SIZE[0] - size) // 2
    draw = ImageDraw.Draw(card)
    try:
        face = ImageOps.fit(Image.open(io.BytesIO(avatar)).convert("RGB"), (size, size)) if avatar else None
    except Exception:
        face = None
    draw.ellipse((left - 5, top - 5, left + size + 4, top + size + 4), fill=(255, 255, 255))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    card.paste(face or Image.new("RGB", (size, size), THEMES.get(theme, THEMES["sana"])[1]), (left, top), mask)
    _centred(draw, title, _card_font(46), CARD_SIZE[0] - 60, 30, 180, (255, 255, 255))
    _centred(draw, subtitle, _card_font(26), CARD_SIZE[0] - 60, 30, 242, (228, 228, 236))
    output = io.BytesIO()
    card.save(output, "PNG", optimize=True)
    return output.getvalue()


def render_banner(text, theme="sana", background=None):
    """The banner on top of the welcome channel's message (PNG bytes)."""
    from PIL import ImageDraw

    from levels import _card_font

    banner = _backdrop(BANNER_SIZE, theme, background)
    if text:
        _centred(ImageDraw.Draw(banner), text, _card_font(84), BANNER_SIZE[0] - 100, 50, 145, (255, 255, 255))
    output = io.BytesIO()
    banner.save(output, "PNG", optimize=True)
    return output.getvalue()


# -- welcome and goodbye ---------------------------------------------------

STYLES = {"text": "Plain message", "embed": "Embed"}
WELCOME_DEFAULTS = {
    "join_on": True, "join_channel": "", "join_style": "text",
    "join_title": "", "join_text": "Welcome to {server}, {user}!", "join_color": DEFAULT_COLOR,
    "card_on": True, "card_title": "{user_name} just joined", "card_subtitle": "Member #{member_count}", "card_theme": "sana",
    "dm_on": False, "dm_text": "Welcome to {server}! Have a look at the rules, then say hello.",
    "role_ids": [], "leave_on": False, "leave_channel": "", "leave_text": "{user_name} has left the server.",
}


def welcome_settings(guild_config):
    return section(guild_config, "welcome", WELCOME_DEFAULTS)


def clean_welcome(form):
    result = {key: bool(form.get(key)) for key in ("join_on", "card_on", "dm_on", "leave_on")}
    result["join_channel"], result["leave_channel"] = digits(form.get("join_channel")), digits(form.get("leave_channel"))
    result["join_style"] = form.get("join_style") if form.get("join_style") in STYLES else "text"
    result["join_title"] = one_line(form.get("join_title"), 200)
    result["join_color"] = clean_color(form.get("join_color"))
    for key, what in (("join_text", "Welcome message"), ("dm_text", "Private message"), ("leave_text", "Goodbye message")):
        result[key] = clean_text(form.get(key), what)
    result["card_title"], result["card_subtitle"] = one_line(form.get("card_title"), 50), one_line(form.get("card_subtitle"), 50)
    result["card_theme"] = form.get("card_theme") if form.get("card_theme") in THEMES else "sana"
    result["role_ids"] = id_list(form.get("role_ids"))
    if len(result["role_ids"]) > 10:
        raise ValueError("Pick up to 10 roles for new members.")
    if result["join_on"]:
        if not result["join_channel"]:
            raise ValueError("Choose the channel for the welcome message, or turn that message off.")
        if not (result["join_text"] or result["card_on"] or (result["join_style"] == "embed" and result["join_title"])):
            raise ValueError("Write a welcome message, or turn on the picture.")
    if result["dm_on"] and not result["dm_text"]:
        raise ValueError("Write the private message, or turn it off.")
    if result["leave_on"] and not (result["leave_channel"] and result["leave_text"]):
        raise ValueError("The goodbye message needs a channel and some text.")
    return result


# -- welcome channel -------------------------------------------------------

MAX_SECTIONS = 6
MAX_LINKS = 5
WELCOME_PAGE_DEFAULTS = {
    "channel": "", "theme": "sana", "banner_on": True, "banner_text": "Welcome",
    "sections": [
        {"title": "Welcome!", "text": "We're glad you're here. Take a look around and say hello."},
        {"title": "Rules", "text": "1. Be kind.\n2. No spam.\n3. Keep things in the right channel."},
    ],
    "links": [],
}


def welcome_page_settings(guild_config):
    return section(guild_config, "welcome_page", WELCOME_PAGE_DEFAULTS)


def clean_link(value):
    link = str(value or "").strip()
    if not re.fullmatch(r"https?://[^\s<>\"]{3,500}", link):
        raise ValueError("Links must start with https:// and have no spaces.")
    return link


def clean_welcome_page(form):
    sections = []
    for title, text in zip(form.get("section_title") or [], form.get("section_text") or []):
        title, text = one_line(title, 200), clean_text(text, "Section", 1000)
        if title or text:
            sections.append({"title": title, "text": text})
    links = []
    for label, url in zip(form.get("link_label") or [], form.get("link_url") or []):
        label = one_line(label, 80)
        if label or str(url or "").strip():
            if not label:
                raise ValueError("Give each link button a name.")
            links.append({"label": label, "url": clean_link(url)})
    if len(sections) > MAX_SECTIONS or len(links) > MAX_LINKS:
        raise ValueError(f"Use up to {MAX_SECTIONS} sections and {MAX_LINKS} link buttons.")
    banner = bool(form.get("banner_on"))
    if not sections and not banner:
        raise ValueError("Add a banner or at least one section.")
    return {
        "channel": digits(form.get("channel")), "theme": form.get("theme") if form.get("theme") in THEMES else "sana",
        "banner_on": banner, "banner_text": one_line(form.get("banner_text"), 40), "sections": sections, "links": links,
    }


def welcome_post(connection, guild_id):
    ensure_essentials_schema(connection)
    row = connection.execute("SELECT * FROM sana_welcome_posts WHERE guild_id = ?", (str(guild_id),)).fetchone()
    return dict(row) if row else {}


def request_welcome_post(connection, guild_id):
    ensure_essentials_schema(connection)
    connection.execute(
        "INSERT INTO sana_welcome_posts (guild_id, status, updated_at) VALUES (?, 'waiting', ?) "
        "ON CONFLICT (guild_id) DO UPDATE SET status = 'waiting', problem = '', updated_at = excluded.updated_at",
        (str(guild_id), now_iso()))


def forget_welcome_post(connection, guild_id):
    ensure_essentials_schema(connection)
    connection.execute("DELETE FROM sana_welcome_posts WHERE guild_id = ?", (str(guild_id),))


def waiting_welcome_posts(connection):
    ensure_essentials_schema(connection)
    return [dict(row) for row in connection.execute("SELECT * FROM sana_welcome_posts WHERE status = 'waiting'").fetchall()]


def finish_welcome_post(connection, post, channel_id="", message_id="", problem=""):
    """Only finishes the request that was read, not one made meanwhile."""
    connection.execute(
        "UPDATE sana_welcome_posts SET status = CASE WHEN updated_at = ? THEN ? ELSE status END, "
        "channel_id = ?, message_id = ?, problem = ? WHERE guild_id = ?",
        (post["updated_at"], "failed" if problem else "posted", channel_id or post["channel_id"],
         message_id or post["message_id"], problem[:300], post["guild_id"]))


# -- moderator -------------------------------------------------------------

RULE_ACTIONS = {"off": "Off", "delete": "Delete it", "warn": "Warn the member", "both": "Delete it and warn"}
# key: (label, help, what the number means or "", default number, lowest, highest)
RULES = {
    "bad_words": ("Bad words", "Messages with a word from your list below.", "", 0, 0, 0),
    "invites": ("Server invites", "Discord invite links to other places.", "", 0, 0, 0),
    "links": ("Links", "Any web link, except to sites you allow below.", "", 0, 0, 0),
    "spam": ("Spam", "Many messages from one member within 5 seconds.", "Messages in 5 seconds", 6, 3, 30),
    "repeated": ("Repeated text", "The same message again and again within a minute.", "Times in a minute", 3, 2, 20),
    "mentions": ("Too many mentions", "Pinging many people or roles in one message.", "Most mentions allowed", 5, 1, 50),
    "emojis": ("Too many emoji", "Messages full of emoji.", "Most emoji allowed", 10, 1, 100),
    "caps": ("Too many capitals", "Longer messages mostly in capitals.", "Most capitals allowed (%)", 70, 20, 100),
    "zalgo": ("Zalgo text", "Text with piles of marks that spill over other messages.", "", 0, 0, 0),
    "spoilers": ("Too many spoilers", "Messages with many hidden parts.", "Most spoilers allowed", 5, 1, 50),
}
PUNISHMENTS = {"timeout": "Time out", "kick": "Kick", "ban": "Ban"}
MAX_PUNISHMENTS = 5
MAX_TIMEOUT_MINUTES = 28 * 24 * 60
MODERATOR_DEFAULTS = {
    "rules": {}, "limits": {}, "words": [], "allowed_sites": [], "exempt_channels": [], "exempt_roles": [],
    "tell_member": True, "punishments": [],
}


def moderator_settings(guild_config):
    settings = section(guild_config, "moderator", MODERATOR_DEFAULTS)
    settings["rules"] = {key: (settings["rules"] or {}).get(key, "off") for key in RULES}
    settings["limits"] = {key: int((settings["limits"] or {}).get(key) or rule[3]) for key, rule in RULES.items() if rule[2]}
    return settings


def clean_site(value):
    site = re.sub(r"^https?://", "", str(value or "").strip().casefold()).split("/")[0].removeprefix("www.")
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", site):
        raise ValueError(f"“{str(value).strip()[:60]}” isn't a site address. Use one like youtube.com.")
    return site


def clean_moderator(form):
    rules, limits = {}, {}
    for key, (label, _help, meaning, default, low, high) in RULES.items():
        action = form.get(f"rule_{key}")
        rules[key] = action if action in RULE_ACTIONS else "off"
        if meaning:
            limits[key] = number(form.get(f"limit_{key}") or default, low, high, label)
    words = list(dict.fromkeys(one_line(word, 60).casefold() for word in re.split(r"[\n,]", form.get("words") or "") if word.strip()))
    if len(words) > 500:
        raise ValueError("The word list can have up to 500 words.")
    if rules["bad_words"] != "off" and not words:
        raise ValueError("Bad words is on, but the word list is empty.")
    sites = list(dict.fromkeys(clean_site(site) for site in re.split(r"[\s,]+", form.get("allowed_sites") or "") if site))[:200]
    punishments = []
    for index, action in enumerate(form.get("punish_action") or []):
        if action not in PUNISHMENTS:
            continue
        step = {
            "action": action,
            "count": number(form["punish_count"][index], 1, 150, "Warnings"),
            "hours": number(form["punish_hours"][index], 1, 8760, "The hours to look back"),
            "minutes": 0,
        }
        minutes = str(form["punish_minutes"][index] or "").strip()
        if action == "timeout":
            step["minutes"] = number(minutes or 60, 1, MAX_TIMEOUT_MINUTES, "Time out length in minutes")
        elif action == "ban" and minutes:
            step["minutes"] = number(minutes, 1, 525600, "Ban length in minutes")
        punishments.append(step)
    if len(punishments) > MAX_PUNISHMENTS:
        raise ValueError(f"Use up to {MAX_PUNISHMENTS} automatic punishments.")
    return {
        "rules": rules, "limits": limits, "words": words, "allowed_sites": sites,
        "exempt_channels": id_list(form.get("exempt_channels")), "exempt_roles": id_list(form.get("exempt_roles")),
        "tell_member": bool(form.get("tell_member")), "punishments": punishments,
    }


INVITE = re.compile(r"(?:discord\.gg|discord(?:app)?\.com/invite|dsc\.gg)/[\w-]+", re.I)
LINK = re.compile(r"https?://([^\s/<>()?#]+)", re.I)
CUSTOM_EMOJI = re.compile(r"<a?:\w{2,32}:\d{15,21}>")
UNICODE_EMOJI = re.compile("[\U0001F1E6-\U0001F1FF]{2}|[\U0001F300-\U0001FAFF\u2600-\u27BF]")
SPOILER = re.compile(r"\|\|.+?\|\|", re.S)


def has_word(text, words):
    """The first listed word in the text, as a whole word. A word ending in *
    also matches longer words that start with it."""
    text = text.casefold()
    for word in words:
        stem = word.rstrip("*")
        ending = "" if word.endswith("*") else r"(?!\w)"
        if stem and re.search(r"(?<!\w)" + re.escape(stem) + ending, text):
            return word
    return ""


def site_allowed(host, allowed):
    host = host.rsplit("@", 1)[-1].split(":")[0].casefold().removeprefix("www.")
    return any(host == site or host.endswith("." + site) for site in allowed)


def broken_rules(settings, text, mention_count=0):
    """Rules this one message breaks, in the order of RULES. Spam and repeated
    text need earlier messages, so the bot counts those itself."""
    rules, limits = settings["rules"], settings["limits"]
    letters = [char for char in CUSTOM_EMOJI.sub("", text) if char.isalpha()]
    capitals = sum(char.isupper() for char in letters)
    marks = sum(0x0300 <= ord(char) <= 0x036F or 0x0489 == ord(char) for char in text)
    checks = {
        "bad_words": lambda: has_word(text, settings["words"]),
        "invites": lambda: INVITE.search(text),
        "links": lambda: any(
            not site_allowed(host, settings["allowed_sites"]) for host in LINK.findall(INVITE.sub("", text)) if "." in host
            and not re.match(r"(www\.)?(discord\.gg|discord(app)?\.com|dsc\.gg)$", host, re.I)),
        "mentions": lambda: mention_count > limits["mentions"],
        "emojis": lambda: len(CUSTOM_EMOJI.findall(text)) + len(UNICODE_EMOJI.findall(text)) > limits["emojis"],
        "caps": lambda: len(letters) >= 12 and capitals * 100 > limits["caps"] * len(letters),
        "zalgo": lambda: marks >= 8 and marks * 2 > len(letters),
        "spoilers": lambda: len(SPOILER.findall(text)) > limits["spoilers"],
    }
    return [key for key, check in checks.items() if rules.get(key, "off") != "off" and check()]


def add_infraction(connection, guild_id, user_id, username, rule, reason, moderator_name="Sana"):
    ensure_essentials_schema(connection)
    connection.execute(
        "INSERT INTO mod_infractions (guild_id, user_id, username, rule, reason, moderator_name, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (str(guild_id), str(user_id), one_line(username, 100), rule, one_line(reason, 500), one_line(moderator_name, 100), now_iso()))


def list_infractions(connection, guild_id, user_id=None, limit=50):
    ensure_essentials_schema(connection)
    where, values = "guild_id = ?", [str(guild_id)]
    if user_id:
        where, values = where + " AND user_id = ?", [*values, str(user_id)]
    rows = connection.execute(f"SELECT * FROM mod_infractions WHERE {where} ORDER BY id DESC LIMIT ?", (*values, limit)).fetchall()
    return [dict(row) for row in rows]


def clear_infractions(connection, guild_id, user_id):
    ensure_essentials_schema(connection)
    count = connection.execute(
        "SELECT COUNT(*) AS n FROM mod_infractions WHERE guild_id = ? AND user_id = ?", (str(guild_id), str(user_id))).fetchone()["n"]
    connection.execute("DELETE FROM mod_infractions WHERE guild_id = ? AND user_id = ?", (str(guild_id), str(user_id)))
    return int(count)


SEVERITY = ("timeout", "kick", "ban")


def punishment_due(connection, guild_id, user_id, punishments):
    """The strictest automatic punishment the newest infraction has just
    reached, or None. Only an exact count sets one off, so it happens once."""
    ensure_essentials_schema(connection)
    due = []
    for step in punishments:
        since = (datetime.now(timezone.utc) - timedelta(hours=step["hours"])).isoformat()
        count = connection.execute(
            "SELECT COUNT(*) AS n FROM mod_infractions WHERE guild_id = ? AND user_id = ? AND created_at >= ?",
            (str(guild_id), str(user_id), since)).fetchone()["n"]
        if int(count) == step["count"]:
            due.append(step)
    return max(due, key=lambda step: SEVERITY.index(step["action"]), default=None)


def add_tempban(connection, guild_id, user_id, username, minutes):
    ensure_essentials_schema(connection)
    until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
    connection.execute(
        "INSERT INTO mod_tempbans (guild_id, user_id, username, unban_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (guild_id, user_id) DO UPDATE SET unban_at = excluded.unban_at",
        (str(guild_id), str(user_id), one_line(username, 100), until))


def due_tempbans(connection):
    ensure_essentials_schema(connection)
    return [dict(row) for row in connection.execute("SELECT * FROM mod_tempbans WHERE unban_at <= ?", (now_iso(),)).fetchall()]


def remove_tempban(connection, guild_id, user_id):
    ensure_essentials_schema(connection)
    connection.execute("DELETE FROM mod_tempbans WHERE guild_id = ? AND user_id = ?", (str(guild_id), str(user_id)))


def parse_length(text):
    """Minutes in "30m", "2h", "7d" or "1w". Raises ValueError."""
    match = re.fullmatch(r"\s*(\d{1,6})\s*([mhdw])\w*\s*", str(text or "").casefold())
    if not match or not int(match[1]):
        raise ValueError("Write the length like 30m, 2h, 7d or 1w.")
    return int(match[1]) * {"m": 1, "h": 60, "d": 1440, "w": 10080}[match[2]]


# -- honeypot --------------------------------------------------------------

HONEYPOT_ACTIONS = {
    "softban": "Kick them and delete their recent messages", "ban": "Ban them",
    "kick": "Kick them", "timeout": "Time them out for a day",
}
HONEYPOT_DEFAULTS = {"channel": "", "action": "softban", "delete_hours": 24, "exempt_roles": []}
HONEYPOT_WARNING = "**Don't post here.** This channel is a trap for spam bots. Anyone who sends a message here is removed from the server automatically."


def honeypot_settings(guild_config):
    return section(guild_config, "honeypot", HONEYPOT_DEFAULTS)


def clean_honeypot(form, used_channels):
    """used_channels: {channel ID: what Sana uses it for}."""
    channel = digits(form.get("channel"))
    if not channel:
        raise ValueError("Choose the trap channel.")
    if channel in used_channels:
        raise ValueError(f"Sana already uses that channel ({used_channels[channel]}). Pick one nobody needs to post in.")
    if form.get("action") not in HONEYPOT_ACTIONS:
        raise ValueError("Choose what happens to someone who posts there.")
    if not form.get("understood"):
        raise ValueError("Tick the box to confirm nobody should ever post in that channel.")
    return {"channel": channel, "action": form.get("action"), "exempt_roles": id_list(form.get("exempt_roles")),
            "delete_hours": number(form.get("delete_hours") or 0, 0, 168, "Hours of messages to delete")}


# -- starboards ------------------------------------------------------------

MAX_STARBOARDS = 10
STARBOARD_DEFAULTS = {
    "name": "Starboard", "enabled": True, "channel": "", "emojis": ["⭐"], "threshold": 3, "color": "#f5b301",
    "only_channels": [], "skip_channels": [], "role_ids": [], "self_star": False, "bot_messages": True,
    "max_age_days": 0, "remove_below": True, "remove_deleted": True,
}


def starboards(guild_config):
    return [{**STARBOARD_DEFAULTS, **board} for board in (guild_config or {}).get("starboards") or [] if isinstance(board, dict) and board.get("id")]


def emoji_key(value):
    """How an emoji is compared: a custom one by its ID, others without the
    invisible "show as emoji" mark."""
    match = re.search(r":(\d{15,21})>?$", str(value or ""))
    return match[1] if match else str(value or "").replace("\ufe0f", "")


def clean_starboard(form, existing=None):
    name = one_line(form.get("name"), 60)
    if not name:
        raise ValueError("Give the starboard a name.")
    board = {
        "id": (existing or {}).get("id") or secrets.token_hex(4), "name": name, "enabled": (existing or {}).get("enabled", True),
        "channel": digits(form.get("channel")), "threshold": number(form.get("threshold"), 1, 1000, "Reactions needed"),
        "emojis": list(dict.fromkeys(str(form.get("emojis") or "").split()))[:10], "color": clean_color(form.get("color")),
        "only_channels": id_list(form.get("only_channels")), "skip_channels": id_list(form.get("skip_channels")),
        "role_ids": id_list(form.get("role_ids")), "max_age_days": number(form.get("max_age_days") or 0, 0, 3650, "Oldest message in days"),
        **{key: bool(form.get(key)) for key in ("self_star", "bot_messages", "remove_below", "remove_deleted")},
    }
    if not board["channel"]:
        raise ValueError("Choose the channel starred messages are posted in.")
    return board


def starboard_post(connection, board_id, message_id):
    ensure_essentials_schema(connection)
    row = connection.execute(
        "SELECT * FROM starboard_posts WHERE board_id = ? AND message_id = ?", (str(board_id), str(message_id))).fetchone()
    return dict(row) if row else None


def starboard_posts_for(connection, guild_id, message_id):
    ensure_essentials_schema(connection)
    return [dict(row) for row in connection.execute(
        "SELECT * FROM starboard_posts WHERE guild_id = ? AND message_id = ?", (str(guild_id), str(message_id))).fetchall()]


def save_starboard_post(connection, guild_id, board_id, message_id, channel_id, post_id, post_channel_id, stars):
    connection.execute(
        "INSERT INTO starboard_posts (guild_id, board_id, message_id, channel_id, post_id, post_channel_id, stars, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (board_id, message_id) DO UPDATE SET "
        "post_id = excluded.post_id, post_channel_id = excluded.post_channel_id, stars = excluded.stars",
        (str(guild_id), str(board_id), str(message_id), str(channel_id), str(post_id), str(post_channel_id), int(stars), now_iso()))


def delete_starboard_post(connection, board_id, message_id):
    connection.execute("DELETE FROM starboard_posts WHERE board_id = ? AND message_id = ?", (str(board_id), str(message_id)))


# -- achievements ----------------------------------------------------------

MAX_ACHIEVEMENTS = 100
MAX_TIERS = 5
# key: (label, what one of them is called)
METRICS = {
    "messages": ("Send messages", "messages"),
    "voice": ("Spend minutes in voice chat", "minutes in voice"),
    "reactions": ("React to messages", "reactions"),
    "threads": ("Start or join threads", "threads"),
    "boost": ("Boost the server", "boosts"),
    "role": ("Get a certain role", "role"),
}
ONE_TIME_METRICS = ("boost", "role")
ANNOUNCE = {"same": "Where they unlocked it", "channel": "A channel I choose", "dm": "A private message", "off": "Nowhere"}
ACHIEVEMENT_DEFAULTS = {
    "announce": "same", "channel": "", "message": "{user} unlocked **{achievement}**!",
    "nearly": False, "count_earlier": False,
}
STARTERS = (
    ("First words", "💬", "messages", ((1, ""),)),
    ("Chatterbox", "🗣️", "messages", ((100, "Bronze"), (1000, "Silver"), (10000, "Gold"))),
    ("Tuned in", "🎧", "voice", ((60, ""),)),
    ("Night owl", "🦉", "voice", ((600, "Bronze"), (3000, "Silver"), (12000, "Gold"))),
    ("First reaction", "👍", "reactions", ((1, ""),)),
    ("Hype crew", "🎉", "reactions", ((50, "Bronze"), (500, "Silver"), (2500, "Gold"))),
    ("Off on a tangent", "🧵", "threads", ((1, ""),)),
    ("Deep diver", "🤿", "threads", ((10, "Bronze"), (50, "Silver"), (200, "Gold"))),
    ("Booster", "🚀", "boost", ((1, ""),)),
)


def achievement_settings(guild_config):
    return section(guild_config, "achievements", ACHIEVEMENT_DEFAULTS)


def clean_achievement_settings(form):
    announce = form.get("announce")
    if announce not in ANNOUNCE:
        raise ValueError("Choose where unlocks are announced.")
    result = {"announce": announce, "channel": digits(form.get("channel")),
              "message": clean_text(form.get("message"), "Message", 500) or ACHIEVEMENT_DEFAULTS["message"],
              "nearly": bool(form.get("nearly")), "count_earlier": bool(form.get("count_earlier"))}
    if announce == "channel" and not result["channel"]:
        raise ValueError("Choose the channel for announcements.")
    return result


def clean_achievement(form):
    """(name, definition) from the form."""
    name = one_line(form.get("name"), 60)
    metric = form.get("metric")
    if not name or metric not in METRICS:
        raise ValueError("Give the achievement a name and choose what it's for.")
    definition = {"description": one_line(form.get("description"), 200), "emoji": one_line(form.get("emoji"), 80) or "🏆",
                  "metric": metric, "tiers": []}
    if metric == "role":
        definition["role_id"] = digits(form.get("metric_role"))
        if not definition["role_id"]:
            raise ValueError("Choose the role that unlocks it.")
    goals = form.get("tier_goal") or []
    for index, goal in enumerate(goals[:1] if metric in ONE_TIME_METRICS else goals):
        if metric in ONE_TIME_METRICS:
            goal = 1
        elif not str(goal or "").strip():
            continue
        definition["tiers"].append({
            "goal": number(goal, 1, 100_000_000, "The amount needed"), "name": one_line(form["tier_name"][index], 30),
            "xp": number(form["tier_xp"][index] or 0, 0, 1_000_000, "XP"),
            "add_role": digits(form["tier_add_role"][index]), "remove_role": digits(form["tier_remove_role"][index]),
        })
    if not definition["tiers"]:
        raise ValueError("Say how many are needed.")
    if len(definition["tiers"]) > MAX_TIERS:
        raise ValueError(f"Use up to {MAX_TIERS} tiers.")
    definition["tiers"].sort(key=lambda tier: tier["goal"])
    if len({tier["goal"] for tier in definition["tiers"]}) < len(definition["tiers"]):
        raise ValueError("Each tier needs a different amount.")
    return name, definition


def list_achievements(connection, guild_id=None):
    ensure_essentials_schema(connection)
    where, values = ("WHERE guild_id = ? ", (str(guild_id),)) if guild_id is not None else ("", ())
    result = []
    for row in connection.execute(f"SELECT * FROM sana_achievements {where}ORDER BY id", values).fetchall():
        item = dict(row)
        item["definition"] = json.loads(item["definition"] or "{}")
        item["enabled"] = bool(item["enabled"])
        result.append(item)
    return result


def save_achievement(connection, guild_id, name, definition, achievement_id=None):
    ensure_essentials_schema(connection)
    body = json.dumps(definition, ensure_ascii=False)
    if achievement_id:
        connection.execute("UPDATE sana_achievements SET name = ?, definition = ? WHERE guild_id = ? AND id = ?",
                           (name, body, str(guild_id), int(achievement_id)))
        return
    count = connection.execute("SELECT COUNT(*) AS n FROM sana_achievements WHERE guild_id = ?", (str(guild_id),)).fetchone()["n"]
    if int(count) >= MAX_ACHIEVEMENTS:
        raise ValueError(f"A server can have up to {MAX_ACHIEVEMENTS} achievements.")
    connection.execute("INSERT INTO sana_achievements (guild_id, name, definition, created_at) VALUES (?, ?, ?, ?)",
                       (str(guild_id), name, body, now_iso()))


def set_achievement_enabled(connection, guild_id, achievement_id, enabled):
    connection.execute("UPDATE sana_achievements SET enabled = ? WHERE guild_id = ? AND id = ?", (1 if enabled else 0, str(guild_id), int(achievement_id)))


def add_starters(connection, guild_id):
    """The nine starter achievements, skipping names already there."""
    names = {item["name"].casefold() for item in list_achievements(connection, guild_id)}
    added = 0
    for name, emoji, metric, tiers in STARTERS:
        if name.casefold() not in names:
            save_achievement(connection, guild_id, name, {"description": "", "emoji": emoji, "metric": metric, "tiers": [
                {"goal": goal, "name": tier, "xp": 0, "add_role": "", "remove_role": ""} for goal, tier in tiers]})
            added += 1
    return added


def delete_achievement(connection, guild_id, achievement_id):
    ensure_essentials_schema(connection)
    connection.execute("DELETE FROM sana_achievements WHERE guild_id = ? AND id = ?", (str(guild_id), int(achievement_id)))
    connection.execute("DELETE FROM sana_achievement_unlocks WHERE guild_id = ? AND achievement_id = ?", (str(guild_id), int(achievement_id)))


def reset_achievements(connection, guild_id, user_id=None):
    """Forget progress and unlocks, for one member or everyone."""
    ensure_essentials_schema(connection)
    where, values = "guild_id = ?", [str(guild_id)]
    if user_id:
        where, values = where + " AND user_id = ?", [*values, str(user_id)]
    for table in ("sana_achievement_progress", "sana_achievement_unlocks"):
        connection.execute(f"DELETE FROM {table} WHERE {where}", values)


def add_progress(connection, guild_id, user_id, metric, amount, count_earlier=False):
    """Add to a member's count. Returns (before, after)."""
    key = (str(guild_id), str(user_id), metric)
    row = connection.execute(
        "SELECT amount FROM sana_achievement_progress WHERE guild_id = ? AND user_id = ? AND metric = ?", key).fetchone()
    before = int(row["amount"]) if row else 0
    start = before
    if row is None and count_earlier and metric in ("messages", "voice"):
        from levels import ensure_levels_schema

        ensure_levels_schema(connection)
        earlier = connection.execute(
            "SELECT message_count, voice_minutes FROM level_members WHERE guild_id = ? AND user_id = ?", key[:2]).fetchone()
        if earlier:
            start = int(earlier["message_count" if metric == "messages" else "voice_minutes"] or 0)
    after = start + int(amount)
    connection.execute(
        "INSERT INTO sana_achievement_progress (guild_id, user_id, metric, amount) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (guild_id, user_id, metric) DO UPDATE SET amount = excluded.amount", (*key, after))
    return before, after


def member_achievements(connection, guild_id, user_id):
    """({metric: amount}, {(achievement ID, tier number)})."""
    ensure_essentials_schema(connection)
    values = (str(guild_id), str(user_id))
    amounts = connection.execute("SELECT metric, amount FROM sana_achievement_progress WHERE guild_id = ? AND user_id = ?", values).fetchall()
    unlocks = connection.execute("SELECT achievement_id, tier FROM sana_achievement_unlocks WHERE guild_id = ? AND user_id = ?", values).fetchall()
    return {row["metric"]: int(row["amount"]) for row in amounts}, {(int(row["achievement_id"]), int(row["tier"])) for row in unlocks}


def metric_key(definition):
    """Role achievements are counted per role."""
    return f"role:{definition.get('role_id')}" if definition["metric"] == "role" else definition["metric"]


def record_activity(connection, guild_id, counts, count_earlier=False):
    """Save {(user ID, name, metric key): amount} and return what it unlocked:
    [{"user_id", "kind": "unlock" or "nearly", "item", "tier"}]."""
    items = [item for item in list_achievements(connection, guild_id) if item["enabled"]]
    events = []
    for (user_id, name, metric), amount in counts.items():
        before, after = add_progress(connection, guild_id, user_id, metric, amount, count_earlier)
        have = None
        for item in items:
            if metric_key(item["definition"]) != metric:
                continue
            for index, tier in enumerate(item["definition"]["tiers"]):
                if after >= tier["goal"]:
                    if have is None:
                        have = member_achievements(connection, guild_id, user_id)[1]
                    if (item["id"], index) in have:
                        continue
                    connection.execute(
                        "INSERT INTO sana_achievement_unlocks (guild_id, user_id, achievement_id, tier, username, unlocked_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (str(guild_id), str(user_id), item["id"], index, one_line(name, 100), now_iso()))
                    events.append({"user_id": str(user_id), "kind": "unlock", "item": item, "tier": tier})
                elif tier["goal"] >= 4 and before * 4 < tier["goal"] * 3 <= after * 4:
                    events.append({"user_id": str(user_id), "kind": "nearly", "item": item, "tier": tier, "amount": after})
    return events


def tier_title(item, tier):
    return f"{item['name']} ({tier['name']})" if tier.get("name") else item["name"]


def unlock_counts(connection, guild_id):
    """{achievement ID: members who have it}."""
    ensure_essentials_schema(connection)
    rows = connection.execute(
        "SELECT achievement_id, COUNT(DISTINCT user_id) AS n FROM sana_achievement_unlocks WHERE guild_id = ? GROUP BY achievement_id",
        (str(guild_id),)).fetchall()
    return {int(row["achievement_id"]): int(row["n"]) for row in rows}
