"""Levels, XP, daily activity streaks, member of the week and server anniversaries.

How XP works
------------
A member earns a random 15-25 XP for a message, at most once a minute, so
spamming does not help. XP is multiplied by the server's XP rate. The XP needed
to go from level L to the next is ``5*L*L + 50*L + 100``, the same curve the
server's previous levelling bot used, so imported levels carry on unchanged.

Every XP award is written straight away in a worker thread (one small write per
member per minute at most). It also adds to that day's row in
``level_daily_activity``; streaks and member of the week are worked out from
those rows. Only counts are saved, never what anyone wrote.

The bot registers ``LevelTracker`` with ``register_level_listeners``. The
website's Levels page (``dashboard_levels.py``) edits the settings, runs the
one-time MEE6 import and shows the public leaderboard.
"""

import asyncio
import json
import random
from datetime import date, datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sana_services import ACTIVITY_SERVICES, default_features

LEVELS_CONFIG_KEY = "levels"
XP_MIN = 15
XP_MAX = 25
XP_COOLDOWN_SECONDS = 60
MAX_LEVEL = 500
LEADERBOARD_SIZE = 10
DAY_BONUS = 0.10  # member of the week: +10% of the week's XP per active day
ANNOUNCE_MODES = ("current", "channel", "dm", "off")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
CATCH_UP_HOURS = 24  # post a missed weekly pick if Sana was offline for less than this
DEFAULT_LEVEL_UP_MESSAGE = "🎉 {player} just reached **level {level}**!"
DEFAULT_MEMBER_OF_WEEK_MESSAGE = "🏆 Congratulations {player}, you are this week's Member of the Week!"
DEFAULT_ANNIVERSARY_MESSAGE = "🎂 Happy server anniversary! Thank you for being part of {server}."
MAX_MESSAGE_LENGTH = 500
MEE6_URL = "https://mee6.xyz/api/plugins/levels/leaderboard/{guild_id}?page={page}&limit=1000"
MEE6_PAGE_SIZE = 1000
MEE6_MAX_PAGES = 20

DEFAULT_LEVEL_SETTINGS = {
    "announce": "current",
    "announce_channel": None,
    "message": DEFAULT_LEVEL_UP_MESSAGE,
    "xp_rate": 1.0,
    "no_xp_channels": [],
    "no_xp_roles": [],
    "role_rewards": [],
    "stack_rewards": True,
    "restore_roles_on_rejoin": True,
    "role_sync_requested": "",
    "motw_channel": None,
    "motw_day": "monday",
    "motw_time": "12:00",
    "motw_role": None,
    "motw_no_repeat": True,
    "motw_message": DEFAULT_MEMBER_OF_WEEK_MESSAGE,
    "anniversary_channel": None,
    "anniversary_time": "12:00",
    "anniversary_message": DEFAULT_ANNIVERSARY_MESSAGE,
}


# -- settings ------------------------------------------------------------


def _id_or_none(value):
    text = str(value or "").strip()
    return text if text.isdigit() else None


def _id_list(values):
    if isinstance(values, str):
        values = values.replace(",", " ").split()
    result = []
    for value in values or []:
        text = _id_or_none(value)
        if text and text not in result:
            result.append(text)
    return result


def _time_or_default(value, default):
    text = str(value or "").strip()
    try:
        hours, minutes = text.split(":")
        hours, minutes = int(hours), int(minutes)
    except (ValueError, AttributeError):
        return default
    if 0 <= hours <= 23 and 0 <= minutes <= 59:
        return f"{hours:02d}:{minutes:02d}"
    return default


def clean_role_rewards(rewards):
    cleaned = {}
    for reward in rewards or []:
        if not isinstance(reward, dict):
            continue
        role_id = _id_or_none(reward.get("role_id"))
        try:
            level = int(reward.get("level"))
        except (TypeError, ValueError):
            continue
        if not role_id or not 1 <= level <= MAX_LEVEL:
            continue
        cleaned[role_id] = {"level": level, "role_id": role_id, "role_name": str(reward.get("role_name") or "")[:100]}
    return sorted(cleaned.values(), key=lambda item: (item["level"], item["role_id"]))


def level_settings(guild_config):
    """This server's level settings, with defaults filled in and bad values fixed."""
    stored = (guild_config or {}).get(LEVELS_CONFIG_KEY) or {}
    settings = {**DEFAULT_LEVEL_SETTINGS, **stored}
    if settings["announce"] not in ANNOUNCE_MODES:
        settings["announce"] = "current"
    for key in ("announce_channel", "motw_channel", "motw_role", "anniversary_channel"):
        settings[key] = _id_or_none(settings.get(key))
    try:
        settings["xp_rate"] = min(5.0, max(0.1, float(settings.get("xp_rate") or 1.0)))
    except (TypeError, ValueError):
        settings["xp_rate"] = 1.0
    settings["no_xp_channels"] = _id_list(settings.get("no_xp_channels"))
    settings["no_xp_roles"] = _id_list(settings.get("no_xp_roles"))
    settings["role_rewards"] = clean_role_rewards(settings.get("role_rewards"))
    settings["stack_rewards"] = bool(settings.get("stack_rewards"))
    settings["restore_roles_on_rejoin"] = bool(settings.get("restore_roles_on_rejoin"))
    settings["motw_no_repeat"] = bool(settings.get("motw_no_repeat"))
    day = str(settings.get("motw_day") or "monday").lower()
    settings["motw_day"] = day if day in WEEKDAYS else "monday"
    settings["motw_time"] = _time_or_default(settings.get("motw_time"), "12:00")
    settings["anniversary_time"] = _time_or_default(settings.get("anniversary_time"), "12:00")
    for key, default in (
        ("message", DEFAULT_LEVEL_UP_MESSAGE),
        ("motw_message", DEFAULT_MEMBER_OF_WEEK_MESSAGE),
        ("anniversary_message", DEFAULT_ANNIVERSARY_MESSAGE),
    ):
        text = str(settings.get(key) or "").strip()[:MAX_MESSAGE_LENGTH]
        settings[key] = text or default
    settings["role_sync_requested"] = str(settings.get("role_sync_requested") or "")
    return settings


def features_of(guild_config):
    guild_config = guild_config or {}
    if guild_config.get("bot_access_disabled"):
        return {key: False for key in default_features()}
    stored = guild_config.get("features") or {}
    return {key: bool(stored.get(key, default)) for key, default in default_features().items()}


def tracking_enabled(guild_config):
    features = features_of(guild_config)
    return any(features.get(key) for key in ACTIVITY_SERVICES)


def fill_message(template, **values):
    """Fill {player}, {level} and friends without failing on other braces."""
    text = template
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def ordinal(number):
    number = int(number)
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


# -- level maths ---------------------------------------------------------


def xp_for_next_level(level):
    level = int(level)
    return 5 * level * level + 50 * level + 100


def total_xp_for_level(level):
    return sum(xp_for_next_level(step) for step in range(max(0, int(level))))


def level_from_xp(xp):
    remaining = max(0, int(xp or 0))
    level = 0
    while level < MAX_LEVEL and remaining >= xp_for_next_level(level):
        remaining -= xp_for_next_level(level)
        level += 1
    return level


def level_progress(xp):
    """(level, XP into this level, XP this level needs)."""
    level = level_from_xp(xp)
    into = max(0, int(xp or 0)) - total_xp_for_level(level)
    return level, into, xp_for_next_level(level)


def progress_bar(into, needed, width=12):
    filled = 0 if needed <= 0 else min(width, int(width * into / needed))
    return "▰" * filled + "▱" * (width - filled)


def roll_xp(rate=1.0, rng=random):
    return max(1, round(rng.randint(XP_MIN, XP_MAX) * float(rate or 1.0)))


def reward_role_changes(rewards, level, stack=True):
    """(role ids to have, reward role ids to take away) for a member at this level."""
    earned = [reward for reward in rewards if reward["level"] <= level]
    reward_ids = {reward["role_id"] for reward in rewards}
    if not earned:
        return set(), set()
    if stack:
        return {reward["role_id"] for reward in earned}, set()
    top_level = max(reward["level"] for reward in earned)
    keep = {reward["role_id"] for reward in earned if reward["level"] == top_level}
    return keep, reward_ids - keep


# -- database ------------------------------------------------------------


def ensure_levels_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS level_members (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            username TEXT NOT NULL DEFAULT '',
            xp INTEGER NOT NULL DEFAULT 0,
            level INTEGER NOT NULL DEFAULT 0,
            message_count INTEGER NOT NULL DEFAULT 0,
            imported_xp INTEGER NOT NULL DEFAULT 0,
            imported_messages INTEGER NOT NULL DEFAULT 0,
            current_streak INTEGER NOT NULL DEFAULT 0,
            best_streak INTEGER NOT NULL DEFAULT 0,
            last_active_day TEXT NOT NULL DEFAULT '',
            last_xp_at TEXT NOT NULL DEFAULT '',
            first_joined_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (guild_id, user_id)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS level_daily_activity (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            day TEXT NOT NULL,
            xp INTEGER NOT NULL DEFAULT 0,
            messages INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (guild_id, user_id, day)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS member_of_week (
            guild_id TEXT NOT NULL,
            week_start TEXT NOT NULL,
            user_id TEXT NOT NULL DEFAULT '',
            username TEXT NOT NULL DEFAULT '',
            score REAL NOT NULL DEFAULT 0,
            xp INTEGER NOT NULL DEFAULT 0,
            active_days INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (guild_id, week_start)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS anniversary_posts (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            years INTEGER NOT NULL,
            posted_on TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (guild_id, user_id, years)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS level_import_staging (
            guild_id TEXT PRIMARY KEY,
            source TEXT NOT NULL DEFAULT '',
            payload TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_level_members_xp ON level_members (guild_id, xp)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_level_members_streak ON level_members (guild_id, current_streak)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_level_members_best ON level_members (guild_id, best_streak)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_level_daily_day ON level_daily_activity (guild_id, day)")


def _previous_day(day_text):
    return (date.fromisoformat(day_text) - timedelta(days=1)).isoformat()


def award_xp(connection, guild_id, user_id, username, amount, day, now_iso):
    """Add XP for one message and update the day's activity and the streak."""
    guild_id, user_id = str(guild_id), str(user_id)
    row = connection.execute(
        "SELECT xp, current_streak, best_streak, last_active_day FROM level_members WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    old_xp = int(row["xp"]) if row else 0
    new_xp = old_xp + int(amount)
    last_day = row["last_active_day"] if row else ""
    current = int(row["current_streak"]) if row else 0
    if last_day == day:
        streak = max(1, current)
    elif last_day and last_day == _previous_day(day):
        streak = current + 1
    else:
        streak = 1
    best = max(streak, int(row["best_streak"]) if row else 0)
    new_level = level_from_xp(new_xp)
    if row:
        connection.execute("""
            UPDATE level_members
            SET username = ?, xp = ?, level = ?, message_count = message_count + 1,
                current_streak = ?, best_streak = ?, last_active_day = ?, last_xp_at = ?, updated_at = ?
            WHERE guild_id = ? AND user_id = ?
        """, (username, new_xp, new_level, streak, best, day, now_iso, now_iso, guild_id, user_id))
    else:
        connection.execute("""
            INSERT INTO level_members (
                guild_id, user_id, username, xp, level, message_count,
                current_streak, best_streak, last_active_day, last_xp_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
        """, (guild_id, user_id, username, new_xp, new_level, streak, best, day, now_iso, now_iso))
    connection.execute("""
        INSERT INTO level_daily_activity (guild_id, user_id, day, xp, messages)
        VALUES (?, ?, ?, ?, 1)
        ON CONFLICT (guild_id, user_id, day) DO UPDATE SET
            xp = level_daily_activity.xp + excluded.xp,
            messages = level_daily_activity.messages + 1
    """, (guild_id, user_id, day, int(amount)))
    return {
        "xp": new_xp,
        "old_level": level_from_xp(old_xp),
        "level": new_level,
        "streak": streak,
        "best_streak": best,
    }


def member_row(connection, guild_id, user_id):
    row = connection.execute(
        "SELECT * FROM level_members WHERE guild_id = ? AND user_id = ?",
        (str(guild_id), str(user_id)),
    ).fetchone()
    return dict(row) if row else None


def member_rank(connection, guild_id, xp):
    return int(connection.execute(
        "SELECT COUNT(*) FROM level_members WHERE guild_id = ? AND xp > ?",
        (str(guild_id), int(xp)),
    ).fetchone()[0]) + 1


def shown_streak(row, today):
    """The current streak, or 0 when the member missed yesterday."""
    if not row or not row.get("last_active_day"):
        return 0
    if row["last_active_day"] in (today, _previous_day(today)):
        return int(row.get("current_streak") or 0)
    return 0


def xp_leaderboard(connection, guild_id, limit=LEADERBOARD_SIZE, offset=0):
    rows = connection.execute("""
        SELECT user_id, username, xp, level, message_count
        FROM level_members
        WHERE guild_id = ? AND xp > 0
        ORDER BY xp DESC, user_id
        LIMIT ? OFFSET ?
    """, (str(guild_id), int(limit), int(offset))).fetchall()
    result = []
    for position, row in enumerate(rows, start=offset + 1):
        level, into, needed = level_progress(row["xp"])
        result.append({**dict(row), "rank": position, "level": level, "into": into, "needed": needed})
    return result


def xp_member_count(connection, guild_id):
    return int(connection.execute(
        "SELECT COUNT(*) FROM level_members WHERE guild_id = ? AND xp > 0", (str(guild_id),),
    ).fetchone()[0])


def streak_leaderboards(connection, guild_id, today, limit=LEADERBOARD_SIZE):
    """(top current streaks, top best streaks)."""
    yesterday = _previous_day(today)
    current = connection.execute("""
        SELECT user_id, username, current_streak AS streak, best_streak
        FROM level_members
        WHERE guild_id = ? AND current_streak > 0 AND last_active_day >= ?
        ORDER BY current_streak DESC, best_streak DESC, user_id
        LIMIT ?
    """, (str(guild_id), yesterday, int(limit))).fetchall()
    best = connection.execute("""
        SELECT user_id, username, best_streak AS streak, current_streak
        FROM level_members
        WHERE guild_id = ? AND best_streak > 0
        ORDER BY best_streak DESC, user_id
        LIMIT ?
    """, (str(guild_id), int(limit))).fetchall()
    return [dict(row) for row in current], [dict(row) for row in best]


def weekly_xp(connection, guild_id, start_day, end_day):
    """{user_id: (xp, active days)} between two days, both included."""
    rows = connection.execute("""
        SELECT user_id, SUM(xp) AS xp, COUNT(*) AS days
        FROM level_daily_activity
        WHERE guild_id = ? AND day >= ? AND day <= ? AND xp > 0
        GROUP BY user_id
    """, (str(guild_id), start_day, end_day)).fetchall()
    return {row["user_id"]: (int(row["xp"]), int(row["days"])) for row in rows}


def member_of_week_score(xp, days):
    return round(xp * (1 + DAY_BONUS * days), 2)


def rank_member_of_week(totals, exclude=(), eligible=None):
    """Candidates best first: [(user_id, score, xp, days)]."""
    ranked = []
    for user_id, (xp, days) in totals.items():
        if user_id in exclude or (eligible is not None and user_id not in eligible):
            continue
        ranked.append((user_id, member_of_week_score(xp, days), xp, days))
    ranked.sort(key=lambda item: (-item[1], -item[3], -item[2], item[0]))
    return ranked


def week_post_date(local_now, day_name, time_text):
    """The most recent weekly post moment at or before now, as a date (or None if
    it was more than CATCH_UP_HOURS ago, so a late switch-on waits a week)."""
    target_weekday = WEEKDAYS.index(day_name)
    hours, minutes = (int(part) for part in time_text.split(":"))
    days_back = (local_now.weekday() - target_weekday) % 7
    moment = (local_now - timedelta(days=days_back)).replace(hour=hours, minute=minutes, second=0, microsecond=0)
    if moment > local_now:
        moment -= timedelta(days=7)
    if local_now - moment > timedelta(hours=CATCH_UP_HOURS):
        return None
    return moment.date()


def claim_member_of_week(connection, guild_id, post_day, now_iso, no_repeat=True, eligible=None):
    """Pick and save the member of the week for the 7 days before post_day.

    Returns None if this week was already handled, {} if nobody was active,
    else the winner row. The save happens first, so two Sana processes can never
    post the same week twice."""
    week_key = post_day.isoformat()
    existing = connection.execute(
        "SELECT 1 FROM member_of_week WHERE guild_id = ? AND week_start = ?",
        (str(guild_id), week_key),
    ).fetchone()
    if existing:
        return None
    start_day = (post_day - timedelta(days=7)).isoformat()
    end_day = (post_day - timedelta(days=1)).isoformat()
    exclude = set()
    previous = None
    if no_repeat:
        previous = connection.execute("""
            SELECT user_id FROM member_of_week
            WHERE guild_id = ? AND week_start < ? AND user_id != ''
            ORDER BY week_start DESC LIMIT 1
        """, (str(guild_id), week_key)).fetchone()
        if previous:
            exclude.add(previous["user_id"])
    ranked = rank_member_of_week(weekly_xp(connection, guild_id, start_day, end_day), exclude, eligible)
    winner = {}
    if ranked:
        user_id, score, xp, days = ranked[0]
        stored = member_row(connection, guild_id, user_id) or {}
        winner = {"user_id": user_id, "username": stored.get("username") or "", "score": score,
                  "xp": xp, "active_days": days, "start_day": start_day, "end_day": end_day}
    cursor = connection.execute("""
        INSERT INTO member_of_week (guild_id, week_start, user_id, username, score, xp, active_days, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (guild_id, week_start) DO NOTHING
    """, (str(guild_id), week_key, winner.get("user_id", ""), winner.get("username", ""),
          winner.get("score", 0), winner.get("xp", 0), winner.get("active_days", 0), now_iso))
    if getattr(cursor, "rowcount", 1) == 0:
        return None
    previous_id = previous["user_id"] if previous else ""
    if not previous_id:
        row = connection.execute("""
            SELECT user_id FROM member_of_week
            WHERE guild_id = ? AND week_start < ? AND user_id != ''
            ORDER BY week_start DESC LIMIT 1
        """, (str(guild_id), week_key)).fetchone()
        previous_id = row["user_id"] if row else ""
    winner["previous_user_id"] = previous_id
    return winner


def member_of_week_history(connection, guild_id, limit=10):
    rows = connection.execute("""
        SELECT week_start, user_id, username, score, xp, active_days
        FROM member_of_week
        WHERE guild_id = ? AND user_id != ''
        ORDER BY week_start DESC
        LIMIT ?
    """, (str(guild_id), int(limit))).fetchall()
    return [dict(row) for row in rows]


# -- anniversaries ---------------------------------------------------------


def anniversary_years(joined, today):
    """Full years since joined if today is the anniversary, else 0.
    Members who joined on 29 February are congratulated on 28 February in other years."""
    if joined is None:
        return 0
    if isinstance(joined, datetime):
        joined = joined.date()
    years = today.year - joined.year
    if years < 1:
        return 0
    if (joined.month, joined.day) == (today.month, today.day):
        return years
    if (joined.month, joined.day) == (2, 29) and (today.month, today.day) == (2, 28):
        try:
            date(today.year, 2, 29)
        except ValueError:
            return years
    return 0


def remember_join_dates(connection, guild_id, members, now_iso):
    """Keep the earliest join date seen for each member, so rejoining does not
    reset their anniversary. members: [(user_id, username, joined_iso)]."""
    for user_id, username, joined_iso in members:
        if not joined_iso:
            continue
        connection.execute("""
            INSERT INTO level_members (guild_id, user_id, username, first_joined_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (guild_id, user_id) DO UPDATE SET
                first_joined_at = CASE
                    WHEN level_members.first_joined_at = '' OR excluded.first_joined_at < level_members.first_joined_at
                    THEN excluded.first_joined_at ELSE level_members.first_joined_at END,
                username = CASE WHEN level_members.username = '' THEN excluded.username ELSE level_members.username END
        """, (str(guild_id), str(user_id), username or "", joined_iso, now_iso))
    rows = connection.execute(
        "SELECT user_id, first_joined_at FROM level_members WHERE guild_id = ? AND first_joined_at != ''",
        (str(guild_id),),
    ).fetchall()
    return {row["user_id"]: row["first_joined_at"] for row in rows}


def claim_anniversaries(connection, guild_id, due, today_iso):
    """Save today's anniversaries; returns only those not announced before.
    due: [(user_id, years)]."""
    claimed = []
    for user_id, years in due:
        cursor = connection.execute("""
            INSERT INTO anniversary_posts (guild_id, user_id, years, posted_on)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (guild_id, user_id, years) DO NOTHING
        """, (str(guild_id), str(user_id), int(years), today_iso))
        if getattr(cursor, "rowcount", 1):
            claimed.append((str(user_id), int(years)))
    return claimed


# -- MEE6 import -----------------------------------------------------------


class LevelImportError(ValueError):
    """A MEE6 import problem, with a message for the website."""


def fetch_mee6_leaderboard(guild_id, opener=urlopen):
    """Read every page of a server's public MEE6 leaderboard. Returns the raw pages."""
    if not str(guild_id).isdigit():
        raise LevelImportError("That is not a Discord server ID.")
    pages = []
    for page in range(MEE6_MAX_PAGES):
        request = Request(
            MEE6_URL.format(guild_id=guild_id, page=page),
            headers={"User-Agent": "Sana-Dashboard (levels import)", "Accept": "application/json"},
        )
        try:
            with opener(request, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            if error.code in (401, 403):
                raise LevelImportError(
                    "MEE6 says this leaderboard is private. In the MEE6 dashboard, open Levels and "
                    "make the leaderboard public, then try again (you can make it private again afterwards)."
                )
            if error.code == 404:
                raise LevelImportError("MEE6 has no leaderboard for this server.")
            if error.code == 429:
                raise LevelImportError("MEE6 is rate limiting requests. Wait a minute and try again.")
            raise LevelImportError(f"MEE6 returned HTTP {error.code}.")
        except (URLError, TimeoutError, OSError) as error:
            raise LevelImportError(f"Could not reach MEE6: {error}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise LevelImportError("MEE6 sent something that is not leaderboard data.")
        pages.append(data)
        players = data.get("players") if isinstance(data, dict) else None
        if not players or len(players) < MEE6_PAGE_SIZE:
            break
    return pages


def parse_mee6_pages(pages):
    """Players and level roles from MEE6 leaderboard data.

    Accepts one page (a dict), a list of pages, or a saved file of either."""
    if isinstance(pages, dict):
        pages = [pages]
    if not isinstance(pages, list) or not pages:
        raise LevelImportError("This is not MEE6 leaderboard data.")
    players = {}
    rewards = []
    found_players_key = False
    for page in pages:
        if not isinstance(page, dict):
            continue
        if "players" in page:
            found_players_key = True
        for player in page.get("players") or []:
            if not isinstance(player, dict):
                continue
            user_id = str(player.get("id") or "").strip()
            if not user_id.isdigit():
                continue
            try:
                xp = max(0, int(player.get("xp") or 0))
                messages = max(0, int(player.get("message_count") or 0))
            except (TypeError, ValueError):
                continue
            username = str(player.get("username") or player.get("global_name") or "")[:100]
            players[user_id] = {"user_id": user_id, "username": username, "xp": xp,
                                "level": level_from_xp(xp), "message_count": messages}
        if not rewards:
            for reward in page.get("role_rewards") or []:
                if not isinstance(reward, dict):
                    continue
                role = reward.get("role") or {}
                rewards.append({
                    "level": reward.get("rank"),
                    "role_id": role.get("id") if isinstance(role, dict) else None,
                    "role_name": role.get("name") if isinstance(role, dict) else "",
                })
    if not found_players_key:
        raise LevelImportError("This is not MEE6 leaderboard data (no players list found).")
    ordered = sorted(players.values(), key=lambda item: (-item["xp"], item["user_id"]))
    return ordered, clean_role_rewards(rewards)


def stage_import(connection, guild_id, source, players, rewards, now_iso):
    payload = json.dumps({"players": players, "role_rewards": rewards})
    connection.execute("""
        INSERT INTO level_import_staging (guild_id, source, payload, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (guild_id) DO UPDATE SET
            source = excluded.source, payload = excluded.payload, created_at = excluded.created_at
    """, (str(guild_id), source, payload, now_iso))


def staged_import(connection, guild_id):
    row = connection.execute(
        "SELECT source, payload, created_at FROM level_import_staging WHERE guild_id = ?",
        (str(guild_id),),
    ).fetchone()
    if not row:
        return None
    data = json.loads(row["payload"] or "{}")
    players = data.get("players") or []
    return {
        "source": row["source"],
        "created_at": row["created_at"],
        "players": players,
        "role_rewards": data.get("role_rewards") or [],
        "total_xp": sum(int(player["xp"]) for player in players),
    }


def discard_staged_import(connection, guild_id):
    connection.execute("DELETE FROM level_import_staging WHERE guild_id = ?", (str(guild_id),))


def apply_import(connection, guild_id, players, now_iso):
    """Use imported XP as each member's starting balance.

    XP a member earned with Sana is kept; importing again replaces the earlier
    import instead of adding it twice. Returns (new members, updated members)."""
    added = updated = 0
    for player in players:
        user_id = str(player["user_id"])
        xp = int(player["xp"])
        messages = int(player.get("message_count") or 0)
        row = connection.execute(
            "SELECT xp, message_count, imported_xp, imported_messages, username FROM level_members WHERE guild_id = ? AND user_id = ?",
            (str(guild_id), user_id),
        ).fetchone()
        if row:
            new_xp = max(0, int(row["xp"]) - int(row["imported_xp"]) + xp)
            new_messages = max(0, int(row["message_count"]) - int(row["imported_messages"]) + messages)
            connection.execute("""
                UPDATE level_members
                SET xp = ?, level = ?, message_count = ?, imported_xp = ?, imported_messages = ?,
                    username = CASE WHEN username = '' THEN ? ELSE username END, updated_at = ?
                WHERE guild_id = ? AND user_id = ?
            """, (new_xp, level_from_xp(new_xp), new_messages, xp, messages,
                  player.get("username") or "", now_iso, str(guild_id), user_id))
            updated += 1
        else:
            connection.execute("""
                INSERT INTO level_members (
                    guild_id, user_id, username, xp, level, message_count,
                    imported_xp, imported_messages, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (str(guild_id), user_id, player.get("username") or "", xp, level_from_xp(xp),
                  messages, xp, messages, now_iso))
            added += 1
    return added, updated


def reset_levels(connection, guild_id):
    """Remove every member's XP, streaks and history for one server."""
    for table in ("level_members", "level_daily_activity", "member_of_week", "anniversary_posts", "level_import_staging"):
        connection.execute(f"DELETE FROM {table} WHERE guild_id = ?", (str(guild_id),))


# -- the bot side ----------------------------------------------------------


def utc_now():
    return datetime.now(timezone.utc)


class LevelTracker:
    """Gives XP for messages and runs the daily and weekly announcements.

    deps keys:
      database: context manager returning a DB connection (commits on exit)
      get_guild_config: callable(guild_id, create=False) -> dict
      guild_now: callable(guild_config) -> aware datetime in the server's time zone
      dashboard_url: base URL of the website (for leaderboard links)
      capture_exception: optional callable(error)
    """

    def __init__(self, bot, deps, rng=None):
        self.bot = bot
        self.deps = deps
        self.rng = rng or random.Random()
        self.cooldowns = {}
        self.anniversary_done = {}
        self.role_syncs_done = {}
        self.role_sync_running = set()

    # -- helpers ---------------------------------------------------------

    def log_error(self, error, where):
        print(f"Levels error in {where}: {error}", flush=True)
        capture = self.deps.get("capture_exception")
        if capture:
            try:
                capture(error)
            except Exception:
                pass

    def guild_config(self, guild_id):
        try:
            return self.deps["get_guild_config"](guild_id, create=False) or {}
        except TypeError:
            return self.deps["get_guild_config"](guild_id) or {}

    def run_db(self, function, *args):
        def work():
            with self.deps["database"]() as connection:
                ensure_levels_schema(connection)
                return function(connection, *args)
        return asyncio.to_thread(work)

    def cooldown_passed(self, guild_id, user_id, now_seconds):
        key = (int(guild_id), int(user_id))
        last = self.cooldowns.get(key)
        if last is not None and now_seconds - last < XP_COOLDOWN_SECONDS:
            return False
        self.cooldowns[key] = now_seconds
        if len(self.cooldowns) > 50000:
            cutoff = now_seconds - XP_COOLDOWN_SECONDS
            self.cooldowns = {item: value for item, value in self.cooldowns.items() if value >= cutoff}
        return True

    # -- XP for messages -------------------------------------------------

    def message_earns_xp(self, message, settings):
        if message.guild is None or getattr(message.author, "bot", False):
            return False
        if getattr(message, "webhook_id", None):
            return False
        channel = message.channel
        channel_ids = {str(getattr(channel, "id", ""))}
        parent_id = getattr(channel, "parent_id", None) or getattr(getattr(channel, "category", None), "id", None)
        if parent_id:
            channel_ids.add(str(parent_id))
        if channel_ids & set(settings["no_xp_channels"]):
            return False
        member_roles = {str(role.id) for role in getattr(message.author, "roles", []) or []}
        if member_roles & set(settings["no_xp_roles"]):
            return False
        return True

    async def on_message(self, message):
        try:
            if message.guild is None or getattr(message.author, "bot", False):
                return
            guild_config = self.guild_config(message.guild.id)
            if not tracking_enabled(guild_config):
                return
            settings = level_settings(guild_config)
            if not self.message_earns_xp(message, settings):
                return
            now = utc_now()
            if not self.cooldown_passed(message.guild.id, message.author.id, now.timestamp()):
                return
            day = self.deps["guild_now"](guild_config).date().isoformat()
            amount = roll_xp(settings["xp_rate"], self.rng)
            username = getattr(message.author, "display_name", None) or getattr(message.author, "name", "")
            result = await self.run_db(
                award_xp, message.guild.id, message.author.id, str(username)[:100], amount, day, now.isoformat(),
            )
            if result["level"] > result["old_level"] and features_of(guild_config).get("levels"):
                await self.apply_role_rewards(message.author, result["level"], settings)
                await self.announce_level_up(message, result["level"], settings)
        except Exception as error:
            self.log_error(error, "on_message")

    async def announce_level_up(self, message, level, settings):
        import discord

        mode = settings["announce"]
        if mode == "off":
            return
        member = message.author
        text = fill_message(
            settings["message"],
            player=member.mention,
            player_name=getattr(member, "display_name", member.name),
            level=level,
            server=message.guild.name,
        )
        mentions = discord.AllowedMentions(everyone=False, roles=False, users=True)
        try:
            if mode == "dm":
                await member.send(text, allowed_mentions=mentions)
                return
            channel = message.channel
            if mode == "channel" and settings["announce_channel"]:
                channel = message.guild.get_channel(int(settings["announce_channel"])) or channel
            await channel.send(text, allowed_mentions=mentions)
        except (discord.Forbidden, discord.HTTPException) as error:
            print(f"Levels: could not send a level-up message in {message.guild.id}: {error}", flush=True)

    async def apply_role_rewards(self, member, level, settings):
        """Give the level roles a member has earned (and in replace mode take
        away the lower ones). Returns the number of roles changed."""
        import discord

        rewards = settings["role_rewards"]
        if not rewards or member is None:
            return 0
        wanted, unwanted = reward_role_changes(rewards, level, settings["stack_rewards"])
        current = {str(role.id) for role in getattr(member, "roles", []) or []}
        guild = member.guild
        to_add = [guild.get_role(int(role_id)) for role_id in wanted - current]
        to_remove = [guild.get_role(int(role_id)) for role_id in unwanted & current]
        to_add = [role for role in to_add if role is not None]
        to_remove = [role for role in to_remove if role is not None]
        changed = 0
        try:
            if to_add:
                await member.add_roles(*to_add, reason=f"Sana level reward (level {level})")
                changed += len(to_add)
            if to_remove:
                await member.remove_roles(*to_remove, reason=f"Sana level reward (level {level})")
                changed += len(to_remove)
        except (discord.Forbidden, discord.HTTPException) as error:
            print(f"Levels: could not change level roles in {guild.id}: {error}", flush=True)
        return changed

    # -- joins -------------------------------------------------------------

    async def on_member_join(self, member):
        try:
            if getattr(member, "bot", False):
                return
            guild_config = self.guild_config(member.guild.id)
            joined = getattr(member, "joined_at", None)
            if joined and features_of(guild_config).get("member_anniversaries"):
                await self.run_db(remember_join_dates, member.guild.id,
                                  [(str(member.id), str(member.name), joined.isoformat())], utc_now().isoformat())
            if not features_of(guild_config).get("levels"):
                return
            settings = level_settings(guild_config)
            if not settings["restore_roles_on_rejoin"] or not settings["role_rewards"]:
                return
            row = await self.run_db(member_row, member.guild.id, member.id)
            if row and int(row["xp"]) > 0:
                await self.apply_role_rewards(member, level_from_xp(row["xp"]), settings)
        except Exception as error:
            self.log_error(error, "on_member_join")

    # -- scheduled jobs ------------------------------------------------------

    async def run_scheduled(self):
        for guild in list(getattr(self.bot, "guilds", []) or []):
            guild_config = self.guild_config(guild.id)
            features = features_of(guild_config)
            settings = level_settings(guild_config)
            try:
                if features.get("member_of_week"):
                    await self.post_member_of_week(guild, guild_config, settings)
                if features.get("member_anniversaries"):
                    await self.post_anniversaries(guild, guild_config, settings)
                if features.get("levels") and settings["role_sync_requested"]:
                    if self.role_syncs_done.get(guild.id) != settings["role_sync_requested"]:
                        self.role_syncs_done[guild.id] = settings["role_sync_requested"]
                        asyncio.create_task(self.sync_level_roles(guild, settings))
            except Exception as error:
                self.log_error(error, f"scheduled jobs for {guild.id}")

    async def post_member_of_week(self, guild, guild_config, settings):
        import discord

        local_now = self.deps["guild_now"](guild_config)
        post_day = week_post_date(local_now, settings["motw_day"], settings["motw_time"])
        if post_day is None:
            return None
        members = getattr(guild, "members", None) or []
        eligible = {str(member.id) for member in members if not getattr(member, "bot", False)} or None
        winner = await self.run_db(
            claim_member_of_week, guild.id, post_day, utc_now().isoformat(), settings["motw_no_repeat"], eligible,
        )
        if not winner or not winner.get("user_id"):
            return winner
        member = guild.get_member(int(winner["user_id"]))
        role_id = settings["motw_role"]
        if role_id:
            role = guild.get_role(int(role_id))
            if role is not None:
                try:
                    previous = winner.get("previous_user_id")
                    previous_member = guild.get_member(int(previous)) if previous else None
                    if previous_member is not None and role in previous_member.roles and previous_member != member:
                        await previous_member.remove_roles(role, reason="Sana: new Member of the Week")
                    if member is not None:
                        await member.add_roles(role, reason="Sana: Member of the Week")
                except (discord.Forbidden, discord.HTTPException) as error:
                    print(f"Levels: could not change the Member of the Week role in {guild.id}: {error}", flush=True)
        channel = guild.get_channel(int(settings["motw_channel"])) if settings["motw_channel"] else None
        if channel is None:
            return winner
        mention = member.mention if member is not None else f"<@{winner['user_id']}>"
        embed = discord.Embed(
            title="Member of the Week",
            description=fill_message(settings["motw_message"], player=mention, server=guild.name,
                                     player_name=getattr(member, "display_name", winner["username"])),
            color=0xF5B942,
        )
        embed.add_field(name="XP gained", value=f"{winner['xp']:,}")
        embed.add_field(name="Days active", value=f"{winner['active_days']} of 7")
        embed.set_footer(text=f"Week of {winner['start_day']} to {winner['end_day']}")
        if member is not None and getattr(member, "display_avatar", None):
            embed.set_thumbnail(url=member.display_avatar.url)
        try:
            await channel.send(content=mention, embed=embed,
                               allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        except (discord.Forbidden, discord.HTTPException) as error:
            print(f"Levels: could not post Member of the Week in {guild.id}: {error}", flush=True)
        return winner

    async def post_anniversaries(self, guild, guild_config, settings):
        import discord

        local_now = self.deps["guild_now"](guild_config)
        today = local_now.date()
        if self.anniversary_done.get(guild.id) == today:
            return []
        if local_now.strftime("%H:%M") < settings["anniversary_time"]:
            return []
        members = [member for member in (getattr(guild, "members", None) or []) if not getattr(member, "bot", False)]
        if not members:
            return []
        self.anniversary_done[guild.id] = today
        seen = [(str(member.id), str(member.name), member.joined_at.isoformat())
                for member in members if getattr(member, "joined_at", None)]
        first_joins = await self.run_db(remember_join_dates, guild.id, seen, utc_now().isoformat())
        due = []
        for member in members:
            joined_text = first_joins.get(str(member.id))
            joined = None
            if joined_text:
                try:
                    joined = datetime.fromisoformat(joined_text)
                except ValueError:
                    joined = None
            joined = joined or getattr(member, "joined_at", None)
            if joined is None:
                continue
            if joined.tzinfo is not None:
                joined = joined.astimezone(local_now.tzinfo)
            years = anniversary_years(joined, today)
            if years:
                due.append((str(member.id), years))
        if not due:
            return []
        claimed = await self.run_db(claim_anniversaries, guild.id, due, today.isoformat())
        channel = guild.get_channel(int(settings["anniversary_channel"])) if settings["anniversary_channel"] else None
        if not claimed or channel is None:
            return claimed
        header = fill_message(settings["anniversary_message"], server=guild.name)
        lines = [f"<@{user_id}>: **{ordinal(years)} year{'s' if years != 1 else ''}** in the server"
                 for user_id, years in sorted(claimed, key=lambda item: (-item[1], item[0]))]
        mentions = discord.AllowedMentions(everyone=False, roles=False, users=True)
        chunk = header
        try:
            for line in lines:
                if len(chunk) + len(line) + 1 > 1900:
                    await channel.send(chunk, allowed_mentions=mentions)
                    chunk = ""
                chunk = f"{chunk}\n{line}" if chunk else line
            if chunk:
                await channel.send(chunk, allowed_mentions=mentions)
        except (discord.Forbidden, discord.HTTPException) as error:
            print(f"Levels: could not post anniversaries in {guild.id}: {error}", flush=True)
        return claimed

    async def sync_level_roles(self, guild, settings):
        """Give every member the level roles their XP has earned (after an
        import or a change to the level roles). Returns the number of changes."""
        if guild.id in self.role_sync_running or not settings["role_rewards"]:
            return 0
        self.role_sync_running.add(guild.id)
        changed = 0
        try:
            def load(connection, guild_id):
                rows = connection.execute(
                    "SELECT user_id, xp FROM level_members WHERE guild_id = ? AND xp > 0", (str(guild_id),),
                ).fetchall()
                return {row["user_id"]: int(row["xp"]) for row in rows}

            xp_by_member = await self.run_db(load, guild.id)
            for member in list(getattr(guild, "members", None) or []):
                xp = xp_by_member.get(str(member.id))
                if xp is None or getattr(member, "bot", False):
                    continue
                changed += await self.apply_role_rewards(member, level_from_xp(xp), settings)
            print(f"Levels: role check for {guild.id} finished, {changed} role change(s).", flush=True)
        except Exception as error:
            self.log_error(error, f"role sync for {guild.id}")
        finally:
            self.role_sync_running.discard(guild.id)
        return changed


LISTENER_NAMES = ("on_message", "on_member_join")


def register_level_listeners(bot, deps):
    """Attach the level listeners with bot.add_listener (keeps existing @bot.event handlers)."""
    tracker = LevelTracker(bot, deps)
    for name in LISTENER_NAMES:
        bot.add_listener(getattr(tracker, name), name)
    return tracker
