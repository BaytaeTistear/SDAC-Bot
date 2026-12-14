"""Admin dashboard page for the moderator action log (/admin/mod-actions).

Moderators log an action they took. If the member already has an action of
the same kind logged in that server, the page shows those earlier actions and
asks "Are you sure?" before saving. The same table and check back /modlog in
Discord (see mod_actions.py).
"""

from flask import Blueprint, abort, redirect, request, url_for

from mod_actions import (
    ACTION_LABELS,
    ACTION_TYPES,
    ACTIONS_WITH_LENGTH,
    MAX_LENGTH_TEXT,
    MAX_NAME,
    MAX_REASON,
    action_label,
    clean_action_type,
    clean_user_id,
    earlier_actions,
    format_when,
    known_members,
    list_actions,
    record_action,
    repeat_warning,
)

MOD_ACTIONS_BODY = """
<style>
    .mod-form { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); }
    .mod-form label { display: block; }
    .mod-form label > input, .mod-form label > select, .mod-form label > textarea { display: block; margin-top: 4px; width: 100%; }
    .mod-form .wide { grid-column: 1 / -1; }
    .mod-form .actions, .repeat-actions { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; }
    body.sdac-theme .repeat-actions button, body.sdac-theme .repeat-actions .button { width: auto !important; }
    .repeat-warning { border: 2px solid #e0a84f; border-radius: 10px; padding: 14px 16px; }
    .repeat-warning h2 { margin-top: 0; }
    .repeat-warning ul { margin: 8px 0 14px; }
    .action-row { background: var(--ui-raised, #0b1220); border: 1px solid var(--ui-border, #30333b); border-left: 4px solid var(--ui-primary, #7c9cff); border-radius: 8px; margin: 10px 0; padding: 10px 14px; }
    .action-row.type-ban, .action-row.type-kick { border-left-color: #e0564f; }
    .action-row.type-timeout, .action-row.type-warning { border-left-color: #e0a84f; }
    .action-row.type-unban, .action-row.type-timeout_removed { border-left-color: #4caf7a; }
    .action-head { align-items: baseline; display: flex; flex-wrap: wrap; gap: 6px 14px; justify-content: space-between; }
    .action-meta { color: var(--ui-muted, #94a3b8); font-size: .875rem; }
    .repeat-tag { border: 1px solid #e0a84f; border-radius: 999px; font-size: .75rem; margin-left: 6px; padding: 1px 8px; }
    .action-filters { align-items: end; display: flex; flex-wrap: wrap; gap: 10px; }
</style>
{% if not guild_options %}
<section class="panel"><p>You aren't a moderator on any server yet.</p></section>
{% else %}
{% if warning %}
<section class="panel repeat-warning" id="confirm">
    <h2>Already done before</h2>
    <p><strong>{{ warning.heading }}</strong></p>
    <ul>{% for line in warning.lines %}<li>{{ line }}</li>{% endfor %}</ul>
    <p>Are you sure you want to log another {{ warning.label|lower }}?</p>
    <form method="post" action="{{ url_for('mod_actions.save') }}" class="repeat-actions">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="confirm_repeat" value="1">
        {% for name, value in form.items() %}<input type="hidden" name="{{ name }}" value="{{ value }}">{% endfor %}
        <button type="submit" class="danger">Yes, log it anyway</button>
        <a class="button secondary" href="{{ url_for('mod_actions.manage', key=admin_key, guild_id=form.guild_id) }}">Cancel</a>
    </form>
</section>
{% endif %}
<section class="panel" id="log-form">
    <h2>Log an action</h2>
    <p class="muted">Write down an action you took. If this member already has the same kind of action logged here, you'll be asked to confirm first.</p>
    <form method="post" action="{{ url_for('mod_actions.save') }}" class="mod-form">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <label>Server
            <select name="guild_id" required>
                {% for guild in guild_options %}<option value="{{ guild.id }}" {% if form.guild_id == guild.id|string %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
            </select>
        </label>
        <label>Member's Discord ID
            <input name="target_id" value="{{ form.target_id }}" required inputmode="numeric" pattern="[0-9<@!>]{15,25}" placeholder="e.g. 123456789012345678" list="known-members">
        </label>
        <datalist id="known-members">{% for member_id, name in members %}<option value="{{ member_id }}" label="{{ name }}"></option>{% endfor %}</datalist>
        <label>Member's name <span class="muted">(optional)</span>
            <input name="target_name" value="{{ form.target_name }}" maxlength="{{ max_name }}" placeholder="So the log is easy to read">
        </label>
        <label>Action
            <select name="action_type" id="action-type" required>
                {% for key, label, _verb in action_types %}<option value="{{ key }}" {% if form.action_type == key %}selected{% endif %}>{{ label }}</option>{% endfor %}
            </select>
        </label>
        <label id="length-field">Length <span class="muted">(optional)</span>
            <input name="length_text" value="{{ form.length_text }}" maxlength="{{ max_length }}" placeholder="For example: 1 hour, 7 days, permanent">
        </label>
        <label class="wide">Reason
            <textarea name="reason" rows="3" maxlength="{{ max_reason }}" required placeholder="What happened, and why you took this action">{{ form.reason }}</textarea>
        </label>
        <div class="actions wide"><button type="submit">Log action</button></div>
    </form>
    <script>
    (() => {
        const select = document.getElementById("action-type");
        const field = document.getElementById("length-field");
        const withLength = {{ with_length|tojson }};
        const update = () => { field.style.display = withLength.includes(select.value) ? "" : "none"; };
        select.addEventListener("change", update);
        update();
        const idInput = document.querySelector('input[name="target_id"]');
        const nameInput = document.querySelector('input[name="target_name"]');
        const names = Object.fromEntries({{ members|tojson }});
        idInput.addEventListener("change", () => { if (!nameInput.value && names[idInput.value]) nameInput.value = names[idInput.value]; });
    })();
    </script>
</section>
<section class="panel">
    <h2>Logged actions</h2>
    <form method="get" action="{{ url_for('mod_actions.manage') }}" class="action-filters">
        <input type="hidden" name="key" value="{{ admin_key }}">
        {% if guild_options|length > 1 %}
        <label>Server <select name="guild_id">
            <option value="">All my servers</option>
            {% for guild in guild_options %}<option value="{{ guild.id }}" {% if filters.guild_id == guild.id|string %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
        </select></label>
        {% endif %}
        <label>Member <input name="target" value="{{ filters.target }}" placeholder="Name or user ID"></label>
        <label>Action <select name="action_type">
            <option value="">All actions</option>
            {% for key, label, _verb in action_types %}<option value="{{ key }}" {% if filters.action_type == key %}selected{% endif %}>{{ label }}</option>{% endfor %}
        </select></label>
        <button type="submit">Filter</button>
        <a class="button secondary" href="{{ url_for('mod_actions.manage', key=admin_key) }}">Clear</a>
    </form>
    {% for row in rows %}
        <article class="action-row type-{{ row.action_type }}">
            <div class="action-head">
                <strong>{{ row.label }}{% if row.length_text %} · {{ row.length_text }}{% endif %}{% if row.confirmed_repeat %}<span class="repeat-tag" title="Logged after the 'already done before' warning">repeat</span>{% endif %}</strong>
                <span class="action-meta">{{ row.when }}{% if row.guild_name %} · {{ row.guild_name }}{% endif %}</span>
            </div>
            <div class="action-meta">
                Member: <strong><a href="{{ url_for('mod_actions.manage', key=admin_key, target=row.target_id) }}">{{ row.target_name or row.target_id }}</a></strong> <code>{{ row.target_id }}</code>
                {% if row.moderator_name %} · by <strong>{{ row.moderator_name }}</strong>{% endif %}
                · from {{ 'Discord' if row.source == 'discord' else 'the website' }}
            </div>
            {% if row.reason %}<p>{{ row.reason }}</p>{% endif %}
        </article>
    {% else %}
        <p class="muted">No actions logged{% if filters.target or filters.action_type %} that match{% endif %} yet. Moderators can also log them with <code>/modlog</code> in Discord.</p>
    {% endfor %}
    {% if rows|length >= limit %}<p class="muted">Showing the newest {{ limit }}. Filter by member to see older ones.</p>{% endif %}
</section>
{% endif %}
"""

LIST_LIMIT = 100


def create_mod_actions_blueprint(deps):
    """deps: ADMIN_KEY, require_admin_login, load_config, guild_options, database,
    admin_tool_shell, require_csrf_token, current_discord_user_id (callable),
    current_username (callable), add_admin_audit_log (callable(connection, guild_id,
    action, actor_id, actor, target_type, target_id, details))."""
    bp = Blueprint("mod_actions", __name__)

    def moderator_servers():
        options = deps["guild_options"](deps["load_config"](), minimum_role="moderator")
        return options, {str(item["id"]): item["name"] for item in options}

    def read_form(source, guild_names):
        guild_id = str(source.get("guild_id", "")).strip()
        if guild_id not in guild_names:
            guild_id = next(iter(guild_names), "")
        action_type = clean_action_type(source.get("action_type")) or "warning"
        return {
            "guild_id": guild_id,
            "target_id": str(source.get("target_id", "")).strip()[:30],
            "target_name": " ".join(str(source.get("target_name", "")).split())[:MAX_NAME],
            "action_type": action_type,
            "length_text": str(source.get("length_text", "")).strip()[:MAX_LENGTH_TEXT] if action_type in ACTIONS_WITH_LENGTH else "",
            "reason": str(source.get("reason", "")).strip()[:MAX_REASON],
        }

    def render(options, guild_names, form, warning=None):
        filters = {
            "guild_id": request.args.get("guild_id", "").strip() if request.method == "GET" else "",
            "target": request.args.get("target", "").strip()[:100] if request.method == "GET" else "",
            "action_type": clean_action_type(request.args.get("action_type")) if request.method == "GET" else "",
        }
        if filters["guild_id"] not in guild_names:
            filters["guild_id"] = ""
        with deps["database"]() as connection:
            rows = list_actions(connection, list(guild_names), limit=LIST_LIMIT, **filters)
            members = known_members(connection, list(guild_names))
        for row in rows:
            row["label"] = action_label(row["action_type"])
            row["when"] = format_when(row["created_at"])
            row["guild_name"] = guild_names.get(row["guild_id"], row["guild_id"]) if len(guild_names) > 1 else ""
        return deps["admin_tool_shell"](
            "Mod Actions",
            "Log the warnings, timeouts, kicks and bans you gave. Sana warns you before logging the same action on a member twice.",
            MOD_ACTIONS_BODY,
            action_types=ACTION_TYPES,
            filters=filters,
            form=form,
            guild_options=options,
            limit=LIST_LIMIT,
            max_length=MAX_LENGTH_TEXT,
            max_name=MAX_NAME,
            max_reason=MAX_REASON,
            members=members,
            rows=rows,
            warning=warning,
            with_length=list(ACTIONS_WITH_LENGTH),
        )

    @bp.route("/admin/mod-actions")
    def manage():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        options, guild_names = moderator_servers()
        form = read_form({"guild_id": request.args.get("guild_id", "")}, guild_names)
        return render(options, guild_names, form)

    @bp.route("/admin/mod-actions", methods=["POST"])
    def save():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        deps["require_csrf_token"]()
        options, guild_names = moderator_servers()
        if str(request.form.get("guild_id", "")).strip() not in guild_names:
            abort(403)
        form = read_form(request.form, guild_names)
        target_id = clean_user_id(form["target_id"])
        if not target_id or not form["reason"]:
            problem = "Enter the member's Discord user ID (a long number)." if not target_id else "Write a reason."
            return redirect(url_for("mod_actions.manage", key=deps["ADMIN_KEY"], guild_id=form["guild_id"],
                                    notice=problem, error=1))
        form["target_id"] = target_id
        confirmed = request.form.get("confirm_repeat") == "1"
        moderator_name = deps["current_username"]() or "moderator"
        moderator_id = deps["current_discord_user_id"]()
        with deps["database"]() as connection:
            earlier = earlier_actions(connection, form["guild_id"], target_id, form["action_type"])
            if earlier and not confirmed:
                heading, lines = repeat_warning(
                    form["action_type"], form["target_name"] or earlier[0].get("target_name") or target_id, earlier,
                )
                warning = {"heading": heading, "lines": lines, "label": ACTION_LABELS[form["action_type"]]}
            else:
                warning = None
                record_action(
                    connection, form["guild_id"], target_id, form["action_type"],
                    target_name=form["target_name"] or (earlier[0].get("target_name", "") if earlier else ""),
                    reason=form["reason"], length_text=form["length_text"],
                    moderator_id=moderator_id, moderator_name=moderator_name,
                    source="website", confirmed_repeat=bool(earlier),
                )
                deps["add_admin_audit_log"](
                    connection, form["guild_id"], "log_mod_action", moderator_id, moderator_name,
                    "member", target_id,
                    f"Logged a {form['action_type']}" + (" after the repeat warning." if earlier else "."),
                )
        if warning:
            return render(options, guild_names, form, warning=warning)
        label = ACTION_LABELS[form["action_type"]]
        return redirect(url_for(
            "mod_actions.manage", key=deps["ADMIN_KEY"], guild_id=form["guild_id"],
            notice=f"{label} logged for {form['target_name'] or target_id}.", error=0,
        ))

    return bp
