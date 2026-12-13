"""Sana's public read-only data feeds (/api/...).

Anyone may read these, including sealed-off custom pages, which have no
origin of their own. Signed-out callers all get the same answer (sealed
pages are always signed out: they have no origin, so no cookies are sent).
Signed-in callers may see a slightly different list of servers, so their
answers are never cached or shared. So:

- every answer may be read from any page (Access-Control-Allow-Origin: *),
- signed-out answers are kept for FEED_CACHE_SECONDS and shared; any
  change made through the website (a POST that succeeds) empties the cache,
  so a vote or an approval shows at once. Changes made in Discord show
  within FEED_CACHE_SECONDS,
- each visitor may make FEED_LIMIT requests per FEED_WINDOW_SECONDS that are
  not already cached; past that they get "429 Too Many Requests" with a
  Retry-After header. Cached answers cost nothing, so they are not counted.

The routes keep their original endpoint names (api_stats, api_server, ...),
so url_for() calls elsewhere are unchanged.
"""

import re
import threading
import time
from collections import deque
from contextlib import closing

from flask import Response, abort, jsonify, request


FEED_CACHE_SECONDS = 30
FEED_LIMIT = 120
FEED_WINDOW_SECONDS = 60
_MAX_TRACKED_VISITORS = 5000

# Endpoints that are public feeds. levels.public_api lives in dashboard_levels.
PUBLIC_DATA_ENDPOINTS = {
    "api_stats",
    "api_servers",
    "api_leaderboard",
    "api_server",
    "public_quotes_api",
    "public_community_api",
    "levels.public_api",
}


class FeedCache:
    """Recent feed answers, keyed by address (path and query)."""

    def __init__(self, seconds=FEED_CACHE_SECONDS, max_entries=500):
        self.seconds = seconds
        self.max_entries = max_entries
        self._entries = {}
        self._lock = threading.Lock()

    def get(self, key, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if entry[0] <= now:
                del self._entries[key]
                return None
            return entry[1]

    def set(self, key, value, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            if len(self._entries) >= self.max_entries:
                for old_key in [item for item, entry in self._entries.items() if entry[0] <= now]:
                    del self._entries[old_key]
                if len(self._entries) >= self.max_entries:
                    self._entries.clear()
            self._entries[key] = (now + self.seconds, value)

    def clear(self):
        with self._lock:
            self._entries.clear()


class VisitorLimiter:
    """Counts recent requests per visitor in memory (per worker process)."""

    def __init__(self, limit=FEED_LIMIT, window_seconds=FEED_WINDOW_SECONDS):
        self.limit = limit
        self.window = window_seconds
        self._hits = {}
        self._lock = threading.Lock()

    def retry_after(self, visitor, now=None):
        """0 when the request may go ahead, else seconds to wait."""
        now = time.monotonic() if now is None else now
        cutoff = now - self.window
        with self._lock:
            hits = self._hits.get(visitor)
            if hits is None:
                if len(self._hits) >= _MAX_TRACKED_VISITORS:
                    self._forget_idle(cutoff)
                hits = self._hits[visitor] = deque()
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(1, int(hits[0] + self.window - now) + 1)
            hits.append(now)
            return 0

    def _forget_idle(self, cutoff):
        for visitor in [key for key, hits in self._hits.items() if not hits or hits[-1] <= cutoff]:
            del self._hits[visitor]
        if len(self._hits) >= _MAX_TRACKED_VISITORS:
            self._hits.clear()

    def reset(self):
        with self._lock:
            self._hits.clear()


def register_public_api(app, deps):
    """deps: load_config, guild_options, guild_id_filter, connect_db, current_month_key,
    rows_as_dicts, feature_enabled, split_values, media_relative_path,
    media_url, community_clean_text, community_quote_rows,
    community_post_rows, remote_address, is_signed_in."""
    limiter = VisitorLimiter()
    cache = FeedCache()
    app.extensions["sana_feed_limiter"] = limiter
    app.extensions["sana_feed_cache"] = cache

    def public_guild_ids(config_data):
        return {
            option["id"]: option["name"]
            for option in deps["guild_options"](config_data, public_only=True)
            if (config_data.get("guilds") or {}).get(option["id"], {}).get("public_stats_enabled", True)
        }

    @app.before_request
    def public_feed_limits_and_cache():
        if request.endpoint not in PUBLIC_DATA_ENDPOINTS or request.method != "GET":
            return None
        cached = None if deps["is_signed_in"]() else cache.get(request.full_path)
        if cached is not None:
            body, mimetype = cached
            response = Response(body, mimetype=mimetype)
            response.headers["X-Sana-Cache"] = "hit"
            return response
        wait = limiter.retry_after(deps["remote_address"]())
        if wait:
            response = jsonify({"error": "Too many requests. Please slow down.", "retry_after": wait})
            response.status_code = 429
            response.headers["Retry-After"] = str(wait)
            return response
        return None

    @app.after_request
    def public_feed_headers(response):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if response.status_code < 400:
                cache.clear()
            return response
        if request.endpoint not in PUBLIC_DATA_ENDPOINTS or request.method != "GET":
            return response
        response.headers.setdefault("Access-Control-Allow-Origin", "*")
        # Browsers ask again each time; the shared cache above keeps that cheap.
        response.headers["Cache-Control"] = "no-cache"
        if (
            response.status_code == 200
            and "X-Sana-Cache" not in response.headers
            and not response.direct_passthrough
            and not deps["is_signed_in"]()
        ):
            cache.set(request.full_path, (response.get_data(), response.mimetype))
        return response

    def public_submission_row(row, guild_id):
        """A posted submission, with links to its media."""
        types = deps["split_values"](row["media_types"]) if row["media_types"] else []
        media = []
        for index, value in enumerate(deps["split_values"](row["media_paths"] or row["file_paths"])):
            relative_path = deps["media_relative_path"](value)
            url = deps["media_url"](relative_path, guild_id) if relative_path else None
            if url:
                media.append({"url": url, "type": types[index] if index < len(types) else ""})
        return {
            "id": row["id"],
            "username": row["username"],
            "category": row["category"],
            "stars": row["stars"],
            "created_at": row["created_at"],
            "media": media,
        }

    @app.route("/api/stats")
    def api_stats():
        public_guilds = public_guild_ids(deps["load_config"]())
        scope_sql, scope_params = deps["guild_id_filter"]("guild_id", set(public_guilds))
        with closing(deps["connect_db"]()) as connection:
            payload = {
                "servers": len(public_guilds),
                "submissions": connection.execute(
                    f"SELECT COUNT(*) FROM submissions WHERE status = 'posted' AND {scope_sql}",
                    scope_params,
                ).fetchone()[0],
                "guess_points": connection.execute(
                    f"SELECT COALESCE(SUM(points), 0) FROM guess_points WHERE {scope_sql}",
                    scope_params,
                ).fetchone()[0],
                "active_games": connection.execute(
                    f"SELECT COUNT(*) FROM guess_games WHERE status = 'active' AND {scope_sql}",
                    scope_params,
                ).fetchone()[0],
            }
        return jsonify(payload)

    @app.route("/api/servers")
    def api_servers():
        config_data = deps["load_config"]()
        rows = []
        with closing(deps["connect_db"]()) as connection:
            for guild_id, name in public_guild_ids(config_data).items():
                rows.append({
                    "id": guild_id,
                    "name": name,
                    "submissions": connection.execute(
                        "SELECT COUNT(*) FROM submissions WHERE guild_id = ? AND status = 'posted'",
                        (guild_id,),
                    ).fetchone()[0],
                    "guess_points": connection.execute(
                        "SELECT COALESCE(SUM(points), 0) FROM guess_points WHERE guild_id = ?",
                        (guild_id,),
                    ).fetchone()[0],
                })
        return jsonify({"servers": rows})

    @app.route("/api/leaderboard")
    def api_leaderboard():
        visible_ids = set(public_guild_ids(deps["load_config"]()))
        month = request.args.get("month", deps["current_month_key"]()).strip()
        if not re.match(r"^\d{4}-\d{2}$", month):
            month = deps["current_month_key"]()
        scope_sql, scope_params = deps["guild_id_filter"]("guild_id", visible_ids)
        with closing(deps["connect_db"]()) as connection:
            rows = connection.execute(f"""
                SELECT guild_id, user_id, username, SUM(points) AS points
                FROM guess_points
                WHERE {scope_sql}
                  AND month = ?
                GROUP BY guild_id, user_id, username
                ORDER BY points DESC, username ASC
                LIMIT 25
            """, scope_params + [month]).fetchall()
        return jsonify({"month": month, "leaderboard": deps["rows_as_dicts"](rows)})

    @app.route("/api/server/<guild_id>")
    def api_server(guild_id):
        guild_config = (deps["load_config"]().get("guilds") or {}).get(str(guild_id))
        if not guild_config or not deps["feature_enabled"](guild_config, "public_gallery"):
            abort(404)
        if not guild_config.get("public_stats_enabled", True):
            abort(404)
        with closing(deps["connect_db"]()) as connection:
            recent = connection.execute("""
                SELECT id, username, category, stars, created_at, media_paths, file_paths, media_types
                FROM submissions
                WHERE guild_id = ?
                  AND status = 'posted'
                ORDER BY created_at DESC, id DESC
                LIMIT 20
            """, (str(guild_id),)).fetchall()
            totals = {
                "submissions": connection.execute(
                    "SELECT COUNT(*) FROM submissions WHERE guild_id = ? AND status = 'posted'",
                    (str(guild_id),),
                ).fetchone()[0],
                "guess_points": connection.execute(
                    "SELECT COALESCE(SUM(points), 0) FROM guess_points WHERE guild_id = ?",
                    (str(guild_id),),
                ).fetchone()[0],
            }
        return jsonify({
            "id": str(guild_id),
            "name": guild_config.get("brand_name") or guild_config.get("guild_name") or f"Discord {guild_id}",
            "totals": totals,
            "recent_submissions": [public_submission_row(row, guild_id) for row in recent],
        })

    def requested_public_guild(config_data):
        guild_id = deps["community_clean_text"](request.args.get("guild_id"), 32)
        public_ids = {str(option["id"]) for option in deps["guild_options"](config_data, public_only=True)}
        if guild_id and guild_id not in public_ids:
            abort(404)
        return guild_id, public_ids

    def requested_limit():
        try:
            return max(1, min(100, int(request.args.get("limit") or 50)))
        except (TypeError, ValueError):
            abort(400, "limit must be a number")

    @app.get("/api/v1/quotes")
    def public_quotes_api():
        guild_id, public_ids = requested_public_guild(deps["load_config"]())
        rows = deps["community_quote_rows"](guild_id, "approved", limit=requested_limit(), allowed_guild_ids=public_ids)
        keys = ("id", "guild_id", "guild_name", "quote_text", "speaker", "source_text", "context_text",
                "category", "score", "vote_count", "created_at")
        return jsonify({"data": [{key: row.get(key) for key in keys} for row in rows], "count": len(rows)})

    @app.get("/api/v1/community")
    def public_community_api():
        guild_id, public_ids = requested_public_guild(deps["load_config"]())
        post_type = deps["community_clean_text"](request.args.get("type"), 20)
        if post_type not in {"", "event", "meetup"}:
            abort(400, "type must be event or meetup")
        rows = deps["community_post_rows"](
            post_type or "all", "approved", limit=requested_limit(), when="all",
            guild_id=guild_id, allowed_guild_ids=public_ids,
        )
        keys = ("id", "guild_id", "guild_name", "post_type", "category", "title", "description", "location",
                "starts_at", "ends_at", "host_name", "contact_url", "tags", "is_featured", "rsvp_count", "created_at")
        return jsonify({"data": [{key: row.get(key) for key in keys} for row in rows], "count": len(rows)})

    return limiter
