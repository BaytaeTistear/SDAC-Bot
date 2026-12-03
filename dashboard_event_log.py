"""Admin dashboard page for Sana's Discord server event log (/admin/event-log)."""

import re
from datetime import datetime, timezone

from flask import Blueprint, Response, request, url_for

from event_log import (
    EVENT_GROUPS,
    EVENT_LABELS,
    EVENT_LOG_CONFIG_KEY,
    build_event_filters,
    ensure_event_log_schema,
    event_group,
    event_label,
    events_to_csv,
    iter_all_events,
    query_events,
)

PAGE_SIZE = 25
CSV_ROW_LIMIT = 100000
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
GROUP_LABELS = {
    "messages": "Messages",
    "members": "Members",
    "moderation": "Moderation",
    "server": "Channels, roles & invites",
}

EVENT_LOG_BODY = """
<style>
    .event-filters { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); }
    .event-filters .actions { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; }
    .event-filters > label > input, .event-filters > label > select { display: block; margin-top: 4px; width: 100%; }
    .event-filters fieldset { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; grid-column: span 2; margin: 0; padding: 6px 10px 10px; }
    .event-filters fieldset legend { padding: 0 4px; }
    .category-options { display: flex; flex-wrap: wrap; gap: 6px 16px; }
    .category-options label { align-items: center; display: inline-flex; font-weight: normal; gap: 6px; }
    .category-options input { width: auto; }
    @media (max-width: 760px) { .event-filters fieldset { grid-column: auto; } }
    .event-row { background: var(--ui-raised, #0b1220); border: 1px solid var(--ui-border, #30333b); border-left: 4px solid var(--ui-primary, #7c9cff); border-radius: 8px; margin: 10px 0; padding: 12px 14px; }
    .event-row.group-members { border-left-color: #4caf7a; }
    .event-row.group-moderation { border-left-color: #e0564f; }
    .event-row.group-server { border-left-color: #e0a84f; }
    .event-head { align-items: baseline; display: flex; flex-wrap: wrap; gap: 6px 14px; justify-content: space-between; }
    .event-head strong { font-size: 1.05rem; }
    .event-meta { color: var(--ui-muted, #94a3b8); font-size: 14px; }
    .diff { display: grid; gap: 10px; grid-template-columns: 1fr 1fr; margin-top: 10px; }
    .diff.single { grid-template-columns: 1fr; }
    .diff div { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); border-radius: 6px; padding: 8px 10px; }
    .diff .label { color: var(--ui-muted, #94a3b8); display: block; font-size: 12px; letter-spacing: .04em; margin-bottom: 4px; text-transform: uppercase; }
    .diff pre { font-family: inherit; margin: 0; white-space: pre-wrap; word-break: break-word; }
    .before { border-color: #7f1d1d !important; }
    .after { border-color: #14532d !important; }
    .pagination { align-items: center; display: flex; gap: 18px; justify-content: center; margin-top: 18px; }
    .disabled { color: #64748b; }
    @media (max-width: 760px) { .diff { grid-template-columns: 1fr; } }
</style>
<section class="panel">
    <form method="get" action="{{ url_for('event_log.manage') }}" class="event-filters">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <label>Server
            <select name="guild_id">
                <option value="">All my servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if filters.guild_id == guild.id|string %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
        </label>
        <fieldset>
            <legend>Categories <span class="muted">(none ticked = all)</span></legend>
            <div class="category-options">
                {% for key, label in group_labels.items() %}
                    <label><input type="checkbox" name="group" value="{{ key }}" {% if key in filters.groups %}checked{% endif %}> {{ label }}</label>
                {% endfor %}
            </div>
        </fieldset>
        <label>Event
            <select name="event_type">
                <option value="">All events</option>
                {% for key, label in event_labels.items() %}
                    <option value="{{ key }}" {% if filters.event_type == key %}selected{% endif %}>{{ label }}</option>
                {% endfor %}
            </select>
        </label>
        <label>Search<input name="q" value="{{ filters.search }}" placeholder="Message text, names, IDs, reason"></label>
        <label>Member<input name="target" value="{{ filters.target }}" placeholder="Name or user ID"></label>
        <label>Done by<input name="actor" value="{{ filters.actor }}" placeholder="Moderator name or ID"></label>
        <label>Channel<input name="channel" value="{{ filters.channel }}" placeholder="Channel name or ID"></label>
        <label>From<input type="date" name="date_from" value="{{ filters.date_from }}"></label>
        <label>To<input type="date" name="date_to" value="{{ filters.date_to }}"></label>
        <div class="actions">
            <button type="submit">Filter</button>
            <a class="button secondary" href="{{ url_for('event_log.manage', key=admin_key) }}">Clear</a>
            <a class="button secondary" href="{{ csv_url }}">Export CSV</a>
        </div>
    </form>
</section>
<p class="muted">
    {{ total }} event{{ '' if total == 1 else 's' }} found. Events are kept for {{ retention_days }} day{{ '' if retention_days == 1 else 's' }} (audit retention).
    {% if log_channels %}Posting to Discord:
        {% for item in log_channels %}{{ item.name }} &rarr; <code>#{{ item.channel }}</code>{% if not loop.last %}, {% endif %}{% endfor %}.
    {% else %}No Discord log channel is set; use <code>/eventlog</code> in a server to post events there.{% endif %}
</p>
{% for row in rows %}
    <article class="event-row group-{{ row.group }}">
        <div class="event-head">
            <strong>{{ row.label }}</strong>
            <span class="event-meta">{{ row.when }}{% if row.guild_name %} &middot; {{ row.guild_name }}{% endif %}</span>
        </div>
        <div class="event-meta">
            {% if row.target_name or row.target_id %}Member/target: <strong>{{ row.target_name or row.target_id }}</strong>{% if row.target_id and row.target_name %} <code>{{ row.target_id }}</code>{% endif %}{% endif %}
            {% if row.actor_name and row.actor_id != row.target_id %} &middot; by <strong>{{ row.actor_name }}</strong>{% elif not row.actor_name and row.group in ['moderation', 'server'] %} &middot; by <em>unknown (no audit-log entry)</em>{% endif %}
            {% if row.channel_name or row.channel_id %} &middot; #{{ row.channel_name or row.channel_id }}{% endif %}
            {% if row.message_id %} &middot; message <code>{{ row.message_id }}</code>{% endif %}
        </div>
        {% if row.before_text or row.after_text %}
            <div class="diff {% if not (row.before_text and row.after_text) and row.event_type not in ['message_edit', 'member_nickname'] %}single{% endif %}">
                {% if row.before_text or row.event_type in ['message_edit', 'member_nickname'] %}
                    <div class="before"><span class="label">{{ 'Before' if row.after_text or row.event_type in ['message_edit', 'member_nickname'] else 'Content' }}</span><pre>{{ row.before_text or '(empty or not cached)' }}</pre></div>
                {% endif %}
                {% if row.after_text or row.event_type in ['message_edit', 'member_nickname'] %}
                    <div class="after"><span class="label">After</span><pre>{{ row.after_text or '(empty)' }}</pre></div>
                {% endif %}
            </div>
        {% endif %}
        {% if row.reason %}<p><span class="muted">Reason:</span> {{ row.reason }}</p>{% endif %}
        {% if row.details %}<p class="muted">{{ row.details }}</p>{% endif %}
    </article>
{% else %}
    <p>No events match these filters yet.</p>
{% endfor %}
<nav class="pagination">
    {% if page > 1 %}<a href="{{ page_url(page - 1) }}">Previous</a>{% else %}<span class="disabled">Previous</span>{% endif %}
    <span>Page {{ page }} of {{ total_pages }}</span>
    {% if page < total_pages %}<a href="{{ page_url(page + 1) }}">Next</a>{% else %}<span class="disabled">Next</span>{% endif %}
</nav>
"""


def positive_int(value, default=1):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def format_when(value):
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value or ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def create_event_log_blueprint(deps):
    """deps: ADMIN_KEY, require_admin_login, load_config, guild_options,
    database, admin_tool_shell, retention_days (callable)."""
    bp = Blueprint("event_log", __name__)

    def read_filters(allowed_ids):
        guild_id = request.args.get("guild_id", "").strip()
        if guild_id not in allowed_ids:
            guild_id = ""
        event_type = request.args.get("event_type", "").strip()
        if event_type not in EVENT_LABELS:
            event_type = ""
        requested_groups = {value.strip() for value in request.args.getlist("group")}
        groups = [key for key in EVENT_GROUPS if key in requested_groups]
        date_from = request.args.get("date_from", "").strip()
        date_to = request.args.get("date_to", "").strip()
        return {
            "guild_id": guild_id,
            "event_type": event_type,
            "groups": groups,
            "search": request.args.get("q", "").strip()[:200],
            "actor": request.args.get("actor", "").strip()[:100],
            "target": request.args.get("target", "").strip()[:100],
            "channel": request.args.get("channel", "").strip()[:100],
            "date_from": date_from if DATE_PATTERN.match(date_from) else "",
            "date_to": date_to if DATE_PATTERN.match(date_to) else "",
        }

    def scope():
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="moderator")
        allowed_ids = {str(item["id"]) for item in options}
        filters = read_filters(allowed_ids)
        where_sql, parameters = build_event_filters(guild_ids=sorted(allowed_ids), **filters)
        return config_data, options, filters, where_sql, parameters

    def query_args(filters, **extra):
        values = {
            "key": deps["ADMIN_KEY"],
            "guild_id": filters["guild_id"],
            "event_type": filters["event_type"],
            "group": filters["groups"],
            "q": filters["search"],
            "actor": filters["actor"],
            "target": filters["target"],
            "channel": filters["channel"],
            "date_from": filters["date_from"],
            "date_to": filters["date_to"],
        }
        values.update(extra)
        return {key: value for key, value in values.items() if value not in ("", None)}

    @bp.route("/admin/event-log")
    def manage():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        config_data, options, filters, where_sql, parameters = scope()
        guild_names = {str(item["id"]): item["name"] for item in options}
        page = positive_int(request.args.get("page"))
        with deps["database"]() as connection:
            ensure_event_log_schema(connection)
            rows, total, page, total_pages = query_events(
                connection, where_sql, parameters, page=page, page_size=PAGE_SIZE,
            )
        for row in rows:
            row["label"] = event_label(row["event_type"])
            row["group"] = event_group(row["event_type"])
            row["when"] = format_when(row["created_at"])
            row["guild_name"] = guild_names.get(row["guild_id"], row["guild_id"]) if len(options) > 1 else ""
        log_channels = []
        for guild_id, guild_config in (config_data.get("guilds") or {}).items():
            channel_id = guild_config.get(EVENT_LOG_CONFIG_KEY)
            if channel_id and guild_id in guild_names:
                log_channels.append({"name": guild_names[guild_id], "channel": channel_id})
        return deps["admin_tool_shell"](
            "Event Log",
            "Message edits and deletions, joins and leaves, moderation, and channel, role and invite changes recorded by Sana.",
            EVENT_LOG_BODY,
            csv_url=url_for("event_log.export_csv", **query_args(filters)),
            event_labels=EVENT_LABELS,
            filters=filters,
            group_labels=GROUP_LABELS,
            guild_options=options,
            log_channels=log_channels,
            page=page,
            page_url=lambda number: url_for("event_log.manage", **query_args(filters, page=number)),
            retention_days=deps["retention_days"](config_data),
            rows=rows,
            total=total,
            total_pages=total_pages,
        )

    @bp.route("/admin/event-log.csv")
    def export_csv():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        _, _, _, where_sql, parameters = scope()
        with deps["database"]() as connection:
            ensure_event_log_schema(connection)
            rows = []
            for row in iter_all_events(connection, where_sql, parameters):
                rows.append(row)
                if len(rows) >= CSV_ROW_LIMIT:
                    break
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        return Response(
            events_to_csv(rows),
            mimetype="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="sana-event-log-{stamp}.csv"',
                "Cache-Control": "no-store",
            },
        )

    return bp
