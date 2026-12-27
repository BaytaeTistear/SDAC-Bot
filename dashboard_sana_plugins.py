"""The hub's pages for Sana's optional plugins, one for each entry in
sana_plugins.py, plus Commands (/admin/sana/commands) and the public page where
a member connects a wallet (/wallet/<token>).

A plugin page is drawn from its entry: a switch for the plugin, one for every
group of options, one for every slash command, and a list of the things made
with it. dashboard_sana_hub.py adds the pages to its blueprint.
"""

import json
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import abort, jsonify, make_response, render_template_string, request

from dashboard_sana_essentials import PIECES
from levels import features_of
from sana_economy import reset_coins
from sana_hub import list_items
from sana_net import SourceProblem, find_account, nft_collection, outside_count
from sana_plugins import (
    ALERT_KEYS,
    ALWAYS_ON,
    COUNTERS,
    PAGE_GROUPS,
    PLUGINS,
    clean_values,
    command_is_off,
    delete_plugin_item,
    get_note,
    get_plugin_item,
    items_kind,
    list_plugin_items,
    local_moment,
    plugin_settings,
    save_plugin_item,
    set_command,
    set_note,
    set_plugin_item,
    values_of,
    with_defaults,
)
from sana_services import SERVICE_LABELS, service_for_command
from sana_web3 import find_request, link_wallet, text_to_sign

PLUGIN_TABS = tuple((label, tuple((f"sana_hub.plugin_{key}", PLUGINS[key].label) for key in keys)) for label, keys in PAGE_GROUPS)
# Plugins with one message of their own to post: the setting with its channel.
PANELS = {"monetize": "promo_channel", "gating": "channel"}
CHANNEL_KINDS = {"text": (0, 5), "voice": (2,), "category": (4,)}
# Only the server's owner decides who pays what.
OWNER_ONLY = ("monetize",)

FIELDS = PIECES + """
{% macro one_of(name, rows, value, label, empty, mark='', check=False, help='') %}
<label>{{ label }} <select name="{{ name }}"><option value="">{{ empty }}</option>
    {% for row in rows %}<option value="{{ row.id }}" {% if value|string == row.id %}selected{% endif %} {% if check and row.problem and value|string != row.id %}disabled{% endif %}>{{ mark }}{{ row.name }}{% if check and row.problem %} ({{ row.problem }}){% endif %}</option>{% endfor %}
    {% if value and value|string not in rows|map(attribute='id')|list %}<option value="{{ value }}" selected>Current one ({{ value }})</option>{% endif %}
</select>{% if help %}<span class="hub-help">{{ help }}</span>{% endif %}</label>
{% endmacro %}
{% macro field(f, value, prefix='') %}{% set name = prefix + f.name %}
{% if f.kind == 'tick' %}{{ tick(name, value, f.label) }}
{% elif f.kind == 'text' %}<label class="wide">{{ f.label }} <textarea name="{{ name }}" rows="3" maxlength="{{ f.extra.limit or 1800 }}">{{ value }}</textarea>{% if f.help %}<span class="hub-help">{{ f.help }}</span>{% endif %}</label>
{% elif f.kind == 'choice' %}<label>{{ f.label }} <select name="{{ name }}">{% for key, text in f.extra.options.items() %}<option value="{{ key }}" {% if value == key %}selected{% endif %}>{{ text }}</option>{% endfor %}</select>{% if f.help %}<span class="hub-help">{{ f.help }}</span>{% endif %}</label>
{% elif f.kind == 'choices' %}<fieldset class="hub-plain wide"><legend>{{ f.label }}</legend><div class="hub-actions">{% for key, text in f.extra.options.items() %}<label class="hub-check"><input type="checkbox" name="{{ name }}" value="{{ key }}" {% if key in value %}checked{% endif %}> {{ text }}</label>{% endfor %}</div></fieldset>
{% elif f.kind == 'channel' %}{{ one_of(name, channels, value, f.label, 'Choose a channel' if f.extra.required else 'None', '#', help=f.help) }}
{% elif f.kind == 'voice' %}{{ one_of(name, voices, value, f.label, 'None', help=f.help) }}
{% elif f.kind == 'category' %}{{ one_of(name, categories, value, f.label, 'None', help=f.help) }}
{% elif f.kind == 'role' %}{{ one_of(name, roles, value, f.label, 'None', help=f.help) }}
{% elif f.kind == 'give_role' %}{{ one_of(name, roles, value, f.label, 'None', check=True, help=f.help) }}
{% elif f.kind == 'channels' %}{{ picks(name, channels, value, f.label, f.help, '#') }}
{% elif f.kind in ('roles', 'give_roles') %}{{ picks(name, roles, value, f.label, f.help, check=f.kind == 'give_roles') }}
{% elif f.kind == 'rows' %}<fieldset class="hub-plain wide" data-rows data-max="{{ f.extra.max }}"><legend>{{ f.label }}</legend>
    <div data-list>{% for row in value %}{{ row_of(f, row) }}{% endfor %}</div>
    <template>{{ row_of(f, blank_rows[f.name]) }}</template>
    <button type="button" class="secondary" data-add>Add to {{ f.label|lower }}</button></fieldset>
{% else %}<label>{{ f.label }} <input name="{{ name }}" value="{{ value }}" {{ {'number': 'type=number', 'decimal': 'type=number step=any', 'color': 'type=color', 'url': 'type=url placeholder=https://', 'time': 'type=time', 'when': 'type=datetime-local'}.get(f.kind, '') }}
    {% if f.extra.low is defined %}min="{{ f.extra.low }}" max="{{ f.extra.high }}"{% endif %} {% if f.extra.limit %}maxlength="{{ f.extra.limit }}"{% endif %} {% if f.extra.placeholder %}placeholder="{{ f.extra.placeholder }}"{% endif %} {% if 'emoji' in f.name %}list="server-emojis"{% endif %}>{% if f.help %}<span class="hub-help">{{ f.help }}</span>{% endif %}</label>
{% endif %}{% endmacro %}
{% macro row_of(f, row) %}<div class="hub-step" data-row><div class="hub-form">{% for part in f.extra.fields %}{{ field(part, row[part.name], f.name + '__') }}{% endfor %}</div>
    <p style="margin:12px 0 0"><button type="button" class="secondary" data-remove>Remove</button></p></div>{% endmacro %}
{% macro parts(sections, values) %}{% for part in sections %}
<div class="hub-step"><div class="hub-part"><h3>{{ part.title }}</h3>{% if part.on is not none %}<label class="hub-check"><input type="checkbox" name="on" value="{{ part.key }}" {% if values.on[part.key] %}checked{% endif %} data-switch aria-label="{{ part.title }}: on"> On</label>{% endif %}</div>
    {% if part.help %}<p class="hub-help">{{ part.help }}</p>{% endif %}
    {% if part.fields %}<div class="hub-form" data-fields>{% for f in part.fields %}{{ field(f, values[f.name]) }}{% endfor %}</div>{% endif %}</div>{% endfor %}{% endmacro %}
"""

SCRIPT = """
<script>
(() => {
    const show = (box) => { const fields = box.closest(".hub-step").querySelector("[data-fields]"); if (fields) fields.hidden = !box.checked; };
    const count = (set) => { set.querySelector("[data-add]").hidden = set.querySelector("[data-list]").children.length >= Number(set.dataset.max); };
    document.querySelectorAll("[data-switch]").forEach((box) => { show(box); box.addEventListener("change", () => show(box)); });
    document.querySelectorAll("[data-rows]").forEach((set) => {
        const list = set.querySelector("[data-list]"), add = set.querySelector("[data-add]");
        count(set);
        add.addEventListener("click", () => {
            list.append(set.querySelector("template").content.cloneNode(true));
            count(set);
            list.lastElementChild.querySelector("input, select, textarea").focus();
        });
        list.addEventListener("click", (event) => {
            if (!event.target.matches("[data-remove]")) return;
            event.target.closest("[data-row]").remove();
            count(set);
            (add.hidden ? list.querySelector("input") : add).focus();
        });
    });
})();
</script>
"""

COMMAND_SWITCHES = """
{% macro command_switch(row) %}<label class="hub-check"><input type="checkbox" name="commands" value="{{ row.name }}" {% if row.on %}checked{% endif %} {% if row.fixed %}disabled{% endif %}>
    <span><code>/{{ row.name }}</code>{% if row.about %} <span class="hub-help">{{ row.about }}</span>{% endif %}{% if row.fixed %} <span class="hub-help">Always on, so nobody gets locked out.</span>{% endif %}</span></label>
    {% if not row.fixed %}<input type="hidden" name="shown" value="{{ row.name }}">{% endif %}{% endmacro %}
"""

PLUGIN_BODY = "<style>.hub-part { align-items: center; display: flex; gap: 12px; justify-content: space-between; } .hub-part h2, .hub-part h3 { margin: 0; } body.sdac-theme .hub-part .button { flex: none; width: auto !important; } #editor { scroll-margin-top: 72px; } .hub-step > .hub-form { margin-top: 12px; } .hub-commands { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); margin-bottom: 16px; }</style>" + FIELDS + COMMAND_SWITCHES + """
{{ switch() }}
{% if missing_keys %}<div class="notice warning">Some of this needs {{ 'a key' if missing_keys|length == 1 else 'keys' }} the bot's owner hasn't set up yet: {% for key in missing_keys %}<code>{{ key }}</code>{{ ', ' if not loop.last }}{% endfor %}.</div>{% endif %}
{% if plugin.note %}<p class="hub-help">{{ plugin.note }}</p>{% endif %}
{% if not can_edit %}<div class="notice warning">Only this server's owner can change this page.</div>{% endif %}
{% for part in lists %}
<section class="panel"><div class="hub-part"><h2>{{ part.kind.plural|capitalize }}</h2>{% if part.rows|length < part.kind.limit and not (editor and editor.kind.kind == part.kind.kind and not editor.id) %}<a class="button" href="{{ url_for(request.endpoint, guild_id=guild_id, new=part.kind.kind) }}#editor">New {{ part.kind.noun }}</a>{% endif %}</div>
    {% for item in part.rows %}<div class="hub-row"><div><strong>{{ item.name }}</strong> <span class="hub-tag">{{ item.status }}</span>
        {% if item.where %}<p class="hub-help">{{ item.where }}</p>{% endif %}{% if item.problem %}<p class="bad">{{ item.problem }}</p>{% endif %}</div>
        {% if can_edit %}<div class="hub-actions"><a class="button secondary" href="{{ url_for(request.endpoint, guild_id=guild_id, edit=item.id) }}#editor" aria-label="Edit {{ item.name }}">Edit</a>
        {% if part.kind.publish and not item.ended %}<form method="post">{{ hidden('publish') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="secondary" aria-label="Post {{ item.name }}">{{ 'Post again' if item.posted else 'Post' }}</button></form>{% endif %}
        <form method="post">{{ hidden('toggle') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="secondary" aria-label="Turn {{ item.name }} {{ 'off' if item.enabled else 'on' }}">Turn {{ 'off' if item.enabled else 'on' }}</button></form>
        <form method="post">{{ hidden('duplicate') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="secondary" aria-label="Duplicate {{ item.name }}">Duplicate</button></form>
        <form method="post" onsubmit="return confirm('Delete this for good?')">{{ hidden('delete') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="danger" aria-label="Delete {{ item.name }}">Delete</button></form></div>{% endif %}</div>
    {% else %}<p class="muted">No {{ part.kind.plural }} yet.{% if editor %} Fill in the form below to make the first one.{% endif %}</p>{% endfor %}</section>
{% endfor %}
{% if editor and can_edit %}
<section class="panel" id="editor"><h2>{{ 'Edit ' + editor.name if editor.id else 'New ' + editor.kind.noun }}</h2>
<form method="post">{{ hidden('save') }}<input type="hidden" name="kind" value="{{ editor.kind.kind }}"><input type="hidden" name="item_id" value="{{ editor.id or '' }}">
    {{ parts(editor.kind.sections, editor.d) }}
    <div class="hub-actions">{% if editor.kind.publish %}<button type="submit" name="publish" value="1">Save and post</button><button type="submit" class="secondary">Save only</button>{% else %}<button type="submit">Save</button>{% endif %}
    <a class="button secondary" href="{{ url_for(request.endpoint, guild_id=guild_id) }}">Cancel</a></div></form></section>
{% endif %}
{% if plugin.sections %}
<section class="panel"><h2>Options</h2><form method="post">{{ hidden('settings') }}
    {{ parts(plugin.sections, s) }}{% if can_edit %}<button type="submit">Save options</button>{% endif %}</form></section>
{% endif %}
{% if panel is not none and can_edit %}
<section class="panel"><h2>Post the message</h2>
    <p>{% if panel.status == 'waiting' %}Sana is posting it. This takes up to a minute.{% elif panel.status == 'failed' %}<span class="bad">{{ panel.problem }}</span>{% elif panel.status == 'posted' %}It's posted. Post it again after you change something.{% else %}Save the options first, then post the message with its buttons.{% endif %}</p>
    <form method="post">{{ hidden('post_panel') }}<button type="submit" class="secondary">{{ 'Post again' if panel.message_id else 'Post it' }}</button></form></section>
{% endif %}
{% if commands %}
<section class="panel"><h2>Commands</h2><form method="post">{{ hidden('commands') }}
    <div class="hub-commands">{% for row in commands %}{{ command_switch(row) }}{% endfor %}</div><button type="submit">Save commands</button></form></section>
{% endif %}
{% if plugin.key == 'economy' %}
<section class="panel"><h2>Start over</h2><p>Sets everyone's coins back to 0. What members own and your shop stay.</p>
    <form method="post" onsubmit="return confirm('Set everyone\\'s coins to 0? This can\\'t be undone.')">{{ hidden('reset_coins') }}<button type="submit" class="danger">Reset all coins</button></form></section>
{% elif plugin.key == 'polls' %}<p><a href="{{ url_for('admin_polls') }}">Polls made on the website</a></p>{% endif %}
<datalist id="server-emojis">{% for emoji in emojis %}<option value="{{ emoji.code }}">{{ emoji.name }}</option>{% endfor %}</datalist>
""" + SCRIPT

COMMANDS_BODY = "<style>.hub-commands { display: grid; gap: 8px; } .hub-command-group { border-top: 1px solid var(--ui-border); padding: 12px 0; } .hub-command-group h3 { margin: 0 0 8px; }</style>" + COMMAND_SWITCHES + """
<section class="panel"><p>Untick a command to turn it off in this server. Members still see it in Discord's list, but Sana says it's off when they use it. Commands you made are switched in <a href="{{ url_for('sana_hub.bot_maker', guild_id=guild_id) }}">Bot Maker</a>.</p>
<label>Find a command <input type="search" id="find-command" autocomplete="off"></label></section>
<form method="post">{{ hidden('commands') }}<section class="panel">
    {% for group in groups %}<div class="hub-command-group" data-names="{{ group.names }}"><h3>/{{ group.name }}{% if group.off %} <span class="hub-tag">{{ group.service }} is off</span>{% endif %}</h3>
        <div class="hub-commands">{% for row in group.rows %}{{ command_switch(row) }}{% endfor %}</div></div>
    {% else %}<p class="muted">Sana's commands couldn't be read from Discord. Try again in a minute.</p>{% endfor %}
    </section>{% if groups %}<button type="submit">Save commands</button>{% endif %}</form>
<script>
document.getElementById("find-command").addEventListener("input", (event) => {
    const wanted = event.target.value.trim().toLowerCase().replace("/", "");
    document.querySelectorAll("[data-names]").forEach((group) => { group.hidden = !group.dataset.names.includes(wanted); });
});
</script>
"""

WALLET_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex"><title>Connect your wallet</title>
<style>
    :root { color-scheme: light dark; --page: #faf8f9; --card: #fff; --text: #231a1e; --muted: #6b5d63; --line: #e2d8dc; --primary: #c0265a; }
    @media (prefers-color-scheme: dark) { :root { --page: #17131a; --card: #211b24; --text: #f3edf0; --muted: #b5a8ae; --line: #3a313c; } }
    body { background: var(--page); color: var(--text); font: 16px/1.5 system-ui, sans-serif; margin: 0; padding: 24px 16px; }
    main { background: var(--card); border: 1px solid var(--line); border-radius: 8px; margin: 5vh auto 0; max-width: 480px; padding: 24px; }
    h1 { font-size: 1.5rem; margin: 0 0 12px; } p { margin: 0 0 16px; } .muted { color: var(--muted); font-size: .875rem; }
    button { background: var(--primary); border: 0; border-radius: 8px; color: #fff; cursor: pointer; font: inherit; font-weight: 600; min-height: 44px; padding: 8px 20px; }
    button:disabled { cursor: default; opacity: .6; } button:focus-visible { outline: 2px solid var(--text); outline-offset: 2px; }
</style></head><body><main>
<h1>Connect your wallet</h1>
{% if text %}
<p>This links a wallet to <strong>{{ username }}</strong> in <strong>{{ server }}</strong>, so you get the roles for what it holds. If that isn't you, close this page.</p>
<p>Your wallet asks you to sign a short text. That's free and can't move anything. Never approve a transaction for this.</p>
<button type="button" id="connect">Connect and sign</button>
<p id="result" role="status" style="margin:16px 0 0"></p>
<p class="muted" style="margin:16px 0 0">Works with MetaMask, Coinbase Wallet, Rabby and other Ethereum wallets. On a phone, open this link in your wallet app's own browser.</p>
<script>
const text = {{ text|tojson }}, button = document.getElementById("connect"), result = document.getElementById("result");
button.addEventListener("click", async () => {
    if (!window.ethereum) { result.textContent = "There is no wallet in this browser. Install one, or open this link in your wallet app."; return; }
    button.disabled = true;
    result.textContent = "Check your wallet.";
    try {
        const [address] = await window.ethereum.request({ method: "eth_requestAccounts" });
        const hex = "0x" + Array.from(new TextEncoder().encode(text), (byte) => byte.toString(16).padStart(2, "0")).join("");
        const signature = await window.ethereum.request({ method: "personal_sign", params: [hex, address] });
        const answer = await fetch(location.href, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ signature }) });
        const data = await answer.json();
        result.textContent = data.message;
        button.hidden = data.ok;
    } catch (error) {
        result.textContent = error && error.code === 4001 ? "You cancelled it. Press the button to try again." : "That didn't work. Try again.";
    }
    button.disabled = false;
});
</script>
{% else %}<p>This link has expired or was already used. Press “Connect wallet” in Discord again for a new one.</p>{% endif %}
</main></body></html>"""


def read_values(sections):
    """The filled-in form in the shape clean_values() takes."""
    form = request.form
    raw = {"on": {key: True for key in form.getlist("on")}}
    for part in sections:
        for field in part.fields:
            if field.kind == "rows":
                columns = {inner.name: form.getlist(f"{field.name}__{inner.name}") for inner in field.extra["fields"]}
                count = min(max(map(len, columns.values())), field.extra["max"])
                raw[field.name] = [{name: values[index] if index < len(values) else "" for name, values in columns.items()} for index in range(count)]
            elif field.kind in ("choices", "channels", "roles", "give_roles"):
                raw[field.name] = form.getlist(field.name)
            else:
                raw[field.name] = form.get(field.name, "")
    return raw


def as_typed(sections, raw):
    """What someone typed, to show the form again when it can't be saved."""
    values = with_defaults(sections, raw)
    values["on"] = {part.key: part.on is None or part.key in raw["on"] for part in sections}
    return values


def add_plugin_pages(bp, hub_page, deps, tools):
    """Add the pages to the hub's blueprint. tools has the Essentials pages'
    switched, render and check_roles."""

    def lists_of(page):
        found = {name: [] for name in CHANNEL_KINDS}
        rows = page.api(f"/guilds/{page.guild_id}/channels") or []
        for row in sorted(rows, key=lambda row: row.get("position", 0)):
            for name, kinds in CHANNEL_KINDS.items():
                if row.get("type") in kinds:
                    found[name].append({"id": str(row["id"]), "name": row.get("name", "")})
        return found

    def command_rows(guild, names, about=None):
        return [{"name": name, "on": not command_is_off(guild, name), "fixed": name.split()[0] in ALWAYS_ON, "about": (about or {}).get(name, "")} for name in names]

    def save_commands(page, known):
        chosen = set(request.form.getlist("commands"))
        for name in set(request.form.getlist("shown")) & set(known):
            if name.split()[0] not in ALWAYS_ON:
                set_command(page.guild, name, name in chosen)
        page.save("dashboard_save_commands", "Commands saved.")
        return page.back("Commands saved.")

    def look_up(plugin, values, before):
        """Check an account with the site it's on. Returns what to remember about it."""
        account = values.get("account")
        if before and before["d"].get("account") == account and before["d"].get("metric") == values.get("metric"):
            return {}
        try:
            if plugin.key in ALERT_KEYS:
                return {"account": find_account(ALERT_KEYS[plugin.key], account), "asked": account, "seen": None, "problem": None}
            if plugin.key == "nft_sales":
                nft_collection(account)
                return {"after": None, "seen": None, "problem": None}
            if plugin.key == "statistics_channels" and COUNTERS[values["metric"]][1]:
                outside_count(values["metric"], account, values["currency"])
        except SourceProblem as error:
            raise ValueError(str(error)) from None
        return {}

    def fresh_start(connection, item):
        """Don't let an alert that was off catch up on everything it missed."""
        if item["plugin"] in ALERT_KEYS and item["state"].get("checked"):
            set_plugin_item(connection, item["id"], state={"checked": "2000-01-01T00:00:00+00:00"})
        elif item["plugin"] == "nft_sales":
            set_plugin_item(connection, item["id"], state={"after": None})

    def clean_up(item):
        """Take a deleted item's message or channel out of Discord. Returns a warning, or ""."""
        state, path = item["state"], ""
        if state.get("message_id") and state.get("channel_id") and items_kind(item["plugin"], item["kind"]).publish:
            path = f"/channels/{state['channel_id']}/messages/{state['message_id']}"
        elif item["plugin"] == "statistics_channels" and state.get("channel_id"):
            path = f"/channels/{state['channel_id']}"
        elif item["plugin"] == "temporary_channels" and state.get("hub_id") and not item["d"]["hub"]:
            path = f"/channels/{state['hub_id']}"
        if not path:
            return ""
        _data, error = deps["discord_api"]("DELETE", path)
        return " What it left in Discord couldn't be removed, so delete that yourself." if error and "Unknown" not in error else ""

    def describe(item, names):
        """What the list says about an item."""
        d, state, kind = item["d"], item["state"], items_kind(item["plugin"], item["kind"])
        ended = bool(state.get("ended"))
        status = "Off" if not item["enabled"] else "Ended" if ended else "On"
        if kind.publish and item["enabled"] and not ended:
            status = {"waiting": "Posting", "posted": "Posted", "failed": "Not posted"}.get(state.get("publish"), "Not posted yet")
        where = []
        if (state.get("account") or {}).get("name") and state["account"]["name"] != item["name"]:
            where.append(state["account"]["name"])
        if d.get("channel"):
            where.append("#" + names.get(d["channel"], d["channel"]))
        if "price" in d:
            where.append(f"{d['price']:,} coins" if isinstance(d["price"], int) else d["price"])
        if "ends" in d and item["kind"] == "giveaway":
            where.append(f"ends {d['ends'].replace('T', ' ')}")
        return {**item, "status": status, "ended": ended, "posted": bool(state.get("message_id")), "where": ", ".join(where), "problem": state.get("problem") or ""}

    def register(plugin):
        path = f"/admin/sana/{plugin.slug}"

        @hub_page(path, f"plugin_{plugin.key}")
        def view(page):
            owner = plugin.key not in OWNER_ONLY or deps["can_access"](page.guild_id, "owner")
            if request.method == "POST" and not owner:
                abort(403)
            action = request.form.get("action") if request.method == "POST" else ""
            if action == "switch" and request.form.get("enabled") == "1":
                with deps["database"]() as connection:
                    for item in list_plugin_items(connection, page.guild_id, plugin.key):
                        fresh_start(connection, item)
            done = tools["switched"](page, plugin.key)
            if done:
                return done
            settings, editor, problem = plugin_settings(page.guild, plugin.key), None, ""
            on = bool(features_of(page.guild).get(plugin.key))
            later = "" if on else f" {plugin.label} is still off, so turn it on when you're ready."
            zone = ZoneInfo(page.guild.get("timezone") or "UTC")
            item = None
            if action in ("save", "toggle", "delete", "duplicate", "publish"):
                item_id = request.form.get("item_id", "")
                with deps["database"]() as connection:
                    item = get_plugin_item(connection, page.guild_id, item_id)
                if item and item["plugin"] != plugin.key:
                    abort(400)
                if item is None and (item_id or action != "save"):
                    return page.back("That one was already deleted.", True)

            if action == "settings":
                raw = read_values(plugin.sections)
                try:
                    cleaned = clean_values(plugin.sections, raw)
                    tools["check_roles"](page, values_of(plugin.sections, cleaned, "give_role", "give_roles"), values_of(plugin.sections, settings, "give_role", "give_roles"))
                except ValueError as error:
                    settings, problem = as_typed(plugin.sections, raw), str(error)
                else:
                    page.guild.setdefault("plugins", {})[plugin.key] = cleaned
                    page.save("dashboard_save_plugin", f"{plugin.label} options saved.")
                    return page.back("Options saved." + later)
            elif action == "commands":
                return save_commands(page, plugin.commands)
            elif action == "reset_coins" and plugin.key == "economy":
                with deps["database"]() as connection:
                    reset_coins(connection, page.guild_id)
                page.audit("dashboard_reset_coins", "Everyone's coins were set to 0.")
                return page.back("Everyone's coins are back to 0.")
            elif action == "post_panel" and plugin.key in PANELS:
                if not settings[PANELS[plugin.key]]:
                    return page.back("Choose the channel to post in and save the options first.", True)
                with deps["database"]() as connection:
                    state = json.loads(get_note(connection, page.guild_id, f"{plugin.key}_panel") or "{}")
                    set_note(connection, page.guild_id, f"{plugin.key}_panel", json.dumps({**state, "status": "waiting"}))
                page.audit("dashboard_post_plugin", f"{plugin.label}: message posted.")
                return page.back(("Sana posts it in under a minute." if on else "Saved.") + later)
            elif action == "save":
                kind = items_kind(plugin.key, request.form.get("kind")) or abort(400)
                if item and item["kind"] != kind.kind:
                    abort(400)
                raw = read_values(kind.sections)
                try:
                    values = clean_values(kind.sections, raw, kind.check)
                    before = item["d"] if item else with_defaults(kind.sections, {})
                    tools["check_roles"](page, values_of(kind.sections, values, "give_role", "give_roles"), values_of(kind.sections, before, "give_role", "give_roles"))
                    if kind.kind == "giveaway":
                        if item and item["state"].get("ended"):
                            raise ValueError("This giveaway has ended. Duplicate it to run it again.")
                        if local_moment(values["ends"], zone) <= datetime.now(timezone.utc):
                            raise ValueError("Choose an end that is still to come.")
                    publish = kind.publish and request.form.get("publish") == "1"
                    state = look_up(plugin, values, item)
                    if publish:
                        state["publish"] = "waiting"
                    with deps["database"]() as connection:
                        item_id = save_plugin_item(connection, page.guild_id, plugin.key, kind.kind, values, item["id"] if item else None)
                        set_plugin_item(connection, item_id, enabled=True if publish else None, state=state or None)
                except ValueError as error:
                    problem = str(error)
                    editor = {"kind": kind, "id": item["id"] if item else "", "name": item["name"] if item else "", "d": as_typed(kind.sections, raw)}
                else:
                    message = f"Saved the {kind.noun}." + (" Sana posts it in under a minute." if publish and on else "")
                    page.audit("dashboard_save_plugin_item", f"{plugin.label}: {message}")
                    return page.back(message + later)
            elif action:
                kind = items_kind(plugin.key, item["kind"]) if item else abort(400)
                message = ""
                with deps["database"]() as connection:
                    if action == "toggle":
                        if not item["enabled"]:
                            fresh_start(connection, item)
                        set_plugin_item(connection, item["id"], enabled=not item["enabled"])
                        message = f"{item['name']} was turned {'off' if item['enabled'] else 'on'}."
                    elif action == "delete":
                        delete_plugin_item(connection, page.guild_id, item["id"])
                        message = f"{item['name']} was deleted."
                    elif action == "publish" and kind.publish and not item["state"].get("ended"):
                        set_plugin_item(connection, item["id"], enabled=True, state={"publish": "waiting"})
                        message = ("Sana posts it in under a minute." if on else "Saved.") + later
                    elif action == "duplicate":
                        values = dict(item["d"])
                        if values.get("name"):
                            values["name"] = f"{values['name'][:50]} copy"
                        try:
                            copied = save_plugin_item(connection, page.guild_id, plugin.key, kind.kind, values)
                        except ValueError as error:
                            return page.back(str(error), True)
                        set_plugin_item(connection, copied, enabled=False)
                        message = f"{item['name']} was duplicated. The copy is off until you turn it on."
                    else:
                        abort(400)
                if action == "delete":
                    message += clean_up(item)
                page.audit(f"dashboard_{action}_plugin_item", f"{plugin.label}: {message}")
                return page.back(message)

            with deps["database"]() as connection:
                items = list_plugin_items(connection, page.guild_id, plugin.key)
                panel = json.loads(get_note(connection, page.guild_id, f"{plugin.key}_panel") or "{}") if plugin.key in PANELS else None
            channels = lists_of(page)
            names = {row["id"]: row["name"] for row in channels["text"]}
            lists = [{"kind": kind, "rows": [describe(row, names) for row in items if row["kind"] == kind.kind]} for kind in plugin.items]
            if editor is None and plugin.items:
                editing = next((row for row in items if str(row["id"]) == request.args.get("edit")), None)
                wanted = items_kind(plugin.key, request.args.get("new")) or (plugin.items[0] if not items else None)
                if editing:
                    editor = {"kind": items_kind(plugin.key, editing["kind"]), "id": editing["id"], "name": editing["name"], "d": editing["d"]}
                elif wanted:
                    editor = {"kind": wanted, "id": "", "name": "", "d": with_defaults(wanted.sections, {})}
            sections = [part for kind in plugin.items for part in kind.sections]
            blank = {field.name: {inner.name: inner.default for inner in field.extra["fields"]} for part in sections for field in part.fields if field.kind == "rows"}
            kinds = {field.kind for part in (*plugin.sections, *sections) for field in part.fields} | {
                inner.kind for part in sections for field in part.fields if field.kind == "rows" for inner in field.extra["fields"]}
            uses_emoji = any("emoji" in field.name for part in plugin.sections for field in part.fields) or any("emoji" in name for row in blank.values() for name in row)
            return tools["render"](
                page, plugin.key, plugin.label, plugin.about, PLUGIN_BODY, needs=plugin.needs, problem=problem, plugin=plugin, s=settings, lists=lists, editor=editor,
                panel=panel, can_edit=owner, blank_rows=blank, channels=channels["text"], voices=channels["voice"], categories=channels["category"],
                roles=page.roles(check=True) if kinds & {"role", "roles", "give_role", "give_roles"} else [], emojis=page.emojis() if uses_emoji else [],
                commands=command_rows(page.guild, plugin.commands), missing_keys=[key for key in plugin.keys if not os.getenv(key, "").strip()],
            )

    for plugin in PLUGINS.values():
        register(plugin)

    # -- every command -----------------------------------------------------

    def all_commands(page):
        """{name: description} of Sana's slash commands here, as Discord has them."""
        found, own = {}, set()
        with deps["database"]() as connection:
            own = {item["name"] for item in list_items(connection, page.guild_id) if item["trigger_type"] == "command"}
        application = page.api("/applications/@me") or {}

        def add(command, before=""):
            name = f"{before} {command['name']}".strip()
            inner = [option for option in command.get("options") or [] if option.get("type") in (1, 2)]
            for option in inner:
                add(option, name)
            if not inner:
                found[name] = command.get("description") or ""

        if application.get("id"):
            for path in ("commands", f"guilds/{page.guild_id}/commands"):
                for command in page.api(f"/applications/{application['id']}/{path}") or []:
                    if command.get("type", 1) == 1 and command["name"] not in own:
                        add(command)
        return found

    @hub_page("/admin/sana/commands", "commands")
    def commands(page):
        found = all_commands(page)
        if request.method == "POST":
            return save_commands(page, found)
        features, groups = features_of(page.guild), {}
        for name in sorted(found):
            root = name.split()[0]
            service = service_for_command(root)
            group = groups.setdefault(root, {"name": root, "names": "", "rows": [], "service": SERVICE_LABELS.get(service, ""), "off": bool(service) and not features.get(service)})
            group["names"] += f"{name} {found[name]} ".lower()
            group["rows"] += command_rows(page.guild, [name], found)
        return page.show("Commands", "Turn each of Sana's slash commands on or off for this server.", COMMANDS_BODY, groups=list(groups.values()))

    # -- the wallet page ---------------------------------------------------

    @bp.route("/wallet/<token>", methods=["GET", "POST"])
    def wallet(token):
        """Reached from a private link in Discord. The one-time code in the
        address says who it is for, so there is no signing in."""
        guild = None
        with deps["database"]() as connection:
            asked = find_request(connection, token)
        if asked:
            guild = (deps["load_config"]().get("guilds") or {}).get(asked["guild_id"])
            if not guild or not features_of(guild).get("gating"):
                asked = None
        server = (guild or {}).get("guild_name") or "a Discord server"
        site = urlsplit(deps["public_url"]()).netloc or request.host
        if request.method == "POST":
            body = request.get_json(silent=True)
            ok, message = False, "This link has expired. Get a new one in Discord."
            if asked and isinstance(body, dict):
                try:
                    with deps["database"]() as connection:
                        link_wallet(connection, asked, server, site, str(body.get("signature") or ""))
                    ok, message = True, "Your wallet is linked. Your roles arrive in Discord within a few minutes, and you can close this page."
                except ValueError as error:
                    message = str(error)
            response = jsonify(ok=ok, message=message)
        else:
            response = make_response(render_template_string(
                WALLET_PAGE, text=text_to_sign(asked, server, site) if asked else "", username=(asked or {}).get("username"), server=server), 200 if asked else 404)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response
