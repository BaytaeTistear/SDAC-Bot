"""The Sana-Chan hub (/admin/sana): one place for a server's Sana options.

Pages: Dashboard, Bot Maker, Commands, Leaderboard, Bot Personalizer, Settings,
Premium and Emojis. Server admins can open all of them. Settings and the
Personalizer can only be changed by a Server Owner, and Premium and Sana's status (shared
by every server) only with Full Site Access. The Essentials pages, such as
Welcome and Moderator, are in dashboard_sana_essentials.py, and the optional
plugins in dashboard_sana_plugins.py.
"""

import base64
import io
from datetime import date
from zoneinfo import available_timezones

from flask import Blueprint, abort, redirect, request, url_for
from PIL import Image

from dashboard_levels import SERVICE_SETTINGS_PAGES
from dashboard_reaction_roles import role_problem
from dashboard_sana_essentials import ESSENTIALS_TABS, add_essentials_pages
from dashboard_sana_plugins import PLUGIN_TABS, add_plugin_pages
from levels import ensure_levels_schema, features_of, xp_leaderboard, xp_member_count
from sana_hub import (
    ACTIONS,
    ACTIVITIES,
    ATTACHMENTS,
    DANGEROUS_ROLE_BITS,
    IN_CHANNEL,
    LIMITS,
    MATCHES,
    MAX_COOLDOWN,
    MAX_TEXT,
    REPLIES,
    ROLE_ACTIONS,
    STATUSES,
    TRIGGERS,
    VARIABLES,
    WITH_MESSAGE,
    button_choices,
    clean_invite,
    clean_leaderboard_slug,
    clean_presence,
    copy_item,
    delete_item,
    get_item,
    guild_for_slug,
    limit_for,
    limit_key,
    list_items,
    mark_running,
    premium_status,
    save_item,
    set_item_enabled,
)
from sana_services import SERVICE_KEYS, SERVICE_LABELS, service_rows

TABS = (
    ("sana_hub.dashboard", "Dashboard"),
    ("sana_hub.bot_maker", "Bot Maker"),
    ("sana_hub.commands", "Commands"),
    ("sana_hub.leaderboard", "Leaderboard"),
    ("sana_hub.personalizer", "Bot Personalizer"),
    ("sana_hub.settings", "Settings"),
    ("sana_hub.premium", "Premium"),
    ("sana_hub.emojis", "Emojis"),
)

PROFILE_IMAGE_MAX_BYTES = 8 * 1024 * 1024
EMOJI_MAX_BYTES = 256 * 1024
EMOJI_UPLOAD_MAX_BYTES = 8 * 1024 * 1024
EMOJI_SIZE = 128
# How many emoji of each kind a server can have at each boost level.
EMOJI_SLOTS = {0: 50, 1: 100, 2: 150, 3: 250}
IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif", "WEBP": "image/webp"}
TEXT_CHANNEL_TYPES = {0, 5}
VOICE_CHANNEL_TYPES = {2}
# The tick lists in Bot Maker's form.
MAKER_LISTS = ("channel_ids", "skip_channel_ids", "role_ids", "all_role_ids", "skip_role_ids", "trigger_role_ids")


def read_image(upload, max_bytes, what):
    """(image, raw bytes, mime type) of an uploaded picture. Raises ValueError."""
    raw = upload.read(max_bytes + 1)
    if not raw:
        raise ValueError(f"{what}: the file is empty.")
    if len(raw) > max_bytes:
        raise ValueError(f"{what}: the picture must be {max_bytes // (1024 * 1024)} MB or smaller.")
    try:
        image = Image.open(io.BytesIO(raw))
        kind = image.format
        image.load()
    except Exception:
        raise ValueError(f"{what}: that file isn't a picture Sana can read.") from None
    if kind not in IMAGE_TYPES:
        raise ValueError(f"{what}: use a PNG, JPEG, GIF or WebP picture.")
    return image, raw, IMAGE_TYPES[kind]


def data_uri(raw, mime):
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def emoji_data(upload):
    """An uploaded picture ready for Discord. Still pictures are shrunk to fit."""
    image, raw, mime = read_image(upload, EMOJI_UPLOAD_MAX_BYTES, "Emoji")
    if not getattr(image, "is_animated", False) and (len(raw) > EMOJI_MAX_BYTES or max(image.size) > EMOJI_SIZE):
        image = image.convert("RGBA")
        image.thumbnail((EMOJI_SIZE, EMOJI_SIZE))
        output = io.BytesIO()
        image.save(output, "PNG", optimize=True)
        raw, mime = output.getvalue(), "image/png"
    if len(raw) > EMOJI_MAX_BYTES:
        raise ValueError("Emoji: Discord only takes animated emoji up to 256 KB. Make it smaller or shorter.")
    return data_uri(raw, mime)


def clean_emoji_name(value):
    name = str(value or "").strip().strip(":")
    if not (2 <= len(name) <= 32) or not all(c.isascii() and (c.isalnum() or c == "_") for c in name):
        raise ValueError("Emoji names need 2 to 32 letters, numbers or underscores.")
    return name


HUB_HEAD = """
<style>
    .hub-tabs { border-bottom: 1px solid var(--ui-border); display: flex; flex-wrap: wrap; gap: 4px; margin: 0 0 16px; }
    .hub-tabs a { border-bottom: 3px solid transparent; color: var(--ui-text) !important; padding: 8px 12px; text-decoration: none; }
    .hub-tabs a[aria-current] { border-bottom-color: var(--ui-primary); font-weight: 600; }
    .hub-server { align-items: end; display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 16px; }
    .hub-form { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); }
    .hub-form > * { min-width: 0; }
    .hub-form .wide { grid-column: 1 / -1; }
    .hub-form label > input:not([type=checkbox]):not([type=color]), .hub-form label > select, .hub-form label > textarea { display: block; margin-top: 4px; width: 100%; }
    .hub-form label.check, .hub-check { align-items: center; display: flex; gap: 8px; font-weight: 400; }
    label.check input, .hub-check input { flex: none; margin: 0; width: auto !important; }
    body.sdac-theme fieldset.hub-plain { background: none !important; border: 0 !important; margin: 0; min-width: 0; padding: 0 !important; }
    body.sdac-theme .hub-step input[type=color], body.sdac-theme .hub-form input[type=color] { display: block; height: 38px !important; margin-top: 4px; padding: 4px !important; width: 72px !important; }
    .hub-step input[type=color]::-webkit-color-swatch-wrapper { padding: 0; }
    .hub-step input[type=color]::-webkit-color-swatch { border: 0; border-radius: 4px; }
    .hub-row { align-items: center; border-top: 1px solid var(--ui-border); display: flex; flex-wrap: wrap; gap: 8px 16px; justify-content: space-between; padding: 12px 0; }
    .hub-row > div:first-child { flex: 1 1 260px; min-width: 0; overflow-wrap: anywhere; }
    .hub-row p { margin: 4px 0 0; }
    .hub-actions { align-items: center; display: flex; flex-wrap: wrap; gap: 8px; }
    .hub-actions form { margin: 0; }
    body.sdac-theme .hub-actions button, body.sdac-theme .hub-actions .button { width: auto !important; }
    .hub-tag { border: 1px solid var(--ui-border); border-radius: 999px; font-size: .75rem; font-weight: 600; padding: 2px 8px; white-space: nowrap; }
    .hub-step { border: 1px solid var(--ui-border); border-radius: 8px; margin: 0 0 12px; padding: 12px 16px; }
    .hub-help { color: var(--ui-muted); font-size: .875rem; }
    [hidden] { display: none !important; }
    .hub-picks { border: 1px solid var(--ui-border); border-radius: 8px; max-height: 180px; overflow: auto; padding: 8px 12px; }
    .hub-find { margin: 0 0 8px; }
    .hub-find input[type=search] { display: block; margin-top: 4px; width: 100%; }
    .hub-find .hub-help { display: block; margin-top: 4px; }
    .hub-profile { align-items: center; display: flex; flex-wrap: wrap; gap: 16px; }
    .hub-profile img { border-radius: 50%; height: 80px; object-fit: cover; width: 80px; }
    .hub-banner { border-radius: 8px; display: block; margin-bottom: 12px; max-height: 160px; max-width: 100%; }
    .hub-emoji { height: 40px; object-fit: contain; width: 40px; }
</style>
<script>
// Every tick list with more than six rows gets a search box. Rows it hides stay
// ticked and are still saved. Lists added later (new steps and rows) get one too.
document.addEventListener("DOMContentLoaded", () => {
    const plain = (text) => text.normalize("NFKD").replace(/\\p{M}/gu, "").toLowerCase().trim();
    const addSearch = (list) => {
        const rows = [...list.querySelectorAll("label")];
        if (list.dataset.searchable || rows.length < 7) return;
        list.dataset.searchable = "1";
        const legend = list.closest("fieldset")?.querySelector("legend")?.textContent.trim() || "this list";
        const box = document.createElement("div"), label = document.createElement("label");
        const search = document.createElement("input"), status = document.createElement("span");
        box.className = "hub-find";
        search.type = "search";
        search.autocomplete = "off";
        search.setAttribute("aria-label", "Search " + legend);
        status.className = "hub-help";
        status.setAttribute("role", "status");
        label.append("Search ", search);
        box.append(label, status);
        list.before(box);
        const refresh = () => {
            const wanted = plain(search.value);
            rows.forEach((row) => { row.hidden = !plain(row.textContent).includes(wanted); });
            const found = rows.filter((row) => !row.hidden).length, ticked = rows.filter((row) => row.querySelector("input").checked).length;
            list.hidden = !found;
            status.textContent = (wanted ? (found ? found + " found, " : "Nothing matches, ") : "") + ticked + " ticked";
        };
        search.addEventListener("input", refresh);
        search.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); });
        list.addEventListener("change", refresh);
        refresh();
    };
    const addAll = () => document.querySelectorAll(".hub-picks").forEach(addSearch);
    addAll();
    new MutationObserver(addAll).observe(document.body, { childList: true, subtree: true });
});
</script>
{% for group, tabs in hub_tabs %}{% if tabs|map(attribute=0)|select('equalto', request.endpoint)|list %}<div class="hub-tabs" role="navigation" aria-label="{{ group }} pages">
    {% for endpoint, label in tabs %}<a href="{{ url_for(endpoint, guild_id=guild_id) }}" {% if request.endpoint == endpoint %}aria-current="page"{% endif %}>{{ label }}</a>{% endfor %}
</div>{% endif %}{% endfor %}
{% if guild_options|length > 1 %}
<form method="get" class="hub-server">
    <label>Server <select name="guild_id" onchange="this.form.submit()">
        {% for guild in guild_options %}<option value="{{ guild.id }}" {% if guild.id|string == guild_id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
    </select></label>
    <noscript><button type="submit">Open</button></noscript>
</form>
{% endif %}
{% macro hidden(action='') %}<input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="guild_id" value="{{ guild_id }}">{% if action %}<input type="hidden" name="action" value="{{ action }}">{% endif %}{% endmacro %}
{% if discord_error %}<div class="notice bad">Sana couldn't read everything from Discord: {{ discord_error }}</div>{% endif %}
"""

DASHBOARD_BODY = """
<section class="panel">
    <h2>{{ guild_name }}</h2>
    <dl class="sdac-stats">
        <div><dt>Features on</dt><dd>{{ services_on }} of {{ services_total }}</dd></div>
        <div><dt>Custom commands</dt><dd>{{ counts.commands }} of {{ limits.commands }}</dd></div>
        <div><dt>Automations</dt><dd>{{ counts.automations }} of {{ limits.automations }}</dd></div>
        <div><dt>Premium</dt><dd>{{ 'On' if premium.active else 'Off' }}</dd></div>
    </dl>
</section>
<style>
    .hub-switch { align-items: flex-start; cursor: pointer; display: flex; flex: 1 1 260px; gap: 12px; min-width: 0; overflow-wrap: anywhere; }
    body.sdac-theme .hub-switch input { flex: none; height: 20px; margin: 2px 0 0; width: 20px !important; }
    .hub-switch strong, .hub-switch .hub-help { display: block; font-weight: 400; }
    .hub-switch strong { font-weight: 600; }
    .hub-apply { align-items: center; background: var(--ui-surface); border: 1px solid var(--ui-border); border-radius: 8px; bottom: 12px; display: flex; flex-wrap: wrap; gap: 8px 16px; justify-content: space-between; padding: 12px 16px; position: sticky; z-index: 2; }
</style>
<form method="post" id="hub-features" autocomplete="off">
{{ hidden() }}
{% for group in groups %}
<section class="panel">
    <h2>{{ group.label }}</h2>
    {% for service in group.services %}
    <div class="hub-row">
        <label class="hub-switch">
            <input type="checkbox" name="on" value="{{ service.key }}" {% if service.enabled %}checked{% endif %}>
            <span><strong>{{ service.label }}</strong><span class="hub-help">{{ service.description }}</span></span>
        </label>
        <input type="hidden" name="shown_{{ 'on' if service.enabled else 'off' }}" value="{{ service.key }}">
        {% if service.settings_url %}<div class="hub-actions"><a class="button secondary" href="{{ service.settings_url }}" aria-label="{{ service.label }} settings">Settings</a></div>{% endif %}
    </div>
    {% endfor %}
</section>
{% endfor %}
<div class="hub-apply">
    <span id="hub-changes" role="status">Tick what should be on, then press Apply.</span>
    <div class="hub-actions"><button type="reset" class="secondary" id="hub-undo" hidden>Undo</button><button type="submit">Apply</button></div>
</div>
</form>
<script>
(() => {
    const form = document.getElementById("hub-features"), status = document.getElementById("hub-changes"), undo = document.getElementById("hub-undo");
    const boxes = [...form.querySelectorAll("input[name=on]")], help = status.textContent;
    let saving = false;
    const changes = () => boxes.filter((box) => box.checked !== box.defaultChecked).length;
    const refresh = () => {
        const count = changes();
        status.textContent = count ? count + (count === 1 ? " change" : " changes") + " not applied yet" : help;
        undo.hidden = !count;
    };
    form.addEventListener("change", refresh);
    form.addEventListener("reset", () => setTimeout(refresh));
    form.addEventListener("submit", () => { saving = true; });
    window.addEventListener("pageshow", () => { saving = false; refresh(); });
    window.addEventListener("beforeunload", (event) => { if (!saving && changes()) event.preventDefault(); });
})();
</script>
"""

BOT_MAKER_BODY = """
{% macro step(action) %}
<div class="hub-step" data-step>
    <div class="hub-form">
        <label>What Sana does <select name="action_type" data-kind>{% for key, label in actions.items() %}<option value="{{ key }}" {% if action.type == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
        <label data-for="message embed repost">Channel <select name="action_channel_id"><option value="">Where it happened</option>
            {% for channel in channels %}<option value="{{ channel.id }}" {% if action.channel_id == channel.id %}selected{% endif %}>#{{ channel.name }}</option>{% endfor %}
            {% if action.channel_id and action.channel_id not in channel_ids %}<option value="{{ action.channel_id }}" selected>Unknown channel ({{ action.channel_id }})</option>{% endif %}</select></label>
        <label data-for="embed thread">Title <input name="action_title" maxlength="200" value="{{ action.title or '' }}"></label>
        <label data-for="embed">Colour <input type="color" name="action_color" value="{{ action.color or '#c0265a' }}"></label>
        <label data-for="add_role remove_role">Role <select name="action_role_id"><option value="">Choose a role</option>
            {% for role in roles %}<option value="{{ role.id }}" {% if action.role_id == role.id %}selected{% endif %} {% if role.problem %}disabled{% endif %}>{{ role.name }}{% if role.problem %} ({{ role.problem }}){% endif %}</option>{% endfor %}</select></label>
        <label data-for="react">Emoji <input name="action_emoji" maxlength="200" value="{{ action.emoji or '' }}" list="server-emojis" placeholder="👍"><span class="hub-help">Several are fine, with spaces between.</span></label>
        <label data-for="coins_add coins_take xp_add xp_take">Amount <input type="number" name="action_amount" min="1" max="1000000" value="{{ action.amount or 100 }}"></label>
        <label data-for="message embed reply thread_message">Button under it <input name="action_button" maxlength="80" value="{{ action.button or '' }}"><span class="hub-help">Optional. Another automation can start when someone presses it.</span></label>
        <label class="wide" data-for="message embed dm reply thread thread_message thread_add">Text <textarea name="action_text" rows="3" maxlength="{{ max_text }}">{{ action.text or '' }}</textarea></label>
    </div>
    <p style="margin:12px 0 0"><button type="button" class="secondary" data-remove>Remove this action</button></p>
</div>
{% endmacro %}
<section class="panel" id="builder">
    <h2>{{ 'Edit' if form.id else 'Make a command or automation' }}{% if form.id %} {{ '/' if form.trigger == 'command' else '' }}{{ form.name }}{% endif %}</h2>
    <form method="post" id="maker-form">
        {{ hidden('save') }}<input type="hidden" name="item_id" value="{{ form.id or '' }}">
        <h3>When</h3>
        <div class="hub-form">
            <label>What starts it <select name="trigger" id="maker-trigger">{% for key, label in triggers.items() %}<option value="{{ key }}" {% if form.trigger == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
            <label><span data-when="command">Command name</span><span data-when="{{ triggers|reject('equalto', 'command')|join(' ') }}">Name for this automation</span> <input name="name" value="{{ form.name }}" maxlength="60" required></label>
            <label data-when="command">Description <input name="description" value="{{ form.description or '' }}" maxlength="100" placeholder="Shown in Discord's command list"></label>
            <label data-when="keyword">Phrase <input name="phrase" value="{{ form.phrase or '' }}" maxlength="100"></label>
            <label data-when="keyword">Where the phrase must be <select name="match">{% for key, label in matches.items() %}<option value="{{ key }}" {% if form.match == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
            <label data-when="button">Which button <select name="button_from"><option value="">Choose a button</option>{% for value, label in buttons %}<option value="{{ value }}" {% if (form.button_from or form.button) == value %}selected{% endif %}>{{ label }}</option>{% endfor %}</select><span class="hub-help">Buttons come from an action's “Button under it”.</span></label>
            <label data-when="reaction">Emoji <input name="emojis" value="{{ typed.emojis }}" list="server-emojis"><span class="hub-help">Empty means any. Several with spaces between.</span></label>
            <label data-when="reaction">Only at this many reactions <input type="number" name="reactions" min="0" max="1000" value="{{ form.reactions or 0 }}"><span class="hub-help">0 runs it for every reaction.</span></label>
            <fieldset class="hub-plain wide" data-when="gain_role lose_role"><legend>Which roles (none ticked means any)</legend><div class="hub-picks">{% for role in roles %}<label class="hub-check"><input type="checkbox" name="trigger_role_ids" value="{{ role.id }}" {% if role.id in (form.trigger_role_ids or []) %}checked{% endif %}> {{ role.name }}</label>{% endfor %}</div></fieldset>
            <label>Seconds to wait between uses <input type="number" name="cooldown" min="0" max="{{ max_cooldown }}" value="{{ form.cooldown }}"></label>
            <label>Who has to wait <select name="cooldown_for"><option value="member">The same member</option><option value="server" {% if form.cooldown_for == 'server' %}selected{% endif %}>Everyone</option></select></label>
            <label class="check" data-when="command"><input type="checkbox" name="private" value="1" {% if form.private %}checked{% endif %}> Only the member who used it sees the reply</label>
        </div>
        {% macro ticks(name, rows, title, mark='', when='') %}<fieldset class="hub-plain" {% if when %}data-when="{{ when }}"{% endif %}><legend>{{ title }}</legend><div class="hub-picks">{% for row in rows %}<label class="hub-check"><input type="checkbox" name="{{ name }}" value="{{ row.id }}" {% if row.id in (form[name] or []) %}checked{% endif %}> {{ mark }}{{ row.name }}</label>{% endfor %}</div></fieldset>{% endmacro %}
        {% set in_channel = in_channel|join(' ') %}{% set with_message = with_message|join(' ') %}
        <details style="margin-top:16px" {% if limited %}open{% endif %}>
            <summary>Only if: channels, roles, members and what the message is</summary>
            <div class="hub-form" style="margin-top:12px">
                {{ ticks('channel_ids', places, 'Only in these channels (none means all)', '', in_channel) }}
                {{ ticks('skip_channel_ids', places, 'Never in these channels', '', in_channel) }}
                {{ ticks('role_ids', roles, 'Has one of these roles (none means everyone)') }}
                {{ ticks('all_role_ids', roles, 'Has all of these roles') }}
                {{ ticks('skip_role_ids', roles, 'Has none of these roles') }}
                <label>Only these members <textarea name="user_ids" rows="3" placeholder="Discord user IDs">{{ typed.user_ids }}</textarea></label>
                <label data-when="{{ with_message }}">Message has one of these <textarea name="words" rows="3">{{ typed.words }}</textarea><span class="hub-help">Words or phrases, one on each line.</span></label>
                <label data-when="{{ with_message }}">Message has none of these <textarea name="skip_words" rows="3">{{ typed.skip_words }}</textarea></label>
                <label data-when="{{ with_message }}">Message comes with <select name="attachment">{% for key, label in attachments.items() %}<option value="{{ key }}" {% if form.attachment == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
                <label data-when="{{ with_message }}">Replies to another message <select name="reply">{% for key, label in replies.items() %}<option value="{{ key }}" {% if form.reply == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
                <label class="hub-check wide" data-when="{{ with_message }}"><input type="checkbox" name="exact_words" value="1" {% if form.exact_words %}checked{% endif %}> The whole message must be exactly one of those phrases</label>
            </div>
        </details>
        <h3>Then</h3>
        <p class="hub-help">Up to {{ limits.actions }} actions, done in order. In text you can use {% for name in variables %}<code>{{ name }}</code>{% if not loop.last %}, {% endif %}{% endfor %}. Write several texts with a line of only <code>---</code> between them, and Sana picks one each time.</p>
        <div id="maker-steps">{% for action in form.actions %}{{ step(action) }}{% endfor %}</div>
        <template id="maker-step">{{ step({'type': 'message'}) }}</template>
        <div class="hub-actions"><button type="button" class="secondary" id="maker-add">Add an action</button>
            <button type="submit">{{ 'Save changes' if form.id else 'Create' }}</button>
            {% if form.id %}<a class="button secondary" href="{{ url_for('sana_hub.bot_maker', guild_id=guild_id) }}">Cancel</a>{% endif %}</div>
    </form>
    <datalist id="server-emojis">{% for emoji in emojis %}<option value="{{ emoji.code }}">{{ emoji.name }}</option>{% endfor %}</datalist>
    <script>
    (() => {
        const trigger = document.getElementById("maker-trigger");
        const steps = document.getElementById("maker-steps");
        const add = document.getElementById("maker-add");
        const max = {{ limits.actions }};
        const anywhere = {{ anywhere|tojson }};
        const refresh = () => {
            document.querySelectorAll("#maker-form [data-when]").forEach((part) => { part.hidden = !part.dataset.when.split(" ").includes(trigger.value); });
            steps.querySelectorAll("[data-step]").forEach((step) => {
                const kind = step.querySelector("[data-kind]").value;
                step.querySelectorAll("[data-for]").forEach((part) => { part.hidden = !part.dataset.for.split(" ").includes(kind); });
                step.querySelector("[data-remove]").hidden = steps.children.length < 2;
                step.querySelector('[name="action_channel_id"] option').textContent = anywhere.includes(trigger.value) ? "Choose a channel" : "Where it happened";
            });
            add.hidden = steps.children.length >= max;
        };
        document.getElementById("maker-form").addEventListener("change", refresh);
        steps.addEventListener("click", (event) => {
            if (!event.target.matches("[data-remove]")) return;
            event.target.closest("[data-step]").remove();
            refresh();
            add.focus();
        });
        add.addEventListener("click", () => {
            steps.append(document.getElementById("maker-step").content.cloneNode(true));
            refresh();
            steps.lastElementChild.querySelector("[data-kind]").focus();
        });
        refresh();
    })();
    </script>
</section>
<section class="panel">
    <h2>Your commands and automations</h2>
    <p class="hub-help">{{ counts.commands }} of {{ limits.commands }} commands and {{ counts.automations }} of {{ limits.automations }} automations used. Changes reach Discord in under a minute.</p>
    {% if service_off %}<div class="notice warning">Bot Maker is turned off for this server, so none of these run. Turn it on from the Dashboard tab.</div>{% endif %}
    {% for item in items %}
    <div class="hub-row">
        <div><h3 style="margin:0">{{ '/' if item.trigger_type == 'command' else '' }}{{ item.name }} <span class="hub-tag">{{ 'On' if item.running else ('Waiting: over the limit' if item.over_limit else 'Off') }}</span></h3>
            <p class="hub-help">{% if item.trigger_type == 'keyword' %}When someone says “{{ item.definition.phrase }}”{% else %}{{ triggers[item.trigger_type] }}{% endif %}: {% for action in item.definition.actions %}{{ actions[action.type]|lower }}{% if not loop.last %}, {% endif %}{% endfor %}. Used {{ item.use_count }} time{{ '' if item.use_count == 1 else 's' }}.</p></div>
        <div class="hub-actions">
            <a class="button secondary" href="{{ url_for('sana_hub.bot_maker', guild_id=guild_id, edit=item.id) }}#builder" aria-label="Edit {{ item.name }}">Edit</a>
            <form method="post">{{ hidden('toggle') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="secondary" aria-label="Turn {{ item.name }} {{ 'off' if item.enabled else 'on' }}">{{ 'Turn off' if item.enabled else 'Turn on' }}</button></form>
            <form method="post">{{ hidden('duplicate') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="secondary" aria-label="Duplicate {{ item.name }}">Duplicate</button></form>
            <form method="post" onsubmit="return confirm('Delete this for good?')">{{ hidden('delete') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="danger" aria-label="Delete {{ item.name }}">Delete</button></form>
        </div>
    </div>
    {% else %}<p class="muted">Nothing here yet. Make the first one above, for example a <code>/rules</code> command that posts your rules.</p>{% endfor %}
</section>
"""

LEADERBOARD_BODY = """
<section class="panel">
    <h2>Top members</h2>
    {% if not levels_on %}<p>Levels &amp; XP is off for this server. Turn it on from the Dashboard tab to start a leaderboard.</p>
    {% elif rows %}
    <table><thead><tr><th scope="col">#</th><th scope="col">Member</th><th scope="col">Level</th><th scope="col">XP</th></tr></thead><tbody>
        {% for row in rows %}<tr><td>{{ row.rank }}</td><td>{{ row.username or 'Member' }}</td><td>{{ row.level }}</td><td>{{ '{:,}'.format(row.xp) }}</td></tr>{% endfor %}
    </tbody></table>
    <p class="hub-help">{{ '{:,}'.format(total) }} member{{ '' if total == 1 else 's' }} with XP.</p>
    {% else %}<p class="muted">Nobody has XP yet. Members earn it by chatting.</p>{% endif %}
    <div class="hub-actions"><a class="button secondary" href="{{ url_for('levels.manage', guild_id=guild_id) }}">Level settings</a></div>
</section>
<section class="panel">
    <h2>Public leaderboard page</h2>
    {% if is_public %}<p>Anyone can see it at <a href="{{ board_url }}">{{ board_url }}</a>.</p>
    {% else %}<p>There's no public page right now. It needs a levels feature turned on, and the public pages turned on in the Settings tab.</p>{% endif %}
    <form method="post" class="hub-form">{{ hidden() }}
        <label>Address <input name="slug" value="{{ form.slug }}" maxlength="40" placeholder="my-server"><span class="hub-help">The page is then at {{ public_url }}/levels/my-server. Leave it empty to use the server ID.</span></label>
        <label>Join link <input type="url" name="invite" value="{{ form.invite }}" placeholder="https://discord.gg/yourserver"><span class="hub-help">Adds a Join button to the page. Leave it empty for no button.</span></label>
        <div class="wide"><button type="submit">Save</button></div>
    </form>
</section>
"""

PERSONALIZER_BODY = """
<section class="panel">
    <h2>How Sana looks in {{ guild_name }}</h2>
    <p class="hub-help">Her name, picture, banner and bio on this server only. Other servers don't change.</p>
    {% if look.banner %}<img class="hub-banner" src="{{ look.banner }}" alt="Current banner">{% endif %}
    <div class="hub-profile">{% if look.avatar %}<img src="{{ look.avatar }}" alt="Current picture">{% endif %}<strong>{{ look.name or 'Sana-Chan' }}</strong></div>
    {% if not can_edit %}<p>Only a Server Owner can change this.</p>{% endif %}
    <form method="post" enctype="multipart/form-data">{{ hidden('look') }}<input type="hidden" name="nickname_before" value="{{ look.nick }}">
        <fieldset class="hub-plain" {% if not can_edit %}disabled{% endif %}>
        <div class="hub-form" style="margin-top:16px">
            <label>Nickname <input name="nickname" maxlength="32" value="{{ look.nick }}" placeholder="Leave empty for her usual name"></label>
            <label>Bio <textarea name="bio" rows="3" maxlength="190" placeholder="{{ 'A bio is set. Write here to replace it.' if look.bio_set else 'Shown on her profile here' }}"></textarea></label>
            <div><label>Picture <input type="file" name="avatar" accept="image/png,image/jpeg,image/gif,image/webp"></label><label class="hub-check"><input type="checkbox" name="reset_avatar" value="1"> Go back to her usual picture</label></div>
            <div><label>Banner <input type="file" name="banner" accept="image/png,image/jpeg,image/gif,image/webp"></label><label class="hub-check"><input type="checkbox" name="reset_banner" value="1"> Remove the banner here</label></div>
            <label class="hub-check"><input type="checkbox" name="reset_bio" value="1"> Go back to her usual bio</label>
            <div class="wide"><button type="submit">Save</button></div>
        </div></fieldset>
    </form>
</section>
<section class="panel">
    <h2>Status</h2>
    <p class="hub-help">Discord gives a bot one status everywhere, so this shows on every server Sana is in.{% if not site_owner %} Only someone with Full Site Access can change it.{% endif %}</p>
    <form method="post">{{ hidden('presence') }}
        <fieldset class="hub-plain" {% if not site_owner %}disabled{% endif %}><div class="hub-form">
            <label>Status <select name="status">{% for key, label in statuses.items() %}<option value="{{ key }}" {% if presence.status == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
            <label>Activity <select name="activity">{% for key, label in activities.items() %}<option value="{{ key }}" {% if presence.activity == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
            <label>Activity text <input name="text" maxlength="128" value="{{ presence.text }}" placeholder="for new screenshots"></label>
            <label>Stream link <input type="url" name="url" value="{{ presence.url }}" placeholder="Only for Streaming"></label>
            <div class="wide"><button type="submit">Save status</button></div>
        </div></fieldset>
    </form>
</section>
"""

SETTINGS_BODY = """
<section class="panel">
    <h2>Server settings</h2>
    {% if not can_edit %}<p>Only a Server Owner can change these.</p>{% endif %}
    <form method="post">{{ hidden() }}
        <fieldset class="hub-plain" {% if not can_edit or discord_error %}disabled{% endif %}><div class="hub-form">
            <fieldset class="hub-plain wide"><legend><strong>Bot managers</strong></legend>
                <p class="hub-help">Members with these roles can use Sana's admin commands in Discord. Administrators always can.</p>
                <div class="hub-picks">{% for role in roles %}<label class="hub-check"><input type="checkbox" name="admin_role_ids" value="{{ role.id }}" {% if role.id in admin_role_ids %}checked{% endif %}> {{ role.name }}</label>{% else %}<span class="muted">No roles to show.</span>{% endfor %}</div></fieldset>
            <label>Time zone <input name="timezone" value="{{ guild_config.timezone or 'UTC' }}" list="time-zones" required></label>
            {% for key, label, help in channel_settings %}
            <label>{{ label }} <select name="{{ key }}"><option value="">Off</option>
                {% for channel in channels %}<option value="{{ channel.id }}" {% if guild_config[key]|string == channel.id %}selected{% endif %}>#{{ channel.name }}</option>{% endfor %}
                {% if guild_config[key] and guild_config[key]|string not in channel_ids %}<option value="{{ guild_config[key] }}" selected>Current channel ({{ guild_config[key] }})</option>{% endif %}
            </select><span class="hub-help">{{ help }}</span></label>{% endfor %}
            <label class="hub-check"><input type="checkbox" name="public_stats_enabled" value="1" {% if guild_config.get('public_stats_enabled', True) %}checked{% endif %}> Show this server's public stats and leaderboard pages</label>
            <div class="wide"><button type="submit">Save settings</button></div>
        </div></fieldset>
    </form>
    <datalist id="time-zones">{% for zone in timezones %}<option value="{{ zone }}"></option>{% endfor %}</datalist>
</section>
<section class="panel"><h2>More settings</h2><div class="hub-actions">
    <a class="button secondary" href="{{ url_for('admin_settings', guild_id=guild_id) }}">All settings</a>
    <a class="button secondary" href="{{ url_for('admin_bot_access', guild_id=guild_id) }}">Bot Access</a>
    <a class="button secondary" href="{{ url_for('admin_theme', guild_id=guild_id) }}">Theme</a></div></section>
"""

PREMIUM_BODY = """
<section class="panel">
    <h2>{{ guild_name }}: Premium is {{ 'on' if premium.active else 'off' }}</h2>
    <p>{% if premium.active %}{{ 'Until the end of ' + premium.until + '.' if premium.until else 'It has no end date.' }}
        {% elif premium.expired %}It ended on {{ premium.until }}. Anything over the usual limits is kept but waits until Premium is back.
        {% else %}Premium raises this server's limits. The site owner turns it on; there's nothing to pay here.{% endif %}</p>
    <table><thead><tr><th scope="col">Limit</th><th scope="col">Without Premium</th><th scope="col">With Premium</th></tr></thead><tbody>
        {% for label, free, paid in limit_table %}<tr><th scope="row">{{ label }}</th><td>{{ free }}</td><td>{{ paid }}</td></tr>{% endfor %}
    </tbody></table>
    <p class="hub-help">Everything else Sana does is the same with or without Premium.</p>
</section>
{% if site_owner %}
<section class="panel">
    <h2>Give or end Premium</h2>
    <form method="post" class="hub-form">{{ hidden() }}
        <label class="hub-check wide"><input type="checkbox" name="enabled" value="1" {% if premium.active or premium.expired %}checked{% endif %}> {{ guild_name }} has Premium</label>
        <label>Last day <input type="date" name="until" value="{{ premium.until }}"><span class="hub-help">Leave empty for no end date.</span></label>
        <label>Note <input name="note" maxlength="200" value="{{ premium.note }}"><span class="hub-help">Only shown here.</span></label>
        <div class="wide"><button type="submit">Save</button></div>
    </form>
    {% if premium_servers %}<h3>Servers with Premium</h3><ul>{% for row in premium_servers %}<li><a href="{{ url_for('sana_hub.premium', guild_id=row.id) }}">{{ row.name }}</a>{% if row.until %}, until {{ row.until }}{% endif %}</li>{% endfor %}</ul>{% endif %}
</section>
{% endif %}
"""

EMOJIS_BODY = """
<section class="panel">
    <h2>Add an emoji</h2>
    <form method="post" enctype="multipart/form-data" class="hub-form">{{ hidden('add') }}
        <label>Picture <input type="file" name="image" accept="image/png,image/jpeg,image/gif,image/webp" required><span class="hub-help">Still pictures are shrunk to fit. Animated ones must be 256 KB or smaller.</span></label>
        <label>Name <input name="name" maxlength="32" pattern=":?[A-Za-z0-9_]{2,32}:?" required placeholder="sana_wave"></label>
        <div class="wide"><button type="submit">Add emoji</button></div>
    </form>
</section>
<section class="panel">
    <h2>Emoji on {{ guild_name }}</h2>
    {% if slots %}<dl class="sdac-stats"><div><dt>Still</dt><dd>{{ used.still }} of {{ slots }}</dd></div><div><dt>Animated</dt><dd>{{ used.animated }} of {{ slots }}</dd></div></dl>{% endif %}
    {% for emoji in emojis %}
    <div class="hub-row">
        <div class="hub-profile" style="flex-wrap:nowrap"><img class="hub-emoji" style="border-radius:0" src="{{ emoji.url }}" alt="" loading="lazy"><span><strong>:{{ emoji.name }}:</strong>{% if emoji.animated %} <span class="hub-tag">Animated</span>{% endif %}</span></div>
        <div class="hub-actions">
            {% if emoji.managed %}<span class="hub-help">Managed by an app</span>{% else %}
            <form method="post" class="hub-actions">{{ hidden('rename') }}<input type="hidden" name="emoji_id" value="{{ emoji.id }}"><input name="name" value="{{ emoji.name }}" maxlength="32" required aria-label="New name for {{ emoji.name }}"><button type="submit" class="secondary">Rename</button></form>
            <form method="post" onsubmit="return confirm('Delete this emoji from the server for good?')">{{ hidden('delete') }}<input type="hidden" name="emoji_id" value="{{ emoji.id }}"><button type="submit" class="danger" aria-label="Delete {{ emoji.name }}">Delete</button></form>{% endif %}
        </div>
    </div>
    {% else %}{% if not discord_error %}<p class="muted">This server has no emoji of its own yet. Add the first one above.</p>{% endif %}{% endfor %}
</section>
"""

CHANNEL_SETTINGS = (
    ("event_log_channel", "Event log channel", "Edits, deletions, joins and moderation are posted here."),
    ("error_channel", "Error channel", "Sana posts here when something needs an admin."),
)


def create_sana_hub_blueprint(deps):
    """deps: require_admin_login, load_config, save_config, guild_options,
    can_access(guild_id, role), is_site_owner(), require_csrf_token, database,
    add_admin_audit_log, web_actor, admin_tool_shell, public_url,
    discord_api(method, path, payload=None) -> (data, error)."""
    bp = Blueprint("sana_hub", __name__)

    class Page:
        """The signed-in person's chosen server and its settings."""

        def __init__(self):
            self.config = deps["load_config"]()
            self.options = deps["guild_options"](self.config, minimum_role="admin")
            names = {str(item["id"]): item["name"] for item in self.options}
            wanted = request.values.get("guild_id", "").strip()
            if request.method == "POST":
                deps["require_csrf_token"]()
                if wanted not in names:
                    abort(403)
            self.guild_id = wanted if wanted in names else next(iter(names), "")
            if self.guild_id and not deps["can_access"](self.guild_id, "admin"):
                abort(403)
            self.name = names.get(self.guild_id, "")
            self.guild = self.config.setdefault("guilds", {}).setdefault(self.guild_id, {}) if self.guild_id else {}
            self.errors = []

        def api(self, path):
            data, error = deps["discord_api"]("GET", path)
            if error:
                self.errors.append(error)
                return None
            return data

        def channels(self, kinds=TEXT_CHANNEL_TYPES):
            rows = self.api(f"/guilds/{self.guild_id}/channels") or []
            rows = [row for row in rows if row.get("type") in kinds]
            return [{"id": str(row["id"]), "name": row.get("name", "")} for row in sorted(rows, key=lambda row: row.get("position", 0))]

        def bot_member(self):
            me = self.api("/users/@me")
            member = self.api(f"/guilds/{self.guild_id}/members/{me['id']}") if me else None
            return me or {}, member or {}

        def roles(self, check=False):
            """The server's own roles, highest first. With check, each has the
            reason Sana can't hand it out (or "")."""
            rows = self.api(f"/guilds/{self.guild_id}/roles") or []
            top = -1
            if check and rows:
                _me, member = self.bot_member()
                mine = {str(value) for value in member.get("roles") or []}
                top = max((int(row.get("position", 0)) for row in rows if str(row["id"]) in mine), default=0)
            result = []
            for row in sorted(rows, key=lambda row: -int(row.get("position", 0))):
                if row.get("managed") or str(row["id"]) == self.guild_id:
                    continue
                problem = role_problem(row, self.guild_id, top) if check else ""
                if check and not problem and int(row.get("permissions") or 0) & DANGEROUS_ROLE_BITS:
                    problem = "has moderator powers"
                result.append({"id": str(row["id"]), "name": row.get("name", ""), "problem": problem})
            return result

        def emojis(self):
            rows = self.api(f"/guilds/{self.guild_id}/emojis") or []
            result = []
            for row in sorted(rows, key=lambda row: str(row.get("name", "")).casefold()):
                animated = bool(row.get("animated"))
                result.append({
                    "id": str(row["id"]), "name": row.get("name", ""), "animated": animated, "managed": bool(row.get("managed")),
                    "code": f"<{'a' if animated else ''}:{row.get('name', '')}:{row['id']}>",
                    "url": f"https://cdn.discordapp.com/emojis/{row['id']}.{'gif' if animated else 'png'}?size=64",
                })
            return result

        def need(self, role):
            if not deps["can_access"](self.guild_id, role):
                abort(403)

        def save(self, action, message):
            deps["save_config"](self.config)
            self.audit(action, message)

        def audit(self, action, message):
            actor_id, actor_name = deps["web_actor"]()
            with deps["database"]() as connection:
                deps["add_admin_audit_log"](connection, self.guild_id, action, actor_id, actor_name, "guild", self.guild_id, message)

        def back(self, notice, error=False):
            return redirect(url_for(request.endpoint, guild_id=self.guild_id, notice=notice[:400], error=1 if error else 0))

        def show(self, title, subtitle, body, **context):
            return deps["admin_tool_shell"](
                title, subtitle, HUB_HEAD + body,
                hub_tabs=(("Sana-Chan", TABS), ("Essentials", ESSENTIALS_TABS), *PLUGIN_TABS), guild_id=self.guild_id, guild_name=self.name, guild_options=self.options,
                guild_config=self.guild, discord_error="; ".join(dict.fromkeys(self.errors)), **context,
            )

    def hub_page(path, name, methods=("GET", "POST")):
        """Route a page: sign-in, server choice and the no-servers message."""
        def decorate(view):
            def run():
                login_response = deps["require_admin_login"]("admin")
                if login_response:
                    return login_response
                page = Page()
                if not page.guild_id:
                    return deps["admin_tool_shell"]("Sana-Chan", "", "<p>No servers you can manage as an admin are set up yet.</p>")
                return view(page)
            bp.add_url_rule(path, name, run, methods=list(methods))
            return view
        return decorate

    def counted(page):
        with deps["database"]() as connection:
            items = mark_running(list_items(connection, page.guild_id), page.guild)
        counts = {"commands": 0, "automations": 0}
        for item in items:
            counts[limit_key(item["trigger_type"])] += 1
        return items, counts, {key: limit_for(page.guild, key) for key in LIMITS}

    # -- dashboard ---------------------------------------------------------

    @hub_page("/admin/sana", "dashboard")
    def dashboard(page):
        if request.method == "POST":
            # Only what was changed on the page is saved, so a page that was
            # left open doesn't undo a change made somewhere else since.
            ticked = set(request.form.getlist("on"))
            turned_on = [key for key in SERVICE_KEYS if key in ticked and key in request.form.getlist("shown_off")]
            turned_off = [key for key in SERVICE_KEYS if key not in ticked and key in request.form.getlist("shown_on")]
            if not turned_on and not turned_off:
                return page.back("Nothing was changed.")
            page.guild.setdefault("features", {}).update({**dict.fromkeys(turned_on, True), **dict.fromkeys(turned_off, False)})
            message = " ".join(
                f"Turned {word}: {', '.join(SERVICE_LABELS[key] for key in keys)}."
                for word, keys in (("on", turned_on), ("off", turned_off)) if keys)
            page.save("dashboard_save_services", message)
            return page.back(message)
        groups = service_rows(page.guild.get("features"))
        rows = [service for group in groups for service in group["services"]]
        for service in rows:
            endpoint = SERVICE_SETTINGS_PAGES.get(service["key"])
            service["settings_url"] = url_for(endpoint, guild_id=page.guild_id) if endpoint else ""
        _items, counts, limits = counted(page)
        return page.show(
            "Sana-Chan", "Everything Sana can do on this server, in one place.",
            DASHBOARD_BODY, groups=groups, services_on=sum(row["enabled"] for row in rows), services_total=len(rows),
            counts=counts, limits=limits, premium=premium_status(page.guild),
        )

    # -- bot maker ---------------------------------------------------------

    def read_maker_form():
        fields = {name: request.form.getlist(f"action_{name}") for name in ("type", "channel_id", "title", "color", "role_id", "emoji", "text", "amount", "button")}
        actions = [
            {name: values[index] if index < len(values) else "" for name, values in fields.items()}
            for index in range(min(len(fields["type"]), 25))
        ]
        return {
            **{name: request.form.get(name, "") for name in ("trigger", "name", "description", "phrase", "match", "cooldown", "cooldown_for", "words", "skip_words", "user_ids", "emojis",
                                                              "reactions", "attachment", "reply", "button_from")},
            "id": request.form.get("item_id", "") if request.form.get("item_id", "").isdigit() else "",
            "private": request.form.get("private") == "1", "exact_words": request.form.get("exact_words") == "1",
            **{name: request.form.getlist(name) for name in MAKER_LISTS}, "actions": actions,
        }

    @hub_page("/admin/sana/bot-maker", "bot_maker")
    def bot_maker(page):
        form, problem, roles = None, "", None
        if request.method == "POST":
            action = request.form.get("action")
            item_id = request.form.get("item_id", "")
            with deps["database"]() as connection:
                item = get_item(connection, page.guild_id, item_id) if item_id.isdigit() else None
            if item_id and item is None:
                return page.back("That one was already deleted.", True)
            if action == "save":
                form = read_maker_form()
                actor_id, _actor = deps["web_actor"]()
                try:
                    picked = {row["role_id"] for row in form["actions"] if row["type"] in ROLE_ACTIONS and row["role_id"]}
                    if picked:
                        roles = page.roles(check=True)
                        safe = {role["id"] for role in roles if not role["problem"]}
                        if page.errors or not picked <= safe:
                            raise ValueError("Sana can't hand out one of those roles. Pick a role that isn't greyed out.")
                    with deps["database"]() as connection:
                        name, trigger = save_item(connection, page.guild_id, page.guild, form, form["id"] or None, actor_id)
                except ValueError as error:
                    problem = str(error)
                else:
                    message = f"Saved {'/' if trigger == 'command' else ''}{name}. It reaches Discord in under a minute."
                    page.audit("bot_maker_save", message)
                    return page.back(message)
            elif action == "duplicate" and item:
                try:
                    with deps["database"]() as connection:
                        name = copy_item(connection, page.guild_id, page.guild, item, deps["web_actor"]()[0])
                except ValueError as error:
                    return page.back(str(error), True)
                page.audit("bot_maker_duplicate", f"Duplicated {item['name']} as {name}.")
                return page.back(f"Made {name}. It's off until you turn it on.")
            elif action in ("toggle", "delete") and item:
                with deps["database"]() as connection:
                    if action == "delete":
                        delete_item(connection, page.guild_id, item_id)
                    else:
                        set_item_enabled(connection, page.guild_id, item_id, not item["enabled"])
                message = f"{item['name']} was {'deleted' if action == 'delete' else 'turned off' if item['enabled'] else 'turned on'}."
                page.audit(f"bot_maker_{action}", message)
                return page.back(message)
            else:
                abort(400)
        items, counts, limits = counted(page)
        if form is None:
            form = {"id": "", "trigger": "command", "name": "", "match": "contains", "cooldown": 5,
                    "channel_ids": [], "role_ids": [], "actions": [{"type": "message"}]}
            editing = next((item for item in items if str(item["id"]) == request.args.get("edit", "")), None)
            if editing:
                form.update(editing["definition"], id=editing["id"], trigger=editing["trigger_type"], name=editing["name"])
        form["actions"] = form["actions"] or [{"type": "message"}]
        channels = page.channels()
        typed = {key: value if isinstance(value, str) else ("\n" if key != "emojis" else " ").join(value or [])
                 for key, value in ((key, form.get(key)) for key in ("words", "skip_words", "user_ids", "emojis"))}
        limited = any(form.get(key) for key in (*MAKER_LISTS, "words", "skip_words", "user_ids", "attachment", "reply"))
        context = {"notice": problem, "error": True} if problem else {}
        return page.show(
            "Bot Maker", "Make your own commands and automations, no code needed.", BOT_MAKER_BODY,
            actions=ACTIONS, channels=channels, channel_ids=[row["id"] for row in channels], counts=counts,
            places=[{**row, "name": f"#{row['name']}"} for row in channels] + [{**row, "name": f"Voice: {row['name']}"} for row in page.channels(VOICE_CHANNEL_TYPES)],
            typed=typed, limited=limited, buttons=button_choices(items), attachments=ATTACHMENTS, replies=REPLIES, in_channel=IN_CHANNEL,
            with_message=WITH_MESSAGE, anywhere=[key for key in TRIGGERS if key not in (*WITH_MESSAGE, "command", "thread")],
            emojis=page.emojis(), form=form, items=items, limits=limits, matches=MATCHES, max_cooldown=MAX_COOLDOWN,
            max_text=MAX_TEXT, roles=roles if roles is not None else page.roles(check=True),
            service_off=not features_of(page.guild).get("bot_maker", True), triggers=TRIGGERS, variables=VARIABLES, **context,
        )

    # -- leaderboard -------------------------------------------------------

    @hub_page("/admin/sana/leaderboard", "leaderboard")
    def leaderboard(page):
        if request.method == "POST":
            try:
                slug = clean_leaderboard_slug(request.form.get("slug"))
                invite = clean_invite(request.form.get("invite"))
                if slug and guild_for_slug(page.config, slug) not in ("", page.guild_id):
                    raise ValueError("Another server already uses that address.")
            except ValueError as error:
                return page.back(str(error), True)
            page.guild["leaderboard_slug"] = slug
            page.guild["leaderboard_invite"] = invite
            page.save("dashboard_save_leaderboard", "Leaderboard page saved.")
            return page.back("Leaderboard page saved.")
        features = features_of(page.guild)
        with deps["database"]() as connection:
            ensure_levels_schema(connection)
            rows = xp_leaderboard(connection, page.guild_id, 10)
            total = xp_member_count(connection, page.guild_id)
        slug = page.guild.get("leaderboard_slug") or ""
        public_url = deps["public_url"]()
        return page.show(
            "Leaderboard", "Who has the most XP, and the page members can share.", LEADERBOARD_BODY,
            board_url=public_url + url_for("levels.public_board", guild_id=slug or page.guild_id),
            form={"slug": slug, "invite": page.guild.get("leaderboard_invite") or ""},
            is_public=page.guild.get("public_stats_enabled", True) and any(
                features.get(key) for key in ("levels", "activity_streaks", "member_of_week")),
            levels_on=bool(features.get("levels")), public_url=public_url, rows=rows, total=total,
        )

    # -- personalizer ------------------------------------------------------

    def save_look(page):
        payload = {}
        nickname = " ".join(request.form.get("nickname", "").split())
        if len(nickname) > 32:
            raise ValueError("The nickname must be 32 characters or fewer.")
        if nickname != request.form.get("nickname_before", ""):
            payload["nick"] = nickname or None
        for field in ("avatar", "banner"):
            upload = request.files.get(field)
            if request.form.get(f"reset_{field}") == "1":
                payload[field] = None
            elif upload and upload.filename:
                _image, raw, mime = read_image(upload, PROFILE_IMAGE_MAX_BYTES, "Picture" if field == "avatar" else "Banner")
                payload[field] = data_uri(raw, mime)
        bio = request.form.get("bio", "").strip()
        if len(bio) > 190:
            raise ValueError("The bio must be 190 characters or fewer.")
        if request.form.get("reset_bio") == "1":
            payload["bio"] = None
        elif bio:
            payload["bio"] = bio
        if not payload:
            raise ValueError("Nothing was changed.")
        _data, error = deps["discord_api"]("PATCH", f"/guilds/{page.guild_id}/members/@me", payload)
        if error:
            raise ValueError(f"Nothing was changed. {error}")
        if "nick" in payload:
            page.guild["bot_nickname"] = nickname
        if "bio" in payload:
            # Discord doesn't say what a bot's bio is, so remember that one is set.
            page.guild["bot_bio_set"] = bool(payload["bio"])

    @hub_page("/admin/sana/personalizer", "personalizer")
    def personalizer(page):
        if request.method == "POST":
            try:
                if request.form.get("action") == "presence":
                    if not deps["is_site_owner"]():
                        abort(403)
                    page.config["presence"] = clean_presence(*(request.form.get(key) for key in ("status", "activity", "text", "url")))
                    message = "Status saved. Sana shows it in under a minute."
                else:
                    page.need("owner")
                    save_look(page)
                    message = "Saved. Discord may take a moment to show it."
            except ValueError as error:
                return page.back(str(error), True)
            page.save("dashboard_personalize_bot", message)
            return page.back(message)
        me, member = page.bot_member()
        look = {"name": member.get("nick") or me.get("global_name") or me.get("username"),
                "nick": member.get("nick") or "", "bio_set": bool(page.guild.get("bot_bio_set")), "avatar": "", "banner": ""}
        cdn = "https://cdn.discordapp.com"
        for field, folder in (("avatar", "avatars"), ("banner", "banners")):
            if member.get(field):
                look[field] = f"{cdn}/guilds/{page.guild_id}/users/{me['id']}/{folder}/{member[field]}.png?size=512"
            elif me.get(field):
                look[field] = f"{cdn}/{folder}/{me['id']}/{me[field]}.png?size=512"
        return page.show(
            "Bot Personalizer", "Change how Sana looks.", PERSONALIZER_BODY,
            activities=ACTIVITIES, can_edit=deps["can_access"](page.guild_id, "owner"), look=look,
            presence={"status": "online", "activity": "", "text": "", "url": "", **(page.config.get("presence") or {})},
            site_owner=deps["is_site_owner"](), statuses=STATUSES,
        )

    # -- settings ----------------------------------------------------------

    @hub_page("/admin/sana/settings", "settings")
    def settings(page):
        zones = available_timezones()
        roles = page.roles()
        channels = page.channels()
        channel_ids = [row["id"] for row in channels]
        if request.method == "POST":
            page.need("owner")
            if page.errors:
                return page.back("Nothing was saved, because Sana couldn't read this server from Discord. " + page.errors[0], True)
            zone = request.form.get("timezone", "").strip()
            if zone not in zones:
                return page.back("Pick a time zone from the list, for example Europe/London.", True)
            known = {role["id"] for role in roles}
            page.guild["admin_role_ids"] = [value for value in request.form.getlist("admin_role_ids") if value in known]
            page.guild["timezone"] = zone
            for key, _label, _help in CHANNEL_SETTINGS:
                value = request.form.get(key, "")
                if value and value not in channel_ids and value != str(page.guild.get(key) or ""):
                    return page.back("Choose a channel from the list.", True)
                page.guild[key] = int(value) if value.isdigit() else None
            page.guild["public_stats_enabled"] = request.form.get("public_stats_enabled") == "1"
            page.save("dashboard_save_sana_settings", "Server settings saved.")
            return page.back("Server settings saved.")
        return page.show(
            "Settings", "The basics for this server.", SETTINGS_BODY,
            admin_role_ids=[str(value) for value in page.guild.get("admin_role_ids") or []],
            can_edit=deps["can_access"](page.guild_id, "owner"), channel_ids=channel_ids,
            channel_settings=CHANNEL_SETTINGS, channels=channels, roles=roles, timezones=sorted(zones),
        )

    # -- premium -----------------------------------------------------------

    @hub_page("/admin/sana/premium", "premium")
    def premium(page):
        if request.method == "POST":
            if not deps["is_site_owner"]():
                abort(403)
            until = request.form.get("until", "").strip()
            if until:
                try:
                    until = date.fromisoformat(until).isoformat()
                except ValueError:
                    return page.back("Pick a valid last day.", True)
            enabled = request.form.get("enabled") == "1"
            page.guild["premium"] = {"enabled": enabled, "until": until if enabled else "", "note": request.form.get("note", "").strip()[:200]}
            message = f"Premium is {'on' if premium_status(page.guild)['active'] else 'off'} for {page.name}."
            page.save("dashboard_save_premium", message)
            return page.back(message)
        names = {str(item["id"]): item["name"] for item in page.options}
        servers = []
        for guild_id, guild_config in (page.config.get("guilds") or {}).items():
            status = premium_status(guild_config)
            if status["active"] and guild_id in names:
                servers.append({"id": guild_id, "name": names[guild_id], "until": status["until"]})
        return page.show(
            "Premium", "Higher limits for a server.", PREMIUM_BODY,
            limit_table=list(LIMITS.values()), premium=premium_status(page.guild), premium_servers=servers,
            site_owner=deps["is_site_owner"](),
        )

    # -- emojis ------------------------------------------------------------

    @hub_page("/admin/sana/emojis", "emojis")
    def emojis(page):
        if request.method == "POST":
            action = request.form.get("action")
            path = f"/guilds/{page.guild_id}/emojis"
            emoji_id = request.form.get("emoji_id", "")
            if action not in ("add", "rename", "delete") or (action != "add" and not emoji_id.isdigit()):
                abort(400)
            try:
                if action == "delete":
                    name = "Emoji"
                    _data, error = deps["discord_api"]("DELETE", f"{path}/{emoji_id}")
                else:
                    name = clean_emoji_name(request.form.get("name"))
                    if action == "add":
                        upload = request.files.get("image")
                        if not upload or not upload.filename:
                            raise ValueError("Choose a picture first.")
                        _data, error = deps["discord_api"]("POST", path, {"name": name, "image": emoji_data(upload)})
                    else:
                        _data, error = deps["discord_api"]("PATCH", f"{path}/{emoji_id}", {"name": name})
            except ValueError as problem:
                return page.back(str(problem), True)
            if error:
                if "403" in error:
                    error = "Sana needs the Create Expressions and Manage Expressions permissions. Add them to her role in Discord, under Server Settings, Roles."
                return page.back(error, True)
            message = {"add": f":{name}: was added.", "rename": f"Renamed to :{name}:.", "delete": "The emoji was deleted."}[action]
            page.audit(f"emoji_{action}", f"{message} ({emoji_id})" if emoji_id else message)
            return page.back(message)
        rows = page.emojis()
        guild = page.api(f"/guilds/{page.guild_id}") or {}
        animated = sum(row["animated"] for row in rows)
        return page.show(
            "Emojis", "Add, rename and delete this server's emoji.", EMOJIS_BODY,
            emojis=rows, slots=EMOJI_SLOTS.get(int(guild.get("premium_tier") or 0)) if guild else None,
            used={"animated": animated, "still": len(rows) - animated},
        )

    add_plugin_pages(bp, hub_page, deps, add_essentials_pages(bp, hub_page, deps))
    return bp
