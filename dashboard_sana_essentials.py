"""The hub's Essentials pages: Welcome & Goodbye, Welcome Channel, Reaction
Roles, Moderator, Levels, Achievements, Starboards, Honeypot and Member of the
Week. dashboard_sana_hub.py adds them to its blueprint, so they share its
sign-in, server choice and layout. Rules and storage are in sana_essentials.py.

Reaction Roles, Levels and Member of the Week already have full settings pages;
here they get an on/off switch, a summary and a link.
"""

import io

from flask import abort, request, send_file, url_for

from dashboard_bot_access import base_permissions, configured_channels, has, label
from levels import ensure_levels_schema, features_of, level_settings, member_of_week_history, xp_leaderboard, xp_member_count
from reaction_roles import ensure_reaction_role_schema
from sana_essentials import (
    ACHIEVEMENT_DEFAULTS,
    ANNOUNCE,
    HONEYPOT_ACTIONS,
    HONEYPOT_WARNING,
    IMAGE_MAX_BYTES,
    IMAGE_SIZES,
    MAX_ACHIEVEMENTS,
    MAX_LINKS,
    MAX_PUNISHMENTS,
    MAX_SECTIONS,
    MAX_STARBOARDS,
    MAX_TIERS,
    METRICS,
    PUNISHMENTS,
    RULE_ACTIONS,
    RULES,
    STARBOARD_DEFAULTS,
    STYLES,
    THEMES,
    achievement_settings,
    add_starters,
    clean_achievement,
    clean_achievement_settings,
    clean_honeypot,
    clean_moderator,
    clean_starboard,
    clean_welcome,
    clean_welcome_page,
    clear_infractions,
    delete_achievement,
    digits,
    forget_welcome_post,
    honeypot_settings,
    list_achievements,
    list_infractions,
    load_image,
    moderator_settings,
    prepare_image,
    render_banner,
    render_welcome_card,
    request_welcome_post,
    reset_achievements,
    save_achievement,
    save_image,
    set_achievement_enabled,
    starboards,
    unlock_counts,
    welcome_page_settings,
    welcome_post,
    welcome_settings,
)
from sana_hub import fill_variables
from sana_services import SERVICE_LABELS

ESSENTIALS_TABS = (
    ("sana_hub.welcome", "Welcome & Goodbye"),
    ("sana_hub.welcome_channel", "Welcome Channel"),
    ("sana_hub.reaction_roles", "Reaction Roles"),
    ("sana_hub.moderator", "Moderator"),
    ("sana_hub.levels", "Levels"),
    ("sana_hub.achievements", "Achievements"),
    ("sana_hub.starboards", "Starboards"),
    ("sana_hub.honeypot", "Honeypot"),
    ("sana_hub.member_of_week", "Member of the Week"),
)

# Shared pieces every Essentials page can use.
PIECES = """
{% macro switch(note='') %}
<section class="panel"><div class="hub-row" style="border:0;padding:0">
    <div><h2>{{ service_label }}: {{ 'on' if service_on else 'off' }}</h2>{% if note %}<p class="hub-help">{{ note }}</p>{% endif %}</div>
    <div class="hub-actions"><form method="post">{{ hidden('switch') }}<input type="hidden" name="enabled" value="{{ 0 if service_on else 1 }}"><button type="submit" {% if service_on %}class="secondary"{% endif %}>Turn {{ 'off' if service_on else 'on' }}</button></form></div>
</div>
{% if missing %}<p class="bad">Sana's role is missing: {{ missing|join(', ') }}. Add {{ 'it' if missing|length == 1 else 'them' }} in Discord, under Server Settings, Roles.</p>{% endif %}
</section>
{% endmacro %}
{% macro channel_select(name, value, label, help='', empty='Choose a channel', extra='') %}
<label>{{ label }} <select name="{{ name }}"><option value="">{{ empty }}</option>{{ extra|safe }}
    {% for channel in channels %}<option value="{{ channel.id }}" {% if value|string == channel.id %}selected{% endif %}>#{{ channel.name }}</option>{% endfor %}
    {% if value and value != 'new' and value|string not in channels|map(attribute='id')|list %}<option value="{{ value }}" selected>Current channel ({{ value }})</option>{% endif %}
</select>{% if help %}<span class="hub-help">{{ help }}</span>{% endif %}</label>
{% endmacro %}
{% macro role_select(name, value, label) %}
<label>{{ label }} <select name="{{ name }}"><option value="">None</option>
    {% for role in roles %}<option value="{{ role.id }}" {% if value|string == role.id %}selected{% endif %} {% if role.problem and value|string != role.id %}disabled{% endif %}>{{ role.name }}{% if role.problem %} ({{ role.problem }}){% endif %}</option>{% endfor %}
</select></label>
{% endmacro %}
{% macro picks(name, rows, chosen, title, help='', mark='', check=False) %}
<fieldset class="hub-plain"><legend>{{ title }}</legend>{% if help %}<p class="hub-help">{{ help }}</p>{% endif %}
    <div class="hub-picks">{% for row in rows %}{% set stuck = check and row.problem and row.id not in chosen %}<label class="hub-check"><input type="checkbox" name="{{ name }}" value="{{ row.id }}" {% if row.id in chosen %}checked{% endif %} {% if stuck %}disabled{% endif %}> {{ mark }}{{ row.name }}{% if check and row.problem %} ({{ row.problem }}){% endif %}</label>{% else %}<span class="muted">Nothing to show.</span>{% endfor %}</div></fieldset>
{% endmacro %}
{% macro tick(name, on, text) %}<label class="hub-check wide"><input type="checkbox" name="{{ name }}" value="1" {% if on %}checked{% endif %}> {{ text }}</label>{% endmacro %}
"""

WELCOME_BODY = PIECES + """
{{ switch('Greets new members and says goodbye. Turn it on once the messages below look right.') }}
<form method="post" enctype="multipart/form-data">{{ hidden('save') }}
<p class="hub-help">In any text you can use {% for name in ('{user}', '{user_name}', '{server}', '{member_count}') %}<code>{{ name }}</code> {% endfor %}. <code>{user}</code> mentions the member.</p>
<section class="panel"><h2>Welcome message</h2><div class="hub-form">
    {{ tick('join_on', s.join_on, 'Post a message when someone joins') }}
    {{ channel_select('join_channel', s.join_channel, 'Channel') }}
    <label>Style <select name="join_style">{% for key, text in styles.items() %}<option value="{{ key }}" {% if s.join_style == key %}selected{% endif %}>{{ text }}</option>{% endfor %}</select></label>
    <label>Embed title <input name="join_title" maxlength="200" value="{{ s.join_title }}"></label>
    <label>Embed colour <input type="color" name="join_color" value="{{ s.join_color }}"></label>
    <label class="wide">Message <textarea name="join_text" rows="3" maxlength="1800">{{ s.join_text }}</textarea></label>
</div>
<h3>Welcome picture</h3><div class="hub-form">
    {{ tick('card_on', s.card_on, "Add a picture with the member's avatar") }}
    <label>Title <input name="card_title" maxlength="50" value="{{ s.card_title }}"></label>
    <label>Subtitle <input name="card_subtitle" maxlength="50" value="{{ s.card_subtitle }}"></label>
    <label>Colours <select name="card_theme">{% for key, theme in themes.items() %}<option value="{{ key }}" {% if s.card_theme == key %}selected{% endif %}>{{ theme[0] }}</option>{% endfor %}</select></label>
    <label>Your own background <input type="file" name="image" accept="image/png,image/jpeg,image/webp"><span class="hub-help">Cut to 900 by 300.</span></label>
    {% if has_image %}{{ tick('remove_image', False, 'Remove the current background') }}{% endif %}
    <figure class="wide" style="margin:0"><img class="hub-banner" src="{{ url_for('sana_hub.essentials_preview', kind='welcome_card', guild_id=guild_id) }}" alt="The saved welcome picture, with your server's name in place of a member"><figcaption class="hub-help">As it was last saved.</figcaption></figure>
</div></section>
<section class="panel"><h2>Private message</h2><div class="hub-form">
    {{ tick('dm_on', s.dm_on, 'Also send new members a private message') }}
    <label class="wide">Message <textarea name="dm_text" rows="3" maxlength="1800">{{ s.dm_text }}</textarea></label></div></section>
<section class="panel"><h2>Roles for new members</h2>
    {{ picks('role_ids', roles, s.role_ids, 'Give these roles to everyone who joins', "Where members have to accept the rules first, Sana waits until they have.", check=True) }}</section>
<section class="panel"><h2>Goodbye message</h2><div class="hub-form">
    {{ tick('leave_on', s.leave_on, 'Post a message when someone leaves') }}
    {{ channel_select('leave_channel', s.leave_channel, 'Channel') }}
    <label class="wide">Message <textarea name="leave_text" rows="2" maxlength="1800">{{ s.leave_text }}</textarea></label></div></section>
<button type="submit">Save</button>
</form>
"""

WELCOME_CHANNEL_BODY = PIECES + """
<section class="panel"><h2>{{ 'Posted' if post.status == 'posted' else 'Waiting for Sana to post it' if post.status == 'waiting' else 'Not posted' if post.status == 'failed' else 'Not posted yet' }}</h2>
    <p>{% if post.status == 'failed' %}<span class="bad">{{ post.problem }}</span>{% elif post.status == 'posted' %}Publishing again replaces the message Sana posted before.{% elif post.status == 'waiting' %}This takes up to a minute. Reload the page to check.{% else %}Set up one message for the channel newcomers see first, then publish it to turn it on.{% endif %}</p>
    {% if post.status %}<form method="post" onsubmit="return confirm('Take the message out of the channel? What you wrote here stays.')">{{ hidden('take_down') }}<button type="submit" class="secondary">Turn off and remove it</button></form>{% endif %}</section>
<form method="post" enctype="multipart/form-data">{{ hidden('save') }}
<section class="panel"><h2>Channel and banner</h2><div class="hub-form">
    {{ channel_select('channel', s.channel, 'Channel', '', 'Choose a channel', '<option value="new">Make a new read-only #welcome</option>') }}
    {{ tick('banner_on', s.banner_on, 'Start with a banner') }}
    <label>Banner text <input name="banner_text" maxlength="40" value="{{ s.banner_text }}"></label>
    <label>Colours <select name="theme">{% for key, theme in themes.items() %}<option value="{{ key }}" {% if s.theme == key %}selected{% endif %}>{{ theme[0] }}</option>{% endfor %}</select></label>
    <label>Your own banner picture <input type="file" name="image" accept="image/png,image/jpeg,image/webp"><span class="hub-help">Cut to 1200 by 400. The text goes on top.</span></label>
    {% if has_image %}{{ tick('remove_image', False, 'Remove the current banner picture') }}{% endif %}
    <figure class="wide" style="margin:0"><img class="hub-banner" src="{{ url_for('sana_hub.essentials_preview', kind='welcome_banner', guild_id=guild_id) }}" alt="The saved banner"><figcaption class="hub-help">As it was last saved.</figcaption></figure>
</div></section>
<section class="panel"><h2>Sections</h2><p class="hub-help">Shown in this order. Leave a section empty to skip it. For example: a welcome, the rules, who the moderators are.</p>
    {% for number in range(max_sections) %}{% set part = s.sections[number] if number < s.sections|length else {} %}
    <div class="hub-step"><h3>Section {{ number + 1 }}</h3><label>Title <input name="section_title" maxlength="200" value="{{ part.title }}"></label>
        <label>Text <textarea name="section_text" rows="3" maxlength="1000">{{ part.text }}</textarea></label></div>{% endfor %}</section>
<section class="panel"><h2>Link buttons</h2><p class="hub-help">Your invite link, website or socials.</p>
    {% for number in range(max_links) %}{% set link = s.links[number] if number < s.links|length else {} %}
    <div class="hub-form"><label>Button {{ number + 1 }} name <input name="link_label" maxlength="80" value="{{ link.label }}"></label>
        <label>Link <input name="link_url" type="url" maxlength="512" value="{{ link.url }}" placeholder="https://"></label></div>{% endfor %}</section>
<div class="hub-actions"><button type="submit" name="publish" value="1">Save and publish</button><button type="submit" class="secondary">Save only</button></div>
</form>
"""

MODERATOR_BODY = PIECES + """
{{ switch('Runs the rules below and the /mod commands. Moderators and the server owner are never punished.') }}
<form method="post">{{ hidden('save') }}
<section class="panel"><h2>Automatic rules</h2>
    {% for key, rule in rules.items() %}
    <div class="hub-row"><div><strong>{{ rule[0] }}</strong><p class="hub-help">{{ rule[1] }}</p></div>
        <div class="hub-actions">{% if rule[2] %}<label>{{ rule[2] }} <input type="number" name="limit_{{ key }}" min="{{ rule[4] }}" max="{{ rule[5] }}" value="{{ s.limits[key] }}" style="width:6rem"></label>{% endif %}
        <label>What Sana does <select name="rule_{{ key }}">{% for action, text in rule_actions.items() %}<option value="{{ action }}" {% if s.rules[key] == action %}selected{% endif %}>{{ text }}</option>{% endfor %}</select></label></div></div>
    {% endfor %}
    <div class="hub-form">
        <label>Bad words <textarea name="words" rows="4">{{ s.words|join('\\n') }}</textarea><span class="hub-help">One on each line. Only whole words count; end one with * to also match longer words.</span></label>
        <label>Allowed sites <textarea name="allowed_sites" rows="4" placeholder="youtube.com">{{ s.allowed_sites|join('\\n') }}</textarea><span class="hub-help">One on each line, for the Links rule.</span></label>
        {{ tick('tell_member', s.tell_member, 'Post a short note telling the member which rule they broke') }}
    </div></section>
<section class="panel"><h2>Automatic punishments</h2>
    <p class="hub-help">Every warning counts, from a rule above or from /mod warn. If one warning reaches two of these, only the stricter one happens.</p>
    {% for number in range(max_punishments) %}{% set step = s.punishments[number] if number < s.punishments|length else {} %}
    <div class="hub-form hub-step">
        <label>Warnings <input type="number" name="punish_count" min="1" max="150" value="{{ step.count or 3 }}"></label>
        <label>Within hours <input type="number" name="punish_hours" min="1" max="8760" value="{{ step.hours or 24 }}"></label>
        <label>Then <select name="punish_action"><option value="">Nothing</option>{% for key, text in punishments.items() %}<option value="{{ key }}" {% if step.action == key %}selected{% endif %}>{{ text }}</option>{% endfor %}</select></label>
        <label>For minutes <input type="number" name="punish_minutes" min="1" value="{{ step.minutes or '' }}"><span class="hub-help">Empty: 1 hour for a time out, for good for a ban.</span></label></div>{% endfor %}</section>
<section class="panel"><h2>Where the rules don't apply</h2><div class="hub-form">
    {{ picks('exempt_channels', channels, s.exempt_channels, 'Channels', mark='#') }}
    {{ picks('exempt_roles', roles, s.exempt_roles, 'Roles', 'Moderators are always left out.') }}</div></section>
<button type="submit">Save</button></form>
<section class="panel"><h2>Latest warnings</h2>
    {% if infractions %}<table><thead><tr><th scope="col">Member</th><th scope="col">Why</th><th scope="col">By</th><th scope="col">When (UTC)</th><th scope="col">Clear</th></tr></thead><tbody>
    {% for row in infractions %}<tr><td>{{ row.username }}<br><span class="hub-help">{{ row.user_id }}</span></td><td>{{ row.reason }}</td><td>{{ row.moderator_name }}</td><td>{{ row.created_at[:16]|replace('T', ' ') }}</td>
        <td><form method="post" onsubmit="return confirm('Remove all of this member\\'s warnings?')">{{ hidden('clear') }}<input type="hidden" name="user_id" value="{{ row.user_id }}"><button type="submit" class="secondary" aria-label="Clear all warnings for {{ row.username }}">Clear all</button></form></td></tr>{% endfor %}</tbody></table>
    {% else %}<p class="muted">Nobody has a warning.</p>{% endif %}</section>
<section class="panel"><h2>Commands and logs</h2>
    <p>In Discord: {% for name in ('warn', 'timeout', 'untimeout', 'kick', 'ban', 'unban', 'warnings', 'clearwarnings', 'purge', 'slowmode', 'user', 'role', 'server') %}<code>/mod {{ name }}</code> {% endfor %}</p>
    <p class="hub-help">Each command needs the matching Discord permission, such as Kick Members for /mod kick. If the same thing was already done to a member, Sana asks first.</p>
    <div class="hub-actions"><a class="button secondary" href="{{ url_for('mod_actions.manage', guild_id=guild_id) }}">Mod Actions</a><a class="button secondary" href="{{ url_for('event_log.manage', guild_id=guild_id) }}">Event Log</a></div></section>
"""

STARBOARDS_BODY = PIECES + """
{{ switch('Messages with enough reactions are shown again in a channel of their own.') }}
<section class="panel"><h2>Your starboards</h2>
    {% for board in boards %}<div class="hub-row"><div><strong>{{ board.name }}</strong> <span class="hub-tag">{{ 'On' if board.enabled else 'Off' }}</span>
        <p class="hub-help">{{ board.threshold }} of {{ board.emojis|join(' ') or 'any emoji' }}, posted in #{{ channel_names.get(board.channel, board.channel) }}</p></div>
        <div class="hub-actions"><a class="button secondary" href="{{ url_for('sana_hub.starboards', guild_id=guild_id, edit=board.id) }}">Edit</a>
        <form method="post">{{ hidden('toggle') }}<input type="hidden" name="board_id" value="{{ board.id }}"><button type="submit" class="secondary">Turn {{ 'off' if board.enabled else 'on' }}</button></form>
        <form method="post" onsubmit="return confirm('Delete this starboard? Messages already posted stay in the channel.')">{{ hidden('delete') }}<input type="hidden" name="board_id" value="{{ board.id }}"><button type="submit" class="danger" aria-label="Delete {{ board.name }}">Delete</button></form></div></div>
    {% else %}<p class="muted">No starboards yet. Make the first one below.</p>{% endfor %}</section>
{% if s.id or boards|length < max_boards %}
<section class="panel"><h2>{{ 'Edit ' + s.name if s.id else 'New starboard' }}</h2>
<form method="post">{{ hidden('save') }}<input type="hidden" name="board_id" value="{{ s.id or '' }}"><div class="hub-form">
    <label>Name <input name="name" maxlength="60" required value="{{ s.name }}"></label>
    {{ channel_select('channel', s.channel, 'Post in') }}
    <label>Emoji <input name="emojis" maxlength="600" value="{{ s.emojis|join(' ') }}"><span class="hub-help">Up to 10, with spaces between. Empty counts any emoji.{% if emojis %} Custom ones are written like {{ emojis[0].code }}.{% endif %}</span></label>
    <label>Reactions needed <input type="number" name="threshold" min="1" max="1000" value="{{ s.threshold }}"><span class="hub-help">Each member counts once.</span></label>
    <label>Colour <input type="color" name="color" value="{{ s.color }}"></label>
    <label>Oldest message, in days <input type="number" name="max_age_days" min="0" max="3650" value="{{ s.max_age_days }}"><span class="hub-help">0 means any age.</span></label>
    {{ tick('self_star', s.self_star, "Count members' reactions to their own messages") }}
    {{ tick('bot_messages', s.bot_messages, 'Include messages from bots') }}
    {{ tick('remove_below', s.remove_below, 'Remove the post if it drops below the number needed') }}
    {{ tick('remove_deleted', s.remove_deleted, 'Remove the post if the original message is deleted') }}
    {{ picks('only_channels', channels, s.only_channels, 'Only from these channels', "Tick none for every channel everyone can see. Private channels only count if you tick them.", '#') }}
    {{ picks('skip_channels', channels, s.skip_channels, 'Never from these channels', mark='#') }}
    {{ picks('role_ids', roles, s.role_ids, 'Only count reactions from these roles', 'Tick none to count everyone.') }}
    </div><div class="hub-actions"><button type="submit">Save</button>{% if s.id %}<a class="button secondary" href="{{ url_for('sana_hub.starboards', guild_id=guild_id) }}">Cancel</a>{% endif %}</div></form></section>
{% else %}<p class="hub-help">This server has all {{ max_boards }} starboards it can have.</p>{% endif %}
"""

ACHIEVEMENTS_BODY = PIECES + """
{{ switch('Counting starts when you turn this on. Members see theirs with /achievements.') }}
<section class="panel"><h2>This server's achievements</h2>
    {% for item in items %}<div class="hub-row"><div><strong>{{ item.definition.emoji }} {{ item.name }}</strong> <span class="hub-tag">{{ 'On' if item.enabled else 'Off' }}</span>
        <p class="hub-help">{{ metrics[item.definition.metric][0] }}{% if item.definition.metric not in one_time %}: {% for tier in item.definition.tiers %}{{ '{:,}'.format(tier.goal) }}{% if tier.name %} ({{ tier.name }}){% endif %}{{ ', ' if not loop.last }}{% endfor %}{% endif %}. Unlocked by {{ unlocked.get(item.id, 0) }}.</p></div>
        <div class="hub-actions"><a class="button secondary" href="{{ url_for('sana_hub.achievements', guild_id=guild_id, edit=item.id) }}">Edit</a>
        <form method="post">{{ hidden('toggle') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="secondary" aria-label="Turn {{ item.name }} {{ 'off' if item.enabled else 'on' }}">Turn {{ 'off' if item.enabled else 'on' }}</button></form>
        <form method="post" onsubmit="return confirm('Delete this achievement, and everyone\\'s unlock of it, for good?')">{{ hidden('delete') }}<input type="hidden" name="item_id" value="{{ item.id }}"><button type="submit" class="danger" aria-label="Delete {{ item.name }}">Delete</button></form></div></div>
    {% else %}<p class="muted">None yet. Start with Sana's nine, or make your own below.</p>{% endfor %}
    <form method="post">{{ hidden('starters') }}<button type="submit" class="secondary">Add the nine starter achievements</button></form></section>
{% if s.id or items|length < max_items %}
<section class="panel"><h2>{{ 'Edit ' + s.name if s.id else 'New achievement' }}</h2>
<form method="post">{{ hidden('save') }}<input type="hidden" name="item_id" value="{{ s.id or '' }}"><div class="hub-form">
    <label>Name <input name="name" maxlength="60" required value="{{ s.name }}"></label>
    <label>Emoji <input name="emoji" maxlength="80" value="{{ s.emoji }}" placeholder="🏆"></label>
    <label>What it's for <select name="metric">{% for key, metric in metrics.items() %}<option value="{{ key }}" {% if s.metric == key %}selected{% endif %}>{{ metric[0] }}</option>{% endfor %}</select></label>
    <label>Role (only for “Get a certain role”) <select name="metric_role"><option value="">None</option>{% for role in roles %}<option value="{{ role.id }}" {% if s.role_id == role.id %}selected{% endif %}>{{ role.name }}</option>{% endfor %}</select></label>
    <label class="wide">Description <input name="description" maxlength="200" value="{{ s.description }}"></label></div>
    <h3>Tiers</h3><p class="hub-help">Fill in one for a single achievement, or more for bronze, silver and so on. Leave the amount empty to skip a tier. Boosting and getting a role only use the first, with no amount.</p>
    {% for number in range(max_tiers) %}{% set tier = s.tiers[number] if number < s.tiers|length else {} %}
    <div class="hub-form hub-step">
        <label>Tier {{ number + 1 }} amount <input type="number" name="tier_goal" min="1" value="{{ tier.goal or '' }}"></label>
        <label>Tier name <input name="tier_name" maxlength="30" value="{{ tier.name }}" placeholder="Bronze"></label>
        <label>XP reward <input type="number" name="tier_xp" min="0" max="1000000" value="{{ tier.xp or 0 }}"><span class="hub-help">Needs Levels turned on.</span></label>
        {{ role_select('tier_add_role', tier.add_role, 'Give a role') }}{{ role_select('tier_remove_role', tier.remove_role, 'Take a role away') }}</div>{% endfor %}
    <div class="hub-actions"><button type="submit">Save</button>{% if s.id %}<a class="button secondary" href="{{ url_for('sana_hub.achievements', guild_id=guild_id) }}">Cancel</a>{% endif %}</div></form></section>
{% endif %}
<section class="panel"><h2>Announcements</h2><form method="post" class="hub-form">{{ hidden('settings') }}
    <label>Announce unlocks in <select name="announce">{% for key, text in announce.items() %}<option value="{{ key }}" {% if options.announce == key %}selected{% endif %}>{{ text }}</option>{% endfor %}</select></label>
    {{ channel_select('channel', options.channel, 'Channel', 'Only for “A channel I choose”.') }}
    <label class="wide">Message <input name="message" maxlength="500" value="{{ options.message }}"><span class="hub-help">You can use <code>{user}</code> <code>{user_name}</code> <code>{achievement}</code> <code>{server}</code>.</span></label>
    {{ tick('nearly', options.nearly, 'Also tell members when they are 75% of the way') }}
    {{ tick('count_earlier', options.count_earlier, "Start members from the messages and voice minutes Levels already counted, if it's their first time being counted here") }}
    <div class="wide"><button type="submit">Save</button></div></form></section>
<section class="panel"><h2>Start over</h2><form method="post" class="hub-form" onsubmit="return confirm('Remove this progress and these unlocks for good? Roles and XP already given stay.')">{{ hidden('reset') }}
    <label>Member's Discord user ID <input name="user_id" inputmode="numeric" maxlength="21"></label>
    {{ tick('everyone', False, 'Everyone in this server') }}<div class="wide"><button type="submit" class="danger">Reset progress</button></div></form></section>
"""

HONEYPOT_BODY = PIECES + """
{{ switch('Spam bots post in every channel they can see. Give them one nobody else uses, and Sana removes whoever posts there.') }}
<section class="panel"><h2>The trap</h2><form method="post" class="hub-form">{{ hidden('save') }}
    {{ channel_select('channel', s.channel, 'Trap channel', 'Everyone must be able to see it and post in it.', 'Choose a channel', '<option value="new">Make a new #do-not-post</option>') }}
    <label>What happens to them <select name="action_taken">{% for key, text in actions.items() %}<option value="{{ key }}" {% if s.action == key %}selected{% endif %}>{{ text }}</option>{% endfor %}</select></label>
    <label>Hours of their messages to delete <input type="number" name="delete_hours" min="0" max="168" value="{{ s.delete_hours }}"><span class="hub-help">Only when they're banned or kicked with their messages.</span></label>
    {{ picks('exempt_roles', roles, s.exempt_roles, 'Never act on these roles', 'Moderators, the owner and bots are always left alone.') }}
    {{ tick('post_warning', not s.channel, 'Post a “Don’t post here” message in the channel now') }}
    {{ tick('understood', False, 'I understand that anyone who posts in this channel is punished straight away') }}
    <div class="wide"><button type="submit">Save</button></div></form></section>
<section class="panel"><h2>Who it caught</h2><p>Every catch is in the Mod Actions log, with Sana as the moderator.</p><a class="button secondary" href="{{ url_for('mod_actions.manage', guild_id=guild_id) }}">Open Mod Actions</a></section>
"""

SUMMARY_BODY = PIECES + """
{{ switch(note) }}
<section class="panel"><h2>{{ heading }}</h2>
    {% if stats %}<dl class="sdac-stats">{% for name, value in stats %}<div><dt>{{ name }}</dt><dd>{{ value }}</dd></div>{% endfor %}</dl>{% endif %}
    {% if lines %}<ul>{% for line in lines %}<li>{{ line }}</li>{% endfor %}</ul>{% else %}<p class="muted">{{ empty }}</p>{% endif %}
    <a class="button" href="{{ settings_url }}">{{ button }}</a></section>
"""


def add_essentials_pages(bp, hub_page, deps):
    """Add the pages to the hub's blueprint. hub_page is its route decorator."""
    def ticked(*names):
        return {name: request.form.get(name) == "1" for name in names}

    def switched(page, service):
        """Handle the on/off button. Returns the redirect, or None."""
        if request.method != "POST" or request.form.get("action") != "switch":
            return None
        enabled = request.form.get("enabled") == "1"
        page.guild.setdefault("features", {})[service] = enabled
        message = f"{SERVICE_LABELS[service]} is now {'on' if enabled else 'off'}."
        page.save("dashboard_save_services", message)
        return page.back(message)

    def missing_permissions(page, *names):
        """Which of these server-wide permissions Sana doesn't have."""
        me, member = page.bot_member()
        guild = page.api(f"/guilds/{page.guild_id}") or {}
        roles = page.api(f"/guilds/{page.guild_id}/roles") or []
        if not me or not guild or not roles:
            return []
        base = base_permissions(page.guild_id, guild.get("owner_id"), roles, str(me["id"]), [str(value) for value in member.get("roles") or []])
        return [label(name) for name in names if not has(base, name)]

    def render(page, service, title, subtitle, body, needs=(), problem="", **context):
        on = bool(features_of(page.guild).get(service)) if service else False
        if problem:
            context.update(notice=problem, error=True)
        return page.show(title, subtitle, body, service_on=on, service_label=SERVICE_LABELS.get(service, ""),
                         missing=missing_permissions(page, *needs) if needs and on else [], **context)

    def check_roles(page, wanted, before=()):
        """Refuse roles Sana can't or won't hand out. Ones that were already
        saved are let through, so an unrelated change can still be saved."""
        new = {value for value in wanted if value} - set(before)
        if new:
            safe = {role["id"] for role in page.roles(check=True) if not role["problem"]}
            if page.errors or not new <= safe:
                raise ValueError("Sana can't hand out one of those roles. Pick a role that isn't greyed out.")

    def save_picture(page, kind):
        upload = request.files.get("image")
        if upload and upload.filename:
            image = prepare_image(upload.read(IMAGE_MAX_BYTES + 1), kind)
        elif request.form.get("remove_image") == "1":
            image = None
        else:
            return
        with deps["database"]() as connection:
            save_image(connection, page.guild_id, kind, image)

    def has_picture(page, kind):
        with deps["database"]() as connection:
            return load_image(connection, page.guild_id, kind) is not None

    def make_channel(page, name, deny):
        """Make a text channel; returns its ID."""
        me, _member = page.bot_member()
        if not me:
            raise ValueError("Sana couldn't reach Discord. Try again in a minute.")
        channel, error = deps["discord_api"]("POST", f"/guilds/{page.guild_id}/channels", {
            "name": name, "type": 0, "permission_overwrites": [
                {"id": page.guild_id, "type": 0, "allow": "0", "deny": str(deny)},
                {"id": str(me["id"]), "type": 1, "allow": str(1 << 10 | 1 << 11 | 1 << 14 | 1 << 15 | 1 << 16), "deny": "0"},
            ] if deny else []})
        if error:
            raise ValueError("Sana couldn't make the channel. Give her Manage Channels, or make it yourself and choose it here.")
        page.audit("dashboard_create_channel", f"Made #{name} ({channel['id']})")
        return str(channel["id"])

    @bp.route("/admin/sana/preview/<kind>")
    def essentials_preview(kind):
        """The saved welcome picture or banner, as members see it."""
        login_response = deps["require_admin_login"]("admin")
        if login_response:
            return login_response
        guild_id = request.args.get("guild_id", "")
        if kind not in IMAGE_SIZES or not digits(guild_id) or not deps["can_access"](guild_id, "admin"):
            abort(404)
        guild = (deps["load_config"]().get("guilds") or {}).get(guild_id) or {}
        with deps["database"]() as connection:
            background = load_image(connection, guild_id, kind)
        if kind == "welcome_banner":
            settings = welcome_page_settings(guild)
            image = render_banner(settings["banner_text"], settings["theme"], background)
        else:
            settings = welcome_settings(guild)
            name = guild.get("guild_name") or "Your server"
            values = {"user": "New member", "user_name": "New member", "server": name, "member_count": 123}
            image = render_welcome_card(fill_variables(settings["card_title"], values), fill_variables(settings["card_subtitle"], values),
                                        None, settings["card_theme"], background)
        response = send_file(io.BytesIO(image), mimetype="image/png")
        response.headers["Cache-Control"] = "private, no-store"
        return response

    # -- welcome -----------------------------------------------------------

    @hub_page("/admin/sana/welcome", "welcome")
    def welcome(page):
        done = switched(page, "welcome")
        if done:
            return done
        settings, problem = welcome_settings(page.guild), ""
        if request.method == "POST":
            form = {**{key: request.form.get(key, "") for key in settings}, "role_ids": request.form.getlist("role_ids"),
                    **ticked("join_on", "card_on", "dm_on", "leave_on")}
            try:
                cleaned = clean_welcome(form)
                check_roles(page, cleaned["role_ids"], settings["role_ids"])
                save_picture(page, "welcome_card")
            except ValueError as error:
                settings, problem = form, str(error)
            else:
                page.guild["welcome"] = cleaned
                page.save("dashboard_save_welcome", "Welcome & Goodbye saved.")
                off = "" if features_of(page.guild).get("welcome") else " It's still off, so turn it on when you're ready."
                return page.back("Welcome & Goodbye saved." + off)
        return render(page, "welcome", "Welcome & Goodbye", "Greet new members, give them roles, and say goodbye.", WELCOME_BODY,
                      problem=problem, s=settings, styles=STYLES, themes=THEMES, channels=page.channels(), roles=page.roles(check=True),
                      has_image=has_picture(page, "welcome_card"), needs=("manage_roles",) if settings["role_ids"] else ())

    @hub_page("/admin/sana/welcome-channel", "welcome_channel")
    def welcome_channel(page):
        settings, problem = welcome_page_settings(page.guild), ""
        if request.form.get("action") == "take_down":
            with deps["database"]() as connection:
                post = welcome_post(connection, page.guild_id)
            if post.get("message_id"):
                _data, error = deps["discord_api"]("DELETE", f"/channels/{post['channel_id']}/messages/{post['message_id']}")
                if error and "Unknown" not in error:
                    return page.back(f"The message is still there. {error}", True)
            with deps["database"]() as connection:
                forget_welcome_post(connection, page.guild_id)
            page.audit("dashboard_remove_welcome_post", "The welcome channel message was removed.")
            return page.back("The welcome message is off and gone from the channel.")
        if request.method == "POST":
            form = {key: request.form.get(key, "") for key in ("channel", "theme", "banner_text")}
            form.update(ticked("banner_on"), **{key: request.form.getlist(key) for key in ("section_title", "section_text", "link_label", "link_url")})
            publish = request.form.get("publish") == "1"
            try:
                cleaned = clean_welcome_page(form)
                if publish and form["channel"] != "new" and not cleaned["channel"]:
                    raise ValueError("Choose the channel to publish in.")
                save_picture(page, "welcome_banner")
                if form["channel"] == "new":
                    cleaned["channel"] = make_channel(page, "welcome", 1 << 11)
            except ValueError as error:
                problem = str(error)
                settings = {**form, "sections": [{"title": a, "text": b} for a, b in zip(form["section_title"], form["section_text"])],
                            "links": [{"label": a, "url": b} for a, b in zip(form["link_label"], form["link_url"])]}
            else:
                page.guild["welcome_page"] = cleaned
                if publish:
                    with deps["database"]() as connection:
                        request_welcome_post(connection, page.guild_id)
                message = "Saved. Sana posts it in under a minute." if publish else "Saved. It isn't published yet."
                page.save("dashboard_save_welcome_channel", message)
                return page.back(message)
        with deps["database"]() as connection:
            post = welcome_post(connection, page.guild_id)
        return render(page, "", "Welcome Channel", "One good-looking message for the channel newcomers see first.", WELCOME_CHANNEL_BODY,
                      problem=problem, s=settings, themes=THEMES, channels=page.channels(), post=post, max_sections=MAX_SECTIONS,
                      max_links=MAX_LINKS, has_image=has_picture(page, "welcome_banner"))

    # -- moderator ---------------------------------------------------------

    @hub_page("/admin/sana/moderator", "moderator")
    def moderator(page):
        done = switched(page, "moderator")
        if done:
            return done
        settings, problem = moderator_settings(page.guild), ""
        if request.method == "POST" and request.form.get("action") == "clear":
            user_id = digits(request.form.get("user_id"))
            with deps["database"]() as connection:
                count = clear_infractions(connection, page.guild_id, user_id)
            message = f"Removed {count} warning{'' if count == 1 else 's'}."
            page.audit("dashboard_clear_warnings", f"{message} ({user_id})")
            return page.back(message)
        if request.method == "POST":
            form = {key: request.form.get(key, "") for key in request.form}
            form.update(ticked("tell_member"), **{key: request.form.getlist(key) for key in (
                "exempt_channels", "exempt_roles", "punish_action", "punish_count", "punish_hours", "punish_minutes")})
            if len({len(form[key]) for key in ("punish_action", "punish_count", "punish_hours", "punish_minutes")}) != 1:
                abort(400)
            try:
                page.guild["moderator"] = clean_moderator(form)
            except ValueError as error:
                problem = str(error)
                settings = {
                    "rules": {key: form.get(f"rule_{key}", "off") for key in RULES}, "limits": {key: form.get(f"limit_{key}", "") for key in RULES},
                    "words": form.get("words", "").splitlines(), "allowed_sites": form.get("allowed_sites", "").splitlines(),
                    "tell_member": form["tell_member"], "exempt_channels": form["exempt_channels"], "exempt_roles": form["exempt_roles"],
                    "punishments": [{"action": a, "count": b, "hours": c, "minutes": d} for a, b, c, d in zip(
                        form["punish_action"], form["punish_count"], form["punish_hours"], form["punish_minutes"])]}
            else:
                page.save("dashboard_save_moderator", "Moderator settings saved.")
                return page.back("Moderator settings saved. Sana uses them in under a minute.")
        with deps["database"]() as connection:
            infractions = list_infractions(connection, page.guild_id, limit=25)
        return render(page, "moderator", "Moderator", "Rules that run by themselves, and tools for your moderators.", MODERATOR_BODY,
                      needs=("moderate_members", "kick_members", "ban_members", "manage_messages"), problem=problem, s=settings, rules=RULES,
                      rule_actions=RULE_ACTIONS, punishments=PUNISHMENTS, max_punishments=MAX_PUNISHMENTS, channels=page.channels(),
                      roles=page.roles(), infractions=infractions)

    # -- starboards --------------------------------------------------------

    @hub_page("/admin/sana/starboards", "starboards")
    def starboard_page(page):
        done = switched(page, "starboards")
        if done:
            return done
        boards, problem = starboards(page.guild), ""
        board_id = request.values.get("board_id") or request.args.get("edit", "")
        current = next((board for board in boards if board["id"] == board_id), None)
        shown = current or {**STARBOARD_DEFAULTS, "id": ""}
        if request.method == "POST":
            action = request.form.get("action")
            if board_id and current is None:
                return page.back("That starboard was already deleted.", True)
            if action == "save":
                form = {**{key: request.form.get(key, "") for key in ("name", "channel", "emojis", "threshold", "color", "max_age_days")},
                        **{key: request.form.getlist(key) for key in ("only_channels", "skip_channels", "role_ids")},
                        **ticked("self_star", "bot_messages", "remove_below", "remove_deleted")}
                try:
                    if current is None and len(boards) >= MAX_STARBOARDS:
                        raise ValueError(f"A server can have up to {MAX_STARBOARDS} starboards.")
                    board = clean_starboard(form, current)
                except ValueError as error:
                    problem, shown = str(error), {**form, "id": board_id, "emojis": form["emojis"].split()}
                else:
                    boards = [board if row["id"] == board["id"] else row for row in boards] if current else [*boards, board]
                    message = f"Saved {board['name']}."
            elif action == "toggle" and current:
                current["enabled"] = not current["enabled"]
                message = f"{current['name']} is now {'on' if current['enabled'] else 'off'}."
            elif action == "delete" and current:
                boards = [board for board in boards if board is not current]
                message = f"{current['name']} was deleted."
            else:
                abort(400)
            if not problem:
                page.guild["starboards"] = boards
                page.save("dashboard_save_starboards", message)
                return page.back(message)
        channels = page.channels()
        return render(page, "starboards", "Starboards", "Keep your server's best messages.", STARBOARDS_BODY, problem=problem, s=shown, boards=boards,
                      channels=channels, channel_names={row["id"]: row["name"] for row in channels}, roles=page.roles(), emojis=page.emojis(),
                      max_boards=MAX_STARBOARDS)

    # -- achievements ------------------------------------------------------

    @hub_page("/admin/sana/achievements", "achievements")
    def achievements(page):
        done = switched(page, "achievements")
        if done:
            return done
        options, problem = achievement_settings(page.guild), ""
        with deps["database"]() as connection:
            items = list_achievements(connection, page.guild_id)
            unlocked = unlock_counts(connection, page.guild_id)
        item_id = request.values.get("item_id") or request.args.get("edit", "")
        current = next((item for item in items if str(item["id"]) == item_id), None)
        shown = {"id": "", "name": "", "metric": "messages", "tiers": [], "emoji": "", "description": ""}
        if current:
            shown = {**current["definition"], "id": current["id"], "name": current["name"]}
        if request.method == "POST":
            action = request.form.get("action")
            if item_id and current is None:
                return page.back("That achievement was already deleted.", True)
            fields = ("goal", "name", "xp", "add_role", "remove_role")
            form = {key: request.form.get(key, "") for key in ("name", "emoji", "metric", "metric_role", "description", "announce", "channel", "message")}
            form.update(ticked("nearly", "count_earlier"), **{f"tier_{key}": request.form.getlist(f"tier_{key}")[:MAX_TIERS] for key in fields})
            try:
                if action == "save":
                    if len({len(form[f"tier_{key}"]) for key in fields}) != 1:
                        abort(400)
                    name, definition = clean_achievement(form)
                    before = [tier.get(key) for tier in shown["tiers"] for key in ("add_role", "remove_role")]
                    check_roles(page, [tier[key] for tier in definition["tiers"] for key in ("add_role", "remove_role")], before)
                    with deps["database"]() as connection:
                        save_achievement(connection, page.guild_id, name, definition, item_id)
                    message = f"Saved {name}."
                elif action == "settings":
                    page.guild["achievements"] = clean_achievement_settings(form)
                    message = "Announcements saved."
                    page.save("dashboard_save_achievements", message)
                    return page.back(message)
                elif action == "starters":
                    with deps["database"]() as connection:
                        added = add_starters(connection, page.guild_id)
                    message = f"Added {added} achievement{'' if added == 1 else 's'}." if added else "This server already has all nine."
                elif action == "toggle" and current:
                    with deps["database"]() as connection:
                        set_achievement_enabled(connection, page.guild_id, item_id, not current["enabled"])
                    message = f"{current['name']} was turned {'off' if current['enabled'] else 'on'}."
                elif action == "delete" and current:
                    with deps["database"]() as connection:
                        delete_achievement(connection, page.guild_id, item_id)
                    message = f"{current['name']} was deleted."
                elif action == "reset":
                    user_id, everyone = digits(request.form.get("user_id")), request.form.get("everyone") == "1"
                    if bool(user_id) == everyone:
                        raise ValueError("Give one member's user ID, or tick Everyone.")
                    with deps["database"]() as connection:
                        reset_achievements(connection, page.guild_id, user_id or None)
                    message = f"Progress was reset for {user_id or 'everyone'}."
                else:
                    abort(400)
            except ValueError as error:
                problem = str(error)
                if action == "save":
                    shown = {**form, "id": item_id, "role_id": form["metric_role"], "tiers": [
                        {key: form[f"tier_{key}"][index] for key in fields} for index in range(len(form["tier_goal"]))]}
                elif action == "settings":
                    options = {**ACHIEVEMENT_DEFAULTS, **form}
            else:
                page.audit("dashboard_save_achievements", message)
                return page.back(message)
        return render(page, "achievements", "Achievements", "Goals members unlock by taking part.", ACHIEVEMENTS_BODY, problem=problem, s=shown, items=items,
                      unlocked=unlocked, metrics=METRICS, one_time=("boost", "role"), max_tiers=MAX_TIERS, max_items=MAX_ACHIEVEMENTS,
                      announce=ANNOUNCE, options=options, channels=page.channels(), roles=page.roles(check=True))

    # -- honeypot ----------------------------------------------------------

    @hub_page("/admin/sana/honeypot", "honeypot")
    def honeypot(page):
        settings, problem = honeypot_settings(page.guild), ""
        if request.form.get("action") == "switch" and request.form.get("enabled") == "1" and not settings["channel"]:
            return page.back("Set up the trap channel below first.", True)
        done = switched(page, "honeypot")
        if done:
            return done
        if request.method == "POST":
            form = {"channel": request.form.get("channel", ""), "action": request.form.get("action_taken"), "delete_hours": request.form.get("delete_hours"),
                    "exempt_roles": request.form.getlist("exempt_roles"), **ticked("understood")}
            used = configured_channels({key: value for key, value in page.guild.items() if key != "honeypot"})
            new = form["channel"] == "new"
            try:
                cleaned = clean_honeypot({**form, "channel": "1"} if new else form, {key: ", ".join(value) for key, value in used.items()})
                if new:
                    cleaned["channel"] = form["channel"] = make_channel(page, "do-not-post", 0)
                if request.form.get("post_warning") == "1":
                    _data, error = deps["discord_api"]("POST", f"/channels/{cleaned['channel']}/messages", {"content": HONEYPOT_WARNING})
                    if error:
                        raise ValueError("Nothing was saved, because Sana couldn't post in that channel. Let her see it and send messages there.")
            except ValueError as error:
                settings, problem = form, str(error)
            else:
                page.guild["honeypot"] = cleaned
                off = "" if features_of(page.guild).get("honeypot") else " It's still off, so turn it on when you're ready."
                page.save("dashboard_save_honeypot", "Honeypot saved.")
                return page.back("Honeypot saved." + off)
        needs = {"ban": ("ban_members",), "softban": ("ban_members",), "kick": ("kick_members",), "timeout": ("moderate_members",)}
        return render(page, "honeypot", "Honeypot", "A trap channel that catches spam bots.", HONEYPOT_BODY, problem=problem, s=settings,
                      actions=HONEYPOT_ACTIONS, channels=page.channels(), roles=page.roles(),
                      needs=(*needs.get(settings["action"], ()), "manage_messages"))

    # -- pages that already exist elsewhere --------------------------------

    @hub_page("/admin/sana/reaction-roles", "reaction_roles")
    def reaction_roles(page):
        done = switched(page, "reaction_roles")
        if done:
            return done
        with deps["database"]() as connection:
            ensure_reaction_role_schema(connection)
            rows = connection.execute(
                "SELECT title FROM reaction_role_panels WHERE guild_id = ? ORDER BY message_id DESC LIMIT 25", (page.guild_id,)).fetchall()
        return render(page, "reaction_roles", "Reaction Roles", "Members pick their own roles.", SUMMARY_BODY, needs=("manage_roles",),
                      note="Panels with reactions, buttons or a dropdown menu.", heading="Your panels", stats=[],
                      lines=[row["title"] or "Untitled panel" for row in rows], empty="No panels yet.",
                      settings_url=url_for("reaction_roles.manage", guild_id=page.guild_id), button="Make or edit panels")

    @hub_page("/admin/sana/levels", "levels")
    def levels(page):
        done = switched(page, "levels")
        if done:
            return done
        settings = level_settings(page.guild)
        with deps["database"]() as connection:
            ensure_levels_schema(connection)
            top = xp_leaderboard(connection, page.guild_id, 5)
            total = xp_member_count(connection, page.guild_id)
        return render(page, "levels", "Levels", "XP, level roles and rank cards.", SUMMARY_BODY, needs=("manage_roles",) if settings["role_rewards"] else (),
                      note="Members earn XP for chatting and, if you like, for voice chat.", heading="Top members",
                      stats=[("Members with XP", f"{total:,}"), ("Role rewards", len(settings["role_rewards"])), ("XP rate", f"{settings['xp_rate']:g}×")],
                      lines=[f"{row['username']}: level {row['level']}, {int(row['xp']):,} XP" for row in top], empty="Nobody has XP yet.",
                      settings_url=url_for("levels.manage", guild_id=page.guild_id), button="Level settings")

    @hub_page("/admin/sana/member-of-the-week", "member_of_week")
    def member_of_week(page):
        done = switched(page, "member_of_week")
        if done:
            return done
        settings = level_settings(page.guild)
        with deps["database"]() as connection:
            ensure_levels_schema(connection)
            winners = member_of_week_history(connection, page.guild_id)
        return render(page, "member_of_week", "Member of the Week", "Celebrate the week's most active member.", SUMMARY_BODY,
                      needs=("manage_roles",) if settings["motw_role"] else (),
                      note="Sana picks the member with the most XP and active days, and announces them.", heading="Latest winners",
                      stats=[("Announced", f"{settings['motw_day'].title()} at {settings['motw_time']}")],
                      lines=[f"{row['username']} (week from {row['week_start']})" for row in winners], empty="No winners yet.",
                      settings_url=url_for("levels.manage", guild_id=page.guild_id), button="Channel, day, message and role")

    return {"switched": switched, "render": render, "check_roles": check_roles}
