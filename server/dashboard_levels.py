"""Website pages for Sana's services and levels.

/admin/services        turn each Sana service on or off for a server
/admin/levels          level, streak, member of the week and anniversary settings,
                       level roles, XP bonuses for roles, voice XP, the rank card,
                       seasons, changing a member's XP (and undoing changes)
                       and the one-time MEE6 import
/admin/levels/card-preview   a sample rank card with this server's colour and background
/levels/<guild_id>     public leaderboard: XP, streaks, member of the week and past seasons
"""

import json
from datetime import date, datetime, timezone

from flask import Blueprint, Response, abort, jsonify, redirect, render_template_string, request, url_for

from levels import (
    ANNOUNCE_MODES,
    CARD_BACKGROUND_MAX_BYTES,
    DEFAULT_LEVEL_SETTINGS,
    LEVELS_CONFIG_KEY,
    MAX_LEVEL,
    MAX_MESSAGE_LENGTH,
    MAX_ROLE_MULTIPLIER,
    MAX_XP_CHANGE,
    NAMED_CARD_COLORS,
    RANK_CARD_STYLES,
    SEASON_LENGTHS,
    VOICE_XP_MAX,
    WEEKDAYS,
    XP_CHANGE_MODES,
    LevelImportError,
    apply_import,
    card_background,
    change_member_xp,
    clean_color,
    clean_role_multipliers,
    clean_role_rewards,
    current_season_start,
    describe_xp_change,
    discard_staged_import,
    end_season,
    ensure_levels_schema,
    features_of,
    fetch_mee6_leaderboard,
    find_level_member,
    format_minutes,
    level_progress,
    level_settings,
    member_of_week_history,
    parse_mee6_pages,
    prepare_card_background,
    recent_xp_changes,
    render_rank_card,
    reset_levels,
    reward_role_changes,
    role_problems,
    save_card_background,
    search_level_members,
    season_list,
    season_name,
    season_results,
    stage_import,
    staged_import,
    streak_leaderboards,
    undo_import,
    undo_season,
    undo_xp_change,
    xp_leaderboard,
    xp_member_count,
)
from sana_hub import guild_for_slug
from sana_plugins import PLUGINS
from sana_services import SERVICE_KEYS, SERVICE_LABELS, service_rows

LEVEL_SERVICES = ("levels", "activity_streaks", "member_of_week", "member_anniversaries")
REWARD_ROWS = 25
MULTIPLIER_ROWS = 10
PUBLIC_PAGE_SIZE = 100
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
TEXT_CHANNEL_TYPES = {0, 5}
CATEGORY_CHANNEL_TYPE = 4

# Where each service's own settings live (endpoint names).
SERVICE_SETTINGS_PAGES = {
    "submissions": "admin_category_manager",
    "approval_queue": "admin_moderation",
    "weekly_posts": "admin_settings",
    "guessing_games": "admin_game_library",
    "anime_profiles": "admin_anime_activities",
    "community_events": "admin_community_submissions",
    "daily_quotes": "admin_quote_submissions",
    "levels": "levels.manage",
    "activity_streaks": "levels.manage",
    "member_of_week": "levels.manage",
    "member_anniversaries": "levels.manage",
    "event_log": "event_log.manage",
    "mod_actions": "mod_actions.manage",
    "bot_maker": "sana_hub.bot_maker",
    "achievements": "sana_hub.achievements",
    "welcome": "sana_hub.welcome",
    "starboards": "sana_hub.starboards",
    "moderator": "sana_hub.moderator",
    "honeypot": "sana_hub.honeypot",
    "reaction_roles": "reaction_roles.manage",
    **{key: f"sana_hub.plugin_{key}" for key in PLUGINS},
}

SERVICES_BODY = """
<style>
    .svc-group { margin-bottom: 22px; }
    .svc-group h2 { font-size: 1.25rem; margin: 0 0 8px; }
    .svc-row { align-items: center; border: 1px solid var(--ui-border, #30333b); border-radius: 8px; display: grid; gap: 4px 16px; grid-template-columns: 1fr auto; margin: 8px 0; padding: 12px 14px; }
    .svc-row p { color: var(--ui-muted, #94a3b8); margin: 2px 0 0; }
    .svc-row code { font-size: .75rem; }
    .svc-actions { align-items: center; display: flex; gap: 12px; }
    .svc-switch { align-items: center; cursor: pointer; display: inline-flex; min-height: 44px; position: relative; }
    .svc-switch input { height: 1px; opacity: 0; position: absolute; width: 1px; }
    .svc-switch span { background: var(--ui-border, #4b5563); border-radius: 999px; display: inline-block; height: 26px; position: relative; transition: background .15s; width: 48px; }
    .svc-switch span::after { background: #fff; border-radius: 50%; content: ""; height: 20px; left: 3px; position: absolute; top: 3px; transition: left .15s; width: 20px; }
    .svc-switch input:checked + span { background: var(--ui-success, #198754); }
    .svc-switch input:checked + span::after { left: 25px; }
    .svc-switch input:focus-visible + span { outline: 2px solid var(--ui-primary, #7c9cff); outline-offset: 2px; }
    .svc-state { font-size: .875rem; min-width: 2.2em; }
    .svc-save { bottom: 12px; position: sticky; }
</style>
<section class="panel">
    <form method="get" action="{{ url_for('levels.services') }}">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <label>Server
            <select name="guild_id" onchange="this.form.submit()">
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if guild.id|string == guild_id %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
        </label>
        <noscript><button type="submit">Show</button></noscript>
    </form>
</section>
{% if access_disabled %}
    <p class="bad">Sana's access to this server is turned off, so every service is off until it is turned back on.</p>
{% endif %}
<form method="post">
    <input type="hidden" name="key" value="{{ admin_key }}">
    <input type="hidden" name="guild_id" value="{{ guild_id }}">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    {% for group in groups %}
        <section class="svc-group">
            <h2>{{ group.label }}</h2>
            {% for service in group.services %}
                <div class="svc-row">
                    <div>
                        <strong>{{ service.label }}</strong>
                        <p>{{ service.description }}</p>
                        {% if service.commands %}<p>Commands: {% for command in service.commands %}<code>{{ command }}</code>{% if not loop.last %}, {% endif %}{% endfor %}</p>{% endif %}
                    </div>
                    <div class="svc-actions">
                        {% if service.settings_url %}<a class="button secondary svc-settings" href="{{ service.settings_url }}" aria-label="{{ service.label }} settings">Settings</a>{% endif %}
                        <label class="svc-switch" title="Turn {{ service.label }} on or off">
                            <input type="checkbox" name="service_{{ service.key }}" value="1" {% if service.enabled %}checked{% endif %}
                                   aria-label="{{ service.label }}" onchange="this.closest('.svc-actions').querySelector('.svc-state').textContent = this.checked ? 'On' : 'Off'">
                            <span></span>
                        </label>
                        <span class="svc-state">{{ 'On' if service.enabled else 'Off' }}</span>
                    </div>
                </div>
            {% endfor %}
        </section>
    {% endfor %}
    <button type="submit" class="svc-save">Save services</button>
</form>
"""

LEVELS_BODY = """
<style>
    .lv-grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
    .lv-grid label, .lv-block > label { display: block; }
    .lv-grid input, .lv-grid select, .lv-grid textarea, .lv-block textarea { box-sizing: border-box; display: block; margin-top: 4px; width: 100%; }
    .lv-grid select[multiple] { min-height: 120px; }
    .lv-check { align-items: center; display: flex !important; gap: 8px; }
    .lv-check input { width: auto !important; }
    .lv-status { display: flex; flex-wrap: wrap; gap: 8px; }
    .lv-pill { border: 1px solid var(--ui-border, #30333b); border-radius: 999px; font-size: .875rem; padding: 4px 12px; }
    .lv-pill.on { border-color: var(--ui-success, #198754); }
    .lv-table { border-collapse: collapse; width: 100%; }
    .lv-table th, .lv-table td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 6px 8px; text-align: left; }
    .lv-table input, .lv-table select { width: 100%; }
    .lv-help { color: var(--ui-muted, #94a3b8); font-size: .875rem; }
    .lv-row-actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
    .lv-danger { border-color: var(--ui-danger, #dc3545) !important; }
    .lv-step { border: 1px solid var(--ui-border, #30333b); border-radius: 10px; margin: 0 0 16px; padding: 14px 16px 16px; }
    .lv-step legend { font-size: 1rem; font-weight: 700; padding: 0 6px; }
    .lv-step > .lv-help:first-of-type { margin-top: 0; }
    .lv-step label { display: block; margin-top: 10px; }
    .lv-step textarea, .lv-step select, .lv-step input[type=number], .lv-step input[type=search], .lv-step input:not([type]) { box-sizing: border-box; display: block; margin-top: 4px; width: 100%; }
    .lv-options { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); }
    .lv-option, .lv-switch-row { align-items: flex-start; border: 1px solid var(--ui-border, #30333b); border-radius: 8px; cursor: pointer; display: flex !important; gap: 10px; margin: 0 !important; padding: 10px 12px; }
    .lv-option:has(input:checked) { border-color: var(--ui-primary, #7c9cff); box-shadow: 0 0 0 1px var(--ui-primary, #7c9cff) inset; }
    .lv-option input, .lv-switch-row input { margin-top: 4px; width: auto !important; }
    .lv-option span, .lv-switch-row span { display: flex; flex-direction: column; gap: 2px; }
    .lv-option small, .lv-switch-row small { color: var(--ui-muted, #94a3b8); font-size: .875rem; }
    .lv-reveal { margin-top: 12px; }
    .lv-insert { align-items: center; display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 6px; }
    .lv-insert button { font-size: .875rem; margin: 0; padding: 4px 10px; width: auto !important; }
    .lv-preview { background: var(--ui-surface-2, rgba(255, 255, 255, .04)); border-radius: 8px; margin-top: 8px; padding: 8px 12px; }
    .lv-preview > div { margin-top: 2px; overflow-wrap: anywhere; }
    .lv-mention { background: rgba(88, 101, 242, .3); border-radius: 4px; color: #c9cdfb; padding: 0 4px; }
    .lv-rate { align-items: center; display: flex; gap: 14px; margin-top: 8px; }
    .lv-rate input[type=range] { flex: 1; }
    .lv-rate-number { align-items: center; display: flex !important; gap: 6px; margin: 0 !important; white-space: nowrap; }
    .lv-rate-number input { width: 90px !important; }
    .lv-rate-explain { font-size: .875rem; margin: 6px 0 0; }
    .lv-two { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
    .lv-sub { display: block; margin: 10px 0 6px; }
    .lv-picker-head { align-items: center; display: flex; flex-wrap: wrap; gap: 8px; justify-content: space-between; margin-bottom: 6px; }
    .lv-picker-count { font-weight: 600; }
    .lv-picker-count.none { color: var(--ui-muted, #94a3b8); font-weight: 400; }
    .lv-picker-tools { display: flex; gap: 6px; }
    .lv-picker .lv-picker-tools button { min-height: 0 !important; font-size: .875rem; margin: 0; padding: 4px 10px; width: auto !important; }
    .lv-picker .lv-picker-tools button[aria-pressed=true] { background: var(--ui-primary, #7c9cff) !important; border-color: var(--ui-primary, #7c9cff) !important; color: #fff !important; }
    .lv-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
    .lv-chips:empty { display: none; }
    .lv-picker .lv-chip { min-height: 0 !important; align-items: center; background: rgba(220, 53, 69, .16) !important; border: 1px solid rgba(220, 53, 69, .6) !important; border-radius: 999px; color: inherit !important; cursor: pointer; display: inline-flex; font-size: .875rem; gap: 6px; margin: 0; padding: 4px 6px 4px 10px; width: auto !important; }
    .lv-picker .lv-chip b { background: rgba(255, 255, 255, .12); border-radius: 999px; font-size: .75rem; line-height: 1; padding: 4px 6px; }
    .lv-picker .lv-chip:hover b, .lv-picker .lv-chip:focus-visible b { background: rgba(220, 53, 69, .8); color: #fff; }
    .lv-picker-list { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-top: 6px; max-height: 260px; overflow-y: auto; padding: 4px; }
    .lv-picker-item { align-items: center; border: 1px solid transparent; border-radius: 6px; cursor: pointer; display: flex !important; gap: 10px; margin: 0 0 2px !important; padding: 6px 8px; }
    .lv-picker-item:hover { background: rgba(255, 255, 255, .05); }
    .lv-picker-item[hidden] { display: none !important; }
    .lv-picker-item input { accent-color: #dc3545; flex: none; height: 18px; margin: 0; width: 18px !important; }
    .lv-picker-item > span:not(.lv-state) { flex: 1; min-width: 0; overflow-wrap: anywhere; }
    .lv-picker-item small { color: var(--ui-muted, #94a3b8); }
    .lv-state { border-radius: 999px; flex: none; font-size: .75rem; padding: 2px 8px; white-space: nowrap; }
    .lv-state::before { content: "XP counts"; }
    .lv-picker-item .lv-state { background: rgba(25, 135, 84, .14); color: #7ad3a5; }
    .lv-picker-item.is-on { background: rgba(220, 53, 69, .14); border-color: rgba(220, 53, 69, .55); font-weight: 600; }
    .lv-picker-item.is-on .lv-state { background: #dc3545; color: #fff; }
    .lv-picker-item.is-on .lv-state::before { content: "✕ No XP"; }
    .lv-picker-item.is-covered { background: rgba(220, 53, 69, .07); }
    .lv-picker-item.is-covered .lv-state { background: rgba(220, 53, 69, .25); color: #f1a1a9; }
    .lv-picker-item.is-covered .lv-state::before { content: "No XP (category)"; }
    html.sdac-light .lv-picker .lv-chip { background: #f8d7da !important; border-color: #dc3545 !important; color: #842029 !important; }
    html.sdac-light .lv-picker .lv-chip b { background: rgba(132, 32, 41, .12); }
    html.sdac-light .lv-picker .lv-chip:hover b { color: #fff; }
    html.sdac-light .lv-picker-item .lv-state { background: #d1e7dd; color: #0f5132; }
    html.sdac-light .lv-picker-item.is-on { background: #f8d7da; border-color: #dc3545; }
    html.sdac-light .lv-picker-item.is-on .lv-state { background: #dc3545; color: #fff; }
    html.sdac-light .lv-picker-item.is-covered { background: #fcebec; }
    html.sdac-light .lv-picker-item.is-covered .lv-state { background: #f5c2c7; color: #842029; }
    .lv-combo { display: block; position: relative; }
    .lv-combo-list { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; box-shadow: 0 8px 24px rgba(0, 0, 0, .35); box-sizing: border-box; overflow-y: auto; padding: 4px; position: fixed; z-index: 30; }
    .lv-combo-list[hidden] { display: none !important; }
    .lv-combo-option { border-radius: 6px; cursor: pointer; font-weight: 400; overflow-wrap: anywhere; padding: 8px; }
    .lv-combo-option small { color: var(--ui-muted, #94a3b8); display: block; font-size: .875rem; }
    .lv-combo-option.is-active { background: var(--ui-primary, #7c9cff); color: #fff; }
    .lv-combo-option.is-active small { color: inherit; }
    .lv-combo-option[aria-selected=true] { font-weight: 700; }
    .lv-combo-none { color: var(--ui-muted, #94a3b8); font-weight: 400; padding: 8px; }
    .lv-small-input { max-width: 140px; }
    .lv-savebar { align-items: center; background: var(--ui-surface, #1b1d22); border-top: 1px solid var(--ui-border, #30333b); bottom: 0; display: flex; gap: 14px; padding: 12px 0 4px; position: sticky; z-index: 2; }
    [data-show-if][hidden] { display: none !important; }
</style>

<section class="panel">
    <form method="get" action="{{ url_for('levels.manage') }}">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <label>Server
            <select name="guild_id" onchange="this.form.submit()">
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if guild.id|string == guild_id %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
        </label>
        <noscript><button type="submit">Show</button></noscript>
    </form>
    <p class="lv-status">
        {% for item in service_status %}<span class="lv-pill {{ 'on' if item.enabled else '' }}">{{ item.label }}: {{ 'On' if item.enabled else 'Off' }}</span>{% endfor %}
    </p>
    <p class="lv-help">Turn these on or off on the <a href="{{ url_for('levels.services', key=admin_key, guild_id=guild_id) }}">Services page</a>.
        Public leaderboard: <a href="{{ public_url }}">{{ public_url }}</a>
        {% if discord_error %}<br><span class="bad">Could not load this server's channels and roles from Discord ({{ discord_error }}), so type IDs instead.</span>{% endif %}</p>
</section>

{% macro channel_picker(name, value, allow_categories=False) %}
    {% if channels %}
        <select name="{{ name }}" data-combo="channels">
            <option value="">Not set</option>
            {% for channel in channels %}{% if allow_categories or not channel.category %}
                <option value="{{ channel.id }}" {% if channel.id == value %}selected{% endif %}>{{ channel.label }}</option>
            {% endif %}{% endfor %}
        </select>
    {% else %}
        <input name="{{ name }}" value="{{ value or '' }}" placeholder="Channel ID">
    {% endif %}
{% endmacro %}
{% macro role_picker(name, value, label='') %}
    {% if roles %}
        <select name="{{ name }}" data-combo="roles" {% if label %}aria-label="{{ label }}"{% endif %}>
            <option value="">{{ 'Not set' }}</option>
            {% for role in roles %}<option value="{{ role.id }}" {% if role.id == value %}selected{% endif %}>{{ role.name }}</option>{% endfor %}
        </select>
    {% else %}
        <input name="{{ name }}" value="{{ value or '' }}" placeholder="Role ID" {% if label %}aria-label="{{ label }}"{% endif %}>
    {% endif %}
{% endmacro %}

{% macro check_picker(name, items, selected, kind) %}
    <div class="lv-picker" data-picker data-kind="{{ kind }}">
        <div class="lv-picker-head">
            <span class="lv-picker-count" data-picker-count aria-live="polite"></span>
            <span class="lv-picker-tools">
                <button type="button" class="secondary" data-picker-only aria-pressed="false">Show chosen only</button>
                <button type="button" class="secondary" data-picker-clear>Clear all</button>
            </span>
        </div>
        <div class="lv-chips" data-chips></div>
        <input type="search" class="lv-picker-search" data-picker-search placeholder="Search {{ kind }}s" aria-label="Search {{ kind }}s">
        <span class="lv-help" data-picker-found role="status"></span>
        <div class="lv-picker-list" role="group" aria-label="{{ kind|title }}s">
            {% for item in items %}
                <label class="lv-picker-item{% if item.id in selected %} is-on{% endif %}" data-id="{{ item.id }}" data-parent="{{ item.parent or '' }}">
                    <input type="checkbox" name="{{ name }}" value="{{ item.id }}" {% if item.id in selected %}checked{% endif %}>
                    {% if item.category %}<span data-label="{{ item.label[10:] }} (category)">📁 {{ item.label[10:] }} <small>(whole category)</small></span>
                    {% else %}<span data-label="{{ item.label if kind == 'channel' else item.name }}">{{ item.label if kind == 'channel' else item.name }}</span>{% endif %}
                    <span class="lv-state" aria-hidden="true"></span>
                </label>
            {% endfor %}
            <p class="lv-help lv-picker-empty" data-picker-empty hidden>Nothing matches.</p>
        </div>
    </div>
{% endmacro %}

<section class="panel">
    <h2>Levels &amp; XP</h2>
    <p class="lv-help">Members earn XP by chatting and level up as it adds up. Change what you like below, then press <strong>Save level settings</strong> at the bottom.</p>
    <form method="post" id="lv-settings">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="save_levels">

        <fieldset class="lv-step">
            <legend>Level-up messages</legend>
            <p class="lv-help">Where Sana tells everyone that a member reached a new level.</p>
            <div class="lv-options">
                {% for mode, title, detail in announce_options %}
                    <label class="lv-option">
                        <input type="radio" name="announce" value="{{ mode }}" {% if settings.announce == mode %}checked{% endif %}>
                        <span><strong>{{ title }}</strong><small>{{ detail }}</small></span>
                    </label>
                {% endfor %}
            </div>
            <div class="lv-reveal" data-show-if="announce=channel">
                <label>Channel for level-up messages
                    {{ channel_picker('announce_channel', settings.announce_channel) }}
                </label>
            </div>
            <div class="lv-reveal" data-show-if="announce!=off">
                <label for="lv-message">Message</label>
                <div class="lv-insert" role="group" aria-label="Add to the message">
                    <span class="lv-help">Add:</span>
                    <button type="button" class="secondary" data-insert="{player}">Member (mention)</button>
                    <button type="button" class="secondary" data-insert="{player_name}">Member's name</button>
                    <button type="button" class="secondary" data-insert="{level}">Level</button>
                    <button type="button" class="secondary" data-insert="{server}">Server name</button>
                </div>
                <textarea id="lv-message" name="message" rows="2" maxlength="{{ max_message }}">{{ settings.message }}</textarea>
                <div class="lv-preview" aria-live="polite">
                    <span class="lv-help">Preview</span>
                    <div data-message-preview data-server="{{ guild_name }}">{{ settings.message }}</div>
                </div>
            </div>
        </fieldset>

        <fieldset class="lv-step">
            <legend>How fast members level up</legend>
            <p class="lv-help">Each message (at most one a minute) gives 15 to 25 XP, multiplied by this speed.</p>
            <div class="lv-rate">
                <input type="range" min="0.1" max="5" step="0.05" value="{{ settings.xp_rate }}" data-rate-slider aria-label="XP speed">
                <label class="lv-rate-number">
                    <input type="number" name="xp_rate" min="0.1" max="5" step="0.05" value="{{ settings.xp_rate }}" data-rate-number aria-label="XP speed (times)"> &times;
                </label>
            </div>
            <div class="lv-insert" role="group" aria-label="Speed presets">
                <button type="button" class="secondary" data-rate="0.5">Slower (0.5&times;)</button>
                <button type="button" class="secondary" data-rate="1">Normal (1&times;)</button>
                <button type="button" class="secondary" data-rate="1.5">Faster (1.5&times;)</button>
                <button type="button" class="secondary" data-rate="2">Much faster (2&times;)</button>
            </div>
            <p class="lv-rate-explain" data-rate-explain>At {{ settings.xp_rate }}&times;, a message gives about {{ (20 * settings.xp_rate)|round|int }} XP.</p>
        </fieldset>

        <fieldset class="lv-step">
            <legend>Where XP doesn't count</legend>
            <p class="lv-help">Bots and webhooks never get XP. Tick the channels (or whole categories) and roles that shouldn't either, such as spam or bot-command channels and muted roles. Ticked rows turn red and say <strong>No XP</strong>; everything else says <strong>XP counts</strong>.</p>
            <div class="lv-two">
                <div>
                    <strong class="lv-sub">Channels and categories</strong>
                    {% if channels %}
                        {{ check_picker('no_xp_channels', channels, settings.no_xp_channels, 'channel') }}
                    {% else %}
                        <input name="no_xp_channels" value="{{ settings.no_xp_channels|join(' ') }}" placeholder="Channel IDs, space separated">
                    {% endif %}
                </div>
                <div>
                    <strong class="lv-sub">Roles</strong>
                    {% if roles %}
                        {{ check_picker('no_xp_roles', roles, settings.no_xp_roles, 'role') }}
                    {% else %}
                        <input name="no_xp_roles" value="{{ settings.no_xp_roles|join(' ') }}" placeholder="Role IDs, space separated">
                    {% endif %}
                </div>
            </div>
        </fieldset>

        <fieldset class="lv-step">
            <legend>Voice chat</legend>
            <label class="lv-switch-row">
                <input type="checkbox" name="voice_xp" value="1" {% if settings.voice_xp %}checked{% endif %}>
                <span><strong>Give XP for time in voice chat</strong>
                    <small>Every minute in a voice channel with at least one other person who isn't deafened. Deafened members, the AFK channel and the channels and roles above get none. It also counts as an active day for streaks.</small></span>
            </label>
            <div class="lv-reveal" data-show-if="voice_xp">
                <label>XP per minute in voice (multiplied by the speed above)
                    <input type="number" name="voice_xp_per_minute" min="1" max="{{ voice_xp_max }}" value="{{ settings.voice_xp_per_minute }}" class="lv-small-input">
                </label>
            </div>
        </fieldset>

        <fieldset class="lv-step">
            <legend>What /rank shows</legend>
            <div class="lv-options">
                <label class="lv-option">
                    <input type="radio" name="rank_card" value="image" {% if settings.rank_card == 'image' %}checked{% endif %}>
                    <span><strong>A picture card</strong><small>Avatar, level and a progress bar. Change its colour and background in "Rank card" below.</small></span>
                </label>
                <label class="lv-option">
                    <input type="radio" name="rank_card" value="text" {% if settings.rank_card == 'text' %}checked{% endif %}>
                    <span><strong>A text card</strong><small>The same details as a plain Discord message.</small></span>
                </label>
            </div>
        </fieldset>

        <div class="lv-savebar">
            <button type="submit">Save level settings</button>
            <span class="lv-help" data-unsaved hidden>You have unsaved changes.</span>
        </div>
    </form>
</section>
<script>
// Search shared by the lists on this page: every word has to match, and
// capitals, accents and fancy lettering don't matter.
function lvPlain(text) { return text.normalize("NFKD").replace(/\\p{M}/gu, "").toLowerCase().trim(); }
function lvMatches(text, wanted) {
    var plain = lvPlain(text);
    return lvPlain(wanted).split(/\\s+/).every(function (word) { return plain.indexOf(word) !== -1; });
}

// A text box with a list of suggestions under it. find(text, show) looks the
// choices up and calls show([{label, detail, chosen, ...}], text when empty).
function lvCombo(input, listLabel, find, pick) {
    var list = document.createElement("div");
    var options = [], active = -1, turn = 0;
    list.id = "lv-combo-" + document.querySelectorAll(".lv-combo-list").length;
    list.className = "lv-combo-list";
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", listLabel);
    list.hidden = true;
    input.after(list);
    input.autocomplete = "off";
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", list.id);
    input.setAttribute("aria-expanded", "false");
    function place() {
        if (list.hidden) { return; }
        var box = input.getBoundingClientRect();
        var below = window.innerHeight - box.bottom - 12, above = box.top - 12;
        var up = below < 200 && above > below;
        list.style.left = box.left + "px";
        list.style.width = box.width + "px";
        list.style.maxHeight = Math.min(280, up ? above : below) + "px";
        list.style.top = up ? "auto" : box.bottom + 4 + "px";
        list.style.bottom = up ? window.innerHeight - box.top + 4 + "px" : "auto";
    }
    function close() {
        turn += 1;
        list.hidden = true;
        input.setAttribute("aria-expanded", "false");
        input.removeAttribute("aria-activedescendant");
    }
    function mark(index) {
        active = index;
        Array.prototype.forEach.call(list.querySelectorAll(".lv-combo-option"), function (row, at) {
            row.classList.toggle("is-active", at === index);
            if (at === index) {
                input.setAttribute("aria-activedescendant", row.id);
                row.scrollIntoView({ block: "nearest" });
            }
        });
        if (index < 0) { input.removeAttribute("aria-activedescendant"); }
    }
    function choose(index) {
        var option = options[index];
        close();
        pick(option);
    }
    function open(text) {
        var mine = turn += 1;
        mark(-1); // Enter must not pick from the old list while a new one loads.
        find(text, function (found, none) {
            if (mine !== turn) { return; }
            options = found;
            list.textContent = "";
            found.forEach(function (option, at) {
                var row = document.createElement("div");
                row.id = list.id + "-" + at;
                row.className = "lv-combo-option";
                row.setAttribute("role", "option");
                row.setAttribute("aria-selected", option.chosen ? "true" : "false");
                row.textContent = option.label;
                if (option.detail) {
                    var detail = document.createElement("small");
                    detail.textContent = option.detail;
                    row.append(detail);
                }
                row.addEventListener("click", function () { choose(at); });
                list.append(row);
            });
            if (!found.length) {
                var empty = document.createElement("div");
                empty.className = "lv-combo-none";
                empty.setAttribute("role", "status");
                empty.textContent = none || "Nothing matches.";
                list.append(empty);
            }
            list.hidden = false;
            input.setAttribute("aria-expanded", "true");
            place();
            var chosen = found.findIndex(function (option) { return option.chosen; });
            mark(text ? (found.length ? 0 : -1) : chosen);
        });
    }
    // Keep the box focused while the list is clicked or scrolled, and don't
    // let the label around it react to the click.
    list.addEventListener("mousedown", function (event) { event.preventDefault(); });
    list.addEventListener("click", function (event) { event.preventDefault(); });
    input.addEventListener("input", function () { open(input.value); });
    input.addEventListener("keydown", function (event) {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            if (list.hidden) { open(""); return; }
            if (!options.length) { return; }
            var step = event.key === "ArrowDown" ? 1 : -1;
            mark(active < 0 ? (step > 0 ? 0 : options.length - 1) : (active + step + options.length) % options.length);
        } else if (event.key === "Enter" && !list.hidden) {
            event.preventDefault();
            if (active >= 0) { choose(active); }
        } else if (event.key === "Escape" && !list.hidden) {
            event.preventDefault();
            close();
        }
    });
    input.addEventListener("blur", close);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return { open: open, close: close };
}

document.addEventListener("DOMContentLoaded", function () {
    // Role and channel dropdowns become search boxes. The dropdown itself stays
    // in the form, hidden, and holds what gets saved.
    document.querySelectorAll("select[data-combo]").forEach(function (select) {
        var kind = select.getAttribute("data-combo");
        var input = document.createElement("input"), wrap = document.createElement("span");
        function current() { return select.options[select.selectedIndex]; }
        function reset() { input.value = select.value ? current().text : ""; }
        input.type = "text";
        input.placeholder = "Not set. Search " + kind;
        if (select.getAttribute("aria-label")) { input.setAttribute("aria-label", select.getAttribute("aria-label")); }
        wrap.className = "lv-combo";
        wrap.append(input);
        select.before(wrap);
        select.hidden = true;
        select.style.setProperty("display", "none", "important");
        reset();
        var combo = lvCombo(input, "Matching " + kind, function (text, show) {
            show(Array.prototype.filter.call(select.options, function (option) {
                return !text || (option.value && lvMatches(option.text, text));
            }).map(function (option) {
                return { label: option.text, value: option.value, chosen: option.value === select.value };
            }), "No " + kind + " match.");
        }, function (option) {
            var changed = select.value !== option.value;
            select.value = option.value;
            reset();
            if (changed) { select.dispatchEvent(new Event("change", { bubbles: true })); }
        });
        input.addEventListener("focus", function () { input.select(); });
        input.addEventListener("click", function () { combo.open(""); });
        // Enter picks a choice here; like the dropdown, it never sends the form.
        input.addEventListener("keydown", function (event) { if (event.key === "Enter") { event.preventDefault(); } });
        // Emptying the box clears the choice; anything else half-typed is put back.
        input.addEventListener("blur", function () {
            if (!input.value.trim() && select.value) {
                select.value = "";
                select.dispatchEvent(new Event("change", { bubbles: true }));
            }
            reset();
        });
        input.addEventListener("change", function (event) { event.stopPropagation(); });
        input.addEventListener("input", function (event) { event.stopPropagation(); });
    });

    // "Change a member's XP": look members up by part of their name or ID.
    var member = document.querySelector("[data-member-search]");
    if (!member) { return; }
    var saved = document.createElement("input"), about = document.querySelector("[data-member-about]");
    var timer = 0, wrapper = document.createElement("span");
    saved.type = "hidden";
    saved.name = member.name;
    member.removeAttribute("name");
    wrapper.className = "lv-combo";
    member.before(wrapper);
    wrapper.append(member);
    wrapper.after(saved);
    var people = lvCombo(member, "Matching members", function (text, show) {
        window.clearTimeout(timer);
        if (!text.trim()) { people.close(); return; }
        timer = window.setTimeout(function () {
            fetch(member.getAttribute("data-member-search") + "&q=" + encodeURIComponent(text), { headers: { Accept: "application/json" } })
                .then(function (answer) { if (!answer.ok) { throw new Error("search"); } return answer.json(); })
                .then(function (data) {
                    show(data.members.map(function (row) {
                        return { label: row.name || row.id, detail: "Level " + row.level + ", " + row.xp.toLocaleString() + " XP, ID " + row.id, id: row.id };
                    }), "Nobody with XP matches. You can still use their full Discord ID.");
                })
                .catch(function () { show([], "Search isn't working right now. Use their Discord ID."); });
        }, 200);
    }, function (option) {
        member.value = option.label;
        saved.value = option.id;
        about.textContent = option.detail;
    });
    member.addEventListener("input", function () {
        saved.value = member.value;
        about.textContent = "";
    });
    saved.value = member.value;
});

(function () {
    var form = document.getElementById("lv-settings");
    if (!form) { return; }

    // Show parts of the form only when they apply.
    function updateReveals() {
        form.querySelectorAll("[data-show-if]").forEach(function (box) {
            var rule = box.getAttribute("data-show-if");
            var show;
            if (rule.indexOf("!=") > 0) {
                var parts = rule.split("!=");
                var picked = form.querySelector('input[name="' + parts[0] + '"]:checked');
                show = !picked || picked.value !== parts[1];
            } else if (rule.indexOf("=") > 0) {
                var pair = rule.split("=");
                var chosen = form.querySelector('input[name="' + pair[0] + '"]:checked');
                show = !!chosen && chosen.value === pair[1];
            } else {
                var box2 = form.querySelector('input[name="' + rule + '"]');
                show = !!box2 && box2.checked;
            }
            box.hidden = !show;
        });
    }

    // Searchable tick-box lists: chosen rows are marked "No XP", listed as tags, and can be shown on their own.
    form.querySelectorAll("[data-picker]").forEach(function (picker) {
        var kind = picker.getAttribute("data-kind");
        var chips = picker.querySelector("[data-chips]");
        var count = picker.querySelector("[data-picker-count]");
        var search = picker.querySelector("[data-picker-search]");
        var empty = picker.querySelector("[data-picker-empty]");
        var found = picker.querySelector("[data-picker-found]");
        var onlyButton = picker.querySelector("[data-picker-only]");
        var clearButton = picker.querySelector("[data-picker-clear]");
        var items = Array.prototype.slice.call(picker.querySelectorAll(".lv-picker-item"));
        var onlyChosen = false;
        function labelOf(item) { return item.querySelector("[data-label]").getAttribute("data-label"); }
        // Searching for a category also finds the channels in it.
        var searchText = new Map(items.map(function (item) {
            var parent = items.find(function (other) { return other.getAttribute("data-id") === item.getAttribute("data-parent"); });
            return [item, labelOf(item) + (parent ? " " + labelOf(parent) : "")];
        }));
        function filter() {
            var text = search.value.trim();
            var shown = 0;
            items.forEach(function (item) {
                var match = !text || lvMatches(searchText.get(item), text);
                if (onlyChosen && !item.classList.contains("is-on") && !item.classList.contains("is-covered")) { match = false; }
                item.hidden = !match;
                if (match) { shown += 1; }
            });
            empty.textContent = onlyChosen && !text ? "Nothing chosen yet." : "Nothing matches.";
            empty.hidden = shown > 0;
            found.textContent = text ? shown + " found" : "";
        }
        function draw() {
            var chosen = {};
            items.forEach(function (item) {
                var on = item.querySelector("input").checked;
                item.classList.toggle("is-on", on);
                if (on) { chosen[item.getAttribute("data-id")] = true; }
            });
            var covered = 0;
            items.forEach(function (item) {
                var parent = item.getAttribute("data-parent");
                var isCovered = !item.classList.contains("is-on") && !!parent && !!chosen[parent];
                item.classList.toggle("is-covered", isCovered);
                if (isCovered) { covered += 1; }
            });
            chips.textContent = "";
            var picked = items.filter(function (item) { return item.classList.contains("is-on"); });
            picked.forEach(function (item) {
                var chip = document.createElement("button");
                chip.type = "button";
                chip.className = "lv-chip";
                chip.title = "Give XP here again";
                chip.setAttribute("aria-label", "Remove " + labelOf(item));
                chip.appendChild(document.createTextNode(labelOf(item)));
                var cross = document.createElement("b");
                cross.textContent = "\u2715";
                chip.appendChild(cross);
                chip.addEventListener("click", function () {
                    item.querySelector("input").checked = false;
                    draw();
                    form.dispatchEvent(new Event("change"));
                });
                chips.appendChild(chip);
            });
            if (!picked.length) {
                count.textContent = "None chosen: XP counts in every " + kind + ".";
            } else {
                count.textContent = "No XP for " + picked.length + " " + kind + (picked.length === 1 ? "" : "s") +
                    (covered ? " (plus " + covered + " channel" + (covered === 1 ? "" : "s") + " in chosen categories)" : "") + ":";
            }
            count.classList.toggle("none", !picked.length);
            clearButton.hidden = !picked.length;
            filter();
        }
        picker.addEventListener("change", draw);
        onlyButton.addEventListener("click", function () {
            onlyChosen = !onlyChosen;
            onlyButton.setAttribute("aria-pressed", onlyChosen ? "true" : "false");
            onlyButton.textContent = onlyChosen ? "Show all" : "Show chosen only";
            filter();
        });
        clearButton.addEventListener("click", function () {
            items.forEach(function (item) { item.querySelector("input").checked = false; });
            draw();
            form.dispatchEvent(new Event("change"));
        });
        search.addEventListener("keydown", function (event) {
            if (event.key === "Enter") { event.preventDefault(); }
        });
        search.addEventListener("input", filter);
        draw();
    });

    // XP speed: slider, number and presets stay in step, with a plain explanation.
    var slider = form.querySelector("[data-rate-slider]");
    var number = form.querySelector("[data-rate-number]");
    var explain = form.querySelector("[data-rate-explain]");
    function totalXp(level) {
        var total = 0;
        for (var step = 0; step < level; step += 1) { total += 5 * step * step + 50 * step + 100; }
        return total;
    }
    function describeRate() {
        var rate = parseFloat(number.value);
        if (!(rate >= 0.1 && rate <= 5)) {
            explain.textContent = "Choose a speed from 0.1× to 5×.";
            return;
        }
        var perMessage = 20 * rate;
        var messages = function (level) { return Math.ceil(totalXp(level) / perMessage).toLocaleString(); };
        var speed = rate < 0.95 ? "Slower than normal" : rate > 1.05 ? "Faster than normal" : "Normal speed";
        explain.textContent = speed + ": a message gives about " + Math.round(perMessage) + " XP, so level 5 takes about " +
            messages(5) + " messages, level 10 about " + messages(10) + " and level 20 about " + messages(20) + ".";
    }
    slider.addEventListener("input", function () { number.value = slider.value; describeRate(); });
    number.addEventListener("input", function () { slider.value = number.value; describeRate(); });
    form.querySelectorAll("[data-rate]").forEach(function (button) {
        button.addEventListener("click", function () {
            number.value = slider.value = button.getAttribute("data-rate");
            describeRate();
            form.dispatchEvent(new Event("change"));
        });
    });
    describeRate();

    // Level-up message: buttons that add a placeholder, and a live preview.
    var message = form.querySelector("#lv-message");
    var preview = form.querySelector("[data-message-preview]");
    function escapeHtml(text) {
        return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }
    function drawPreview() {
        var server = preview.getAttribute("data-server") || "your server";
        var text = escapeHtml(message.value || "")
            .split("{player}").join('<span class="lv-mention">@Sample member</span>')
            .split("{player_name}").join("Sample member")
            .split("{level}").join("5")
            .split("{server}").join(escapeHtml(server))
            .replace(/\\*\\*(.+?)\\*\\*/g, "<strong>$1</strong>")
            .replace(/\\*(.+?)\\*/g, "<em>$1</em>")
            .replace(/\\n/g, "<br>");
        preview.innerHTML = text || '<span class="lv-help">(empty: Sana uses the default message)</span>';
    }
    form.querySelectorAll("[data-insert]").forEach(function (button) {
        button.addEventListener("click", function () {
            var piece = button.getAttribute("data-insert");
            var start = message.selectionStart, end = message.selectionEnd;
            message.value = message.value.slice(0, start) + piece + message.value.slice(end);
            message.focus();
            message.selectionStart = message.selectionEnd = start + piece.length;
            drawPreview();
            form.dispatchEvent(new Event("change"));
        });
    });
    message.addEventListener("input", drawPreview);
    drawPreview();

    // Remind about saving.
    var unsaved = form.querySelector("[data-unsaved]");
    function markUnsaved() { unsaved.hidden = false; updateReveals(); }
    form.addEventListener("change", markUnsaved);
    form.addEventListener("input", function (event) {
        if (!event.target.matches("[data-picker-search]")) { unsaved.hidden = false; }
    });
    updateReveals();
})();
</script>

<section class="panel">
    <h2>Level roles</h2>
    <p class="lv-help">Members get the role when they reach the level. Sana's own role must be above these roles in Discord's role list, and Sana needs Manage Roles.</p>
    {% if role_overall_problem %}<p class="bad">{{ role_overall_problem }} Give Sana's role Manage Roles in Server Settings &gt; Roles.</p>{% endif %}
    <form method="post">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="save_rewards">
        <table class="lv-table">
            <thead><tr><th style="width: 120px">Level</th><th scope="col">Role</th></tr></thead>
            <tbody>
                {% for reward in reward_rows %}
                    <tr>
                        <td><input type="number" name="reward_level_{{ loop.index }}" min="1" max="{{ max_level }}" value="{{ reward.level or '' }}" aria-label="Level for role row {{ loop.index }}"></td>
                        <td>{{ role_picker('reward_role_' ~ loop.index, reward.role_id, 'Role for row ' ~ loop.index) }}
                            {% if reward.role_id and reward.missing %}<span class="bad">This role no longer exists in Discord.</span>
                            {% elif reward.role_id and role_problem_map.get(reward.role_id) %}<span class="bad">Sana can't give this role: {{ role_problem_map[reward.role_id] }}</span>{% endif %}</td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
        <div class="lv-grid" style="margin-top: 12px">
            <label class="lv-check"><input type="radio" name="stack_rewards" value="1" {% if settings.stack_rewards %}checked{% endif %}> Keep earlier level roles (stack)</label>
            <label class="lv-check"><input type="radio" name="stack_rewards" value="0" {% if not settings.stack_rewards %}checked{% endif %}> Only keep the highest level role</label>
            <label class="lv-check"><input type="checkbox" name="restore_roles_on_rejoin" value="1" {% if settings.restore_roles_on_rejoin %}checked{% endif %}> Give level roles back when a member rejoins</label>
        </div>
        <div class="lv-row-actions">
            <button type="submit">Save level roles</button>
            <button type="submit" name="also_sync" value="1" class="secondary">Save and check everyone's roles</button>
        </div>
        {% if settings.role_sync_requested %}<p class="lv-help">Last role check requested {{ settings.role_sync_requested }}. Sana runs it within 5 minutes; it only adds missing roles (and, with "only keep the highest", takes away lower level roles).</p>{% endif %}
    </form>
</section>

<section class="panel">
    <h2>XP bonuses for roles</h2>
    <p class="lv-help">Members with one of these roles get more XP per message, for example 1.5x for server boosters. If a member has more than one, the biggest bonus counts. It is multiplied by the XP rate above.</p>
    <form method="post">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="save_multipliers">
        <table class="lv-table">
            <thead><tr><th scope="col">Role</th><th style="width: 160px">XP bonus</th></tr></thead>
            <tbody>
                {% for item in multiplier_rows %}
                    <tr>
                        <td>{{ role_picker('multiplier_role_' ~ loop.index, item.role_id, 'Role for row ' ~ loop.index) }}</td>
                        <td><input type="number" name="multiplier_value_{{ loop.index }}" min="1.05" max="{{ max_multiplier }}" step="0.05" value="{{ item.multiplier or '' }}" placeholder="e.g. 1.5" aria-label="XP bonus for role row {{ loop.index }}"></td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
        <div class="lv-row-actions"><button type="submit">Save XP bonuses</button></div>
    </form>
</section>

<section class="panel">
    <h2>Change a member's XP</h2>
    <p class="lv-help">Fix a wrong import, or take away XP someone farmed. This doesn't count as activity, so streaks and member of the week are not changed. Sana updates the member's level roles straight away; lowering someone's level takes away level roles above it. In Discord, admins can do the same with <code>/xp</code>.</p>
    <form method="post">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="change_xp">
        <div class="lv-grid">
            <label>Member (part of their name, or their Discord ID)<input name="member" required data-member-search="{{ member_search_url }}"><span class="lv-help" data-member-about role="status"></span></label>
            <label>Change
                <select name="change">
                    <option value="add">Add XP</option>
                    <option value="remove">Remove XP</option>
                    <option value="set_xp">Set XP to</option>
                    <option value="set_level">Set level to</option>
                </select>
            </label>
            <label>Amount (XP, or the level)<input type="number" name="amount" min="0" max="{{ max_xp_change }}" required></label>
        </div>
        <div class="lv-row-actions"><button type="submit">Change XP</button></div>
    </form>
    {% if xp_changes %}
        <h3>Recent XP changes</h3>
        <p class="lv-help">Undo takes back only what the change did, so XP the member earned since is kept.</p>
        <table class="lv-table">
            <thead><tr><th scope="col">When (UTC)</th><th scope="col">Member</th><th scope="col">Change</th><th scope="col">XP</th><th scope="col">By</th><th scope="col"></th></tr></thead>
            <tbody>
                {% for change in xp_changes %}
                    <tr>
                        <td>{{ change.created_at[:16].replace('T', ' ') }}</td>
                        <td>{{ change.username or change.user_id }}</td>
                        <td>{{ change.description }}</td>
                        <td>{{ '{:,}'.format(change.old_xp) }} &rarr; {{ '{:,}'.format(change.new_xp) }}</td>
                        <td>{{ change.actor_name or 'Unknown' }}{% if change.source %} ({{ 'Discord' if change.source == 'discord' else 'website' }}){% endif %}</td>
                        <td>
                            {% if change.undone_at %}
                                <span class="lv-help">Undone{% if change.undone_by %} by {{ change.undone_by }}{% endif %}</span>
                            {% else %}
                                <form method="post" style="margin:0">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="guild_id" value="{{ guild_id }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="undo_xp_change">
                                    <input type="hidden" name="change_id" value="{{ change.id }}">
                                    <button type="submit" class="secondary">Undo</button>
                                </form>
                            {% endif %}
                        </td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    {% endif %}
</section>

<section class="panel">
    <h2>Rank card</h2>
    <p class="lv-help">How the <code>/rank</code> picture looks. Members can pick their own colour with <code>/rankcolor</code> if you allow it.</p>
    <form method="post" enctype="multipart/form-data">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="save_card">
        <div class="lv-grid">
            <label>Colour <input type="color" name="card_color" value="{{ settings.card_color }}"></label>
            <label class="lv-check"><input type="checkbox" name="member_card_colors" value="1" {% if settings.member_card_colors %}checked{% endif %}> Members can choose their own colour</label>
            <label>Background picture (optional, PNG, JPEG or WebP, under {{ background_max_mb }} MB)
                <input type="file" name="card_background" accept="image/png,image/jpeg,image/webp">
            </label>
            {% if has_background %}<label class="lv-check"><input type="checkbox" name="remove_background" value="1"> Remove the background picture</label>{% endif %}
        </div>
        <p class="lv-help">The picture is cropped to 934 &times; 282 pixels and darkened behind the text.</p>
        <div class="lv-row-actions"><button type="submit">Save rank card</button></div>
    </form>
    <p><img src="{{ card_preview_url }}" alt="A sample rank card with these settings" style="border-radius: 12px; max-width: 100%; width: 467px"></p>
</section>

<section class="panel">
    <h2>Seasons</h2>
    <p class="lv-help">At the end of each season Sana saves the final leaderboard (shown on the public leaderboard page) and everyone's XP starts again from 0. Streaks, member of the week and server anniversaries are not affected. Seasons end at the first check after midnight ({{ timezone }}) on the first day of a month or quarter.</p>
    <form method="post">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="save_seasons">
        <div class="lv-grid">
            <label>A season lasts
                <select name="season_length">
                    {% for value, label in season_labels %}<option value="{{ value }}" {% if settings.season_length == value %}selected{% endif %}>{{ label }}</option>{% endfor %}
                </select>
            </label>
            <label>Announce the final standings in {{ channel_picker('season_channel', settings.season_channel) }}</label>
            <label class="lv-check"><input type="checkbox" name="season_take_roles" value="1" {% if settings.season_take_roles %}checked{% endif %}> Take level roles away when a season ends</label>
        </div>
        <div class="lv-block">
            <label>Message<textarea name="season_message" rows="2" maxlength="{{ max_message }}">{{ settings.season_message }}</textarea></label>
            <p class="lv-help">You can use <code>{season}</code> and <code>{server}</code>. The top 10 are listed under it.</p>
        </div>
        <button type="submit">Save seasons</button>
    </form>
    {% if settings.season_length != 'off' %}<p class="lv-help">This season started {{ season_started }}{% if next_season_end %} and ends on {{ next_season_end }}{% endif %}.</p>{% endif %}
    <form method="post" class="lv-row-actions" onsubmit="return confirm('End the season now? Everyone\\'s XP starts again from 0. You can undo this.');">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="end_season">
        <label class="lv-check"><input type="checkbox" name="confirm_end_season" value="1"> I want to end the season now</label>
        <button type="submit" class="secondary">End the season now</button>
    </form>
    {% if seasons %}
        <table class="lv-table" style="margin-top: 12px">
            <thead><tr><th scope="col">Season</th><th scope="col">Ended</th><th scope="col">Members with XP</th><th scope="col">Winner</th><th scope="col"></th></tr></thead>
            <tbody>
                {% for season in seasons %}
                    <tr>
                        <td><a href="{{ url_for('levels.public_board', guild_id=guild_id, season=season.id) }}">{{ season.name }}</a></td>
                        <td>{{ season.created_at[:16].replace('T', ' ') }} UTC{% if season.ended_by %} ({{ season.ended_by }}){% endif %}</td>
                        <td>{{ '{:,}'.format(season.member_count) }}</td>
                        <td>{{ season.winner or '' }}</td>
                        <td>
                            {% if season.undone_at %}<span class="lv-help">Undone</span>
                            {% elif season.id == undoable_season_id %}
                                <form method="post" style="margin:0" onsubmit="return confirm('Give everyone back the XP they had when this season ended? XP earned since is kept.');">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="guild_id" value="{{ guild_id }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="undo_season">
                                    <input type="hidden" name="season_id" value="{{ season.id }}">
                                    <button type="submit" class="secondary">Undo</button>
                                </form>
                            {% endif %}
                        </td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    {% endif %}
</section>

<section class="panel">
    <h2>Member of the week</h2>
    <p class="lv-help">Once a week Sana picks the member with the best score for the 7 days before: XP gained, plus 10% for each day they were active, so chatting every day beats one busy evening. Last week's winner can be skipped.</p>
    <form method="post">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="save_motw">
        <div class="lv-grid">
            <label>Announcement channel {{ channel_picker('motw_channel', settings.motw_channel) }}</label>
            <label>Day
                <select name="motw_day">{% for day in weekdays %}<option value="{{ day }}" {% if settings.motw_day == day %}selected{% endif %}>{{ day|title }}</option>{% endfor %}</select>
            </label>
            <label>Time ({{ timezone }})<input type="time" name="motw_time" value="{{ settings.motw_time }}"></label>
            <label>Winner role (optional) {{ role_picker('motw_role', settings.motw_role) }}
                {% if settings.motw_role and role_problem_map.get(settings.motw_role) %}<span class="bad">Sana can't give this role: {{ role_problem_map[settings.motw_role] }}</span>{% endif %}</label>
            <label class="lv-check"><input type="checkbox" name="motw_no_repeat" value="1" {% if settings.motw_no_repeat %}checked{% endif %}> Last week's winner can't win twice in a row</label>
        </div>
        <div class="lv-block">
            <label>Message<textarea name="motw_message" rows="2" maxlength="{{ max_message }}">{{ settings.motw_message }}</textarea></label>
            <p class="lv-help">You can use <code>{player}</code>, <code>{player_name}</code> and <code>{server}</code>.</p>
        </div>
        <button type="submit">Save member of the week</button>
    </form>
    {% if motw_history %}
        <table class="lv-table" style="margin-top: 12px">
            <thead><tr><th scope="col">Week posted</th><th scope="col">Member</th><th scope="col">XP gained</th><th scope="col">Days active</th></tr></thead>
            <tbody>{% for row in motw_history %}<tr><td>{{ row.week_start }}</td><td>{{ row.username or row.user_id }}</td><td>{{ '{:,}'.format(row.xp) }}</td><td>{{ row.active_days }}</td></tr>{% endfor %}</tbody>
        </table>
    {% endif %}
</section>

<section class="panel">
    <h2>Server anniversaries</h2>
    <p class="lv-help">Every day at this time Sana congratulates members who joined on this date in an earlier year. Discord resets a member's join date if they leave and come back, so Sana also remembers the earliest join date it has seen.</p>
    <form method="post">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="save_anniversaries">
        <div class="lv-grid">
            <label>Announcement channel {{ channel_picker('anniversary_channel', settings.anniversary_channel) }}</label>
            <label>Time ({{ timezone }})<input type="time" name="anniversary_time" value="{{ settings.anniversary_time }}"></label>
        </div>
        <div class="lv-block">
            <label>Heading<textarea name="anniversary_message" rows="2" maxlength="{{ max_message }}">{{ settings.anniversary_message }}</textarea></label>
            <p class="lv-help">Each member is listed under it with their year count. You can use <code>{server}</code>.</p>
        </div>
        <button type="submit">Save anniversaries</button>
    </form>
</section>

<section class="panel">
    <h2>Import from MEE6</h2>
    {% if staged %}
        <p>Ready to import <strong>{{ '{:,}'.format(staged.players|length) }}</strong> members with <strong>{{ '{:,}'.format(staged.total_xp) }}</strong> XP in total
            (read {{ staged.created_at[:16].replace('T', ' ') }} UTC from {{ staged.source }}).</p>
        <table class="lv-table">
            <thead><tr><th scope="col">#</th><th scope="col">Member</th><th scope="col">Level</th><th scope="col">XP</th><th scope="col">Messages</th></tr></thead>
            <tbody>{% for player in staged.players[:10] %}<tr><td>{{ loop.index }}</td><td>{{ player.username or player.user_id }}</td><td>{{ player.level }}</td><td>{{ '{:,}'.format(player.xp) }}</td><td>{{ '{:,}'.format(player.message_count) }}</td></tr>{% endfor %}</tbody>
        </table>
        {% if staged.role_rewards %}
            <p>MEE6 level roles found: {% for reward in staged.role_rewards %}level {{ reward.level }} &rarr; <strong>{{ reward.role_name or reward.role_id }}</strong>{% if not loop.last %}, {% endif %}{% endfor %}</p>
        {% endif %}
        <form method="post" class="lv-row-actions">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="guild_id" value="{{ guild_id }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            {% if staged.role_rewards %}<label class="lv-check"><input type="checkbox" name="use_rewards" value="1" checked> Use these as Sana's level roles</label>{% endif %}
            <button type="submit" name="action" value="confirm_import">Import these members</button>
            <button type="submit" name="action" value="discard_import" class="secondary">Discard</button>
        </form>
        <p class="lv-help">Importing sets each member's starting XP. XP they already earned with Sana is kept, and importing again replaces the earlier import instead of adding to it. Nobody loses a role.</p>
    {% else %}
        <p class="lv-help">Copies every member's MEE6 XP, level and message count as their starting point, so nobody loses progress. The server's MEE6 leaderboard must be public while Sana reads it. Nothing is saved until you check the preview and confirm.</p>
        <form method="post" class="lv-row-actions">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="guild_id" value="{{ guild_id }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <button type="submit" name="action" value="fetch_mee6">Read the MEE6 leaderboard</button>
        </form>
        <form method="post" enctype="multipart/form-data" class="lv-row-actions">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="guild_id" value="{{ guild_id }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="upload_mee6">
            <label>If MEE6 blocks Sana: open <a href="{{ mee6_url }}" rel="noopener" target="_blank">this link</a> in your browser, save the page as a file, and upload it here
                <input type="file" name="mee6_file" accept=".json,application/json,.txt">
            </label>
            <button type="submit">Upload</button>
        </form>
    {% endif %}
    {% if imported_count %}
        <p class="lv-help">{{ '{:,}'.format(imported_count) }} member(s) have imported XP.</p>
        <form method="post" class="lv-row-actions" onsubmit="return confirm('Take away the XP and messages the MEE6 import added? XP earned with Sana is kept.');">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="guild_id" value="{{ guild_id }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="undo_import">
            <button type="submit" class="secondary">Undo the MEE6 import</button>
        </form>
    {% endif %}
</section>

<section class="panel">
    <h2>Top 10</h2>
    {% if top %}
        <table class="lv-table">
            <thead><tr><th scope="col">#</th><th scope="col">Member</th><th scope="col">Level</th><th scope="col">XP</th></tr></thead>
            <tbody>{% for row in top %}<tr><td>{{ row.rank }}</td><td>{{ row.username or row.user_id }}</td><td>{{ row.level }}</td><td>{{ '{:,}'.format(row.xp) }}</td></tr>{% endfor %}</tbody>
        </table>
        <p class="lv-help">{{ '{:,}'.format(member_total) }} member(s) have XP. <a href="{{ public_url }}">Full leaderboard</a></p>
    {% else %}
        <p class="lv-help">Nobody has XP yet.</p>
    {% endif %}
</section>

<section class="panel">
    <h2>Start over</h2>
    <form method="post" class="lv-row-actions" onsubmit="return confirm('Delete every member\\'s XP, levels, streaks and member of the week history for this server? This cannot be undone.');">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <input type="hidden" name="guild_id" value="{{ guild_id }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="action" value="reset">
        <label class="lv-check"><input type="checkbox" name="confirm_reset" value="1"> I want to delete all XP, levels, streaks and history for this server</label>
        <button type="submit" class="lv-danger secondary">Reset levels</button>
    </form>
</section>
"""

PUBLIC_LEVELS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ guild_name }} Leaderboard</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: 14px; justify-content: center; margin-bottom: 20px; }
        .board { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; margin: 16px 0; padding: 16px; }
        .columns { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
        table { border-collapse: collapse; width: 100%; }
        .board table { display: table !important; width: 100% !important; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 8px 10px; text-align: left; }
        .bar { background: var(--ui-border, #30333b); border-radius: 999px; height: 6px; margin-top: 4px; overflow: hidden; width: 100%; }
        .bar span { background: var(--ui-primary, #7c9cff); display: block; height: 100%; }
        .muted, .empty { color: var(--ui-muted, #a8adb8); }
        .empty { text-align: center; }
        .winner { font-size: 1.25rem; text-align: center; }
        .pages { display: flex; gap: 18px; justify-content: center; margin-top: 12px; }
    </style>
</head>
<body>
<main>
    <h1>{{ guild_name }}</h1>
    <nav>
        {% if invite_url %}<a href="{{ invite_url }}" rel="noopener">Join {{ guild_name }} on Discord</a>{% endif %}
        <a href="{{ url_for('index') }}">Submissions</a>
        <a href="{{ url_for('levels.public_index') }}">All leaderboards</a>
        {% for option in other_servers %}<a href="{{ url_for('levels.public_board', guild_id=option.id) }}">{{ option.name }}</a>{% endfor %}
    </nav>
    {% if motw %}
        <section class="board">
            <h2>Member of the Week</h2>
            <p class="winner">🏆 <strong>{{ motw[0].username or 'A member' }}</strong></p>
            <p class="muted" style="text-align:center">{{ '{:,}'.format(motw[0].xp) }} XP gained, active {{ motw[0].active_days }} of 7 days (announced {{ motw[0].week_start }})</p>
            {% if motw|length > 1 %}
                <p class="muted" style="text-align:center">Earlier: {% for row in motw[1:] %}{{ row.username or 'A member' }} ({{ row.week_start }}){% if not loop.last %}, {% endif %}{% endfor %}</p>
            {% endif %}
        </section>
    {% endif %}
    {% if show_streaks %}
        <div class="columns">
            <section class="board">
                <h2>Top 10 current streaks</h2>
                {% if current_streaks %}
                    <table><tbody>{% for row in current_streaks %}<tr><td>{{ loop.index }}</td><td>{{ row.username or 'Member' }}</td><td>{{ row.streak }} day{{ '' if row.streak == 1 else 's' }}</td></tr>{% endfor %}</tbody></table>
                {% else %}<p class="empty">No streaks yet.</p>{% endif %}
            </section>
            <section class="board">
                <h2>Top 10 best streaks</h2>
                {% if best_streaks %}
                    <table><tbody>{% for row in best_streaks %}<tr><td>{{ loop.index }}</td><td>{{ row.username or 'Member' }}</td><td>{{ row.streak }} day{{ '' if row.streak == 1 else 's' }}</td></tr>{% endfor %}</tbody></table>
                {% else %}<p class="empty">No streaks yet.</p>{% endif %}
            </section>
        </div>
    {% endif %}
    {% if show_xp and season %}
        <section class="board">
            <h2>{{ season.name }}: final standings</h2>
            <p class="muted" style="text-align:center">{{ '{:,}'.format(season.member_count) }} members earned XP this season. <a href="{{ url_for('levels.public_board', guild_id=guild_id) }}">Back to the current season</a></p>
            {% if season_rows %}
                <table>
                    <thead><tr><th scope="col">#</th><th scope="col">Member</th><th scope="col">Level</th><th scope="col">XP</th><th scope="col">Messages</th>{% if show_voice %}<th scope="col">Voice</th>{% endif %}</tr></thead>
                    <tbody>
                        {% for row in season_rows %}
                            <tr><td>{{ row.rank }}</td><td>{{ row.username or 'Member' }}</td><td>{{ row.level }}</td><td>{{ '{:,}'.format(row.xp) }}</td><td>{{ '{:,}'.format(row.message_count) }}</td>{% if show_voice %}<td>{{ row.voice_text }}</td>{% endif %}</tr>
                        {% endfor %}
                    </tbody>
                </table>
            {% else %}<p class="empty"><strong>Nobody earned XP this season.</strong>XP shows up here as members chat.</p>{% endif %}
        </section>
    {% elif show_xp %}
        <section class="board">
            <h2>{{ 'Levels: current season' if seasons else 'Levels' }}</h2>
            {% if rows %}
                <table>
                    <thead><tr><th scope="col">#</th><th scope="col">Member</th><th scope="col">Level</th><th scope="col">XP</th><th scope="col">Messages</th></tr></thead>
                    <tbody>
                        {% for row in rows %}
                            <tr>
                                <td>{{ row.rank }}</td>
                                <td>{{ row.username or 'Member' }}</td>
                                <td>{{ row.level }}<div class="bar" title="{{ row.into }} / {{ row.needed }} XP to level {{ row.level + 1 }}"><span style="width: {{ (100 * row.into / row.needed)|round(1) if row.needed else 0 }}%"></span></div></td>
                                <td>{{ '{:,}'.format(row.xp) }}</td>
                                <td>{{ '{:,}'.format(row.message_count) }}</td>
                            </tr>
                        {% endfor %}
                    </tbody>
                </table>
                <div class="pages">
                    {% if page > 1 %}<a href="{{ url_for('levels.public_board', guild_id=guild_id, page=page - 1) }}">Previous</a>{% endif %}
                    <span class="muted">Page {{ page }} of {{ total_pages }}</span>
                    {% if page < total_pages %}<a href="{{ url_for('levels.public_board', guild_id=guild_id, page=page + 1) }}">Next</a>{% endif %}
                </div>
            {% else %}<p class="empty"><strong>Nobody has XP yet.</strong>Members earn XP by chatting; the first ones show up here.</p>{% endif %}
        </section>
    {% endif %}
    {% if show_xp and seasons %}
        <section class="board">
            <h2>Past seasons</h2>
            <nav>{% for item in seasons %}<a href="{{ url_for('levels.public_board', guild_id=guild_id, season=item.id) }}">{{ item.name }}</a>{% endfor %}</nav>
        </section>
    {% endif %}
</main>
</body>
</html>
"""

PUBLIC_INDEX_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Leaderboards</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 700px); }
        h1 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        li { margin: 10px 0; }
        .empty { color: var(--ui-muted, #a8adb8); text-align: center; }
    </style>
</head>
<body>
<main>
    <h1>Leaderboards</h1>
    {% if servers %}
        <ul>{% for option in servers %}<li><a href="{{ url_for('levels.public_board', guild_id=option.id) }}">{{ option.name }}</a></li>{% endfor %}</ul>
    {% else %}
        <p class="empty"><strong>No server has a public leaderboard yet.</strong>One appears here once a server turns on levels in Levels &amp; Activity.</p>
    {% endif %}
    <p style="text-align:center"><a href="{{ url_for('index') }}">Back to submissions</a></p>
</main>
</body>
</html>
"""


def guild_today(guild_config):
    try:
        from zoneinfo import ZoneInfo

        zone = ZoneInfo(str((guild_config or {}).get("timezone") or "UTC"))
    except Exception:
        zone = timezone.utc
    return datetime.now(zone).date().isoformat()


def checkbox(name):
    return request.form.get(name) == "1"


def create_levels_blueprint(deps):
    """deps: ADMIN_KEY, require_admin_login, load_config, save_config,
    guild_options(config, minimum_role=None), can_access(guild_id, minimum_role),
    require_csrf_token, database, add_admin_audit_log, web_actor, utc_now_iso,
    admin_tool_shell, discord_api(method, path) -> (data, error), public_url (callable),
    fetch_mee6(guild_id) -> MEE6 leaderboard pages."""
    bp = Blueprint("levels", __name__)
    admin_key = deps["ADMIN_KEY"]

    def pick_guild(options):
        allowed = {str(item["id"]) for item in options}
        guild_id = request.values.get("guild_id", "").strip()
        if guild_id not in allowed:
            guild_id = str(options[0]["id"]) if options else ""
        if guild_id and not deps["can_access"](guild_id, "admin"):
            abort(403)
        return guild_id

    def back(endpoint, guild_id, notice, error=False):
        return redirect(url_for(endpoint, key=admin_key, guild_id=guild_id, notice=notice, error=1 if error else 0))

    def audit(guild_id, action, message):
        actor_id, actor_name = deps["web_actor"]()
        with deps["database"]() as connection:
            deps["add_admin_audit_log"](connection, guild_id, action, actor_id, actor_name, "guild", guild_id, message)

    def no_servers(title):
        return deps["admin_tool_shell"](title, "", "<p>No servers you can manage as an admin are set up yet.</p>")

    # -- services ----------------------------------------------------------

    @bp.route("/admin/services", methods=["GET", "POST"])
    def services():
        login_response = deps["require_admin_login"]("admin")
        if login_response:
            return login_response
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="admin")
        guild_id = pick_guild(options)
        if not guild_id:
            return no_servers("Services")
        guild_config = (config_data.get("guilds") or {}).get(guild_id) or {}
        if request.method == "POST":
            deps["require_csrf_token"]()
            features = guild_config.setdefault("features", {})
            changes = []
            for key in SERVICE_KEYS:
                enabled = checkbox(f"service_{key}")
                if bool(features.get(key, features_of({}).get(key))) != enabled:
                    changes.append(f"{SERVICE_LABELS[key]} {'on' if enabled else 'off'}")
                features[key] = enabled
            deps["save_config"](config_data)
            message = "Services saved" + (": " + ", ".join(changes) + "." if changes else " (nothing changed).")
            audit(guild_id, "dashboard_save_services", message)
            return back("levels.services", guild_id, message)
        groups = service_rows(features_of(guild_config) if not guild_config.get("bot_access_disabled") else guild_config.get("features"))
        for group in groups:
            for service in group["services"]:
                endpoint = SERVICE_SETTINGS_PAGES.get(service["key"])
                service["settings_url"] = ""
                if endpoint:
                    try:
                        service["settings_url"] = url_for(endpoint, key=admin_key, guild_id=guild_id)
                    except Exception:
                        service["settings_url"] = ""
        return deps["admin_tool_shell"](
            "Services",
            "Turn each of Sana's services on or off for this server. A service that is off stops in Discord and on the website; its data is kept.",
            SERVICES_BODY,
            access_disabled=bool(guild_config.get("bot_access_disabled")),
            groups=groups,
            guild_id=guild_id,
            guild_options=options,
        )

    # -- levels settings ---------------------------------------------------

    def discord_lists(guild_id):
        """(channels, roles, error text, problem for the whole server, {role_id: problem})."""
        channels, roles, errors = [], [], []
        overall, problems = "", {}
        data, error = deps["discord_api"]("GET", f"/guilds/{guild_id}/channels")
        if error:
            errors.append(error)
        elif isinstance(data, list):
            categories = {str(item["id"]): item.get("name", "") for item in data if item.get("type") == CATEGORY_CHANNEL_TYPE}
            for item in sorted(data, key=lambda value: (value.get("position", 0), value.get("name", ""))):
                kind = item.get("type")
                if kind in TEXT_CHANNEL_TYPES:
                    parent = categories.get(str(item.get("parent_id") or ""), "")
                    label = f"#{item.get('name', '')}" + (f" ({parent})" if parent else "")
                    channels.append({"id": str(item["id"]), "label": label, "category": False,
                                     "parent": str(item.get("parent_id") or "")})
                elif kind == CATEGORY_CHANNEL_TYPE:
                    channels.append({"id": str(item["id"]), "label": f"Category: {item.get('name', '')}", "category": True})
        data, error = deps["discord_api"]("GET", f"/guilds/{guild_id}/roles")
        if error:
            errors.append(error)
        elif isinstance(data, list):
            for item in sorted(data, key=lambda value: -int(value.get("position", 0))):
                if str(item.get("id")) == str(guild_id) or item.get("managed"):
                    continue
                roles.append({"id": str(item["id"]), "name": item.get("name", "")})
            bot_role_ids = sana_role_ids(guild_id)
            if bot_role_ids is not None:
                overall, problems = role_problems(data, bot_role_ids, guild_id)
        return channels, roles, "; ".join(dict.fromkeys(errors)), overall, problems

    def sana_role_ids(guild_id):
        """Sana's own role ids in the server, or None if Discord didn't say."""
        user, error = deps["discord_api"]("GET", "/users/@me")
        if error or not isinstance(user, dict) or not user.get("id"):
            return None
        member, error = deps["discord_api"]("GET", f"/guilds/{guild_id}/members/{user['id']}")
        if error or not isinstance(member, dict):
            return None
        return [str(role_id) for role_id in member.get("roles") or []]

    def update_member_roles(guild_id, user_id, level, settings, take_higher):
        """Give or take away one member's level roles through Discord's API.
        Returns (roles changed, problem text)."""
        rewards = settings["role_rewards"]
        if not rewards:
            return 0, ""
        member, error = deps["discord_api"]("GET", f"/guilds/{guild_id}/members/{user_id}")
        if error or not isinstance(member, dict):
            return 0, "the member isn't in the server" if error and "404" in error else (error or "")
        current = {str(role_id) for role_id in member.get("roles") or []}
        wanted, unwanted = reward_role_changes(rewards, level, settings["stack_rewards"])
        if take_higher:
            unwanted |= {reward["role_id"] for reward in rewards if reward["level"] > level}
        steps = [("PUT", role_id) for role_id in sorted(wanted - current)]
        steps += [("DELETE", role_id) for role_id in sorted(unwanted & current)]
        changed, problems = 0, []
        for method, role_id in steps:
            _, error = deps["discord_api"](method, f"/guilds/{guild_id}/members/{user_id}/roles/{role_id}")
            if error:
                problems.append(error)
            else:
                changed += 1
        return changed, "; ".join(dict.fromkeys(problems))

    def save_level_settings(config_data, guild_id, updates):
        guild_config = config_data.setdefault("guilds", {}).setdefault(guild_id, {})
        stored = dict(guild_config.get(LEVELS_CONFIG_KEY) or {})
        stored.update(updates)
        guild_config[LEVELS_CONFIG_KEY] = stored
        # keep only known keys, cleaned
        cleaned = level_settings(guild_config)
        guild_config[LEVELS_CONFIG_KEY] = {key: cleaned[key] for key in DEFAULT_LEVEL_SETTINGS}
        deps["save_config"](config_data)

    def form_ids(name):
        values = request.form.getlist(name)
        if len(values) == 1:
            values = values[0].replace(",", " ").split()
        return [value.strip() for value in values if value.strip().isdigit()]

    def form_time(name, default):
        value = request.form.get(name, "").strip()
        return value[:5] if value else default

    def handle_levels_post(config_data, guild_id):
        action = request.form.get("action", "")
        now_iso = deps["utc_now_iso"]()
        if action == "save_levels":
            announce = request.form.get("announce", "current")
            if announce not in ANNOUNCE_MODES:
                return back("levels.manage", guild_id, "Choose where level-up messages go.", True)
            channel = request.form.get("announce_channel", "").strip()
            if announce == "channel" and not channel.isdigit():
                return back("levels.manage", guild_id, "Choose the channel for level-up messages.", True)
            try:
                rate = float(request.form.get("xp_rate", "1") or 1)
            except ValueError:
                return back("levels.manage", guild_id, "The XP rate must be a number.", True)
            if not 0.1 <= rate <= 5:
                return back("levels.manage", guild_id, "The XP rate must be between 0.1 and 5.", True)
            rank_card = request.form.get("rank_card", "image")
            voice_text = request.form.get("voice_xp_per_minute", "").strip() or "5"
            if not voice_text.isdigit() or not 1 <= int(voice_text) <= VOICE_XP_MAX:
                return back("levels.manage", guild_id, f"Voice XP per minute must be a whole number from 1 to {VOICE_XP_MAX}.", True)
            save_level_settings(config_data, guild_id, {
                "voice_xp": checkbox("voice_xp"),
                "voice_xp_per_minute": int(voice_text),
                "rank_card": rank_card if rank_card in RANK_CARD_STYLES else "image",
                "announce": announce,
                "announce_channel": channel or None,
                "xp_rate": round(rate, 2),
                "no_xp_channels": form_ids("no_xp_channels"),
                "no_xp_roles": form_ids("no_xp_roles"),
                "message": request.form.get("message", "").strip()[:MAX_MESSAGE_LENGTH],
            })
            audit(guild_id, "dashboard_save_levels", "Level settings saved.")
            return back("levels.manage", guild_id, "Level settings saved.")
        if action == "save_rewards":
            rewards = []
            levels_seen = set()
            for index in range(1, REWARD_ROWS + 1):
                level_text = request.form.get(f"reward_level_{index}", "").strip()
                role_id = request.form.get(f"reward_role_{index}", "").strip()
                if not level_text and not role_id:
                    continue
                if not level_text.isdigit() or not role_id.isdigit() or not 1 <= int(level_text) <= MAX_LEVEL:
                    return back("levels.manage", guild_id, f"Level role row {index} needs a level (1-{MAX_LEVEL}) and a role.", True)
                rewards.append({"level": int(level_text), "role_id": role_id})
                levels_seen.add(int(level_text))
            if len({reward["role_id"] for reward in rewards}) != len(rewards):
                return back("levels.manage", guild_id, "Each role can only be given at one level.", True)
            updates = {
                "role_rewards": clean_role_rewards(rewards),
                "stack_rewards": request.form.get("stack_rewards", "1") == "1",
                "restore_roles_on_rejoin": checkbox("restore_roles_on_rejoin"),
            }
            message = f"Level roles saved ({len(rewards)} role{'s' if len(rewards) != 1 else ''})."
            if checkbox("also_sync"):
                updates["role_sync_requested"] = now_iso
                updates["role_sync_take"] = False
                message += " Sana will check everyone's roles within 5 minutes."
            save_level_settings(config_data, guild_id, updates)
            audit(guild_id, "dashboard_save_level_roles", message)
            return back("levels.manage", guild_id, message)
        if action == "save_multipliers":
            multipliers = []
            for index in range(1, MULTIPLIER_ROWS + 1):
                role_id = request.form.get(f"multiplier_role_{index}", "").strip()
                value_text = request.form.get(f"multiplier_value_{index}", "").strip()
                if not role_id and not value_text:
                    continue
                try:
                    value = float(value_text)
                except ValueError:
                    value = 0
                if not role_id.isdigit() or not 1.0 < value <= MAX_ROLE_MULTIPLIER:
                    return back("levels.manage", guild_id,
                                f"XP bonus row {index} needs a role and a bonus above 1 and up to {MAX_ROLE_MULTIPLIER:g}.", True)
                multipliers.append({"role_id": role_id, "multiplier": value})
            if len({item["role_id"] for item in multipliers}) != len(multipliers):
                return back("levels.manage", guild_id, "Each role can only have one XP bonus.", True)
            save_level_settings(config_data, guild_id, {"role_multipliers": clean_role_multipliers(multipliers)})
            message = f"XP bonuses saved ({len(multipliers)} role{'s' if len(multipliers) != 1 else ''})."
            audit(guild_id, "dashboard_save_xp_bonuses", message)
            return back("levels.manage", guild_id, message)
        if action == "change_xp":
            mode = request.form.get("change", "")
            amount_text = request.form.get("amount", "").strip()
            if mode not in XP_CHANGE_MODES:
                return back("levels.manage", guild_id, "Choose how to change the XP.", True)
            if not amount_text.isdigit():
                return back("levels.manage", guild_id, "The amount must be a whole number of 0 or more.", True)
            amount = int(amount_text)
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                found, problem = find_level_member(connection, guild_id, request.form.get("member", ""))
                if not found:
                    return back("levels.manage", guild_id, problem, True)
                actor_id, actor_name = deps["web_actor"]()
                try:
                    result = change_member_xp(connection, guild_id, found["user_id"], found.get("username") or "",
                                              mode, amount, now_iso, actor_id=actor_id, actor_name=actor_name,
                                              source="website")
                except ValueError as error:
                    return back("levels.manage", guild_id, str(error), True)
            name = result["username"] or found["user_id"]
            message = (f"{describe_xp_change(mode, amount).capitalize()} for {name}: now level {result['level']} "
                       f"with {result['xp']:,} XP (was level {result['old_level']}, {result['old_xp']:,} XP).")
            if result["level"] != result["old_level"]:
                settings = level_settings((config_data.get("guilds") or {}).get(guild_id) or {})
                changed, role_error = update_member_roles(guild_id, found["user_id"], result["level"], settings,
                                                          result["level"] < result["old_level"])
                if changed:
                    message += f" {changed} level role{'s' if changed != 1 else ''} updated."
                if role_error:
                    message += f" Level roles were not updated ({role_error})."
            audit(guild_id, "dashboard_change_xp", message)
            return back("levels.manage", guild_id, message)
        if action == "undo_xp_change":
            change_id = request.form.get("change_id", "").strip()
            if not change_id.isdigit():
                return back("levels.manage", guild_id, "Choose an XP change to undo.", True)
            _, actor_name = deps["web_actor"]()
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                try:
                    result = undo_xp_change(connection, guild_id, int(change_id), actor_name, now_iso)
                except ValueError as error:
                    return back("levels.manage", guild_id, str(error), True)
            name = result["username"] or result["user_id"]
            message = (f"Undid \"{result['description']}\" for {name}: now level {result['level']} with {result['xp']:,} XP "
                       f"(was level {result['old_level']}, {result['old_xp']:,} XP).")
            if result["level"] != result["old_level"]:
                settings = level_settings((config_data.get("guilds") or {}).get(guild_id) or {})
                changed, role_error = update_member_roles(guild_id, result["user_id"], result["level"], settings,
                                                          result["level"] < result["old_level"])
                if changed:
                    message += f" {changed} level role{'s' if changed != 1 else ''} updated."
                if role_error:
                    message += f" Level roles were not updated ({role_error})."
            audit(guild_id, "dashboard_undo_xp_change", message)
            return back("levels.manage", guild_id, message)
        if action == "save_card":
            color = clean_color(request.form.get("card_color", ""))
            if not color:
                return back("levels.manage", guild_id, "Choose a colour for the rank card.", True)
            upload = request.files.get("card_background")
            background = None
            if upload and upload.filename:
                try:
                    background = prepare_card_background(upload.read(CARD_BACKGROUND_MAX_BYTES + 1))
                except ValueError as error:
                    return back("levels.manage", guild_id, str(error), True)
            save_level_settings(config_data, guild_id, {
                "card_color": color,
                "member_card_colors": checkbox("member_card_colors"),
            })
            message = "Rank card saved."
            if background is not None or checkbox("remove_background"):
                with deps["database"]() as connection:
                    ensure_levels_schema(connection)
                    save_card_background(connection, guild_id, background, now_iso)
                message = "Rank card saved with the new background." if background is not None else "Rank card saved without a background."
            audit(guild_id, "dashboard_save_rank_card", message)
            return back("levels.manage", guild_id, message)
        if action == "save_seasons":
            length = request.form.get("season_length", "off")
            if length not in SEASON_LENGTHS:
                return back("levels.manage", guild_id, "Choose how long a season lasts.", True)
            guild_config = (config_data.get("guilds") or {}).get(guild_id) or {}
            previous = level_settings(guild_config)
            updates = {
                "season_length": length,
                "season_channel": request.form.get("season_channel", "").strip() or None,
                "season_take_roles": checkbox("season_take_roles"),
                "season_message": request.form.get("season_message", "").strip()[:MAX_MESSAGE_LENGTH],
            }
            if length != "off" and previous["season_length"] == "off":
                updates["season_started"] = guild_today(guild_config)
            save_level_settings(config_data, guild_id, updates)
            message = "Season settings saved." if length == "off" else f"Season settings saved. Seasons now last {'a month' if length == 'monthly' else 'a quarter'}."
            audit(guild_id, "dashboard_save_seasons", message)
            return back("levels.manage", guild_id, message)
        if action == "end_season":
            if not checkbox("confirm_end_season"):
                return back("levels.manage", guild_id, "Tick the box to confirm ending the season.", True)
            guild_config = (config_data.get("guilds") or {}).get(guild_id) or {}
            settings = level_settings(guild_config)
            today = date.fromisoformat(guild_today(guild_config))
            _, actor_name = deps["web_actor"]()
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                started_on = current_season_start(connection, guild_id, settings, today)
                summary = end_season(connection, guild_id, season_name(started_on, today, "manual"), started_on, today,
                                     now_iso, ended_by=actor_name or "website")
            message = (f"{summary['name']} ended. Its final leaderboard ({summary['members']:,} member(s) with XP) is saved, "
                       "and everyone's XP starts again from 0.")
            follow_ups = []
            if settings["season_channel"]:
                follow_ups.append("post the final standings")
            if settings["season_take_roles"] and settings["role_rewards"]:
                follow_ups.append("take away level roles")
            if follow_ups:
                message += " Sana will " + " and ".join(follow_ups) + " within 5 minutes."
            audit(guild_id, "dashboard_end_season", message)
            return back("levels.manage", guild_id, message)
        if action == "undo_season":
            season_id = request.form.get("season_id", "").strip()
            if not season_id.isdigit():
                return back("levels.manage", guild_id, "Choose a season to undo.", True)
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                try:
                    count = undo_season(connection, guild_id, int(season_id), now_iso)
                except ValueError as error:
                    return back("levels.manage", guild_id, str(error), True)
            message = f"Season end undone: {count:,} member(s) got their XP back, on top of XP earned since."
            settings = level_settings((config_data.get("guilds") or {}).get(guild_id) or {})
            if settings["role_rewards"]:
                save_level_settings(config_data, guild_id, {"role_sync_requested": now_iso, "role_sync_take": False})
                message += " Sana will give back level roles within 5 minutes."
            audit(guild_id, "dashboard_undo_season", message)
            return back("levels.manage", guild_id, message)
        if action == "undo_import":
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                count, taken = undo_import(connection, guild_id, now_iso)
            if not count:
                return back("levels.manage", guild_id, "Nobody has imported XP.", True)
            message = f"MEE6 import undone: took {taken:,} imported XP away from {count:,} member(s). XP earned with Sana is kept."
            settings = level_settings((config_data.get("guilds") or {}).get(guild_id) or {})
            if settings["role_rewards"]:
                save_level_settings(config_data, guild_id, {"role_sync_requested": now_iso, "role_sync_take": True})
                message += " Sana will take away level roles members no longer have the level for within 5 minutes."
            audit(guild_id, "dashboard_undo_mee6_import", message)
            return back("levels.manage", guild_id, message)
        if action == "save_motw":
            day = request.form.get("motw_day", "monday")
            if day not in WEEKDAYS:
                return back("levels.manage", guild_id, "Choose a day of the week.", True)
            save_level_settings(config_data, guild_id, {
                "motw_channel": request.form.get("motw_channel", "").strip() or None,
                "motw_day": day,
                "motw_time": form_time("motw_time", "12:00"),
                "motw_role": request.form.get("motw_role", "").strip() or None,
                "motw_no_repeat": checkbox("motw_no_repeat"),
                "motw_message": request.form.get("motw_message", "").strip()[:MAX_MESSAGE_LENGTH],
            })
            audit(guild_id, "dashboard_save_member_of_week", "Member of the week settings saved.")
            return back("levels.manage", guild_id, "Member of the week settings saved.")
        if action == "save_anniversaries":
            save_level_settings(config_data, guild_id, {
                "anniversary_channel": request.form.get("anniversary_channel", "").strip() or None,
                "anniversary_time": form_time("anniversary_time", "12:00"),
                "anniversary_message": request.form.get("anniversary_message", "").strip()[:MAX_MESSAGE_LENGTH],
            })
            audit(guild_id, "dashboard_save_anniversaries", "Anniversary settings saved.")
            return back("levels.manage", guild_id, "Anniversary settings saved.")
        if action in {"fetch_mee6", "upload_mee6"}:
            try:
                if action == "fetch_mee6":
                    pages = deps["fetch_mee6"](guild_id)
                    source = "the MEE6 leaderboard"
                else:
                    upload = request.files.get("mee6_file")
                    if not upload or not upload.filename:
                        return back("levels.manage", guild_id, "Choose the saved MEE6 file to upload.", True)
                    raw = upload.read(MAX_UPLOAD_BYTES + 1)
                    if len(raw) > MAX_UPLOAD_BYTES:
                        return back("levels.manage", guild_id, "That file is too big to be a MEE6 leaderboard.", True)
                    try:
                        pages = json.loads(raw.decode("utf-8-sig"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        raise LevelImportError("That file is not MEE6 leaderboard data. Save the page exactly as your browser shows it (it starts with {).")
                    source = f"the uploaded file {upload.filename[:80]}"
                players, rewards = parse_mee6_pages(pages)
            except LevelImportError as error:
                return back("levels.manage", guild_id, str(error), True)
            if not players:
                return back("levels.manage", guild_id, "MEE6 has nobody on this server's leaderboard.", True)
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                stage_import(connection, guild_id, source, players, rewards, now_iso)
            return back("levels.manage", guild_id, f"Read {len(players):,} members. Check the preview, then confirm the import.")
        if action == "discard_import":
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                discard_staged_import(connection, guild_id)
            return back("levels.manage", guild_id, "Import discarded.")
        if action == "confirm_import":
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                staged = staged_import(connection, guild_id)
                if not staged:
                    return back("levels.manage", guild_id, "There is nothing waiting to be imported.", True)
                added, updated = apply_import(connection, guild_id, staged["players"], now_iso)
                discard_staged_import(connection, guild_id)
            message = f"Imported {added + updated:,} members ({added:,} new, {updated:,} updated)."
            if staged["role_rewards"] and checkbox("use_rewards"):
                save_level_settings(config_data, guild_id, {
                    "role_rewards": staged["role_rewards"],
                    "role_sync_requested": now_iso,
                    "role_sync_take": False,
                })
                message += f" {len(staged['role_rewards'])} level role(s) set up; Sana will add any missing ones within 5 minutes."
            audit(guild_id, "dashboard_import_mee6_levels", message)
            return back("levels.manage", guild_id, message)
        if action == "reset":
            if not checkbox("confirm_reset"):
                return back("levels.manage", guild_id, "Tick the box to confirm the reset.", True)
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                reset_levels(connection, guild_id)
            audit(guild_id, "dashboard_reset_levels", "All XP, levels, streaks and history deleted.")
            return back("levels.manage", guild_id, "All XP, levels, streaks and history for this server were deleted.")
        return back("levels.manage", guild_id, "Unknown action.", True)

    @bp.route("/admin/levels", methods=["GET", "POST"])
    def manage():
        login_response = deps["require_admin_login"]("admin")
        if login_response:
            return login_response
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="admin")
        guild_id = pick_guild(options)
        if not guild_id:
            return no_servers("Levels & Activity")
        if request.method == "POST":
            deps["require_csrf_token"]()
            return handle_levels_post(config_data, guild_id)
        guild_config = (config_data.get("guilds") or {}).get(guild_id) or {}
        settings = level_settings(guild_config)
        features = features_of(guild_config)
        channels, roles, discord_error, role_overall_problem, role_problem_map = discord_lists(guild_id)
        role_ids = {role["id"] for role in roles}
        reward_rows = [dict(reward, missing=bool(roles) and reward["role_id"] not in role_ids) for reward in settings["role_rewards"]]
        blank_rows = max(0, min(REWARD_ROWS, len(reward_rows) + 3) - len(reward_rows))
        reward_rows += [{"level": "", "role_id": "", "missing": False} for _ in range(blank_rows)]
        multiplier_rows = list(settings["role_multipliers"])[:MULTIPLIER_ROWS]
        multiplier_rows += [{"role_id": "", "multiplier": ""}
                            for _ in range(max(0, min(MULTIPLIER_ROWS, len(multiplier_rows) + 3) - len(multiplier_rows)))]
        with deps["database"]() as connection:
            ensure_levels_schema(connection)
            staged = staged_import(connection, guild_id)
            top = xp_leaderboard(connection, guild_id)
            member_total = xp_member_count(connection, guild_id)
            history = member_of_week_history(connection, guild_id, 8)
            imported_count = int(connection.execute(
                "SELECT COUNT(*) FROM level_members WHERE guild_id = ? AND imported_xp > 0", (guild_id,),
            ).fetchone()[0])
            xp_changes = recent_xp_changes(connection, guild_id)
            has_background = card_background(connection, guild_id) is not None
            seasons = season_list(connection, guild_id, include_undone=True)
            for season in seasons:
                winner = season_results(connection, guild_id, season["id"], 1)
                season["winner"] = (winner[0]["username"] or winner[0]["user_id"]) if winner else ""
            today = date.fromisoformat(guild_today(guild_config))
            season_started = current_season_start(connection, guild_id, settings, today)
        undoable_season_id = next((season["id"] for season in seasons if not season["undone_at"]), None)
        next_season_end = ""
        if settings["season_length"] in ("monthly", "quarterly"):
            months = 1 if settings["season_length"] == "monthly" else 3
            start = date(today.year, today.month, 1) if months == 1 else date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
            month_index = start.month - 1 + months
            next_season_end = date(start.year + month_index // 12, month_index % 12 + 1, 1).isoformat()
        return deps["admin_tool_shell"](
            "Levels & Activity",
            "XP and levels, voice XP, level roles, the rank card, seasons, activity streaks, member of the week, server anniversaries and the MEE6 import.",
            LEVELS_BODY,
            announce_options=[
                ("current", "Where they're chatting", "In the channel where the member sent the message that levelled them up."),
                ("channel", "One channel", "Every level-up goes to a channel you choose."),
                ("dm", "Direct message", "Only the member sees it."),
                ("off", "Don't announce", "Members still level up and get level roles, quietly."),
            ],
            guild_name=next((item["name"] for item in options if str(item["id"]) == guild_id), ""),
            background_max_mb=CARD_BACKGROUND_MAX_BYTES // (1024 * 1024),
            card_preview_url=url_for("levels.card_preview", key=admin_key, guild_id=guild_id, v=settings["card_color"].lstrip("#")),
            has_background=has_background,
            next_season_end=next_season_end,
            season_labels=[("off", "Forever (no seasons)"), ("monthly", "A month"), ("quarterly", "A quarter (3 months)")],
            season_started=season_started.isoformat(),
            seasons=seasons,
            undoable_season_id=undoable_season_id,
            voice_xp_max=VOICE_XP_MAX,
            xp_changes=xp_changes,
            channels=channels,
            discord_error=discord_error,
            guild_id=guild_id,
            guild_options=options,
            imported_count=imported_count,
            max_level=MAX_LEVEL,
            max_message=MAX_MESSAGE_LENGTH,
            max_multiplier=MAX_ROLE_MULTIPLIER,
            max_xp_change=MAX_XP_CHANGE,
            multiplier_rows=multiplier_rows,
            role_overall_problem=role_overall_problem if settings["role_rewards"] or settings["motw_role"] else "",
            role_problem_map=role_problem_map,
            mee6_url=f"https://mee6.xyz/api/plugins/levels/leaderboard/{guild_id}?page=0&limit=1000",
            member_search_url=url_for("levels.member_search", key=admin_key, guild_id=guild_id),
            member_total=member_total,
            motw_history=history,
            public_url=deps["public_url"]() + url_for("levels.public_board", guild_id=guild_id),
            reward_rows=reward_rows,
            roles=roles,
            service_status=[{"label": SERVICE_LABELS[key], "enabled": features.get(key)} for key in LEVEL_SERVICES],
            settings=settings,
            staged=staged,
            timezone=guild_config.get("timezone") or "UTC",
            top=top,
            weekdays=WEEKDAYS,
        )

    @bp.route("/admin/levels/members")
    def member_search():
        """Members for the "Change a member's XP" search box."""
        login_response = deps["require_admin_login"]("admin")
        if login_response:
            return login_response
        guild_id = pick_guild(deps["guild_options"](deps["load_config"](), minimum_role="admin"))
        if not guild_id:
            abort(404)
        with deps["database"]() as connection:
            ensure_levels_schema(connection)
            members = search_level_members(connection, guild_id, request.args.get("q", "")[:100])
        response = jsonify({"members": members})
        response.headers["Cache-Control"] = "no-store"
        return response

    @bp.route("/admin/levels/card-preview")
    def card_preview():
        """A sample rank card with this server's colour and background."""
        login_response = deps["require_admin_login"]("admin")
        if login_response:
            return login_response
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="admin")
        guild_id = pick_guild(options)
        if not guild_id:
            abort(404)
        settings = level_settings((config_data.get("guilds") or {}).get(guild_id) or {})
        with deps["database"]() as connection:
            ensure_levels_schema(connection)
            background = card_background(connection, guild_id)
        level, into, needed = level_progress(23_456)
        picture = render_rank_card("Sample member", level, into, needed, 3, 23_456, 12, None, settings["card_color"],
                                   background, 754 if settings["voice_xp"] else None)
        response = Response(picture, mimetype="image/png")
        response.headers["Cache-Control"] = "no-store"
        return response

    # -- public pages ------------------------------------------------------

    def public_servers(config_data):
        """Servers whose leaderboard anyone may see (no key needed)."""
        servers = []
        for guild_id, guild_config in (config_data.get("guilds") or {}).items():
            if guild_config.get("bot_access_disabled") or not guild_config.get("public_stats_enabled", True):
                continue
            features = features_of(guild_config)
            if any(features.get(key) for key in ("levels", "activity_streaks", "member_of_week")):
                name = guild_config.get("brand_name") or guild_config.get("guild_name") or f"Discord {guild_id}"
                servers.append({"id": str(guild_id), "name": name})
        return sorted(servers, key=lambda item: item["name"].casefold())

    @bp.route("/levels")
    def public_index():
        config_data = deps["load_config"]()
        return render_template_string(PUBLIC_INDEX_HTML, servers=public_servers(config_data))

    @bp.route("/api/levels/<guild_id>")
    def public_api(guild_id):
        """The top of a public XP leaderboard as JSON (for custom pages)."""
        config_data = deps["load_config"]()
        option = next((item for item in public_servers(config_data) if str(item["id"]) == guild_id), None)
        if option is None:
            abort(404)
        features = features_of((config_data.get("guilds") or {}).get(guild_id) or {})
        try:
            limit = max(1, min(100, int(request.args.get("limit", "25"))))
        except ValueError:
            limit = 25
        rows = []
        if features.get("levels"):
            with deps["database"]() as connection:
                ensure_levels_schema(connection)
                rows = xp_leaderboard(connection, guild_id, limit, 0)
        return jsonify({
            "id": guild_id,
            "name": option["name"],
            "leaderboard": [
                {key: row[key] for key in ("rank", "username", "level", "xp", "message_count")}
                for row in rows
            ],
        })

    @bp.route("/levels/<guild_id>")
    def public_board(guild_id):
        config_data = deps["load_config"]()
        # A server can have its own address, such as /levels/my-server.
        guild_id = guild_for_slug(config_data, guild_id) or guild_id
        servers = public_servers(config_data)
        option = next((item for item in servers if str(item["id"]) == guild_id), None)
        if option is None:
            abort(404)
        guild_config = (config_data.get("guilds") or {}).get(guild_id) or {}
        features = features_of(guild_config)
        try:
            page = max(1, int(request.args.get("page", "1")))
        except ValueError:
            page = 1
        rows, current, best, motw, total = [], [], [], [], 0
        seasons, season, season_rows = [], None, []
        with deps["database"]() as connection:
            ensure_levels_schema(connection)
            if features.get("levels"):
                total = xp_member_count(connection, guild_id)
                total_pages = max(1, -(-total // PUBLIC_PAGE_SIZE))
                page = min(page, total_pages)
                rows = xp_leaderboard(connection, guild_id, PUBLIC_PAGE_SIZE, (page - 1) * PUBLIC_PAGE_SIZE)
                seasons = season_list(connection, guild_id)
                wanted = request.args.get("season", "")
                season = next((item for item in seasons if str(item["id"]) == wanted), None)
                if season is not None:
                    season_rows = season_results(connection, guild_id, season["id"], PUBLIC_PAGE_SIZE)
                    for row in season_rows:
                        row["voice_text"] = format_minutes(row["voice_minutes"])
            if features.get("activity_streaks"):
                current, best = streak_leaderboards(connection, guild_id, guild_today(guild_config))
            if features.get("member_of_week"):
                motw = member_of_week_history(connection, guild_id, 5)
        return render_template_string(
            PUBLIC_LEVELS_HTML,
            season=season,
            season_rows=season_rows,
            seasons=seasons,
            show_voice=any(int(row["voice_minutes"]) for row in season_rows),
            best_streaks=best,
            current_streaks=current,
            guild_id=guild_id,
            guild_name=option["name"],
            invite_url=guild_config.get("leaderboard_invite") or "",
            motw=motw,
            other_servers=[item for item in servers if str(item["id"]) != guild_id][:8],
            page=page,
            rows=rows,
            show_streaks=bool(features.get("activity_streaks")),
            show_xp=bool(features.get("levels")),
            total_pages=max(1, -(-total // PUBLIC_PAGE_SIZE)),
        )

    return bp


def default_fetch_mee6(guild_id):
    return fetch_mee6_leaderboard(guild_id)
