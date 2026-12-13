"""Admin dashboard page for Sana's Discord server event log (/admin/event-log)."""

import re
from datetime import datetime, timezone

from flask import Blueprint, Response, abort, redirect, request, url_for

from event_log import (
    BACKFILL_MAX_AGE_DAYS,
    EVENT_GROUPS,
    EVENT_LABELS,
    EVENT_LOG_CONFIG_KEY,
    SORT_ORDERS,
    AuditLogUnavailable,
    build_event_filters,
    ensure_event_log_schema,
    event_group,
    event_label,
    events_to_csv,
    fill_missing_actors,
    iter_all_events,
    people_in_events,
    roles_in_events,
    query_events,
)
from mod_alerts import SUGGESTED_ALERTS, alert_groups, get_alert_choices, set_alert_choices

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
    .event-head strong { font-size: 1rem; }
    .event-meta { color: var(--ui-muted, #94a3b8); font-size: .875rem; }
    .diff { display: grid; gap: 10px; grid-template-columns: 1fr 1fr; margin-top: 10px; }
    .diff.single { grid-template-columns: 1fr; }
    .diff div { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); border-radius: 6px; padding: 8px 10px; }
    .diff .label { color: var(--ui-muted, #94a3b8); display: block; font-size: .75rem; letter-spacing: .04em; margin-bottom: 4px; text-transform: uppercase; }
    .diff pre { font-family: inherit; margin: 0; white-space: pre-wrap; word-break: break-word; }
    .before { border-color: #7f1d1d !important; }
    .after { border-color: #14532d !important; }
    .fill-names { align-items: center; display: flex; flex-wrap: wrap; gap: 8px 12px; margin: 0 0 12px; }
    .pagination { align-items: center; display: flex; gap: 18px; justify-content: center; margin-top: 18px; }
    .disabled { color: #64748b; }
    @media (max-width: 760px) { .diff { grid-template-columns: 1fr; } }
    .alerts summary { cursor: pointer; display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: baseline; }
    .alerts summary strong { font-size: 1rem; }
    .alert-state { border-radius: 999px; font-size: .875rem; padding: 2px 10px; border: 1px solid var(--ui-border, #30333b); }
    .alert-state.on { border-color: #4caf7a; color: #7fd4a2; }
    html.sdac-light .alert-state.on { color: #1f7a45; }
    .alert-groups { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); margin: 12px 0; }
    .alert-groups fieldset { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0; padding: 6px 12px 10px; }
    .alert-groups fieldset.group-moderation { border-color: #e0564f; }
    .alert-groups legend { font-weight: 700; padding: 0 4px; }
    .alert-option { align-items: flex-start; display: flex; gap: 8px; margin: 6px 0; font-weight: normal; }
    .alert-option input { margin-top: 4px; width: auto; }
    .alert-option small { color: var(--ui-muted, #94a3b8); display: block; }
    .alert-actions { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; }
    body.sdac-theme .alert-actions button.alert-quick { width: auto !important; }
</style>
<section class="panel alerts" id="alerts">
    <details {% if alerts.open %}open{% endif %}>
        <summary><strong>Alerts sent to you</strong>
            {% if alerts.chosen %}<span class="alert-state on">On: {{ alerts.chosen|length }} event{{ '' if alerts.chosen|length == 1 else 's' }}</span>{% else %}<span class="alert-state">Off</span>{% endif %}
            <span class="muted">Get a DM from Sana when something you choose happens, like a ban or a timeout.</span>
        </summary>
        {% if not alerts.discord_id %}
            <p>Your account isn't linked to Discord, so Sana can't DM you. Sign in once with <strong>Continue with Discord</strong> to link it, then come back here.</p>
        {% elif not guild_options %}
            <p>You aren't a moderator on any server yet.</p>
        {% else %}
            <form method="get" action="{{ url_for('event_log.manage') }}#alerts" class="alert-actions">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="alerts" value="1">
                {% if guild_options|length > 1 %}
                    <label>Server <select name="alerts_guild" onchange="this.form.submit()">
                        {% for guild in guild_options %}<option value="{{ guild.id }}" {% if alerts.guild_id == guild.id|string %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
                    </select></label>
                {% endif %}
            </form>
            <form method="post" action="{{ url_for('event_log.save_alerts') }}" id="alert-form">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <input type="hidden" name="guild_id" value="{{ alerts.guild_id }}">
                <p class="muted">Tick each event you want a DM for{% if guild_options|length > 1 %} in <strong>{{ alerts.guild_name }}</strong>{% endif %}. You won't get alerts about things you did yourself.</p>
                <div class="alert-groups">
                    {% for group, title, events in alerts.groups %}
                        <fieldset class="group-{{ group }}"><legend>{{ title }}</legend>
                            {% for event_type, label, hint in events %}
                                <label class="alert-option"><input type="checkbox" name="event_type" value="{{ event_type }}" {% if event_type in alerts.chosen %}checked{% endif %}><span>{{ label }}<small>{{ hint }}</small></span></label>
                            {% endfor %}
                        </fieldset>
                    {% endfor %}
                </div>
                <div class="alert-actions">
                    <button type="submit">Save my alerts</button>
                    <button type="button" class="secondary alert-quick" data-alert-pick="moderation">Just moderation</button>
                    <button type="button" class="secondary alert-quick" data-alert-pick="none">Untick all</button>
                </div>
                <p class="muted">Alerts arrive as DMs, so allow Direct Messages from this server in Discord. Use <code>/modalerts</code> in the server to send yourself a test, or to change these from Discord.</p>
            </form>
            <script>
            (() => {
                const form = document.getElementById("alert-form");
                const moderation = {{ alerts.suggested|tojson }};
                form.querySelectorAll("[data-alert-pick]").forEach((button) => button.addEventListener("click", () => {
                    const pick = button.dataset.alertPick;
                    form.querySelectorAll('input[name="event_type"]').forEach((box) => {
                        box.checked = pick === "moderation" && moderation.includes(box.value);
                    });
                }));
            })();
            </script>
        {% endif %}
    </details>
</section>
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
        <label>Member affected<input name="target" value="{{ filters.target }}" placeholder="Name or user ID" list="event-targets"></label>
        <label>Done by<input name="actor" value="{{ filters.actor }}" placeholder="Moderator name or ID" list="event-actors"></label>
        <datalist id="event-targets">{% for name, count in people.targets %}<option value="{{ name }}" label="{{ count }} event{{ '' if count == 1 else 's' }}"></option>{% endfor %}</datalist>
        <datalist id="event-actors">{% for name, count in people.actors %}<option value="{{ name }}" label="{{ count }} event{{ '' if count == 1 else 's' }}"></option>{% endfor %}</datalist>
        <label>Role<input name="role" value="{{ filters.role }}" placeholder="Role name" list="event-roles"></label>
        <datalist id="event-roles">{% for name, count in people.roles %}<option value="{{ name }}" label="{{ count }} change{{ '' if count == 1 else 's' }}"></option>{% endfor %}</datalist>
        <label>Role was
            <select name="role_change">
                <option value="">Added or removed</option>
                <option value="added" {% if filters.role_change == 'added' %}selected{% endif %}>Added</option>
                <option value="removed" {% if filters.role_change == 'removed' %}selected{% endif %}>Removed</option>
            </select>
        </label>
        <label>Channel<input name="channel" value="{{ filters.channel }}" placeholder="Channel name or ID"></label>
        <label>From<input type="date" name="date_from" value="{{ filters.date_from }}"></label>
        <label>To<input type="date" name="date_to" value="{{ filters.date_to }}"></label>
        <label>Sort by
            <select name="sort">
                {% for key, item in sort_orders.items() %}<option value="{{ key }}" {% if filters.sort == key %}selected{% endif %}>{{ item[0] }}</option>{% endfor %}
            </select>
        </label>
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
<form method="post" action="{{ url_for('event_log.fill_names') }}" class="fill-names">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <input type="hidden" name="guild_id" value="{{ filters.guild_id }}">
    <button type="submit" class="secondary">Fill in missing names</button>
    <span class="muted">Looks up who made older changes in Discord's audit log{% if filters.guild_id %} for this server{% elif guild_options|length > 1 %} for every server you moderate{% endif %}. Discord only keeps the last {{ backfill_days }} days.</span>
</form>
{% for row in rows %}
    <article class="event-row group-{{ row.group }}">
        <div class="event-head">
            <strong>{{ row.label }}</strong>
            <span class="event-meta">{{ row.when }}{% if row.guild_name %} &middot; {{ row.guild_name }}{% endif %}</span>
        </div>
        <div class="event-meta">
            {% if row.target_name or row.target_id %}Member/target: <strong>{% if row.target_id %}<a href="{{ person_url('target', row.target_id) }}" title="Show everything that happened to them">{{ row.target_name or row.target_id }}</a>{% else %}{{ row.target_name }}{% endif %}</strong>{% if row.target_id and row.target_name %} <code>{{ row.target_id }}</code>{% endif %}{% endif %}
            {% if row.actor_name and row.actor_id != row.target_id %} &middot; by <strong>{% if row.actor_id %}<a href="{{ person_url('actor', row.actor_id) }}" title="Show everything they did">{{ row.actor_name }}</a>{% else %}{{ row.actor_name }}{% endif %}</strong>{% elif not row.actor_name and (row.group in ['moderation', 'server'] or row.event_type in ['member_roles', 'member_timeout', 'member_timeout_removed']) %} &middot; by <em>unknown (no audit-log entry)</em>{% endif %}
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
    database, admin_tool_shell, retention_days (callable), require_csrf_token,
    current_discord_user_id (callable returning the signed-in account's Discord ID or ""),
    fetch_audit_page (callable(guild_id, action_type, before) returning Discord's
    audit-log JSON, raising AuditLogUnavailable when Discord refuses)."""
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
        sort = request.args.get("sort", "").strip()
        role_change = request.args.get("role_change", "").strip()
        return {
            "guild_id": guild_id,
            "event_type": event_type,
            "groups": groups,
            "search": request.args.get("q", "").strip()[:200],
            "actor": request.args.get("actor", "").strip()[:100],
            "target": request.args.get("target", "").strip()[:100],
            "channel": request.args.get("channel", "").strip()[:100],
            "role": request.args.get("role", "").strip()[:100],
            "role_change": role_change if role_change in {"added", "removed"} else "",
            "date_from": date_from if DATE_PATTERN.match(date_from) else "",
            "date_to": date_to if DATE_PATTERN.match(date_to) else "",
            "sort": sort if sort in SORT_ORDERS else "newest",
        }

    def scope():
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="moderator")
        allowed_ids = {str(item["id"]) for item in options}
        filters = read_filters(allowed_ids)
        where_sql, parameters = build_event_filters(
            guild_ids=sorted(allowed_ids), **{key: value for key, value in filters.items() if key != "sort"},
        )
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
            "role": filters["role"],
            "role_change": filters["role_change"] if filters["role"] else "",
            "date_from": filters["date_from"],
            "date_to": filters["date_to"],
            "sort": "" if filters["sort"] == "newest" else filters["sort"],
        }
        values.update(extra)
        return {key: value for key, value in values.items() if value not in ("", None)}

    def alert_settings(options, filters):
        discord_id = deps["current_discord_user_id"]()
        guild_names = {str(item["id"]): item["name"] for item in options}
        guild_id = request.args.get("alerts_guild", "").strip()
        if guild_id not in guild_names:
            guild_id = filters["guild_id"] or (str(options[0]["id"]) if options else "")
        chosen = []
        if discord_id and guild_id:
            with deps["database"]() as connection:
                chosen = get_alert_choices(connection, guild_id, discord_id)
        return {
            "discord_id": discord_id,
            "guild_id": guild_id,
            "guild_name": guild_names.get(guild_id, ""),
            "chosen": chosen,
            "groups": alert_groups(),
            "suggested": list(SUGGESTED_ALERTS),
            "open": bool(request.args.get("alerts")),
        }

    @bp.route("/admin/event-log/alerts", methods=["POST"])
    def save_alerts():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        deps["require_csrf_token"]()
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="moderator")
        guild_names = {str(item["id"]): item["name"] for item in options}
        guild_id = request.form.get("guild_id", "").strip()
        if guild_id not in guild_names:
            abort(403)
        discord_id = deps["current_discord_user_id"]()
        if not discord_id:
            notice, error = "Link your Discord account first so Sana can DM you.", 1
        else:
            with deps["database"]() as connection:
                chosen = set_alert_choices(connection, guild_id, discord_id, request.form.getlist("event_type"))
            if chosen:
                notice, error = f"Saved. Sana will DM you about {len(chosen)} kind{'' if len(chosen) == 1 else 's'} of event in {guild_names[guild_id]}.", 0
            else:
                notice, error = f"Alerts are off for {guild_names[guild_id]}.", 0
        return redirect(url_for(
            "event_log.manage", key=deps["ADMIN_KEY"], alerts=1, alerts_guild=guild_id,
            notice=notice, error=error,
        ) + "#alerts")

    @bp.route("/admin/event-log/fill-names", methods=["POST"])
    def fill_names():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        deps["require_csrf_token"]()
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="moderator")
        guild_names = {str(item["id"]): item["name"] for item in options}
        guild_id = request.form.get("guild_id", "").strip()
        if guild_id and guild_id not in guild_names:
            abort(403)
        targets = [guild_id] if guild_id else list(guild_names)
        checked = filled = 0
        problems = []
        for target in targets:
            try:
                with deps["database"]() as connection:
                    result = fill_missing_actors(connection, target, deps["fetch_audit_page"])
            except AuditLogUnavailable as error:
                problems.append(f"{guild_names[target]}: {error}")
                continue
            checked += result["checked"]
            filled += result["filled"]
        if not checked and not problems:
            notice = f"Nothing to fill in: every event from the last {BACKFILL_MAX_AGE_DAYS} days already says who did it."
        else:
            notice = f"Filled in {filled} of {checked} event{'' if checked == 1 else 's'} with no name."
            if checked > filled:
                notice += " The rest had no matching audit-log entry (for example, changes Discord made on its own)."
        if problems:
            notice += " Couldn't read the audit log for " + "; ".join(problems) + "."
        args = {"key": deps["ADMIN_KEY"], "notice": notice, "error": 1 if problems and not filled else 0}
        if guild_id:
            args["guild_id"] = guild_id
        return redirect(url_for("event_log.manage", **args))

    @bp.route("/admin/event-log")
    def manage():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        config_data, options, filters, where_sql, parameters = scope()
        guild_names = {str(item["id"]): item["name"] for item in options}
        page = positive_int(request.args.get("page"))
        alerts = alert_settings(options, filters)
        with deps["database"]() as connection:
            ensure_event_log_schema(connection)
            rows, total, page, total_pages = query_events(
                connection, where_sql, parameters, page=page, page_size=PAGE_SIZE, sort=filters["sort"],
            )
            people_scope, people_parameters = build_event_filters(
                guild_ids=sorted(guild_names), guild_id=filters["guild_id"],
            )
            people = {
                "actors": people_in_events(connection, people_scope, people_parameters, "actor_name"),
                "targets": people_in_events(connection, people_scope, people_parameters, "target_name"),
                "roles": roles_in_events(connection, people_scope, people_parameters)[:300],
            }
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
            alerts=alerts,
            backfill_days=BACKFILL_MAX_AGE_DAYS,
            csv_url=url_for("event_log.export_csv", **query_args(filters)),
            event_labels=EVENT_LABELS,
            filters=filters,
            group_labels=GROUP_LABELS,
            guild_options=options,
            log_channels=log_channels,
            page=page,
            page_url=lambda number: url_for("event_log.manage", **query_args(filters, page=number)),
            people=people,
            person_url=lambda field, value: url_for("event_log.manage", **query_args(
                {**filters, "search": "", "actor": "", "target": ""}, **{field: value})),
            sort_orders=SORT_ORDERS,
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
        _, _, filters, where_sql, parameters = scope()
        with deps["database"]() as connection:
            ensure_event_log_schema(connection)
            rows = []
            for row in iter_all_events(connection, where_sql, parameters, sort=filters["sort"]):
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
