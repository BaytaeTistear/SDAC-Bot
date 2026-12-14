"""The website's Bot health page (/admin/bot-health).

Shows whether the bot is running (its heartbeat), the problems it recorded
(missing permissions, failed reposts, Discord rate limits, command errors;
see sana_bot_health.py) and which member cooldowns were hit most. Server
owners see their own servers; the site owner also sees problems that belong
to no server, like Discord-wide rate limits.

The route keeps the endpoint name admin_bot_health.
"""

from contextlib import closing
from datetime import datetime, timedelta, timezone

from flask import abort, redirect, request, url_for

import sana_bot_health


PAGE_TEMPLATE = """
<style>
.bh-cards { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); margin: 0 0 18px; }
.bh-card { border: 1px solid var(--ui-border, #dee2e6); border-radius: 8px; padding: 12px 14px; }
.bh-card h3 { font-size: 1rem; margin: 0 0 6px; }
.bh-card .bh-number { font-size: 1.6rem; font-weight: 600; line-height: 1.1; }
.bh-card.bh-bad { border-color: var(--ui-danger, #dc3545); }
.bh-details { max-width: 46ch; overflow-wrap: anywhere; }
.bh-table-wrap { overflow-x: auto; }
.bh-filter { align-items: end; display: flex; flex-wrap: wrap; gap: 10px; margin: 0 0 14px; }
</style>

<section aria-labelledby="bh-bot">
  <h2 id="bh-bot">Bot</h2>
  {% if status.available %}
    <p class="notice {{ 'success' if status.fresh else 'warning' }}">
      {% if status.fresh %}The bot is running.{% else %}The bot has not checked in for over 10 minutes. It may be stopped or stuck.{% endif %}
      Last check-in: {{ status.updated_at or 'unknown' }}{% if status.event %} ({{ status.event }}){% endif %}.
    </p>
  {% else %}
    <p class="notice warning">{{ status.message }} Start the bot to see its status here.</p>
  {% endif %}
</section>

<form class="bh-filter" method="get" action="{{ url_for('admin_bot_health') }}">
  <label>Server
    <select name="guild_id">
      {% if show_global %}<option value="all" {{ 'selected' if selected == 'all' }}>All servers</option>{% endif %}
      {% for option in options %}<option value="{{ option.id }}" {{ 'selected' if selected == option.id|string }}>{{ option.name }}</option>{% endfor %}
    </select>
  </label>
  <label><input type="checkbox" name="fixed" value="1" {{ 'checked' if include_resolved }}> Show fixed problems</label>
  <button type="submit" class="secondary">Show</button>
</form>

<section aria-labelledby="bh-summary">
  <h2 id="bh-summary">Last 7 days</h2>
  <div class="bh-cards">
    {% for kind, label in kinds.items() %}
      <div class="bh-card {{ 'bh-bad' if totals[kind].day }}">
        <h3 class="bh-title">{{ label }}</h3>
        <div class="bh-number">{{ totals[kind].week }}</div>
        <small>{{ totals[kind].day }} in the last 24 hours</small>
      </div>
    {% endfor %}
  </div>
</section>

<section aria-labelledby="bh-problems">
  <h2 id="bh-problems">Problems</h2>
  {% if problems %}
  <div class="bh-table-wrap">
  <table>
    <thead><tr><th scope="col">What</th><th scope="col">Server</th><th scope="col">Channel</th><th scope="col">Details</th><th scope="col">Times</th><th scope="col">Last seen</th><th scope="col">Fix</th></tr></thead>
    <tbody>
    {% for row in problems %}
      <tr>
        <td>{{ kinds.get(row.kind, row.kind) }}{% if row.action %}<br><small>{{ row.action }}</small>{% endif %}</td>
        <td>{{ server_names.get(row.guild_id, row.guild_id or 'All of Discord') }}</td>
        <td>{% if row.channel_id %}<code>{{ row.channel_id }}</code>{% else %}-{% endif %}</td>
        <td class="bh-details">{{ row.details }}</td>
        <td>{{ row.count }}</td>
        <td>{{ row.last_seen }}</td>
        <td>
          {% if row.resolved_at %}
            <small>Fixed {{ row.resolved_at }}{% if row.resolved_by %} by {{ row.resolved_by }}{% endif %}</small>
          {% else %}
          <form method="post" action="{{ url_for('admin_bot_health_resolve', problem_id=row.id) }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="guild_id" value="{{ selected }}">
            <button type="submit" class="secondary" aria-label="Mark this problem fixed">Mark fixed</button>
          </form>
          {% endif %}
        </td>
      </tr>
    {% endfor %}
    </tbody>
  </table>
  </div>
  {% else %}
  <p>No problems recorded{% if not include_resolved %} that still need fixing{% endif %}. Missing permissions, failed reposts and Discord rate limits show here as they happen.</p>
  {% endif %}
  <p><small>Missing a permission? <a href="{{ url_for('admin_bot_access', guild_id=selected if selected != 'all' else None) }}">Check what Sana can do</a>, read live from Discord.</small></p>
</section>

<section aria-labelledby="bh-cooldowns">
  <h2 id="bh-cooldowns">Member cooldowns hit (last 24 hours)</h2>
  {% if cooldowns %}
  <table>
    <thead><tr><th scope="col">Cooldown</th><th scope="col">Command</th><th scope="col">Times</th><th scope="col">Members</th></tr></thead>
    <tbody>{% for row in cooldowns %}<tr><td>{{ row.bucket }}</td><td>{{ row.action }}</td><td>{{ row.hits }}</td><td>{{ row.members }}</td></tr>{% endfor %}</tbody>
  </table>
  {% else %}
  <p>No member hit a cooldown in the last 24 hours.</p>
  {% endif %}
</section>
"""


def register_bot_health(app, deps):
    """deps: require_admin_login, require_csrf_token, load_config,
    guild_options, is_site_owner, database, connect_db, read_bot_status,
    admin_tool_shell, web_actor."""

    def visible_servers():
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="owner")
        return options, deps["is_site_owner"]()

    def admin_bot_health():
        response = deps["require_admin_login"]("owner")
        if response:
            return response
        options, show_global = visible_servers()
        allowed = [str(option["id"]) for option in options]
        selected = str(request.args.get("guild_id", "all" if show_global else (allowed[0] if allowed else "")))
        if selected != "all" and selected not in allowed:
            selected = "all" if show_global else (allowed[0] if allowed else "")
        if selected == "all":
            guild_ids = None if show_global else allowed
        else:
            guild_ids = [selected] if selected else []
        include_resolved = request.args.get("fixed") == "1"
        since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
        with closing(deps["connect_db"]()) as connection:
            problems = sana_bot_health.problem_rows(connection, guild_ids, include_resolved=include_resolved)
            week_rows = sana_bot_health.problem_rows(connection, guild_ids, include_resolved=False, limit=2000)
            cooldowns = cooldown_rows(connection, guild_ids, since)
        return deps["admin_tool_shell"](
            "Bot health",
            "Is the bot running, and what has it run into lately?",
            PAGE_TEMPLATE,
            status=deps["read_bot_status"](),
            options=options,
            selected=selected,
            show_global=show_global,
            include_resolved=include_resolved,
            kinds=sana_bot_health.KINDS,
            totals=sana_bot_health.summary(week_rows),
            problems=problems,
            cooldowns=cooldowns,
            server_names={str(option["id"]): option["name"] for option in options},
        )

    def admin_bot_health_resolve(problem_id):
        response = deps["require_admin_login"]("owner")
        if response:
            return response
        deps["require_csrf_token"]()
        options, show_global = visible_servers()
        allowed = {str(option["id"]) for option in options}
        with deps["database"]() as connection:
            row = connection.execute("SELECT guild_id FROM bot_problems WHERE id = ?", (problem_id,)).fetchone()
            if not row:
                abort(404)
            guild_id = str(row[0] or "")
            if not (show_global or guild_id in allowed):
                abort(403)
            _actor_id, actor_name = deps["web_actor"]()
            sana_bot_health.resolve_problem(connection, problem_id, actor_name)
        return redirect(url_for(
            "admin_bot_health",
            guild_id=request.form.get("guild_id", "all"),
            notice="Marked fixed. It shows again if it happens again.",
        ))

    app.add_url_rule("/admin/bot-health", "admin_bot_health", admin_bot_health)
    app.add_url_rule(
        "/admin/bot-health/<int:problem_id>/fixed",
        "admin_bot_health_resolve",
        admin_bot_health_resolve,
        methods=["POST"],
    )


def cooldown_rows(connection, guild_ids, since):
    clauses, params = ["created_at >= ?"], [since]
    if guild_ids is not None:
        if not guild_ids:
            return []
        clauses.append("guild_id IN (" + ",".join("?" for _ in guild_ids) + ")")
        params.extend(guild_ids)
    rows = connection.execute(
        "SELECT bucket, action, COUNT(*) AS hits, COUNT(DISTINCT user_id) AS members FROM rate_limit_events "
        f"WHERE {' AND '.join(clauses)} GROUP BY bucket, action ORDER BY hits DESC LIMIT 20",
        params,
    ).fetchall()
    return [
        {"bucket": row[0], "action": row[1], "hits": row[2], "members": row[3]}
        for row in rows
    ]
