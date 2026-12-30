"""Page templates for the website (dashboard.py).

These are the Jinja templates that used to sit inside dashboard.py. dashboard.py
imports each one by name, so routes and tests still use dashboard.SETTINGS_HTML
and so on. Change a page's layout here; its logic stays in dashboard.py.
"""

HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Dashboard</title>
    <style>
        :root {
            --bg: #101114;
            --panel: #1b1d22;
            --border: #30333b;
            --muted: #a8adb8;
            --accent: #7c9cff;
            --danger: #e45d68;
            --success: #63c174;
        }

        * { box-sizing: border-box; }
        body {
            background: var(--bg);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }

        main {
            margin: 0 auto;
            width: min(100%, 1000px);
        }

        h1, h2 { text-align: center; }
        h1 { margin-bottom: 8px; }
        a { color: var(--accent); }

        .mode, .empty {
            color: var(--muted);
            text-align: center;
        }

        .mode { margin: 0 0 24px; }
        .mode strong { color: var(--accent); }

        .admin-nav {
            display: flex;
            gap: 14px;
            justify-content: center;
            margin-bottom: 20px;
        }

        .filter {
            display: flex;
            justify-content: center;
            margin-bottom: 30px;
        }

        .filter-panel {
            border: 1px solid var(--border);
            border-radius: 8px;
            margin: 0 auto 30px;
            max-width: 980px;
            padding: 10px;
        }
        .filter-panel summary {
            cursor: pointer;
            font-weight: bold;
            padding: 6px 8px;
        }
        .filter form {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            justify-content: center;
        }

        select, input, button {
            border: 1px solid var(--border);
            border-radius: 7px;
            font-size: 16px;
            padding: 10px 12px;
        }

        button {
            background: var(--accent);
            color: var(--ui-on-primary, #0b1020);
            cursor: pointer;
            font-weight: bold;
        }

        .section { margin-bottom: 40px; }
        .post, .audit-row {
            background: var(--panel);
            border: 1px solid var(--border);
            border-radius: 12px;
            margin: 14px 0;
            padding: 16px;
        }

        .post {
            align-items: flex-start;
            display: flex;
            flex-wrap: wrap;
            gap: 10px 12px;
        }

        .post-header {
            display: contents;
        }

        .post-header > form,
        .post-header .vote-controls {
            flex: 0 1 auto;
            min-width: 0;
            order: 4;
        }

        .meta {
            color: var(--muted);
            flex: 1 1 320px;
            font-size: .875rem;
            min-width: min(100%, 260px);
        }

        .post-header .meta {
            flex-basis: 100%;
            order: 1;
        }

        .stars {
            color: #ffd75e;
            font-weight: bold;
        }

        .vote-controls {
            align-items: center;
            display: flex;
            flex: 0 0 auto;
            flex-wrap: wrap;
            gap: 8px;
            justify-content: flex-start;
        }

        .vote-controls form,
        .post-header form:not(.remove-controls) {
            display: flex;
        }

        .post-header button {
            min-height: 40px;
            white-space: nowrap;
        }

        .vote-button.voted {
            background: #ffd75e;
            color: #111827;
        }

        .status {
            border: 1px solid var(--border);
            border-radius: 999px;
            display: inline-block;
            margin-left: 6px;
            padding: 2px 7px;
        }

        .status-posted { color: var(--success); }
        .status-pending { color: #ffd75e; }

        .message {
            flex: 1 0 100%;
            margin-top: 2px;
            order: 2;
            overflow-wrap: anywhere;
            white-space: pre-wrap;
        }

        .media-grid {
            display: grid;
            flex: 1 0 100%;
            gap: 12px;
            grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
            margin-top: 4px;
            order: 3;
            width: 100%;
        }

        .media-grid > div,
        .media-grid a {
            display: block;
            min-width: 0;
            width: 100%;
        }

        .media-grid img, .media-grid video {
            background: #090a0c;
            border-radius: 8px;
            display: block;
            height: auto;
            max-height: min(600px, 72dvh);
            object-fit: contain;
            width: 100%;
        }

        .media-grid img.is-broken { min-height: 120px; padding: 18px; }
        .media-grid audio { width: 100%; }
        .media-caption {
            color: var(--muted);
            font-size: .875rem;
            line-height: 1.35;
            margin-top: 8px;
            word-break: break-word;
        }
        .pill {
            border: 1px solid var(--border);
            border-radius: 999px;
            color: var(--ui-text, #cdd7ff);
            display: inline-block;
            font-size: .75rem;
            margin: 4px 4px 0 0;
            padding: 2px 7px;
        }
        .download { overflow-wrap: anywhere; }
        .post-report-link { flex: 1 0 100%; order: 5; }

        .remove-controls {
            align-items: center;
            display: grid;
            flex: 1 1 520px;
            gap: 8px;
            grid-template-columns: max-content minmax(160px, 1fr) minmax(180px, 1.2fr) max-content;
            min-width: min(100%, 360px);
            order: 4;
        }

        .remove-controls span {
            color: var(--muted);
            font-size: .875rem;
            font-weight: bold;
            white-space: nowrap;
        }

        .remove-controls select,
        .remove-controls input {
            font-size: .875rem;
            min-width: 0;
            padding: 8px 10px;
            width: 100%;
        }

        .delete-button {
            background: var(--danger);
            border-color: var(--danger);
            color: white;
            font-size: .875rem;
            padding: 8px 10px;
        }

        .notice {
            border: 1px solid var(--border);
            border-radius: 8px;
            margin: 0 auto 20px;
            padding: 12px;
            text-align: center;
        }

        .notice.error { border-color: var(--danger); }
        .empty { margin-top: 40px; }

        .pagination {
            align-items: center;
            display: flex;
            gap: 18px;
            justify-content: center;
            margin: 30px 0;
        }

        .pagination .disabled {
            color: var(--muted);
        }

        @media (max-width: 900px) {
            .remove-controls {
                flex-basis: 100%;
                grid-template-columns: 1fr 1fr;
            }
            .remove-controls span { grid-column: 1 / -1; }
        }

        @media (max-width: 700px) {
            body { padding: 12px; }
            .admin-nav, .filter form {
                align-items: stretch;
                flex-direction: column;
            }
            .remove-controls {
                flex: 1 1 100%;
                grid-template-columns: minmax(0, 1fr) auto;
                min-width: 0;
            }
            .remove-controls span,
            .remove-controls select,
            .remove-controls input { grid-column: 1 / -1; }
            .admin-nav {
                flex-wrap: wrap;
                gap: 10px;
            }
            select, input, button { width: 100%; }
            .post button,
            .post-header button { width: auto; }
            .post-header > form:not(.remove-controls),
            .vote-controls,
            .vote-controls form { display: inline-flex; }
            .remove-controls button { justify-self: start; width: auto; }
            .remove-controls span { margin-bottom: -4px; }
            .media-grid { grid-template-columns: 1fr; }
        }
    </style>
</head>
<body>
<main>
    <h1>Sana-Chan Dashboard</h1>
    <p class="mode">
        {% if is_admin %}
            <strong>Admin mode</strong>
        {% else %}
            Public gallery
        {% endif %}
    </p>

    <nav class="admin-nav">
        <a href="{{ url_for('index', key=admin_key if is_admin else None) }}">Submissions</a>
        <a href="{{ url_for('my_submissions', key=admin_key if is_admin else None) }}">My submissions</a>
        <a href="{{ url_for('about') }}">About</a>
        <a href="{{ url_for('servers') }}">Servers</a>
        <a href="{{ url_for('bot_invite') }}">Invite bot</a>
        <a href="{{ url_for('setup_guide') }}">Setup guide</a>
        <a href="{{ url_for('guessing_leaderboard', key=admin_key if is_admin else None) }}">Guessing leaderboard</a>
        <a href="{{ url_for('achievements', key=admin_key if is_admin else None) }}">Achievements</a>
        {% if account_logged_in %}
            <a href="{{ url_for('account_home') }}">Account: {{ account_username }}</a>
            <a href="{{ url_for('account_logout') }}">Log out</a>
        {% else %}
            <a href="{{ url_for('account_login') }}">Log in</a>
            <a href="{{ url_for('account_register') }}">Create account</a>
        {% endif %}
        {% if is_admin %}
            <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
            <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
            <a href="{{ url_for('admin_seasons', key=admin_key) }}">Seasons</a>
            <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
            <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
            <a href="{{ url_for('admin_monthly_report', key=admin_key) }}">Reports</a>
            <a href="{{ url_for('admin_jobs', key=admin_key) }}">Jobs</a>
            <a href="{{ url_for('admin_privacy', key=admin_key) }}">Privacy</a>
            <a href="{{ url_for('admin_onboarding', key=admin_key) }}">Onboarding</a>
            <a href="{{ url_for('admin_releases', key=admin_key) }}">Releases</a>
            <a href="{{ url_for('admin_install_doctor', key=admin_key) }}">Install Doctor</a>
            <a href="{{ url_for('admin_approvals', key=admin_key) }}">Approvals</a>
            <a href="{{ url_for('admin_owner_portal', key=admin_key) }}">Owner Portal</a>
            <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
            <a href="{{ url_for('admin_logout') }}">Log out</a>
        {% endif %}
    </nav>

    {% if notice %}
        <div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>
    {% endif %}

    <details class="filter filter-panel">
        <summary>Filters</summary>
        <form method="get" action="{{ url_for('index') }}">
            {% if is_admin %}
                <input type="hidden" name="key" value="{{ admin_key }}">
            {% endif %}
            <select name="guild_id" aria-label="Discord server">
                <option value="all">All Discord Servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>
                        {{ guild.name }}
                    </option>
                {% endfor %}
            </select>
            <select name="category" aria-label="Category">
                <option value="">All Categories</option>
                {% for cat in categories %}
                    <option value="{{ cat }}" {% if selected_category == cat %}selected{% endif %}>
                        {{ cat }}
                    </option>
                {% endfor %}
            </select>
            <select name="sort" aria-label="Sort">
                <option value="newest" {% if selected_sort == "newest" %}selected{% endif %}>Newest</option>
                <option value="votes" {% if selected_sort == "votes" %}selected{% endif %}>Most Votes</option>
            </select>
            <select name="month" aria-label="Month">
                <option value="">All Months</option>
                {% for month in months %}
                    <option value="{{ month }}" {% if selected_month == month %}selected{% endif %}>
                        {{ month }}
                    </option>
                {% endfor %}
            </select>
            {% if is_admin %}
                <select name="status" aria-label="Status">
                    <option value="">All Statuses</option>
                    {% for status in ("posted", "pending", "needs_review", "removed") %}
                        <option value="{{ status }}" {% if selected_status == status %}selected{% endif %}>
                            {{ status }}
                        </option>
                    {% endfor %}
                </select>
            {% endif %}
            <input type="search" name="q" value="{{ search_query }}" placeholder="Search text, user, ID" aria-label="Search submissions">
            <button type="submit">Filter</button>
        </form>
    </details>
    <p class="mode">Viewing: {{ selected_guild_name }}</p>

    {% if grouped_posts %}
        {% if selected_month %}
            <p class="mode">Showing preserved top 10 snapshots for {{ selected_month }}.</p>
        {% endif %}
        {% for category, category_posts in grouped_posts.items() %}
            <section class="section">
                <h2>{{ category }}</h2>
                {% for post in category_posts %}
                    <article class="post">
                        <div class="post-header">
                            <div class="meta">
                                ID {{ post.id }}
                                &middot;
                                <a href="{{ url_for('user_profile', user_id=post.user_id, guild_id=post.guild_id or 'all', key=admin_key if is_admin else None) }}">{{ post.username }}</a>
                                {% if post.guild_name %}
                                    &middot; {{ post.guild_name }}
                                {% endif %}
                                &middot; {{ post.category }}
                                &middot; <span class="stars">{{ post.stars or 0 }} votes</span>
                                {% if is_admin %}
                                    <span class="status status-{{ post.status }}">{{ post.status }}</span>
                                    {% if post.spam_score %}
                                        <span class="status status-pending" title="{{ post.spam_reasons|join('; ') }}">score {{ post.spam_score }}</span>
                                    {% endif %}
                                {% endif %}
                            </div>
                            <div class="vote-controls">
                                {% if account_logged_in and not selected_month and post.status == "posted" %}
                                    <form method="post" action="{{ url_for(
                                        'vote_submission',
                                        submission_id=post.id,
                                        category=selected_category,
                                        guild_id=selected_guild_id or 'all',
                                        q=search_query,
                                        sort=selected_sort,
                                        status=selected_status,
                                        page=page
                                    ) }}">
                                        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                        <button class="vote-button {{ 'voted' if post.current_user_voted else '' }}" type="submit">
                                            {{ 'Remove Vote' if post.current_user_voted else 'Vote' }}
                                        </button>
                                    </form>
                                {% elif not account_logged_in and post.status == "posted" %}
                                    <a href="{{ url_for('account_login', next=request.full_path) }}">Log in to vote</a>
                                {% endif %}
                            </div>
                            {% if is_admin %}
                                <form class="remove-controls" method="post"
                                      action="{{ url_for(
                                          'delete_submission',
                                          submission_id=post.id,
                                          key=admin_key,
                                          category=selected_category,
                                          guild_id=selected_guild_id or 'all',
                                          q=search_query,
                                          status=selected_status,
                                          page=page
                                      ) }}"
                                      onsubmit="return confirm('Remove this submission from the website and Discord?');">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <span>Remove because</span>
                                    <select name="reason_preset" aria-label="Removal reason">
                                        <option value="policy" selected>Server policy</option>
                                        {% for value, label in removal_reasons if value != "policy" %}<option value="{{ value }}">{{ label }}</option>{% endfor %}
                                    </select>
                                    <input name="reason" placeholder="Audit note (optional)" aria-label="Removal audit note">
                                    <button class="delete-button" type="submit">Remove</button>
                                </form>
                                <form method="post"
                                      action="{{ url_for(
                                          'set_submission_status',
                                          submission_id=post.id,
                                          key=admin_key,
                                          category=selected_category,
                                          guild_id=selected_guild_id or 'all',
                                          q=search_query,
                                          status=selected_status,
                                          page=page
                                      ) }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="new_status" value="{{ 'posted' if post.status == 'needs_review' else 'needs_review' }}">
                                    <button type="submit">{{ 'Clear Review' if post.status == 'needs_review' else 'Needs Review' }}</button>
                                </form>
                                <form method="post"
                                      action="{{ url_for(
                                          'quarantine_submission',
                                          submission_id=post.id,
                                          key=admin_key,
                                          category=selected_category,
                                          guild_id=selected_guild_id or 'all',
                                          q=search_query,
                                          status=selected_status,
                                          page=page
                                      ) }}"
                                      onsubmit="return confirm('Move this submission media into quarantine?');">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="reason" value="Manual dashboard quarantine">
                                    <button type="submit">Quarantine</button>
                                </form>
                            {% endif %}
                        </div>

                        {% if post.message_text %}
                            <div class="message">{{ post.message_text }}</div>
                        {% endif %}

                        {% if post.media %}
                            <div class="media-grid">
                                {% for item in post.media %}
                                    <div>
                                        {% if item.type == "image" %}
                                            <a href="{{ item.display_url or item.url }}" target="_blank" rel="noopener">
                                                <img src="{{ item.display_thumbnail_url or item.display_url or item.url }}" alt="{{ item.name }}" loading="lazy" onerror="if (!this.dataset.fallbackApplied) { this.dataset.fallbackApplied = '1'; this.src = this.closest('a').href; } else { this.classList.add('is-broken'); }">
                                            </a>
                                        {% elif item.type == "video" %}
                                            <video src="{{ item.display_url or item.url }}" controls preload="metadata"></video>
                                        {% elif item.type == "audio" %}
                                            <audio src="{{ item.display_url or item.url }}" controls preload="metadata"></audio>
                                        {% else %}
                                            <a class="download" href="{{ item.display_url or item.url }}" download>{{ item.name }}</a>
                                        {% endif %}
                                        <div class="media-caption">
                                            <strong>{{ item.name }}</strong><br>
                                            <span class="pill">{{ item.type }}</span>
                                            {% if item.size_label %}<span class="pill">{{ item.size_label }}</span>{% endif %}
                                            {% if not item.local_original_available %}
                                                <span class="pill">remote original</span>
                                                {% if is_admin and post.guild_id %}
                                                    <form method="post" action="{{ url_for('admin_media_cleanup', key=admin_key) }}">
                                                        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                                        <input type="hidden" name="guild_id" value="{{ post.guild_id }}">
                                                        <button type="submit" name="action" value="restore_guild_media">Restore Server Media</button>
                                                    </form>
                                                {% endif %}
                                            {% endif %}
                                            {% if item.content_type %}<span class="pill">{{ item.content_type }}</span>{% endif %}
                                            {% if item.duration_label %}<span class="pill">{{ item.duration_label }}</span>{% endif %}
                                        </div>
                                    </div>
                                {% endfor %}
                            </div>
                        {% endif %}
                        <p class="meta post-report-link">
                            <a href="{{ url_for('report_submission', submission_id=post.id) }}">Report this submission</a>
                        </p>
                    </article>
                {% endfor %}
            </section>
        {% endfor %}
    {% else %}
        <div class="empty">
            {% if search_query %}
                <strong>Nothing matches “{{ search_query }}”.</strong>
                Try fewer words, or <a href="{{ url_for('index', guild_id=request.args.get('guild_id')) }}">clear the filters</a>.
            {% else %}
                <strong>No submissions here yet.</strong>
                Members can add the first one with <code>/submit</code> in Discord.
            {% endif %}
        </div>
    {% endif %}

    <nav class="pagination">
        {% if page > 1 %}
            <a href="{{ page_url(page - 1) }}">Previous</a>
        {% else %}
            <span class="disabled">Previous</span>
        {% endif %}
        <span>Page {{ page }} of {{ total_pages }}</span>
        {% if page < total_pages %}
            <a href="{{ page_url(page + 1) }}">Next</a>
        {% else %}
            <span class="disabled">Next</span>
        {% endif %}
    </nav>
</main>
</body>
</html>
"""


ACCOUNT_HOME_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Account</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; margin: 60px auto; padding: 24px; width: min(100%, 640px); }
        a { color: var(--ui-link, #7c9cff); }
        a.button { background: var(--ui-primary, #7c9cff); border-radius: 7px; color: var(--ui-on-primary, #0b1020); display: inline-block; font-weight: bold; padding: 10px 12px; text-decoration: none; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; }
        input, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; font-size: 1rem; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        code { color: var(--ui-text, #cdd7ff); }
        pre { background: var(--ui-surface, #111318); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; max-height: 360px; overflow: auto; padding: 12px; white-space: pre-wrap; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 10px; text-align: center; }
        .notice.error { border-color: #e45d68; }
        .panel { border-top: 1px solid var(--ui-border, #30333b); margin-top: 18px; padding-top: 18px; }
        .stack { display: grid; gap: 8px; }
    </style>
</head>
<body>
<main>
    <h1>Your Sana-Chan Account</h1>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}

    <section class="panel">
        <h2>Self-Service Requests</h2>
        <p class="muted">Verify the requester, then use the server-scoped export/delete controls below. Two-admin approval remains enforced when configured.</p>
        <table><thead><tr><th scope="col">User</th><th scope="col">Request</th><th scope="col">Status</th></tr></thead><tbody>
        {% for item in privacy_requests %}<tr><td>{{ item.user_id }}</td><td>{{ item.request_type }}<br>{{ item.created_at }}</td><td>{{ item.status }}</td></tr>{% else %}<tr><td colspan="3" class="muted">No privacy requests.</td></tr>{% endfor %}
        </tbody></table>
    </section>
    <table>
        <tbody>
            <tr><th>Username</th><td><code>{{ account.username }}</code></td></tr>
            <tr><th>Email</th><td>{{ account.email or "Not set" }}{% if account.email %} · {{ "Verified" if account.email_verified else "Not verified" }}{% endif %}</td></tr>
            <tr><th>Display name</th><td>{{ account.display_name or account.username }}</td></tr>
            <tr><th>Discord user ID</th><td>{{ account.discord_user_id or "Not linked" }}</td></tr>
            <tr><th>Role</th><td>{{ role_labels.get(account.role, account.role) }}</td></tr>
            <tr><th>Server access</th><td>{{ access_summary }}</td></tr>
            <tr><th>Status</th><td>{{ "Disabled" if account.disabled else "Active" }}</td></tr>
        </tbody>
    </table>
    <section class="panel">
        <h2>Account Details</h2>
        <form method="post" action="{{ url_for('account_update') }}" class="stack">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <label>Email<input name="email" type="email" value="{{ account.email or '' }}" placeholder="optional@example.com"></label>
            <label>Display name<input name="display_name" maxlength="120" value="{{ account.display_name or '' }}" placeholder="Name shown on Sana-Chan"></label>
            <label><input name="notify_discord" type="checkbox" value="1" {% if account.notify_discord %}checked{% endif %}> Send private Discord DM status updates</label>
            <label><input name="notify_email" type="checkbox" value="1" {% if account.notify_email %}checked{% endif %} {% if not account.email_verified %}disabled{% endif %}> Send private email status updates</label>
            {% if account.email and not account.email_verified %}<p>Email updates remain disabled until this address is verified.</p>{% endif %}
            <button type="submit">Save Account Details</button>
        </form>
        {% if account.email and not account.email_verified %}
        <form method="post" action="{{ url_for('account_email_verify_send') }}" class="stack">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <button type="submit">Send Verification Email</button>
        </form>
        {% endif %}
    </section>
    <section class="panel">
        <h2>MyAnimeList Account</h2>
        {% if mal_connection %}
            <p>Connected as <a href="https://myanimelist.net/profile/{{ mal_connection.mal_username|urlencode }}" rel="noopener" target="_blank"><strong>{{ mal_connection.mal_username }}</strong></a>.</p>
            <p>Last sync: {{ mal_connection.last_sync_at or "Not synced yet" }}{% if mal_connection.last_sync_status %} · {{ mal_connection.last_sync_status }}{% endif %}</p>
            {% if mal_connection.last_sync_error %}<p class="notice error">{{ mal_connection.last_sync_error }}</p>{% endif %}
            <form method="post" action="{{ url_for('account_mal_sync') }}" class="stack">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <button type="submit">Sync Anime and Manga Lists</button>
            </form>
            <form method="post" action="{{ url_for('account_mal_disconnect') }}" class="stack">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <button type="submit">Disconnect MyAnimeList</button>
            </form>
        {% elif mal_ready %}
            <p>Sign in at MyAnimeList to securely import your own anime and manga lists. Public username importing remains disabled.</p>
            <a class="button" href="{{ url_for('account_mal_start') }}">Connect MyAnimeList Account</a>
        {% else %}
            <p>MyAnimeList account connection is not configured on this host yet.</p>
            <p>Register the callback <code>{{ mal_callback_url }}</code>, then set <code>SANA_MAL_CLIENT_ID</code> and <code>SANA_MAL_CLIENT_SECRET</code>.</p>
        {% endif %}
    </section>
    <section class="panel">
        <h2>AniList Account</h2>
        {% if anilist_connection %}
            <p>Connected as <a href="https://anilist.co/user/{{ anilist_connection.anilist_username|urlencode }}/" rel="noopener" target="_blank"><strong>{{ anilist_connection.anilist_username }}</strong></a>.</p>
            <p>Last sync: {{ anilist_connection.last_sync_at or "Not synced yet" }}{% if anilist_connection.last_sync_status %} · {{ anilist_connection.last_sync_status }}{% endif %}</p>
            {% if anilist_connection.last_sync_error %}<p class="notice error">{{ anilist_connection.last_sync_error }}</p>{% endif %}
            <form method="post" action="{{ url_for('account_anilist_sync') }}" class="stack">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <button type="submit">Sync Anime and Manga Lists</button>
            </form>
            <p><a class="button" href="{{ url_for('account_anilist_export') }}">Export AniList Backup (JSON)</a></p>
            <form method="post" action="{{ url_for('account_anilist_disconnect') }}" class="stack">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <button type="submit">Disconnect AniList</button>
            </form>
        {% elif anilist_ready %}
            <p>Sign in at AniList to securely import your own anime and manga lists and download a portable JSON backup.</p>
            <a class="button" href="{{ url_for('account_anilist_start') }}">Connect AniList Account</a>
        {% else %}
            <p>AniList account connection is not configured on this host yet.</p>
            <p>Register the callback <code>{{ anilist_callback_url }}</code>, then set <code>SANA_ANILIST_CLIENT_ID</code> and <code>SANA_ANILIST_CLIENT_SECRET</code>.</p>
        {% endif %}
    </section>
    <section class="panel">
        <h2>Authenticate With Code</h2>
        <form method="post" action="{{ url_for('account_auth_code') }}" class="stack">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <label for="account-auth-code">Authentication code</label>
            <input id="account-auth-code" name="auth_code" autocomplete="one-time-code" placeholder="Code from a server admin" required>
            <button type="submit">Authenticate Server Access</button>
        </form>
    </section>
    {% if can_open_admin %}
        <p><a href="{{ url_for('admin_settings', key=admin_key) }}">Open admin dashboard</a></p>
    {% endif %}
    <p>
        <a href="{{ url_for('my_submissions') }}">My submissions</a>
        &middot; <a href="{{ url_for('index') }}">Gallery</a>
        &middot; <a href="{{ url_for('account_logout') }}">Log out</a>
    </p>
</main>
</body>
</html>
"""


ACCOUNT_SERVER_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Choose Sana-Chan Server</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; margin: 60px auto; padding: 24px; width: min(100%, 520px); }
        h1 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        label { display: block; font-weight: bold; margin: 14px 0 6px; }
        select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; font-size: 16px; padding: 10px 12px; width: 100%; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; margin-top: 18px; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 10px; text-align: center; }
        .error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>Choose Server</h1>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    {% if guild_options %}
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="next" value="{{ next_url }}">
            <label for="guild_id">Server</label>
            <select id="guild_id" name="guild_id" required>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}">{{ guild.name }}</option>
                {% endfor %}
            </select>
            <button type="submit">Use This Server</button>
        </form>
    {% else %}
        <p class="muted">Discord did not return any SDAC-configured servers for your account. Join a configured server, then sign in with Discord again.</p>
    {% endif %}
    <p><a href="{{ url_for('account_home') }}">Back to account</a></p>
</main>
</body>
</html>
"""


REPORT_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Report Submission</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; margin: 40px auto; padding: 24px; width: min(100%, 640px); }
        a { color: var(--ui-link, #7c9cff); }
        label { display: block; font-weight: bold; margin: 16px 0 6px; }
        input, textarea, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 16px; padding: 10px 12px; width: 100%; }
        textarea { min-height: 130px; resize: vertical; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; margin-top: 16px; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 12px; }
        .error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>Report Submission {{ submission.id }}</h1>
    <p class="muted">
        {{ submission.username }} &middot; {{ submission.category }}
        {% if submission.guild_name %}&middot; {{ submission.guild_name }}{% endif %}
    </p>
    {% if notice %}
        <div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>
    {% endif %}
    <form method="post">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <label for="reporter_name">Your name or Discord username</label>
        <input id="reporter_name" name="reporter_name" maxlength="120" placeholder="Optional">
        <label for="reason">What should admins review?</label>
        <textarea id="reason" name="reason" maxlength="1000" required></textarea>
        <button type="submit">Send Report</button>
    </form>
    <p><a href="{{ url_for('index', guild_id=submission.guild_id or 'all') }}">Back to submissions</a></p>
</main>
</body>
</html>
"""


USER_PROFILE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ profile.username }} - Sana-Chan Profile</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 900px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>{{ profile.username }}</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key if is_admin else None, guild_id=selected_guild_id or 'all') }}">Submissions</a>
        <a href="{{ url_for('guessing_leaderboard', key=admin_key if is_admin else None, guild_id=selected_guild_id or 'all') }}">Guessing leaderboard</a>
    </nav>
    <section class="panel">
        <h2>Stats</h2>
        <p>Submissions: {{ profile.submissions }}</p>
        <p>Total votes: {{ profile.total_votes }}</p>
        <p>Guessing points: {{ profile.guess_points }}</p>
        <p>Correct guesses: {{ profile.correct_guesses }}</p>
    </section>
    <section class="panel">
        <h2>Recent Submissions</h2>
        <table>
            <thead><tr><th scope="col">ID</th><th scope="col">Server</th><th scope="col">Category</th><th scope="col">Votes</th><th scope="col">Created</th></tr></thead>
            <tbody>
                {% for post in posts %}
                    <tr>
                        <td><a href="{{ url_for('index', q=post.id, guild_id=post.guild_id or 'all', key=admin_key if is_admin else None) }}">{{ post.id }}</a></td>
                        <td>{{ guild_names.get(post.guild_id, post.guild_id) }}</td>
                        <td>{{ post.category }}</td>
                        <td>{{ post.stars or 0 }}</td>
                        <td>{{ post.created_at or post.submitted_at }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No public submissions yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    <section class="panel">
        <h2>Guessing Points By Month</h2>
        <table>
            <thead><tr><th scope="col">Month</th><th scope="col">Points</th></tr></thead>
            <tbody>
                {% for row in monthly_points %}
                    <tr><td>{{ row.month }}</td><td>{{ row.points }}</td></tr>
                {% else %}
                    <tr><td colspan="2" class="muted">No points yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


MY_SUBMISSIONS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>My Sana-Chan Submissions</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 900px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: 12px; justify-content: center; margin-bottom: 20px; }
        .filter-panel { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 18px; padding: 10px; }
        .filter-panel summary { cursor: pointer; font-weight: bold; padding: 6px 8px; }
        .filter-panel form { display: flex; flex-wrap: wrap; gap: 12px; justify-content: center; margin: 12px 0 10px; }
        input, select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 16px; padding: 10px 12px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; }
        .muted { color: var(--ui-muted, #a8adb8); }
        .status { border: 1px solid var(--ui-border, #30333b); border-radius: 999px; display: inline-block; padding: 2px 7px; }
        .pagination { align-items: center; display: flex; gap: 18px; justify-content: center; margin: 22px 0 0; }
        .pagination .disabled { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>My Submissions</h1>
    <nav>
        <a href="{{ url_for('account_home') }}">Account</a>
        <a href="{{ url_for('index', key=admin_key if is_admin else None) }}">Gallery</a>
        <a href="{{ url_for('community_quotes') }}">Quotes</a>
        <a href="{{ url_for('community_events') }}">Events</a>
        <a href="{{ url_for('community_meetups') }}">Meetups</a>
        <a href="{{ url_for('guessing_leaderboard', key=admin_key if is_admin else None) }}">Guessing leaderboard</a>
    </nav>
    <details class="panel filter-panel">
        <summary>Filters</summary>
        <form method="get">
            {% if is_admin %}<input type="hidden" name="key" value="{{ admin_key }}">{% endif %}
            {% if is_admin %}<input name="q" value="{{ search_query }}" placeholder="Discord user ID or username">{% endif %}
            <select name="guild_id">
                <option value="all">All public servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
            <button type="submit">Find Submissions</button>
        </form>
        <p class="muted">{% if is_admin %}Discord user ID is the most accurate search.{% else %}Signed-in users see private moderation status for submissions linked to their Discord account.{% endif %}</p>
    </details>
    {% if identity_missing %}<section class="panel"><p class="muted">Link a Discord account before using My Submissions.</p></section>{% endif %}
    <section class="panel">
        <h2>Media, Quotes, Events, And Meetups</h2>
        <div style="overflow-x:auto"><table>
            <thead><tr><th scope="col">Type</th><th scope="col">Submission</th><th scope="col">Server</th><th scope="col">Status</th><th scope="col">Review Notes</th><th scope="col">Created</th><th scope="col">Actions</th></tr></thead>
            <tbody>
                {% for row in rows %}
                    <tr>
                        <td>{{ row.type }}</td>
                        <td><a href="{{ row.url }}">#{{ row.id }} · {{ row.title }}</a>{% if row.category %}<br><span class="muted">{{ row.category }}</span>{% endif %}</td>
                        <td>{{ guild_names.get(row.guild_id, row.guild_id) }}</td>
                        <td><span class="status">{{ row.status.title() }}</span></td>
                        <td>{{ row.review_notes or '' }}</td>
                        <td>{{ row.created_at }}</td>
                        <td>{% if row.edit_url %}<a href="{{ row.edit_url }}">Edit / withdraw</a>{% else %}<span class="muted">Locked after review</span>{% endif %}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="7" class="muted">No matching submissions yet.</td></tr>
                {% endfor %}
            </tbody>
        </table></div>
        <nav class="pagination">
            {% if page > 1 %}
                <a href="{{ page_url(page - 1) }}">Previous</a>
            {% else %}
                <span class="disabled">Previous</span>
            {% endif %}
            <span>Page {{ page }} of {{ total_pages }}</span>
            {% if page < total_pages %}
                <a href="{{ page_url(page + 1) }}">Next</a>
            {% else %}
                <span class="disabled">Next</span>
            {% endif %}
        </nav>
    </section>
</main>
</body>
</html>
"""


AUDIT_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Audit Log</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { margin-bottom: 24px; text-align: center; }
        .audit-row {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 10px;
            margin: 12px 0;
            padding: 14px;
        }
        .meta { color: var(--ui-muted, #a8adb8); font-size: .875rem; }
        .pagination {
            display: flex;
            gap: 18px;
            justify-content: center;
            margin-top: 30px;
        }
        .disabled { color: #777; }
        .filter-panel {
            border: 1px solid var(--border);
            border-radius: 8px;
            margin: 0 auto 30px;
            max-width: 980px;
            padding: 10px;
        }
        .filter-panel summary {
            cursor: pointer;
            font-weight: bold;
            padding: 6px 8px;
        }
        .filter form {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            justify-content: center;
            margin-bottom: 24px;
        }
        input, select, button, textarea {
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 7px;
            font-size: 1rem;
            padding: 8px 10px;
        }
        textarea { box-sizing: border-box; min-height: 120px; width: 100%; }
        button {
            background: var(--ui-primary, #7c9cff);
            color: var(--ui-on-primary, #0b1020);
            cursor: pointer;
            font-weight: bold;
        }
    </style>
</head>
<body>
<main>
    <h1>Sana-Chan Audit Log</h1>
    <nav><a href="{{ url_for('index', key=admin_key) }}">Back to submissions</a></nav>
    <nav><a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a></nav>
    <nav><a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a></nav>
    <nav><a href="{{ url_for('event_log.manage', key=admin_key) }}">Discord Event Log</a></nav>
    <nav><a href="{{ url_for('admin_logout') }}">Log out</a></nav>
    <section class="filter">
        <form method="get" action="{{ url_for('audit_log') }}">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <select name="guild_id">
                <option value="all">All Discord Servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>
                        {{ guild.name }}
                    </option>
                {% endfor %}
            </select>
            <select name="action">
                <option value="">All Actions</option>
                {% for action in action_options %}
                    <option value="{{ action }}" {% if action_filter == action %}selected{% endif %}>{{ action }}</option>
                {% endfor %}
            </select>
            <input type="search" name="q" value="{{ search_query }}" placeholder="Search audit text" aria-label="Search audit text">
            <input name="actor" value="{{ actor_filter }}" placeholder="Actor user/name" aria-label="Actor user or name">
            <input type="date" name="date_from" value="{{ date_from }}" aria-label="From date">
            <input type="date" name="date_to" value="{{ date_to }}" aria-label="To date">
            <button type="submit">Filter</button>
        </form>
    </section>
    {% for row in rows %}
        <article class="audit-row">
            <strong>{{ row.action }}</strong>
            {% if row.target_type or row.target_id %}
                {{ row.target_type or "target" }} {{ row.target_id or "unknown" }}
            {% endif %}
            <div class="meta">
                {{ row.actor_username or "unknown" }}
                &middot; {{ row.created_at }}
                {% if row.guild_id %}&middot; guild {{ row.guild_id }}{% endif %}
            </div>
            {% if row.details %}<div>{{ row.details }}</div>{% endif %}
        </article>
    {% else %}
        <p>No audit events recorded.</p>
    {% endfor %}
    <nav class="pagination">
        {% if page > 1 %}
            <a href="{{ url_for('audit_log', key=admin_key, page=page - 1, guild_id=selected_guild_id or 'all', action=action_filter, q=search_query, actor=actor_filter, date_from=date_from, date_to=date_to) }}">Previous</a>
        {% else %}
            <span class="disabled">Previous</span>
        {% endif %}
        <span>Page {{ page }} of {{ total_pages }}</span>
        {% if page < total_pages %}
            <a href="{{ url_for('audit_log', key=admin_key, page=page + 1, guild_id=selected_guild_id or 'all', action=action_filter, q=search_query, actor=actor_filter, date_from=date_from, date_to=date_to) }}">Next</a>
        {% else %}
            <span class="disabled">Next</span>
        {% endif %}
    </nav>
</main>
</body>
</html>
"""


GUESSING_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Guessing Leaderboard</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav {
            display: flex;
            flex-wrap: wrap;
            gap: 14px;
            justify-content: center;
            margin-bottom: 24px;
        }
        .channel {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 12px;
            margin: 16px 0;
            padding: 16px;
        }
        table {
            border-collapse: collapse;
            width: 100%;
        }
        th, td {
            border-bottom: 1px solid var(--ui-border, #30333b);
            padding: 10px;
            text-align: left;
        }
        .filter-panel { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 24px; padding: 10px; }
        .filter-panel summary { cursor: pointer; font-weight: bold; padding: 6px 8px; }
        .filter-panel form {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            justify-content: center;
            margin: 12px 0 10px;
        }
        select, button {
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 7px;
            font-size: 16px;
            padding: 10px 12px;
        }
        button {
            background: var(--ui-primary, #7c9cff);
            color: var(--ui-on-primary, #0b1020);
            cursor: pointer;
            font-weight: bold;
        }
        .empty {
            color: var(--ui-muted, #a8adb8);
            text-align: center;
        }
    </style>
</head>
<body>
<main>
    <h1>Guessing Leaderboard</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key if is_admin else None) }}">Submissions</a>
        <a href="{{ url_for('servers') }}">Servers</a>
        <a href="{{ url_for('guessing_leaderboard', key=admin_key if is_admin else None) }}">Guessing leaderboard</a>
        <a href="{{ url_for('achievements', key=admin_key if is_admin else None) }}">Achievements</a>
        {% if is_admin %}
            <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
            <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
            <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
            <a href="{{ url_for('admin_logout') }}">Log out</a>
        {% endif %}
    </nav>
    <details class="filter-panel">
        <summary>Filters</summary>
    <form method="get" action="{{ url_for('guessing_leaderboard') }}">
        {% if is_admin %}
            <input type="hidden" name="key" value="{{ admin_key }}">
        {% endif %}
        <select name="guild_id" aria-label="Discord server">
            <option value="all">All Discord Servers</option>
            {% for guild in guild_options %}
                <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>
                    {{ guild.name }}
                </option>
            {% endfor %}
        </select>
        <select name="month" aria-label="Month">
            {% for available_month in months %}
                <option value="{{ available_month }}" {% if month == available_month %}selected{% endif %}>
                    {{ available_month }}
                </option>
            {% endfor %}
        </select>
        <button type="submit">Filter</button>
    </form>
    </details>
    <p class="muted">Viewing: {{ selected_guild_name }}</p>

    <h2>Cross-Server Ranking - {{ month }}</h2>
    {% if cross_server_scores %}
        <section class="channel">
            <table>
                <thead>
                    <tr>
                        <th scope="col">Rank</th>
                        <th scope="col">User</th>
                        <th scope="col">Total Points</th>
                        <th scope="col">Servers</th>
                    </tr>
                </thead>
                <tbody>
                    {% for row in cross_server_scores %}
                        <tr>
                            <td>{{ loop.index }}</td>
                            <td>{{ row.username }}</td>
                            <td>{{ row.points }}</td>
                            <td>{{ row.server_count }}</td>
                        </tr>
                    {% endfor %}
                </tbody>
            </table>
        </section>
    {% else %}
        <p class="empty"><strong>No cross-server points this month yet.</strong>Points appear here once members play Sana's games.</p>
    {% endif %}
    <nav>
        {% if page > 1 %}
            <a href="{{ page_url(page - 1) }}">Previous</a>
        {% endif %}
        <span>Page {{ page }} of {{ total_pages }}</span>
        {% if page < total_pages %}
            <a href="{{ page_url(page + 1) }}">Next</a>
        {% endif %}
    </nav>

    <h2>{{ selected_guild_name }} Channel Rankings - {{ month }}</h2>
    {% if grouped_scores %}
        {% for group in grouped_scores %}
            <section class="channel">
                <h2>{{ group.guild_name }} - Channel {{ group.channel_id }}</h2>
                <table>
                    <thead>
                        <tr>
                            <th scope="col">Rank</th>
                            <th scope="col">User</th>
                            <th scope="col">Points</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for row in group.rows %}
                            <tr>
                                <td>{{ loop.index }}</td>
                                <td>{{ row.username }}</td>
                                <td>{{ row.points }}</td>
                            </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </section>
        {% endfor %}
    {% else %}
        <p class="empty"><strong>No guessing points this month yet.</strong>Points appear here after the first guessing round.</p>
    {% endif %}
</main>
</body>
</html>
"""


SERVERS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Servers</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 900px); }
        h1 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav {
            display: flex;
            gap: 14px;
            justify-content: center;
            margin-bottom: 24px;
        }
        .server {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 12px;
            margin: 14px 0;
            padding: 16px;
        }
        .meta { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>Sana-Chan Servers</h1>
    <nav>
        <a href="{{ url_for('index') }}">Submissions</a>
        <a href="{{ url_for('guessing_leaderboard') }}">Guessing leaderboard</a>
        <a href="{{ url_for('achievements') }}">Achievements</a>
    </nav>
    {% for server in servers %}
        <article class="server">
            <h2><a href="{{ url_for('server_profile', guild_id=server.id) }}">{{ server.name }}</a></h2>
            <p class="meta">
                {{ server.submissions }} submission(s)
                &middot; {{ server.guess_points }} guessing point(s)
                &middot; {{ server.categories }} categor{{ "y" if server.categories == 1 else "ies" }}
            </p>
            <p>
                <a href="{{ url_for('index', guild_id=server.id) }}">Gallery</a>
                &middot;
                <a href="{{ url_for('guessing_leaderboard', guild_id=server.id) }}">Leaderboard</a>
            </p>
        </article>
    {% else %}
        <p>No Discord servers are configured yet.</p>
    {% endfor %}
</main>
</body>
</html>
"""


SERVER_PROFILE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ server.name }} - SDAC</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 900px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav {
            display: flex;
            gap: 14px;
            justify-content: center;
            margin-bottom: 24px;
        }
        .panel {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 12px;
            margin: 14px 0;
            padding: 16px;
        }
    </style>
</head>
<body>
<main>
    <h1>{{ server.name }}</h1>
    <nav>
        <a href="{{ url_for('servers') }}">All servers</a>
        <a href="{{ url_for('index', guild_id=server.id) }}">Gallery</a>
        <a href="{{ url_for('guessing_leaderboard', guild_id=server.id) }}">Leaderboard</a>
        <a href="{{ url_for('achievements', guild_id=server.id) }}">Achievements</a>
    </nav>
    <section class="panel">
        <h2>Stats</h2>
        <p>Submissions: {{ stats.submissions }}</p>
        <p>Guessing points: {{ stats.guess_points }}</p>
        <p>Categories: {{ stats.categories }}</p>
    </section>
    <section class="panel">
        <h2>Top Submissions</h2>
        {% for post in top_posts %}
            <p><strong>{{ post.category }}</strong> - {{ post.username }} - {{ post.stars or 0 }} vote(s)</p>
        {% else %}
            <p>No submissions yet.</p>
        {% endfor %}
    </section>
    <section class="panel">
        <h2>Top Guessers</h2>
        {% for row in top_guessers %}
            <p>{{ loop.index }}. {{ row.username }} - {{ row.points }} point(s)</p>
        {% else %}
            <p>No guessing points yet.</p>
        {% endfor %}
    </section>
</main>
</body>
</html>
"""


ACHIEVEMENTS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Achievements</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 900px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav, form {
            display: flex;
            flex-wrap: wrap;
            gap: 14px;
            justify-content: center;
            margin-bottom: 24px;
        }
        select, button {
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 7px;
            font-size: 16px;
            padding: 10px 12px;
        }
        button {
            background: var(--ui-primary, #7c9cff);
            color: var(--ui-on-primary, #0b1020);
            cursor: pointer;
            font-weight: bold;
        }
        table { border-collapse: collapse; width: 100%; }
        th, td {
            border-bottom: 1px solid var(--ui-border, #30333b);
            padding: 10px;
            text-align: left;
            vertical-align: top;
        }
        .panel {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 12px;
            margin: 14px 0;
            padding: 16px;
        }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Achievements</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key if is_admin else None) }}">Submissions</a>
        <a href="{{ url_for('servers') }}">Servers</a>
        <a href="{{ url_for('guessing_leaderboard', key=admin_key if is_admin else None) }}">Guessing leaderboard</a>
    </nav>
    <form method="get" action="{{ url_for('achievements') }}">
        {% if is_admin %}<input type="hidden" name="key" value="{{ admin_key }}">{% endif %}
        <select name="guild_id">
            <option value="all">All Discord Servers</option>
            {% for guild in guild_options %}
                <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
            {% endfor %}
        </select>
        <select name="month">
            {% for available_month in months %}
                <option value="{{ available_month }}" {% if month == available_month %}selected{% endif %}>{{ available_month }}</option>
            {% endfor %}
        </select>
        <button type="submit">Filter</button>
    </form>
    <section class="panel">
        <h2>Monthly Guessing Winner</h2>
        {% if top_guesser %}
            <p>{{ top_guesser.username }} - {{ top_guesser.points }} point(s)</p>
        {% else %}
            <p>No guessing points for this month.</p>
        {% endif %}
    </section>
    <section class="panel">
        <h2>Most Voted Submission</h2>
        {% if top_submission %}
            <p>{{ top_submission.username }} - {{ top_submission.category }} - {{ top_submission.stars or 0 }} vote(s)</p>
        {% else %}
            <p>No submissions for this month.</p>
        {% endif %}
    </section>
    <section class="panel">
        <h2>Top Submitter</h2>
        {% if top_submitter %}
            <p>{{ top_submitter.username }} - {{ top_submitter.submission_count }} submission(s)</p>
        {% else %}
            <p>No submitter stats for this month.</p>
        {% endif %}
    </section>
    <section class="panel">
        <h2>Achievement Totals</h2>
        <table>
            <thead><tr><th scope="col">Achievement</th><th scope="col">Awards</th></tr></thead>
            <tbody>
                {% for row in achievement_totals %}
                    <tr><td>{{ row.label }}</td><td>{{ row.award_count }}</td></tr>
                {% else %}
                    <tr><td colspan="2" class="muted">No achievements have been awarded for this view yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    <section class="panel">
        <h2>Recent Achievement Awards</h2>
        <table>
            <thead><tr><th scope="col">User</th><th scope="col">Achievement</th><th scope="col">Details</th><th scope="col">Awarded</th></tr></thead>
            <tbody>
                {% for row in achievement_rows %}
                    <tr>
                        <td>{{ row.username }}</td>
                        <td>{{ row.label }}{% if row.month %}<br><code>{{ row.month }}</code>{% endif %}</td>
                        <td>{{ row.details or "" }}</td>
                        <td>{{ row.awarded_at }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="4" class="muted">No recent achievements for this view yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


GAME_LIBRARY_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Game Library</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 69rem); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav {
            display: flex;
            flex-wrap: wrap;
            gap: 14px;
            justify-content: center;
            margin-bottom: 24px;
        }
        .panel {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 12px;
            margin: 16px 0;
            padding: 16px;
        }
        table {
            border-collapse: collapse;
            width: 100%;
        }
        th, td {
            border-bottom: 1px solid var(--ui-border, #30333b);
            padding: 10px;
            text-align: left;
            vertical-align: top;
        }
        input, select, textarea, button {
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 7px;
            font-size: 1rem;
            padding: 8px 10px;
        }
        input, select, textarea { width: 100%; }
        input[type="checkbox"] { width: auto; }
        textarea { min-height: 84px; resize: vertical; }
        button {
            background: var(--ui-primary, #7c9cff);
            color: var(--ui-on-primary, #0b1020);
            cursor: pointer;
            font-weight: bold;
            width: auto;
        }
        .danger {
            background: #e45d68;
            color: white;
        }
        .notice {
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 8px;
            margin: 0 auto 20px;
            padding: 12px;
            text-align: center;
        }
        .notice.error { border-color: #e45d68; }
        .grid {
            display: grid;
            gap: 12px;
            grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
        }
        .actions form {
            display: inline-block;
            margin: 0 6px 6px 0;
        }
        .actions button { padding: 7px 8px; }
                .queued { color: #ffd75e; }
        .running { color: var(--ui-link, #7c9cff); }
        .complete { color: var(--ui-success-text, #63c174); }
        .failed { color: #e45d68; }
        .import-hint { margin-top: 0; text-align: center; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Game Library</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_seasons', key=admin_key) }}">Seasons</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_analytics', key=admin_key) }}">Analytics</a>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
        <a href="{{ url_for('admin_jobs', key=admin_key) }}">Jobs</a>
        <a href="{{ url_for('admin_privacy', key=admin_key) }}">Privacy</a>
        <a href="{{ url_for('admin_onboarding', key=admin_key) }}">Onboarding</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>

    {% if notice %}
        <div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>
    {% endif %}

    <section class="panel">
        <h2>Add Guess Item</h2>
        <p class="muted">
            Add reusable media and answers here, then start one in Discord with
            <code>/startlibrarygame #channel item_id</code>. Use <code>|</code>
            between alternate answers, for example <code>Jack Black|Jables</code>.
            Matching ignores capitalization and special characters.
        </p>
        <form method="post" enctype="multipart/form-data" action="{{ url_for('admin_game_library') }}">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="create_item">
            <div class="grid">
                <label>Discord server
                    <select name="guild_id" required>
                        {% for guild in guild_options %}
                            <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                        {% endfor %}
                    </select>
                </label>
                <label>Title
                    <input name="title" maxlength="120" placeholder="Optional display title">
                </label>
                <label>Answer and aliases
                    <input name="answer" required maxlength="300" placeholder="Minecraft: The Movie | Minecraft Movie">
                </label>
                <label>Category
                    <input name="category" maxlength="80" placeholder="movie, game, music, etc.">
                </label>
                <label>Pack
                    <input name="pack_name" maxlength="80" placeholder="Movie night, music pack, season 1">
                </label>
                <label>Tags
                    <input name="tags" maxlength="400" placeholder="easy, 2000s, comedy">
                </label>
                <label>Auto hint minutes
                    <input name="auto_hint_minutes" type="number" min="0" max="1440" value="0">
                </label>
                <label>Media
                    <input name="media" type="file" required>
                </label>
            </div>
            <label>
                <input type="hidden" name="enabled" value="0">
                <input name="enabled" type="checkbox" value="1" checked>
                Enabled for scheduled/random library games
            </label>
            <p class="muted">Maximum file size: {{ max_file_label }}.</p>
            <label>Prompt text
                <textarea name="prompt_text" maxlength="{{ max_text_length }}" placeholder="Optional text shown with the media"></textarea>
            </label>
            <label>Custom hint
                <textarea name="hint_text" maxlength="500" placeholder="Optional hint included in generated hints"></textarea>
            </label>
            <label>Admin notes
                <textarea name="notes" maxlength="1000" placeholder="Optional private notes for admins"></textarea>
            </label>
            <p><button type="submit">Add Library Item</button></p>
        </form>
    </section>

    <section class="panel">
        <h2>Bulk Import Guess Items</h2>
        <p class="muted">
            Upload a CSV to add many guess items at once. Add an optional media archive when
            rows include <code>media_filename</code>. Supported media includes PNG, GIF,
            MP3, MP4, WAV, and the other normal Sana-Chan media formats. The importer matches
            the CSV value to a file in the archive by full path or filename, stores the media in the normal
            Game Library folder, and leaves rows without matching media as drafts.
            Use <code>status=active</code> only for rows with media; text-only or missing-media
            rows are kept as drafts until media is attached.
            <a href="{{ url_for('download_guess_bulk_import_example', key=admin_key) }}">Download an example CSV</a>.
        </p>
        <p class="muted">
            Quick setup: put files such as <code>skyline.png</code>, <code>anime/clip.mp4</code>,
            <code>audio/theme.mp3</code>, or <code>audio/line.wav</code> in a media archive, then put the same
            value in the CSV <code>media_filename</code> column. Leave
            <code>media_filename</code> blank for quote/clue-only drafts.
        </p>
        <form method="post" enctype="multipart/form-data" action="{{ url_for('admin_game_library') }}">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="bulk_import">
            <div class="grid">
                <label>Discord server
                    <select name="guild_id" required>
                        {% for guild in guild_options %}
                            <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                        {% endfor %}
                    </select>
                </label>
                <label>CSV file
                    <input name="csv_file" type="file" accept=".csv,text/csv" required>
                </label>
                <label>Media archive (optional)
                    <input name="media_zip" type="file" accept=".zip,.7z,.tar,.tgz,.tar.gz,.rar,application/zip,application/x-7z-compressed,application/x-tar,application/vnd.rar">
                </label>
            </div>
            <p><button type="submit">Import Drafts</button></p>
        </form>
            <div class="notice">
                <strong>Import preview:</strong> after upload, CSV-only imports report totals immediately. CSV + archive imports show a queued job first, then update Recent Imports with archive indexing, rows seen, media matches, missing media, skipped rows, and any extraction error. If a job stays queued, open Jobs or Install Doctor to verify the dashboard worker is running.
            </div>
    </section>

        <section class="panel">
        <h2>Recent Imports</h2>
        <p class="muted import-hint">
            CSV-only imports finish during the upload request. Imports with a media archive run as background jobs;
            refresh this page to see extraction progress or open <a href="{{ url_for('admin_jobs', key=admin_key, guild_id=selected_guild_id or 'all') }}">Jobs</a> for the full log.
        </p>
        <table>
            <thead>
                <tr>
                    <th scope="col">Job</th>
                    <th scope="col">Files Accepted</th>
                    <th scope="col">Status</th>
                    <th scope="col">Extraction</th>
                    <th scope="col">Imported</th>
                    <th scope="col">When</th>
                    <th scope="col">Actions</th>
                </tr>
            </thead>
            <tbody>
                {% for job in import_jobs %}
                    <tr>
                        <td><code>#{{ job.id }}</code></td>
                        <td>
                            CSV: <code>{{ job.csv_filename or "unknown" }}</code><br>
                            Archive: {% if job.archive_filename %}<code>{{ job.archive_filename }}</code>{% else %}<span class="muted">none</span>{% endif %}
                            {% if job.archive_size_label %}<br><span class="muted">{{ job.archive_size_label }}</span>{% endif %}
                        </td>
                        <td class="{{ job.status }}">
                            {{ job.status }}<br>
                            <span class="muted">{{ job.stage_label }}</span>
                            {% if job.error %}<br><span class="failed">{{ job.error }}</span>{% endif %}
                        </td>
                        <td>
                            Stage: <code>{{ job.stage }}</code><br>
                            Media entries indexed: {{ job.media_entries }}<br>
                            Rows seen: {{ job.rows_seen }}
                        </td>
                        <td>
                            Items: {{ job.imported }}<br>
                            Media attached: {{ job.attached_media }}<br>
                            Missing media: {{ job.missing_media }}<br>
                            Skipped rows: {{ job.skipped }}
                        </td>
                        <td>
                            Created: {{ job.created_at or "" }}<br>
                            Started: {{ job.started_at or "" }}<br>
                            Finished: {{ job.finished_at or "" }}
                        </td>
                        <td>
                            {% if job.can_cancel %}
                                <form method="post" action="{{ url_for('admin_game_library') }}" onsubmit="return confirm('Cancel this import job?');">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="cancel_import">
                                    <input type="hidden" name="guild_id" value="{{ selected_guild_id or 'all' }}">
                                    <input type="hidden" name="job_id" value="{{ job.id }}">
                                    <button class="danger" type="submit">Cancel</button>
                                </form>
                            {% endif %}
                            {% if job.can_retry %}
                                <form method="post" action="{{ url_for('admin_game_library') }}">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="retry_import">
                                    <input type="hidden" name="guild_id" value="{{ selected_guild_id or 'all' }}">
                                    <input type="hidden" name="job_id" value="{{ job.id }}">
                                    <button type="submit">Retry</button>
                                </form>
                            {% endif %}
                            {% if job.can_delete_files %}
                                <form method="post" action="{{ url_for('admin_game_library') }}" onsubmit="return confirm('Delete staged CSV/archive files for this failed import?');">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="delete_import_files">
                                    <input type="hidden" name="guild_id" value="{{ selected_guild_id or 'all' }}">
                                    <input type="hidden" name="job_id" value="{{ job.id }}">
                                    <button class="danger" type="submit">Delete Files</button>
                                </form>
                            {% endif %}
                            {% if not job.can_cancel and not job.can_retry and not job.can_delete_files %}
                                <span class="muted">-</span>
                            {% endif %}
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="7" class="muted">No recent CSV or media archive imports yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Saved Items</h2>
        <form method="get" action="{{ url_for('admin_game_library') }}">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <select name="guild_id">
                <option value="all">All Discord Servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
            <button type="submit">Filter</button>
        </form>
        <form method="post" action="{{ url_for('admin_game_library') }}" onsubmit="return prepareBulkLibraryAction(this);">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="bulk_item_action">
            <input type="hidden" name="guild_id" value="{{ selected_guild_id or 'all' }}">
            <input type="hidden" name="item_ids" value="">
            <div class="actions">
                <button type="submit" name="bulk_action" value="enable">Enable Selected</button>
                <button type="submit" name="bulk_action" value="disable">Disable Selected</button>
                <button class="danger" type="submit" name="bulk_action" value="delete">Delete Selected</button>
            </div>
        </form>
        <table>
            <thead>
                <tr>
                    <th scope="col"><input type="checkbox" aria-label="Select all saved items" onclick="toggleLibraryItems(this)"></th>
                    <th scope="col">ID</th>
                    <th scope="col">Server</th>
                    <th scope="col">Title / Answer</th>
                    <th scope="col">Media</th>
                    <th scope="col">Status</th>
                    <th scope="col">Used</th>
                    <th scope="col">Actions</th>
                </tr>
            </thead>
            <tbody>
                {% for item in items %}
                    <tr>
                        <td><input class="library-item-selector" type="checkbox" value="{{ item.id }}" aria-label="Select saved item {{ item.id }}"></td>
                        <td><code>{{ item.id }}</code></td>
                        <td>{{ item.guild_name }}</td>
                        <td>
                            <strong>{{ item.title or item.answer_display }}</strong><br>
                            Answer: <code>{{ item.answer_display }}</code><br>
                            Aliases: {{ item.alias_count }}<br>
                            {% if item.category %}Category: {{ item.category }}<br>{% endif %}
                            {% if item.pack_name %}Pack: {{ item.pack_name }}<br>{% endif %}
                            {% if item.tags %}Tags: {{ item.tags|join(', ') }}<br>{% endif %}
                            {% if item.prompt_text %}<span class="muted">{{ item.prompt_text }}</span>{% endif %}
                            {% if item.notes %}<br><span class="muted">Notes: {{ item.notes }}</span>{% endif %}
                        </td>
                        <td>
                            {% if item.media_url %}
                                <a href="{{ item.media_url }}" target="_blank">{{ item.media_name }}</a>
                            {% else %}
                                <span class="muted">No media attached</span>
                            {% endif %}
                            <br>{{ item.media_type }}{% if item.size_label %} - {{ item.size_label }}{% endif %}
                        </td>
                        <td>
                            <code>{{ item.status }}</code><br>
                            <span class="{{ '' if item.enabled else 'muted' }}">{{ "Enabled" if item.enabled else "Picker disabled" }}</span>
                        </td>
                        <td>
                            {{ item.times_used or 0 }} time(s)<br>
                            <span class="muted">Last: {{ item.last_used_at or "Never" }}</span><br>
                            <span class="muted">Created: {{ item.created_at or "" }}</span>
                        </td>
                        <td class="actions">
                            <details>
                                <summary>Edit / attach media</summary>
                                <form method="post" enctype="multipart/form-data" action="{{ url_for('admin_game_library') }}">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="update_item">
                                    <input type="hidden" name="guild_id" value="{{ selected_guild_id or 'all' }}">
                                    <input type="hidden" name="item_id" value="{{ item.id }}">
                                    <input name="title" value="{{ item.title or '' }}" placeholder="Title">
                                    <input name="answer" value="{{ item.answer_display }}" placeholder="Answer | Alias">
                                    <input name="category" value="{{ item.category or '' }}" placeholder="Category">
                                    <input name="pack_name" value="{{ item.pack_name or '' }}" placeholder="Pack">
                                    <input name="tags" value="{{ item.tags|join(', ') }}" placeholder="Tags">
                                    <input name="auto_hint_minutes" type="number" min="0" max="1440" value="{{ item.auto_hint_minutes or 0 }}">
                                    <textarea name="prompt_text" placeholder="Prompt text">{{ item.prompt_text or '' }}</textarea>
                                    <textarea name="hint_text" placeholder="Hint text">{{ item.hint_text or '' }}</textarea>
                                    <textarea name="notes" placeholder="Admin notes">{{ item.notes or '' }}</textarea>
                                    <select name="status">
                                        {% for status in ["draft", "active", "disabled"] %}
                                            <option value="{{ status }}" {% if item.status == status %}selected{% endif %}>{{ status }}</option>
                                        {% endfor %}
                                    </select>
                                    <label>
                                        <input type="hidden" name="enabled" value="0">
                                        <input name="enabled" type="checkbox" value="1" {% if item.enabled %}checked{% endif %}>
                                        Enabled for scheduled/random games
                                    </label>
                                    <input name="media" type="file">
                                    <button type="submit">Save Item</button>
                                </form>
                            </details>
                            {% if item.media_url %}
                                <form method="post" action="{{ url_for('admin_game_library') }}">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="set_status">
                                    <input type="hidden" name="guild_id" value="{{ selected_guild_id or 'all' }}">
                                    <input type="hidden" name="item_id" value="{{ item.id }}">
                                    <input type="hidden" name="status" value="{{ 'disabled' if item.status == 'active' else 'active' }}">
                                    <button type="submit">{{ 'Disable' if item.status == 'active' else 'Enable' }}</button>
                                </form>
                            {% else %}
                                <span class="muted">Create a media item to activate.</span>
                            {% endif %}
                            <form method="post" action="{{ url_for('admin_game_library') }}">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="delete_item">
                                <input type="hidden" name="guild_id" value="{{ selected_guild_id or 'all' }}">
                                <input type="hidden" name="item_id" value="{{ item.id }}">
                                <button class="danger" type="submit">Delete</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="8" class="muted">No game library items yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
<script>
function selectedLibraryItemIds() {
    return Array.from(document.querySelectorAll(".library-item-selector:checked"))
        .map((item) => item.value)
        .filter(Boolean);
}
function toggleLibraryItems(source) {
    document.querySelectorAll(".library-item-selector").forEach((item) => {
        item.checked = source.checked;
    });
}
function prepareBulkLibraryAction(form) {
    const ids = selectedLibraryItemIds();
    if (!ids.length) {
        alert("Select at least one saved item.");
        return false;
    }
    const submitter = document.activeElement;
    const action = submitter && submitter.name === "bulk_action" ? submitter.value : "update";
    const labels = {enable: "enable", disable: "disable", delete: "delete"};
    const label = labels[action] || "update";
    if (!confirm(`Bulk ${label} ${ids.length} saved item(s)?`)) {
        return false;
    }
    form.querySelector('input[name="item_ids"]').value = ids.join(",");
    return true;
}
</script>
</body>
</html>
"""


ANIME_ACTIVITIES_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Anime Activities</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .grid { display: grid; gap: clamp(0.65rem, 1.5vw, 0.85rem); grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); }
        .card { background: var(--ui-surface, #111318); border: 1px solid var(--ui-border, #30333b); border-radius: 0.5rem; padding: clamp(0.75rem, 1.8vw, 0.9rem); }
        .card h3 { margin: 0 0 8px; }
        .muted { color: var(--ui-muted, #a8adb8); }
        .warning { border-color: #f59e0b; color: #ffd28a; }
        .commands { display: grid; gap: clamp(0.65rem, 1.5vw, 0.85rem); grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); }
        .commands code { display: block; white-space: normal; }
        .actions { align-items: end; display: grid; gap: 0.75rem; grid-template-columns: minmax(0, 1fr) auto; }
        input, select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 0.45rem; box-sizing: border-box; font-size: 0.95rem; padding: 0.55rem 0.65rem; }
        select { width: 100%; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: 800; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 0.5rem; margin: 0 0 1rem; padding: 0.75rem; text-align: center; }
        .notice.error { border-color: #e45d68; }
        code { color: var(--ui-text, #cdd7ff); }
        @media (max-width: 44rem) { .actions { grid-template-columns: 1fr; } button { width: 100%; } }
    </style>
</head>
<body>
<main>
    <h1>Anime Activities</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
        <a href="{{ url_for('admin_polls', key=admin_key) }}">Polls</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    <section class="panel warning">
        <h2>Experimental Notice</h2>
        <p>{{ retirement_note }}</p>
        <p class="muted">These slash commands are enabled by default and sync to Discord when the bot starts. Set <code>SDAC_ENABLE_ANIME_COMMANDS=0</code> before startup if you want to hide them. Individual modes may change or be removed.</p>
    </section>
    <section class="panel">
        <h2>Seed All Activities</h2>
        <p class="muted">Create one draft Game Library item for every anime activity key. Drafts include prompts, tags, pack names, and admin notes; attach media and replace answers before activating them.</p>
        <form class="actions" method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="seed_anime_library">
            <label>Discord server
                <select name="guild_id" required>
                    {% for guild in guild_options %}
                        <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                    {% endfor %}
                </select>
            </label>
            <button type="submit">Seed Drafts</button>
        </form>
    </section>
    <section class="panel">
        <h2>Implemented Entry Points</h2>
        <div class="commands">
            <div class="card"><code>/animeevent activity #channel details</code><p>Post an activity prompt to Discord using one of the keys below.</p></div>
            <div class="card"><code>/animechallenge mode prompt answer hint</code><p>Create a Game Library item for anime guessing modes.</p></div>
            <div class="card"><code>/animeprofile favorites watching</code><p>Let users save favorite anime and currently watching notes.</p></div>
            <div class="card"><code>/sana → Anime Profile → Connect Anime Accounts</code><p>Sign into MyAnimeList or AniList to sync Anime and Manga lists. AniList also supports JSON backup export, and MAL XML remains available as a fallback.</p></div>
            <div class="card"><code>/animeleaderboard month</code><p>Show a combined anime score from submission votes and guessing points.</p></div>
        </div>
    </section>
    {% for group in catalog %}
        <section class="panel">
            <h2>{{ group["category"] }}</h2>
            <div class="grid">
                {% for item in group["items"] %}
                    <article class="card">
                        <h3>{{ item["name"] }}</h3>
                        <p><code>{{ activity_key(item["name"]) }}</code></p>
                        <p>{{ item["summary"] }}</p>
                        <p class="muted"><strong>Note:</strong> {{ retirement_note }}</p>
                    </article>
                {% endfor %}
            </div>
        </section>
    {% endfor %}
</main>
</body>
</html>
"""


USERS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Users</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1120px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, select, button, textarea { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; padding: 8px 10px; }
        textarea { min-height: 70px; width: min(100%, 520px); }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        button.secondary { background: transparent; color: var(--ui-text, #f4f5f7); }
        .danger { background: #e45d68; color: #19080b; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0 auto 20px; padding: 12px; text-align: center; overflow-wrap: anywhere; }
        .notice.error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        .stack { display: grid; gap: 8px; }
        .row { align-items: center; display: flex; flex-wrap: wrap; gap: 8px; }
        .server-role { align-items: center; display: grid; gap: 6px; grid-template-columns: minmax(8rem, 1fr) auto auto; margin: 0 0 6px; }
        .badge { border: 1px solid var(--ui-border, #30333b); border-radius: 999px; display: inline-block; font-size: .75rem; margin-top: 4px; padding: 2px 8px; }
        .badge.strong { border-color: var(--ui-primary, #7c9cff); color: var(--ui-primary, #7c9cff); }
        summary { cursor: pointer; }
        .edit-details > summary { color: var(--ui-link, #7c9cff); padding: 6px 0; }
        .edit-details form { margin-top: 6px; max-width: 420px; }
        .account-search input[type="search"] { flex: 1 1 16rem; min-width: 0; }
        .accounts { border-top: 1px solid var(--ui-border, #30333b); margin-top: 12px; }
        .account { border-bottom: 1px solid var(--ui-border, #30333b); scroll-margin-top: 80px; }
        .account > summary, .fold > summary { align-items: center; display: flex; gap: 12px; list-style: none; }
        .account > summary { min-height: 44px; padding: 4px 6px; }
        .account > summary::-webkit-details-marker, .fold > summary::-webkit-details-marker { display: none; }
        .account > summary::before, .fold > summary::before { color: var(--ui-muted, #a8adb8); content: "\\25B8"; flex: none; }
        .account[open] > summary::before, .fold[open] > summary::before { content: "\\25BE"; }
        .account > summary:hover { background: var(--ui-surface-2, rgba(127, 127, 127, .12)); }
        .account-name { flex: 0 1 15rem; min-width: 0; overflow-wrap: anywhere; }
        .account-roles { display: flex; flex: 1 1 0; flex-wrap: wrap; gap: 4px; min-width: 0; }
        .account-roles .badge { margin: 0; }
        .account-seen { flex: none; font-size: .85rem; }
        .account-body { display: grid; gap: 14px; padding: 8px 6px 18px 28px; }
        .account-body p { margin: 0; }
        .account-body .notice { margin: 0; }
        .server-roles { display: grid; gap: 4px 28px; grid-template-columns: repeat(auto-fill, minmax(min(100%, 24rem), 1fr)); }
        .fold > summary { min-height: 32px; }
        .fold > summary h2 { font-size: 1.1rem; margin: 0; text-align: left; }
        .copy-field { min-width: 16rem; width: 100%; }
        @media (max-width: 760px) {
            body { padding: 12px; }
            input, select, button, textarea { box-sizing: border-box; width: 100%; }
            table, thead, tbody, tr, th, td { display: block; }
            thead { display: none; }
            tr { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px 0; }
            th, td { border-bottom: 0; padding: 6px 0; }
            .account > summary { flex-wrap: wrap; gap: 4px 10px; padding: 8px 0; }
            .account-name { flex: 1 1 0; }
            .account-roles { flex: 1 0 100%; order: 3; padding-left: 22px; }
            .account-body { padding-left: 0; }
        }
    </style>
</head>
<body>
<main>
    <h1>Users</h1>
    {% if notice and not notice_in_account %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    <section class="panel">
        <form class="row account-search" method="get">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="search" name="q" value="{{ search }}" placeholder="Search by name, email or Discord ID" aria-label="Search accounts">
            <button type="submit">Search</button>
            {% if search %}<a href="{{ url_for('admin_users', key=admin_key) }}">Show all</a>{% endif %}
        </form>
        <p class="muted">{{ accounts|length }} of {{ account_total }} account{{ '' if account_total == 1 else 's' }} shown. Open one to change its roles or details.</p>
        <div class="accounts">
            {% for account in accounts %}
            {% set held = account.servers|rejectattr('role', 'equalto', 'not_added')|list %}
            <details class="account" id="account-{{ account.username }}" {% if account.username == open_account or (search and accounts|length == 1) %}open{% endif %}>
                <summary>
                    <span class="account-name"><strong>{{ account.display_name or account.username }}</strong>{% if account.display_name and account.display_name|lower != account.username|lower %} <span class="muted">{{ account.username }}</span>{% endif %}</span>
                    <span class="account-roles">
                        {% if account.disabled %}<span class="badge">Banned</span>{% endif %}
                        {% if account.site_access %}
                            <span class="badge strong">Full Site Access</span>{% if account.is_primary %}<span class="badge">Primary owner</span>{% endif %}
                        {% else %}
                            {% for server in held[:3] %}<span class="badge">{{ server.name }}: {{ role_labels.get(server.role, server.role) }}</span>{% endfor %}
                            {% if held|length > 3 %}<span class="badge">+{{ held|length - 3 }} more</span>{% endif %}
                            {% if not held %}<span class="muted">No server roles</span>{% endif %}
                        {% endif %}
                    </span>
                    <span class="account-seen muted" title="Last sign-in{% if account.last_login_at %}: {{ account.last_login_at[:16].replace('T', ' ') }} UTC{% endif %}">{{ 'Signed in ' ~ account.last_login_at[:10] if account.last_login_at else 'Never signed in' }}</span>
                </summary>
                <div class="account-body">
                    {% if notice and notice_in_account and account.username == open_account %}<div class="notice {{ 'error' if error else '' }}" role="status">{{ notice }}</div>{% endif %}
                    <p class="muted">Username <code>{{ account.username }}</code>{% if account.discord_user_id %} &middot; Discord {{ account.discord_user_id }}{% endif %} &middot; Last sign-in {{ account.last_login_at[:16].replace('T', ' ') ~ ' UTC' if account.last_login_at else 'never' }}</p>
                    {% if account.site_access %}
                        <p class="muted">Full Site Access covers every server and the whole website.</p>
                    {% else %}
                        <div class="server-roles">
                            {% for server in account.servers %}
                                {% if server.choices %}
                                    <form method="post" class="server-role">
                                        <input type="hidden" name="key" value="{{ admin_key }}">
                                        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                        <input type="hidden" name="action" value="set_dashboard_server_role">
                                        <input type="hidden" name="username" value="{{ account.username }}">
                                        <input type="hidden" name="guild_id" value="{{ server.id }}">
                                        <span>{{ server.name }}</span>
                                        <select name="role" aria-label="{{ account.username }}'s role on {{ server.name }}" data-autosubmit>
                                            {% for role_key in server.choices %}
                                                <option value="{{ role_key }}" {% if role_key == server.role %}selected{% endif %}>{{ role_labels.get(role_key, role_key) }}</option>
                                            {% endfor %}
                                        </select>
                                        <button type="submit" class="secondary">Save</button>
                                    </form>
                                {% elif server.role != 'not_added' %}
                                    <div class="server-role"><span>{{ server.name }}</span><span class="muted">{{ role_labels.get(server.role, server.role) }}</span></div>
                                {% endif %}
                            {% endfor %}
                        </div>
                        {% if account.hidden_server_count %}<span class="muted">+ {{ account.hidden_server_count }} server{{ '' if account.hidden_server_count == 1 else 's' }} you don't manage</span>{% endif %}
                        {% if not account.servers %}<span class="muted">No servers you manage.</span>{% endif %}
                    {% endif %}
                    <div class="row">
                        {% if account.can_toggle_site_access %}
                            <form method="post" {% if not account.site_access %}onsubmit="return confirm('Give {{ account.username }} Full Site Access? They will be able to change every server, every account and every setting.');"{% endif %}>
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="set_site_access">
                                <input type="hidden" name="username" value="{{ account.username }}">
                                <input type="hidden" name="enabled" value="{{ '0' if account.site_access else '1' }}">
                                <button type="submit" class="{{ 'secondary' if account.site_access else '' }}">{{ 'Remove Full Site Access' if account.site_access else 'Grant Full Site Access' }}</button>
                            </form>
                        {% endif %}
                        {% if account.can_ban %}
                            <form method="post" onsubmit="return confirm('Ban {{ account.username }}? They are signed out straight away.');">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="ban_dashboard_user">
                                <input type="hidden" name="username" value="{{ account.username }}">
                                <button class="danger" type="submit">Ban</button>
                            </form>
                        {% elif account.can_owner_code %}
                            <form method="post" class="row">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="request_owner_ban_code">
                                <input type="hidden" name="username" value="{{ account.username }}">
                                <button type="submit" class="secondary">Get owner-ban code</button>
                            </form>
                            <form method="post" class="row">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="ban_dashboard_user">
                                <input type="hidden" name="username" value="{{ account.username }}">
                                <input name="owner_code" inputmode="numeric" placeholder="Owner-ban code" aria-label="Owner-ban code">
                                <button class="danger" type="submit">Ban owner</button>
                            </form>
                        {% elif account.can_unban %}
                            <form method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="unban_dashboard_user">
                                <input type="hidden" name="username" value="{{ account.username }}">
                                <button type="submit" class="secondary">Unban</button>
                            </form>
                        {% endif %}
                    </div>
                    {% if account.can_edit %}
                        <details class="edit-details">
                            <summary>Edit details</summary>
                            <form method="post" class="stack">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="update_dashboard_account">
                                <input type="hidden" name="username" value="{{ account.username }}">
                                <input name="display_name" value="{{ account.display_name }}" placeholder="Display name" aria-label="Display name">
                                <input name="email" type="email" value="{{ account.email }}" placeholder="Email (optional)" aria-label="Email">
                                <input name="discord_user_id" inputmode="numeric" value="{{ account.discord_user_id }}" placeholder="Discord user ID (optional)" aria-label="Discord user ID">
                                <input name="password" type="password" autocomplete="new-password" placeholder="New password (optional)" aria-label="New password">
                                <button type="submit">Save details</button>
                            </form>
                        </details>
                    {% endif %}
                </div>
            </details>
            {% else %}
            <p class="muted">{{ 'No accounts match that search.' if search else 'No accounts yet.' }}</p>
            {% endfor %}
        </div>
    </section>
    {% if invite_servers %}
    <details class="panel fold" id="section-invites" {% if open_section == 'invites' %}open{% endif %}>
        <summary><h2>Invite links</h2><span class="muted">{{ invites|length }} active</span></summary>
        <p class="muted">Send someone a link: they sign in (or create an account, or use Discord) and get the role on that server. An invite never lowers a role someone already has.</p>
        <form method="post" class="row">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="create_invite">
            <select name="guild_id" aria-label="Server">
                {% for server in invite_servers %}<option value="{{ server.id }}">{{ server.name }}</option>{% endfor %}
            </select>
            <select name="role" aria-label="Role the invite gives">
                {% for role_key in invite_roles %}<option value="{{ role_key }}" {% if role_key == 'user' %}selected{% endif %}>{{ role_labels.get(role_key, role_key) }}</option>{% endfor %}
            </select>
            <select name="expires_days" aria-label="Link works for">
                {% for days, label in expiry_choices.items() %}<option value="{{ days }}" {% if days == '7' %}selected{% endif %}>Works for {{ label|lower if days != '0' else 'ever' }}</option>{% endfor %}
            </select>
            <input name="max_uses" inputmode="numeric" placeholder="Max uses (blank = no limit)" aria-label="Max uses">
            <button type="submit">Create invite link</button>
        </form>
        <table>
            <thead><tr><th scope="col">Link</th><th scope="col">Server</th><th scope="col">Role</th><th scope="col">Used</th><th scope="col">Expires</th><th scope="col"></th></tr></thead>
            <tbody>
            {% for invite in invites %}
                <tr>
                    <td><input class="copy-field" readonly value="{{ invite.url }}" aria-label="Invite link" onclick="this.select()"></td>
                    <td>{{ invite.server }}</td>
                    <td>{{ role_labels.get(invite.role, invite.role) }}</td>
                    <td>{{ invite.uses }}{% if invite.max_uses %} / {{ invite.max_uses }}{% endif %}</td>
                    <td>{{ invite.expires_at[:16].replace('T', ' ') if invite.expires_at else 'Never' }}</td>
                    <td>
                        <form method="post">
                            <input type="hidden" name="key" value="{{ admin_key }}">
                            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                            <input type="hidden" name="action" value="revoke_invite">
                            <input type="hidden" name="code" value="{{ invite.code }}">
                            <button type="submit" class="secondary">Turn off</button>
                        </form>
                    </td>
                </tr>
            {% else %}
                <tr><td colspan="6" class="muted">No active invite links.</td></tr>
            {% endfor %}
            </tbody>
        </table>
    </details>
    <details class="panel fold" id="section-add" {% if open_section == 'add' %}open{% endif %}>
        <summary><h2>Add an account</h2></summary>
        <p class="muted">For someone who can't use an invite link. They can change the password after signing in.</p>
        <form method="post" class="stack">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="create_dashboard_user">
            <div class="row">
                <input name="username" required placeholder="Username" aria-label="Username">
                <input name="display_name" placeholder="Display name (optional)" aria-label="Display name">
                <input name="email" type="email" placeholder="Email (optional)" aria-label="Email">
                <input name="discord_user_id" inputmode="numeric" placeholder="Discord user ID (optional)" aria-label="Discord user ID">
                <input name="password" type="password" required minlength="10" autocomplete="new-password" placeholder="Password (10+ characters)" aria-label="Password">
            </div>
            <div class="row">
                <select name="guild_id" aria-label="Server">
                    {% for server in invite_servers %}<option value="{{ server.id }}">{{ server.name }}</option>{% endfor %}
                </select>
                <select name="role" aria-label="Role on that server">
                    {% for role_key in invite_roles %}<option value="{{ role_key }}" {% if role_key == 'user' %}selected{% endif %}>{{ role_labels.get(role_key, role_key) }}</option>{% endfor %}
                </select>
                <button type="submit">Add account</button>
            </div>
        </form>
    </details>
    {% endif %}
    {% if can_merge %}
    <details class="panel fold" id="section-merge" {% if open_section == 'merge' %}open{% endif %}>
        <summary><h2>Merge two accounts</h2></summary>
        <p class="muted">For one person with two accounts. Server roles are combined (the higher role wins) and the first account is turned off. Discord history stays with each Discord ID.</p>
        <form method="post" class="row" onsubmit="return confirm('Merge these accounts? The first account will be turned off.');">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="merge_dashboard_users">
            <select name="source_username" required aria-label="Account to merge and turn off">{% for user in all_accounts %}<option value="{{ user.username }}">{{ user.username }}</option>{% endfor %}</select>
            <span class="muted">into</span>
            <select name="target_username" required aria-label="Account to keep">{% for user in all_accounts %}<option value="{{ user.username }}">{{ user.username }}</option>{% endfor %}</select>
            <input name="confirm_merge" placeholder="Type MERGE" required aria-label="Type MERGE to confirm">
            <button type="submit">Merge</button>
        </form>
    </details>
    {% endif %}
    <details class="panel fold" id="section-lockouts" {% if open_section == 'lockouts' %}open{% endif %}>
        <summary><h2>User Lockouts</h2><span class="muted">{{ restrictions|length }} active</span></summary>
        <form method="post" class="stack">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="set_user_lockout">
            <label>Server
                <select name="guild_id">
                    <option value="">All servers</option>
                    {% for guild in guilds %}<option value="{{ guild.id }}">{{ guild.name }} ({{ guild.id }})</option>{% endfor %}
                </select>
            </label>
            <label>Discord user ID <input name="user_id" inputmode="numeric" required></label>
            <label>Username <input name="username" placeholder="Display name for audit rows"></label>
            <label>Lockout
                <select name="scope">
                    {% for scope_key, scope_label in lockout_scope_labels.items() %}<option value="{{ scope_key }}">{{ scope_label }}</option>{% endfor %}
                </select>
            </label>
            <label>Reason <textarea name="reason" placeholder="Reason shown to admins and stored in audit history"></textarea></label>
            <button type="submit">Save Lockout</button>
        </form>
        <table>
            <thead><tr><th scope="col">User</th><th scope="col">Server</th><th scope="col">Lockout</th><th scope="col">Reason</th><th scope="col">Updated</th><th scope="col">Action</th></tr></thead>
            <tbody>
                {% for row in restrictions %}
                    <tr>
                        <td>{{ row.username or row.dashboard_username or row.user_id }}<br><code>{{ row.user_id }}</code></td>
                        <td>{{ guild_names.get(row.guild_id, row.guild_id) if row.guild_id else 'All servers' }}</td>
                        <td>{% if row.lock_games %}Games{% endif %}{% if row.lock_games and row.lock_submissions %}, {% endif %}{% if row.lock_submissions %}Submissions{% endif %}</td>
                        <td>{{ row.reason or '' }}</td>
                        <td>{{ row.updated_at or row.created_at }}</td>
                        <td>
                            <form method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="clear_user_lockout">
                                <input type="hidden" name="restriction_id" value="{{ row.id }}">
                                <button type="submit">Clear</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No active lockouts.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </details>
    <details class="panel fold" id="section-recent" {% if open_section == 'recent' %}open{% endif %}>
        <summary><h2>Recent Discord Users</h2></summary>
        <table>
            <thead><tr><th scope="col">User</th><th scope="col">Submissions</th><th scope="col">Guess Points</th><th scope="col">Last Seen</th></tr></thead>
            <tbody>
                {% for row in known_users %}
                    <tr><td>{{ row.username or row.user_id }}<br><code>{{ row.user_id }}</code></td><td>{{ row.submissions or 0 }}</td><td>{{ row.guess_points or 0 }}</td><td>{{ row.last_seen_at or '' }}</td></tr>
                {% else %}
                    <tr><td colspan="4" class="muted">No Discord user activity recorded yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </details>
    <script>
    (() => {
        document.querySelectorAll('select[data-autosubmit]').forEach((select) => {
            const button = select.form && select.form.querySelector('button[type="submit"]');
            if (button) button.hidden = true;
            select.addEventListener('change', () => select.form.requestSubmit ? select.form.requestSubmit() : select.form.submit());
        });
    })();
    </script>
</main>
</body>
</html>
"""


INVITE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Invite</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; margin: 60px auto; padding: 24px; width: min(100%, 520px); box-sizing: border-box; }
        h1 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        .button, button { background: var(--ui-primary, #7c9cff); border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; color: var(--ui-on-primary, #0b1020); cursor: pointer; display: block; font-size: 16px; font-weight: bold; margin-top: 12px; padding: 10px 12px; text-align: center; text-decoration: none; width: 100%; }
        .button.secondary { background: transparent; color: var(--ui-text, #f4f5f7); }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 10px; text-align: center; }
        .error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>Server invite</h1>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    {% if problem %}
        <p>{{ problem }}</p>
        <p class="muted">Ask whoever sent it for a new link.</p>
        <a class="button secondary" href="{{ url_for('index') }}">Go to Sana-Chan</a>
    {% else %}
        <p>You're invited to <strong>{{ server }}</strong> as <strong>{{ role_label }}</strong>.</p>
        {% if signed_in %}
            <p class="muted">Signed in as <code>{{ username }}</code>. <a href="{{ url_for('account_logout') }}">Not you?</a></p>
            <form method="post">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <button type="submit">Accept invite</button>
            </form>
        {% else %}
            <p class="muted">Sign in or create a Sana-Chan account to accept it.</p>
            {% if oauth_enabled %}<a class="button" href="{{ url_for('account_oauth_start', next=invite_path) }}">Continue with Discord</a>{% endif %}
            <a class="button {{ 'secondary' if oauth_enabled else '' }}" href="{{ url_for('account_login', next=invite_path) }}">Sign in</a>
            <a class="button secondary" href="{{ url_for('account_register') }}">Create an account</a>
        {% endif %}
    {% endif %}
</main>
</body>
</html>
"""


SETTINGS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Admin Settings</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav {
            display: flex;
            gap: 14px;
            justify-content: center;
            margin-bottom: 24px;
        }
        .panel {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 12px;
            margin: 16px 0;
            padding: 16px;
        }
        table {
            border-collapse: collapse;
            width: 100%;
        }
        th, td {
            border-bottom: 1px solid var(--ui-border, #30333b);
            padding: 10px;
            text-align: left;
            vertical-align: top;
        }
        input, select, button {
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 7px;
            font-size: 1rem;
            padding: 8px 10px;
        }
        button {
            background: var(--ui-primary, #7c9cff);
            color: var(--ui-on-primary, #0b1020);
            cursor: pointer;
            font-weight: bold;
        }
        .notice {
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 8px;
            margin: 0 auto 20px;
            padding: 12px;
            text-align: center;
        }
        .notice.error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        @media (max-width: 760px) {
            body { padding: 12px; }
            input, select, button, textarea { box-sizing: border-box; width: 100%; }
            table, thead, tbody, tr, th, td { display: block; }
            thead { display: none; }
            tr { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px 0; }
            th, td { border-bottom: 0; padding: 6px 0; }
        }
    </style>
</head>
<body>
<main>
    <h1>Admin Settings</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('guessing_leaderboard', key=admin_key) }}">Guessing leaderboard</a>
        <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
        <a href="{{ url_for('admin_seasons', key=admin_key) }}">Seasons</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_analytics', key=admin_key) }}">Analytics</a>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
        <a href="{{ url_for('admin_onboarding', key=admin_key) }}">Onboarding</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_health', key=admin_key) }}">Health</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>

    {% if notice %}
        <div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>
    {% endif %}

    {% if security_warnings %}
        <section class="panel">
            <h2>Security Warnings</h2>
            {% for warning in security_warnings %}
                <p class="notice error">{{ warning }}</p>
            {% endfor %}
        </section>
    {% endif %}

    <section class="panel">
        <h2>Bot Discord Name</h2>
        <p class="muted">
            Server Owners can change the nickname users see inside a selected Discord server.
            Bot Owners can also change the global bot username, which affects every server and may be rate limited by Discord.
        </p>
        {% if can_manage_bot_identity and guilds %}
            <form method="post">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="action" value="set_bot_nickname">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <table>
                    <tbody>
                        <tr><th scope="row">Server</th><td>
                            <select aria-label="Server" name="guild_id">
                                {% for guild in guilds %}
                                    <option value="{{ guild.id }}" data-nickname="{{ guild.bot_nickname }}" {% if selected_settings_guild_id == guild.id %}selected{% endif %}>{{ guild.name }} ({{ guild.id }})</option>
                                {% endfor %}
                            </select>
                        </td></tr>
                        <tr><th scope="row">Bot nickname</th><td><input aria-label="Bot nickname" id="bot-nickname-input" name="bot_nickname" maxlength="32" value="{{ selected_bot_nickname }}" placeholder="Blank resets to the bot's global username"></td></tr>
                    </tbody>
                </table>
                <button type="submit">Save Server Nickname</button>
            </form>
        {% elif guilds %}
            <p class="muted">Server Owner access is required to update this server's bot nickname.</p>
        {% else %}
            <p class="muted">No accessible servers are configured yet.</p>
        {% endif %}
        {% if can_manage_global_bot_username %}
            <form method="post">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="action" value="set_global_bot_username">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <table>
                    <tbody>
                        <tr><th scope="row">Global bot username</th><td><input aria-label="Global bot username" name="bot_username" maxlength="32" value="{{ global_bot_username }}" placeholder="Sana-Chan Bot"></td></tr>
                    </tbody>
                </table>
                <button type="submit">Save Global Username</button>
            </form>
            <form method="post" enctype="multipart/form-data">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="action" value="set_global_bot_avatar">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <table>
                    <tbody>
                        <tr><th scope="row">Global bot image</th><td><input aria-label="Global bot image" name="bot_avatar_file" type="file" accept="image/png,image/jpeg,image/gif,image/webp"></td></tr>
                        <tr><th scope="row">Or image URL</th><td><input aria-label="Or image URL" name="bot_avatar_url" maxlength="500" placeholder="https://example.com/bot-avatar.png"></td></tr>
                        <tr><th>Last updated</th><td>{{ bot_avatar_updated_at or "Not tracked yet" }}</td></tr>
                    </tbody>
                </table>
                <p class="muted">This changes the bot's global Discord avatar for every server. Discord may rate limit frequent image changes.</p>
                <button type="submit">Save Global Bot Image</button>
            </form>
        {% endif %}
        <script>
        (() => {
            const select = document.querySelector('select[name="guild_id"]');
            const input = document.getElementById('bot-nickname-input');
            if (!select || !input) return;
            select.addEventListener('change', () => {
                input.value = select.selectedOptions[0]?.dataset.nickname || '';
            });
        })();
        </script>
    </section>

    <section class="panel">
        <h2>Dashboard Access</h2>
        <p>
            Signed in as <code>{{ current_admin_username }}</code>
            with <code>{{ current_admin_role }}</code> access.
        </p>
        <p class="muted">Accounts, server roles, Full Site Access and invite links are managed on the <a href="{{ url_for('admin_users', key=admin_key) }}">Users page</a>.</p>
    </section>

    <section class="panel">
        <h2>Admin Notifications</h2>
        <p class="muted">
            Route important SDAC alerts to a Discord channel. If no route exists,
            system errors fall back to each server's Error channel.
        </p>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="action" value="set_notification_route">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <table>
                <tbody>
                    <tr><th scope="row">Server</th><td>
                        <select aria-label="Server" name="guild_id">
                            {% for guild in guilds %}
                                <option value="{{ guild.id }}">{{ guild.name }} ({{ guild.id }})</option>
                            {% endfor %}
                        </select>
                    </td></tr>
                    <tr><th scope="row">Event</th><td>
                        <select aria-label="Event" name="event_key">
                            {% for event_key, event_label in notification_event_labels.items() %}
                                <option value="{{ event_key }}">{{ event_label }}</option>
                            {% endfor %}
                        </select>
                    </td></tr>
                    <tr><th scope="row">Channel ID</th><td><input aria-label="Channel ID" name="channel_id" placeholder="Discord channel ID"></td></tr>
                    <tr><th scope="row">Status</th><td>
                        <select aria-label="Status" name="enabled">
                            <option value="1" selected>Enabled</option>
                            <option value="0">Disabled</option>
                        </select>
                    </td></tr>
                </tbody>
            </table>
            <button type="submit">Save Notification Route</button>
        </form>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Event</th><th scope="col">Channel</th><th scope="col">Status</th><th scope="col">Updated</th></tr></thead>
            <tbody>
                {% for route in notification_routes %}
                    <tr>
                        <td>{{ route.guild_name }} <br><code>{{ route.guild_id }}</code></td>
                        <td>{{ route.event_label }}</td>
                        <td><code>{{ route.channel_id or "Not set" }}</code></td>
                        <td>{{ "Enabled" if route.enabled else "Disabled" }}</td>
                        <td>{{ route.updated_at }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No notification routes configured yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>


    <section class="panel">
        <h2>Email Delivery</h2>
        <p class="muted">
            SMTP status: <strong>{{ "Configured" if email_status.configured else "Not configured" }}</strong>.
            Host: <code>{{ email_status.host }}</code>, Port: <code>{{ email_status.port }}</code>, From: <code>{{ email_status.from_email }}</code>.
            {% if email_status.missing %}Missing: <code>{{ email_status.missing|join(', ') }}</code>.{% endif %}
        </p>
        <form method="post" class="actions">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="action" value="send_test_email">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input name="recipient" type="email" placeholder="recipient@example.com" aria-label="Test email recipient" required>
            <button type="submit">Send Test Email</button>
        </form>
    </section>

    <section class="panel">
        <h2>Database</h2>
        <table>
            <tbody>
                <tr><th>Database file</th><td><code>{{ db_file }}</code></td></tr>
                <tr><th>Size</th><td>{{ db_size }}</td></tr>
                <tr><th>Submissions</th><td>{{ stats.submissions }}</td></tr>
                <tr><th>Active games</th><td>{{ stats.active_games }}</td></tr>
                <tr><th>Audit entries</th><td>{{ stats.audit_entries }}</td></tr>
                <tr><th>Rate-limit events</th><td>{{ stats.rate_limit_events }}</td></tr>
                <tr><th>Media size</th><td>{{ stats.media_size }}</td></tr>
            </tbody>
        </table>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="action" value="backup_now">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <button type="submit">Create Backup Now</button>
        </form>
        <p>
            Export:
            <a href="{{ url_for('export_submissions', key=admin_key) }}">Submissions CSV</a>
            &middot;
            <a href="{{ url_for('export_guessing', key=admin_key) }}">Guessing CSV</a>
            &middot;
            <a href="{{ url_for('export_audit', key=admin_key) }}">Audit CSV</a>
        </p>
    </section>

    <section class="panel">
        <h2>Bot Limits</h2>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="action" value="update_limits">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <table>
                <tbody>
                    <tr><th scope="row">Wrong guess timeout seconds</th><td><input aria-label="Wrong guess timeout seconds" name="wrong_guess_timeout_seconds" value="{{ limits.get('wrong_guess_timeout_seconds', 600) }}"></td></tr>
                    <tr><th scope="row">Submit user cooldown seconds</th><td><input aria-label="Submit user cooldown seconds" name="submission_user_cooldown_seconds" value="{{ limits.get('submission_user_cooldown_seconds', 30) }}"></td></tr>
                    <tr><th scope="row">Submit category cooldown seconds</th><td><input aria-label="Submit category cooldown seconds" name="submission_category_cooldown_seconds" value="{{ limits.get('submission_category_cooldown_seconds', 5) }}"></td></tr>
                    <tr><th scope="row">Guess command cooldown seconds</th><td><input aria-label="Guess command cooldown seconds" name="guess_command_cooldown_seconds" value="{{ limits.get('guess_command_cooldown_seconds', 2) }}"></td></tr>
                    <tr><th scope="row">Admin action cooldown seconds</th><td><input aria-label="Admin action cooldown seconds" name="admin_action_cooldown_seconds" value="{{ limits.get('admin_action_cooldown_seconds', 1) }}"></td></tr>
                    <tr><th scope="row">Rate-limit retention days</th><td><input aria-label="Rate-limit retention days" name="rate_limit_retention_days" value="{{ limits.get('rate_limit_retention_days', 30) }}"></td></tr>
                    <tr><th scope="row">Audit retention days</th><td><input aria-label="Audit retention days" name="audit_retention_days" value="{{ limits.get('audit_retention_days', 365) }}"></td></tr>
                    <tr><th scope="row">Pending submission retention hours</th><td><input aria-label="Pending submission retention hours" name="pending_submission_retention_hours" value="{{ limits.get('pending_submission_retention_hours', 48) }}"></td></tr>
                    <tr><th scope="row">Media warning bytes</th><td><input aria-label="Media warning bytes" name="media_warning_bytes" value="{{ limits.get('media_warning_bytes', 5368709120) }}"></td></tr>
                    <tr><th scope="row">Database warning bytes</th><td><input aria-label="Database warning bytes" name="database_warning_bytes" value="{{ limits.get('database_warning_bytes', 536870912) }}"></td></tr>
                    <tr><th scope="row">Monthly submissions per guild</th><td><input aria-label="Monthly submissions per guild" name="monthly_submission_limit_per_guild" value="{{ limits.get('monthly_submission_limit_per_guild', 0) }}"></td></tr>
                    <tr><th scope="row">Active games per guild</th><td><input aria-label="Active games per guild" name="active_game_limit_per_guild" value="{{ limits.get('active_game_limit_per_guild', 0) }}"></td></tr>
                    <tr><th scope="row">Guild storage limit bytes</th><td><input aria-label="Guild storage limit bytes" name="guild_storage_limit_bytes" value="{{ limits.get('guild_storage_limit_bytes', 0) }}"></td></tr>
                    <tr><th scope="row">Offsite backup warning hours</th><td><input aria-label="Offsite backup warning hours" name="offsite_backup_warning_hours" value="{{ limits.get('offsite_backup_warning_hours', 72) }}"></td></tr>
                    <tr><th scope="row">Local original retention days</th><td><input aria-label="Local original retention days" name="local_original_retention_days" value="{{ limits.get('local_original_retention_days', 30) }}"></td></tr>
                    <tr><th scope="row">Thumbnail max dimension</th><td><input aria-label="Thumbnail max dimension" name="thumbnail_max_dimension" value="{{ limits.get('thumbnail_max_dimension', 640) }}"></td></tr>
                    <tr><th scope="row">Image compression quality</th><td><input aria-label="Image compression quality" name="image_compression_quality" value="{{ limits.get('image_compression_quality', 85) }}"></td></tr>
                    <tr><th scope="row">Archive full history after months</th><td><input aria-label="Archive full history after months" name="archive_full_history_after_months" value="{{ limits.get('archive_full_history_after_months', 18) }}"></td></tr>
                    <tr><th scope="row">Spam review score threshold</th><td><input aria-label="Spam review score threshold" name="spam_review_threshold" value="{{ limits.get('spam_review_threshold', 40) }}"></td></tr>
                    <tr><th scope="row">Spam burst count</th><td><input aria-label="Spam burst count" name="spam_burst_count" value="{{ limits.get('spam_burst_count', 5) }}"></td></tr>
                    <tr><th scope="row">Spam burst window minutes</th><td><input aria-label="Spam burst window minutes" name="spam_burst_window_minutes" value="{{ limits.get('spam_burst_window_minutes', 10) }}"></td></tr>
                    <tr><th scope="row">Restore test weekday</th><td>
                        <select aria-label="Restore test weekday" name="restore_test_weekday">
                            {% for day in weekdays %}
                                <option value="{{ day }}" {% if limits.get('restore_test_weekday', 'sunday') == day %}selected{% endif %}>{{ day.title() }}</option>
                            {% endfor %}
                        </select>
                    </td></tr>
                    <tr><th scope="row">Restore test time UTC</th><td><input aria-label="Restore test time UTC" name="restore_test_time_utc" value="{{ limits.get('restore_test_time_utc', '03:30') }}" placeholder="HH:MM"></td></tr>
                    <tr><th scope="row">Restore test</th><td>
                        <select aria-label="Restore test" name="restore_test_enabled">
                            <option value="1" {% if limits.get('restore_test_enabled', True) %}selected{% endif %}>Enabled</option>
                            <option value="0" {% if not limits.get('restore_test_enabled', True) %}selected{% endif %}>Disabled</option>
                        </select>
                    </td></tr>
                    <tr><th scope="row">Monthly restore drill</th><td>
                        <select aria-label="Monthly restore drill" name="restore_drill_enabled">
                            <option value="1" {% if limits.get('restore_drill_enabled', True) %}selected{% endif %}>Enabled</option>
                            <option value="0" {% if not limits.get('restore_drill_enabled', True) %}selected{% endif %}>Disabled</option>
                        </select>
                    </td></tr>
                    <tr><th scope="row">Monthly digest posts</th><td>
                        <select aria-label="Monthly digest posts" name="monthly_digest_enabled">
                            <option value="1" {% if limits.get('monthly_digest_enabled', True) %}selected{% endif %}>Enabled</option>
                            <option value="0" {% if not limits.get('monthly_digest_enabled', True) %}selected{% endif %}>Disabled</option>
                        </select>
                    </td></tr>
                    <tr><th scope="row">Two-admin approval for dangerous actions</th><td>
                        <select aria-label="Two-admin approval for dangerous actions" name="two_admin_approval_enabled">
                            <option value="0" {% if not limits.get('two_admin_approval_enabled', False) %}selected{% endif %}>Disabled</option>
                            <option value="1" {% if limits.get('two_admin_approval_enabled', False) %}selected{% endif %}>Enabled</option>
                        </select>
                    </td></tr>
                    <tr><th scope="row">Orphan media cleanup</th><td>
                        <select aria-label="Orphan media cleanup" name="orphan_media_cleanup_enabled">
                            <option value="1" {% if limits.get('orphan_media_cleanup_enabled', True) %}selected{% endif %}>Enabled</option>
                            <option value="0" {% if not limits.get('orphan_media_cleanup_enabled', True) %}selected{% endif %}>Disabled</option>
                        </select>
                    </td></tr>
                    <tr><th scope="row">Image compression</th><td>
                        <select aria-label="Image compression" name="image_compression_enabled">
                            <option value="0" {% if not limits.get('image_compression_enabled', False) %}selected{% endif %}>Disabled</option>
                            <option value="1" {% if limits.get('image_compression_enabled', False) %}selected{% endif %}>Enabled</option>
                        </select>
                    </td></tr>
                    <tr><th scope="row">Scheduled thumbnail pre-generation</th><td>
                        <select aria-label="Scheduled thumbnail pre-generation" name="thumbnail_pregeneration_enabled">
                            <option value="1" {% if limits.get('thumbnail_pregeneration_enabled', True) %}selected{% endif %}>Enabled</option>
                            <option value="0" {% if not limits.get('thumbnail_pregeneration_enabled', True) %}selected{% endif %}>Disabled</option>
                        </select>
                    </td></tr>
                    <tr><th scope="row">Scheduled database maintenance</th><td>
                        <select aria-label="Scheduled database maintenance" name="database_maintenance_enabled">
                            <option value="1" {% if limits.get('database_maintenance_enabled', True) %}selected{% endif %}>Enabled</option>
                            <option value="0" {% if not limits.get('database_maintenance_enabled', True) %}selected{% endif %}>Disabled</option>
                        </select>
                    </td></tr>
                </tbody>
            </table>
            <button type="submit">Save Limits</button>
        </form>
        <table>
            <tbody>
                {% for key, value in limits.items() %}
                    <tr><th>{{ key }}</th><td>{{ value }}</td></tr>
                {% else %}
                    <tr><td colspan="2" class="muted">No limits configured.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Guild Settings</h2>
        {% for guild in guilds %}
            <h3>{{ guild.name }} ({{ guild.id }})</h3>
            <div class="panel">
                <h4>Config Portability</h4>
                <p class="muted">Export this server's SDAC settings or paste a previous export to restore/copy setup.</p>
                <p><a href="{{ url_for('admin_export_guild_config', guild_id=guild.id, key=admin_key) }}">Download server config JSON</a></p>
                <form method="post" action="{{ url_for('admin_import_guild_config') }}">
                    <input type="hidden" name="key" value="{{ admin_key }}">
                    <input type="hidden" name="guild_id" value="{{ guild.id }}">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                    <textarea name="config_json" placeholder="Paste exported sdac-guild-config JSON here"></textarea>
                    <button type="submit">Preview Import</button>
                </form>
            </div>
            <form method="post">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="action" value="update_guild">
                <input type="hidden" name="guild_id" value="{{ guild.id }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <table>
                    <tbody>
                        <tr><th scope="row">Brand display name</th><td><input aria-label="Brand display name" name="brand_name" value="{{ guild.brand_name }}"></td></tr>
                        <tr><th scope="row">Brand accent</th><td><input aria-label="Brand accent" name="brand_accent" value="{{ guild.brand_accent }}" placeholder="#7c9cff"></td></tr>
                        <tr><th scope="row">Brand logo URL</th><td><input aria-label="Brand logo URL" name="brand_logo_url" value="{{ guild.brand_logo_url }}"></td></tr>
                        <tr><th scope="row">Timezone</th><td><input aria-label="Timezone" name="timezone" value="{{ guild.timezone }}"></td></tr>
                        <tr><th scope="row">Submit channel ID</th><td><input aria-label="Submit channel ID" name="submit_channel" value="{{ guild.submit_channel or '' }}"></td></tr>
                        <tr><th scope="row">Weekly channel ID</th><td><input aria-label="Weekly channel ID" name="weekly_channel" value="{{ guild.daily_top_channel or '' }}"></td></tr>
                        <tr><th scope="row">Weekly day</th><td>
                            <select aria-label="Weekly day" name="weekly_top_day">
                                {% for day in weekdays %}
                                    <option value="{{ day }}" {% if guild.weekly_top_day_lower == day %}selected{% endif %}>{{ day.title() }}</option>
                                {% endfor %}
                            </select>
                        </td></tr>
                        <tr><th scope="row">Weekly time</th><td><input aria-label="Weekly time" name="weekly_time" value="{{ guild.daily_top_time_utc }}" placeholder="HH:MM"></td></tr>
                        <tr><th scope="row">Approval</th><td>
                            <select aria-label="Approval" name="approval_enabled">
                                <option value="0" {% if not guild.approval_enabled %}selected{% endif %}>Disabled</option>
                                <option value="1" {% if guild.approval_enabled %}selected{% endif %}>Enabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Approval channel ID</th><td><input aria-label="Approval channel ID" name="approval_channel" value="{{ guild.approval_channel or '' }}"></td></tr>
                        <tr><th scope="row">Emergency pause</th><td>
                            <select aria-label="Emergency pause" name="emergency_paused">
                                <option value="0" {% if not guild.emergency_paused %}selected{% endif %}>Disabled</option>
                                <option value="1" {% if guild.emergency_paused %}selected{% endif %}>Enabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Emergency reason</th><td><input aria-label="Emergency reason" name="emergency_reason" value="{{ guild.emergency_reason }}" placeholder="Shown to users while paused"></td></tr>
                        <tr><th scope="row">Game summary channel ID</th><td><input aria-label="Game summary channel ID" name="game_summary_channel" value="{{ guild.game_summary_channel or '' }}"></td></tr>
                        <tr><th scope="row">Error channel ID</th><td><input aria-label="Error channel ID" name="error_channel" value="{{ guild.error_channel or '' }}"></td></tr>
                        <tr><th scope="row">Admin role IDs</th><td><input aria-label="Admin role IDs" name="admin_role_ids" value="{{ guild.admin_role_ids }}"></td></tr>
                        <tr><th scope="row">Public stats</th><td>
                            <select aria-label="Public stats" name="public_stats_enabled">
                                <option value="1" {% if guild.public_stats_enabled %}selected{% endif %}>Enabled</option>
                                <option value="0" {% if not guild.public_stats_enabled %}selected{% endif %}>Disabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">External backup</th><td>
                            <select aria-label="External backup" name="external_backup_enabled">
                                <option value="1" {% if guild.external_backup.enabled %}selected{% endif %}>Enabled</option>
                                <option value="0" {% if not guild.external_backup.enabled %}selected{% endif %}>Disabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Backup remote</th><td><input aria-label="Backup remote" name="external_backup_remote" value="{{ guild.external_backup.remote }}" placeholder="drive:sdac/{{ guild.id }}"></td></tr>
                        <tr><th scope="row">Public media base URL</th><td><input aria-label="Public media base URL" name="external_backup_public_base_url" value="{{ guild.external_backup.public_base_url }}" placeholder="https://cdn.example.com/sana/{{ guild.id }}"></td></tr>
                        <tr><th scope="row">Backup includes media</th><td>
                            <select aria-label="Backup includes media" name="external_backup_include_media">
                                <option value="1" {% if guild.external_backup.include_media %}selected{% endif %}>Enabled</option>
                                <option value="0" {% if not guild.external_backup.include_media %}selected{% endif %}>Disabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Backup includes DB export</th><td>
                            <select aria-label="Backup includes DB export" name="external_backup_include_database_export">
                                <option value="1" {% if guild.external_backup.include_database_export %}selected{% endif %}>Enabled</option>
                                <option value="0" {% if not guild.external_backup.include_database_export %}selected{% endif %}>Disabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Backup zip archives</th><td>
                            <select aria-label="Backup zip archives" name="external_backup_zip_backups">
                                <option value="1" {% if guild.external_backup.zip_backups %}selected{% endif %}>Enabled</option>
                                <option value="0" {% if not guild.external_backup.zip_backups %}selected{% endif %}>Disabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Delete local media after backup</th><td>
                            <select aria-label="Delete local media after backup" name="external_backup_delete_local_media_after_success">
                                <option value="0" {% if not guild.external_backup.delete_local_media_after_success %}selected{% endif %}>Disabled</option>
                                <option value="1" {% if guild.external_backup.delete_local_media_after_success %}selected{% endif %}>Enabled after successful rclone copy</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Max file bytes override</th><td><input aria-label="Max file bytes override" name="guild_max_file_bytes" value="{{ guild.limits.max_file_bytes }}"></td></tr>
                        <tr><th scope="row">Max total bytes override</th><td><input aria-label="Max total bytes override" name="guild_max_total_bytes" value="{{ guild.limits.max_total_bytes }}"></td></tr>
                        <tr><th scope="row">Monthly submission limit</th><td><input aria-label="Monthly submission limit" name="guild_monthly_submission_limit" value="{{ guild.limits.monthly_submission_limit }}"></td></tr>
                        <tr><th scope="row">Active game limit</th><td><input aria-label="Active game limit" name="guild_active_game_limit" value="{{ guild.limits.active_game_limit }}"></td></tr>
                        <tr><th scope="row">Storage limit bytes</th><td><input aria-label="Storage limit bytes" name="guild_storage_limit_bytes" value="{{ guild.limits.storage_limit_bytes }}"></td></tr>
                        <tr><th scope="row">Blocked words</th><td><input aria-label="Blocked words" name="blocked_words" value="{{ guild.moderation.blocked_words|join(', ') }}" placeholder="comma separated"></td></tr>
                        <tr><th scope="row">Allowed media types</th><td><input aria-label="Allowed media types" name="allowed_media_types" value="{{ guild.moderation.allowed_media_types|join(',') }}" placeholder="image,video,audio"></td></tr>
                        <tr><th scope="row">New-user approval</th><td>
                            <select aria-label="New-user approval" name="require_approval_for_new_users">
                                <option value="0" {% if not guild.moderation.require_approval_for_new_users %}selected{% endif %}>Disabled</option>
                                <option value="1" {% if guild.moderation.require_approval_for_new_users %}selected{% endif %}>Enabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">New-user days</th><td><input aria-label="New-user days" name="new_user_days" value="{{ guild.moderation.new_user_days }}"></td></tr>
                        <tr><th scope="row">Spoiler approval</th><td>
                            <select aria-label="Spoiler approval" name="spoiler_requires_approval">
                                <option value="0" {% if not guild.moderation.spoiler_requires_approval %}selected{% endif %}>Disabled</option>
                                <option value="1" {% if guild.moderation.spoiler_requires_approval %}selected{% endif %}>Enabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Duplicate media review</th><td>
                            <select aria-label="Duplicate media review" name="duplicate_requires_approval">
                                <option value="1" {% if guild.moderation.duplicate_requires_approval %}selected{% endif %}>Enabled</option>
                                <option value="0" {% if not guild.moderation.duplicate_requires_approval %}selected{% endif %}>Disabled</option>
                            </select>
                        </td></tr>
                        <tr><th scope="row">Spam burst count</th><td><input aria-label="Spam burst count" name="spam_burst_count" value="{{ guild.moderation.spam_burst_count }}"></td></tr>
                        <tr><th scope="row">Spam burst window minutes</th><td><input aria-label="Spam burst window minutes" name="spam_burst_window_minutes" value="{{ guild.moderation.spam_burst_window_minutes }}"></td></tr>
                        <tr><th scope="row">Spam review score threshold</th><td><input aria-label="Spam review score threshold" name="spam_review_threshold" value="{{ guild.moderation.spam_review_threshold }}"></td></tr>
                        <tr><th scope="row">Answer reuse cooldown days</th><td><input aria-label="Answer reuse cooldown days" name="reuse_cooldown_days" value="{{ guild.game_settings.reuse_cooldown_days }}"></td></tr>
                        <tr><th scope="row">Default auto-hint minutes</th><td><input aria-label="Default auto-hint minutes" name="default_auto_hint_minutes" value="{{ guild.game_settings.default_auto_hint_minutes }}"></td></tr>
                        <tr><th scope="row">Default difficulty</th><td><input aria-label="Default difficulty" name="default_difficulty" value="{{ guild.game_settings.default_difficulty }}"></td></tr>
                        <tr><th>Services</th><td>
                            <a href="{{ url_for('levels.services', key=admin_key, guild_id=guild.id) }}">Turn services on or off on the Services page</a>
                        </td></tr>
                    </tbody>
                </table>
                <button type="submit">Save Guild Settings</button>
            </form>
            <form method="post">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="action" value="save_category">
                <input type="hidden" name="guild_id" value="{{ guild.id }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <input name="category" placeholder="category" aria-label="Category name">
                <input name="channel_id" placeholder="channel ID" aria-label="Category channel ID">
                <button type="submit">Add / Update Category</button>
            </form>
            <table>
                <tbody>
                    <tr><th>Brand display name</th><td>{{ guild.brand_name or guild.name }}</td></tr>
                    <tr><th>Brand accent</th><td><code>{{ guild.brand_accent }}</code></td></tr>
                    <tr><th>Brand logo URL</th><td>{{ guild.brand_logo_url or "Not set" }}</td></tr>
                    <tr><th>Timezone</th><td><code>{{ guild.timezone }}</code></td></tr>
                    <tr><th>Submit channel</th><td>{{ guild.submit_channel or "Not set" }}</td></tr>
                    <tr><th>Weekly channel</th><td>{{ guild.daily_top_channel or "Not set" }}</td></tr>
                    <tr><th>Weekly day</th><td>{{ guild.weekly_top_day }}</td></tr>
                    <tr><th>Weekly time</th><td>{{ guild.daily_top_time_utc }} {{ guild.timezone }}</td></tr>
                    <tr><th>Approval</th><td>{{ "Enabled" if guild.approval_enabled else "Disabled" }}</td></tr>
                    <tr><th>Approval channel</th><td>{{ guild.approval_channel or "Not set" }}</td></tr>
                    <tr><th>Emergency pause</th><td>{{ "Enabled" if guild.emergency_paused else "Disabled" }}{% if guild.emergency_reason %}: {{ guild.emergency_reason }}{% endif %}</td></tr>
                    <tr><th>External backup</th><td>
                        <div>Enabled: <code>{{ "Yes" if guild.external_backup.enabled else "No" }}</code></div>
                        <div>Remote: <code>{{ guild.external_backup.remote or "Not set" }}</code></div>
                        <div>Public media URL: <code>{{ guild.external_backup.public_base_url or "Not set" }}</code></div>
                        <div>Zip archives: <code>{{ "Yes" if guild.external_backup.zip_backups else "No" }}</code></div>
                        <div>Last status: <code>{{ guild.external_backup.last_status or "Unknown" }}</code></div>
                        <div>Last success: <code>{{ guild.external_backup.last_success_at or "Never" }}</code></div>
                    </td></tr>
                    <tr><th>Features</th><td>
                        {% for feature in guild.features %}
                            <div>{{ feature.label }}: <code>{{ "Enabled" if feature.enabled else "Disabled" }}</code></div>
                        {% endfor %}
                    </td></tr>
                    <tr><th>Categories</th><td>
                        {% for category, channel_id in guild.categories %}
                            <form method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="action" value="delete_category">
                                <input type="hidden" name="guild_id" value="{{ guild.id }}">
                                <input type="hidden" name="category" value="{{ category }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <code>{{ category }}</code> -> {{ channel_id }}
                                <button type="submit">Delete</button>
                            </form>
                        {% else %}
                            <span class="muted">No categories set.</span>
                        {% endfor %}
                    </td></tr>
                </tbody>
            </table>
        {% else %}
            <p class="muted">No guild settings have been saved yet.</p>
        {% endfor %}
    </section>

    <section class="panel">
        <h2>Active Games</h2>
        <table>
            <thead>
                <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Guild</th>
                    <th scope="col">Channel</th>
                    <th scope="col">Started By</th>
                    <th scope="col">Media</th>
                    <th scope="col">Started</th>
                </tr>
            </thead>
            <tbody>
                {% for game in active_games %}
                    <tr>
                        <td>{{ game.id }}</td>
                        <td>{{ game.guild_id }}</td>
                        <td>{{ game.channel_id }}</td>
                        <td>{{ game.starter_username }}</td>
                        <td>{{ game.media_name }}</td>
                        <td>{{ game.started_at }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No active games.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Recent Backups</h2>
        <table>
            <thead>
                <tr><th scope="col">File</th><th scope="col">Size</th><th scope="col">Modified</th><th scope="col">Checksum</th><th scope="col">Restore</th><th scope="col">Download</th></tr>
            </thead>
            <tbody>
                {% for backup in backups %}
                    <tr>
                        <td><code>{{ backup.name }}</code></td>
                        <td>{{ backup.size }}</td>
                        <td>{{ backup.modified }}</td>
                        <td><code>{{ backup.sha256[:12] if backup.sha256 else "Not checked" }}</code></td>
                        <td class="{{ 'ok' if backup.restore_status == 'passed' else 'bad' if backup.restore_status == 'failed' else '' }}">{{ backup.restore_status or "Not tested" }}</td>
                        <td><a href="{{ url_for('download_backup', name=backup.name, key=admin_key) }}">Download</a></td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No backups found yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


MAINTENANCE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Maintenance</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        button { background: var(--ui-primary, #7c9cff); border: 0; border-radius: 7px; color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; padding: 8px 10px; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0 auto 20px; padding: 12px; text-align: center; }
        .notice.error { border-color: #e45d68; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Maintenance</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
        <a href="{{ url_for('admin_seasons', key=admin_key) }}">Seasons</a>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
        <a href="{{ url_for('admin_onboarding', key=admin_key) }}">Onboarding</a>
        <a href="{{ url_for('admin_monthly_report', key=admin_key) }}">Monthly Report</a>
        <a href="{{ url_for('admin_releases', key=admin_key) }}">Releases</a>
        <a href="{{ url_for('admin_install_doctor', key=admin_key) }}">Install Doctor</a>
        <a href="{{ url_for('admin_approvals', key=admin_key) }}">Approvals</a>
        <a href="{{ url_for('admin_owner_portal', key=admin_key) }}">Owner Portal</a>
        <a href="{{ url_for('admin_server_health_cards', key=admin_key) }}">Server Health</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_jobs', key=admin_key) }}">Jobs</a>
        <a href="{{ url_for('admin_production_health', key=admin_key) }}">Health Score</a>
        <a href="{{ url_for('admin_health', key=admin_key) }}">Health JSON</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>

    {% if notice %}
        <div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>
    {% endif %}

    {% if warnings %}
        <section class="panel">
            <h2>Warnings</h2>
            {% for warning in warnings %}
                <p class="notice error">{{ warning }}</p>
            {% endfor %}
        </section>
    {% endif %}

    <section class="panel">
        <h2>Runtime</h2>
        <table>
            <tbody>
                <tr><th>Release</th><td>{{ release }}</td></tr>
                <tr><th>Update repo</th><td><code>{{ release_status.repo }}</code></td></tr>
                <tr><th>Configured update tag</th><td><code>{{ release_status.configured_tag }}</code></td></tr>
                <tr><th>Latest official</th><td><code>{{ release_status.official.tag }}</code>{% if release_status.official.published_at %} ({{ release_status.official.published_at }}){% endif %}</td></tr>
                <tr><th>Latest experimental</th><td><code>{{ release_status.experimental.tag }}</code>{% if release_status.experimental.published_at %} ({{ release_status.experimental.published_at }}){% endif %}</td></tr>
                <tr><th>Release dashboard</th><td><a href="{{ url_for('admin_releases', key=admin_key) }}">Open release channel page</a></td></tr>
                {% if release_status.error %}<tr><th>Release check</th><td>{{ release_status.error }}</td></tr>{% endif %}
                <tr><th>Server name</th><td>{{ server_name }}</td></tr>
                <tr><th>Started</th><td>{{ started_at }}</td></tr>
                <tr><th>Uptime</th><td>{{ uptime }}</td></tr>
                <tr><th>Database</th><td><code>{{ db_file }}</code></td></tr>
                <tr><th>Database size</th><td>{{ db_size }}</td></tr>
                <tr><th>Media files</th><td>{{ media_files }}</td></tr>
                <tr><th>Media size</th><td>{{ media_size }}</td></tr>
                <tr><th>Cache entries</th><td>{{ cache_entries }}</td></tr>
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Bot Status</h2>
        <table>
            <tbody>
                <tr><th>Heartbeat</th><td class="{{ 'ok' if bot_status.fresh else 'bad' }}">{{ bot_status.message }}</td></tr>
                <tr><th>Updated</th><td>{{ bot_status.updated_at or "Unknown" }}</td></tr>
                <tr><th>Bot instance</th><td><code>{{ bot_status.instance_id or "Unknown" }}</code></td></tr>
                <tr><th>Bot host / PID</th><td>{{ bot_status.hostname or "Unknown" }} / {{ bot_status.pid or "Unknown" }}</td></tr>
                <tr><th>Bot directory</th><td><code>{{ bot_status.base_dir or "Unknown" }}</code></td></tr>
                <tr><th>Dashboard instance</th><td><code>{{ dashboard_instance_id }}</code></td></tr>
                <tr><th>Bot user</th><td>{{ bot_status.bot_user or "Unknown" }}</td></tr>
                <tr><th>Guild count</th><td>{{ bot_status.guild_count or 0 }}</td></tr>
                <tr><th>Slash commands synced</th><td>{{ "Yes" if bot_status.slash_commands_synced else "No" }}</td></tr>
                <tr><th>Last event</th><td>{{ bot_status.event or "Unknown" }}</td></tr>
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Actions</h2>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <button name="action" value="backup_now" type="submit">Create Backup Now</button>
            <button name="action" value="restore_test" type="submit">Run Restore Test</button>
            <button name="action" value="restore_config" type="submit">Restore Latest Config Backup</button>
            <button name="action" value="archive_history" type="submit">Archive Old History</button>
            <button name="action" value="archive_history_delete" type="submit" onclick="return confirm('Archive and remove old full submission rows from the live database? Monthly top snapshots stay preserved.');">Archive And Remove Old Full History</button>
            <button name="action" value="rollback_latest_snapshot" type="submit" onclick="return confirm('Queue rollback to the latest deploy snapshot? This can restart SDAC services if the server permissions allow it.');">Rollback Latest Snapshot</button>
            <button name="action" value="optimize_database" type="submit">Optimize SQLite Database</button>
        </form>
        <p class="muted">
            Monthly report export:
            <a href="{{ url_for('admin_monthly_report', key=admin_key) }}">open report page</a>
            or
            <a href="{{ url_for('export_monthly_report', key=admin_key) }}">download current month CSV</a>.
        </p>
    </section>

    <section class="panel">
        <h2>Storage Forecast</h2>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Current</th><th scope="col">Limit</th><th scope="col">Recent Growth</th><th scope="col">Forecast</th></tr></thead>
            <tbody>
                {% for row in storage_forecasts %}
                    <tr>
                        <td>{{ row.name }}<br><code>{{ row.guild_id }}</code></td>
                        <td>{{ row.current }}</td>
                        <td>{{ row.limit }}</td>
                        <td>{{ row.average }}</td>
                        <td>{{ row.forecast }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No server storage history yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Offsite Backups</h2>
        <table>
            <tbody>
                <tr><th>Provider</th><td>{{ offsite_backup.provider or "Not set" }}</td></tr>
                <tr><th>Remote</th><td><code>{{ offsite_backup.remote or "Not set" }}</code></td></tr>
                <tr><th>Last success</th><td>{{ offsite_backup.last_success_at or "Unknown" }}</td></tr>
                <tr><th>Last status</th><td>{{ offsite_backup.last_status or "Unknown" }}</td></tr>
                <tr><th>Details</th><td>{{ offsite_backup.last_details or "" }}</td></tr>
            </tbody>
        </table>
        <p class="muted">
            Free options: Google Drive via rclone, Mega via rclone,
            Backblaze B2 free allowance, an existing VPS with rsync, or encrypted
            config-only archives stored in a private GitHub release.
        </p>
        <p><code>bash scripts/backup_offsite.sh remote:sdac-backups</code></p>
        <p><code>bash scripts/sync_media_rclone.sh remote:sdac-media</code></p>
        <h3>Per-Server Backup Targets</h3>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Remote</th><th scope="col">Media URL</th><th scope="col">Last status</th><th scope="col">Last success</th></tr></thead>
            <tbody>
                {% for row in guild_backup_rows %}
                    <tr>
                        <td>{{ row.name }}<br><code>{{ row.guild_id }}</code></td>
                        <td><code>{{ row.remote or "Not set" }}</code></td>
                        <td><code>{{ row.public_base_url or "Not set" }}</code></td>
                        <td>{{ row.last_status or "Unknown" }}</td>
                        <td>{{ row.last_success_at or "Never" }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No per-server backup targets configured yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
        <p><code>SDAC_GUILD_ID=123456789 bash scripts/backup_guild_offsite.sh</code></p>
    </section>

    <section class="panel">
        <h2>Recent Restore Tests</h2>
        <table>
            <thead><tr><th scope="col">Run</th><th scope="col">Backup</th><th scope="col">Status</th><th scope="col">Details</th><th scope="col">Created</th></tr></thead>
            <tbody>
                {% for row in restore_runs %}
                    <tr>
                        <td><code>{{ row.run_key }}</code></td>
                        <td>{{ row.backup_name }}</td>
                        <td class="{{ 'ok' if row.status == 'passed' else 'bad' }}">{{ row.status }}</td>
                        <td>{{ row.details }}</td>
                        <td>{{ row.created_at }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No restore tests have run yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Recent Backups</h2>
        <table>
            <thead><tr><th scope="col">File</th><th scope="col">Size</th><th scope="col">Modified</th><th scope="col">Checksum</th><th scope="col">Restore</th><th scope="col">Download</th></tr></thead>
            <tbody>
                {% for backup in backups %}
                    <tr>
                        <td><code>{{ backup.name }}</code></td>
                        <td>{{ backup.size }}</td>
                        <td>{{ backup.modified }}</td>
                        <td><code>{{ backup.sha256[:12] if backup.sha256 else "Not checked" }}</code></td>
                        <td class="{{ 'ok' if backup.restore_status == 'passed' else 'bad' if backup.restore_status == 'failed' else '' }}">{{ backup.restore_status or "Not tested" }}</td>
                        <td><a href="{{ url_for('download_backup', name=backup.name, key=admin_key) }}">Download</a></td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No backups found yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Recent Config Backups</h2>
        <table>
            <thead><tr><th scope="col">File</th><th scope="col">Size</th><th scope="col">Modified</th></tr></thead>
            <tbody>
                {% for backup in config_backups %}
                    <tr>
                        <td><code>{{ backup.name }}</code></td>
                        <td>{{ backup.size }}</td>
                        <td>{{ backup.modified }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="3" class="muted">No config backups found yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


OPTIMIZATION_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Optimization</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1160px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .metric { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); border-radius: 10px; padding: 14px; }
        .metric strong { display: block; font-size: 1.7rem; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        button, select, input { border-radius: 7px; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); border: 0; color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        input, select { background: #12151c; border: 1px solid var(--ui-border, #30333b); color: var(--ui-text, #f4f5f7); }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0 auto 20px; padding: 12px; text-align: center; }
        .notice.error { border-color: #e45d68; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        @media (max-width: 760px) {
            body { padding: 12px; }
            table, thead, tbody, tr, th, td { display: block; }
            thead { display: none; }
            tr { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px 0; }
            th, td { border-bottom: 0; padding: 6px 0; }
            button, select, input { width: 100%; }
        }
    </style>
</head>
<body>
<main>
    <h1>Optimization</h1>
    <nav>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_jobs', key=admin_key) }}">Jobs</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_server_health_cards', key=admin_key) }}">Server Health</a>
        <a href="{{ url_for('admin_releases', key=admin_key) }}">Releases</a>
    </nav>

    {% if notice %}
        <div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>
    {% endif %}

    {% if metrics.warnings %}
        <section class="panel">
            <h2>Warnings</h2>
            {% for warning in metrics.warnings %}
                <p class="notice error">{{ warning }}</p>
            {% endfor %}
        </section>
    {% endif %}

    <section class="grid">
        <div class="metric"><span>Database</span><strong>{{ metrics.database_size }}</strong><code>{{ metrics.database_file }}</code></div>
        <div class="metric"><span>Media</span><strong>{{ metrics.media_size }}</strong><span class="muted">{{ metrics.media_files }} file(s)</span></div>
        <div class="metric"><span>Runtime Cache</span><strong>{{ metrics.cache_entries }}</strong><span class="muted">{{ metrics.ttl_cache_entries }} TTL entries</span></div>
        <div class="metric"><span>Bot Watchdog</span><strong class="{{ 'ok' if metrics.bot_status.fresh else 'bad' }}">{{ "Fresh" if metrics.bot_status.fresh else "Stale" }}</strong><span class="muted">{{ metrics.bot_status.message }}</span></div>
    </section>

    <section class="panel">
        <h2>Run Optimization</h2>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <button name="action" value="optimization_suite" type="submit">Queue Full Optimization Suite</button>
            <button name="action" value="generate_thumbnails" type="submit">Queue Thumbnail Pre-Generation</button>
            <button name="action" value="rebuild_media_fingerprints" type="submit">Queue Duplicate Index Rebuild</button>
            <button name="action" value="optimize_database" type="submit">Queue SQLite Optimize</button>
            <button name="action" value="clear_caches" type="submit">Clear Runtime Caches</button>
        </form>
        <p class="muted">The full suite generates missing thumbnails, rebuilds media fingerprints, and runs the database optimize job with a pre-optimize backup.</p>
    </section>

    <section class="panel">
        <h2>Performance Presets</h2>
        <table>
            <thead><tr><th scope="col">Preset</th><th scope="col">Purpose</th><th scope="col">Apply</th></tr></thead>
            <tbody>
                {% for key, preset in performance_presets.items() %}
                    <tr>
                        <td>{{ preset.label }}</td>
                        <td>{{ preset.description }}</td>
                        <td>
                            <form method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="preset" value="{{ key }}">
                                <button name="action" value="apply_performance_preset" type="submit">Apply</button>
                            </form>
                        </td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Notification Presets</h2>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <table>
                <tbody>
                    <tr><th scope="row">Server</th><td>
                        <select aria-label="Server" name="guild_id">
                            {% for guild in guilds %}
                                <option value="{{ guild.id }}">{{ guild.name }} ({{ guild.id }})</option>
                            {% endfor %}
                        </select>
                    </td></tr>
                    <tr><th scope="row">Preset</th><td>
                        <select aria-label="Preset" name="preset">
                            {% for key, preset in notification_presets.items() %}
                                <option value="{{ key }}">{{ preset.label }}</option>
                            {% endfor %}
                        </select>
                    </td></tr>
                    <tr><th scope="row">Channel ID</th><td><input aria-label="Channel ID" name="channel_id" placeholder="Optional, reused when routes already have channels"></td></tr>
                </tbody>
            </table>
            <button name="action" value="apply_notification_preset" type="submit">Apply Notification Preset</button>
        </form>
    </section>

    <section class="panel">
        <h2>SQLite Status</h2>
        <table>
            <tbody>
                {% for row in metrics.sqlite %}
                    <tr><th>{{ row.name }}</th><td><code>{{ row.value }}</code></td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Storage Forecast</h2>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Current</th><th scope="col">Limit</th><th scope="col">Growth</th><th scope="col">Forecast</th></tr></thead>
            <tbody>
                {% for row in metrics.storage %}
                    <tr>
                        <td>{{ row.name }}<br><code>{{ row.guild_id }}</code></td>
                        <td>{{ row.current }}</td>
                        <td>{{ row.limit }}</td>
                        <td>{{ row.average }}</td>
                        <td>{{ row.forecast }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No storage data yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="grid">
        <div class="panel">
            <h2>Cleanup Snapshot</h2>
            <p>Orphaned files: <code>{{ metrics.cleanup.orphaned_total }}</code></p>
            <p>Missing references: <code>{{ metrics.cleanup.missing_total }}</code></p>
            <p>Oversized files: <code>{{ metrics.cleanup.oversized_total }}</code></p>
            <p><a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Open media cleanup</a></p>
        </div>
        <div class="panel">
            <h2>Exports</h2>
            <p><a href="{{ metrics.audit_export_url }}">Download audit CSV</a></p>
            <p><a href="{{ url_for('export_submissions', key=admin_key) }}">Download submissions CSV</a></p>
            <p><a href="{{ url_for('export_guessing', key=admin_key) }}">Download guessing CSV</a></p>
        </div>
    </section>

    <section class="panel">
        <h2>Largest Tables</h2>
        <table>
            <thead><tr><th scope="col">Table</th><th scope="col">Rows</th></tr></thead>
            <tbody>
                {% for row in metrics.tables|sort(attribute='rows', reverse=True) %}
                    <tr><td><code>{{ row.table }}</code></td><td>{{ row.rows }}</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Recent Jobs</h2>
        <table>
            <thead><tr><th scope="col">ID</th><th scope="col">Job</th><th scope="col">Status</th><th scope="col">Requested</th><th scope="col">Result/Error</th></tr></thead>
            <tbody>
                {% for job in metrics.recent_jobs %}
                    <tr>
                        <td>{{ job.id }}</td>
                        <td>{{ job.label }}</td>
                        <td><code>{{ job.status }}</code></td>
                        <td>{{ job.created_at }}</td>
                        <td><code>{{ job.error or job.result }}</code></td>
                    </tr>
                {% else %}
                    <tr><td colspan="5" class="muted">No jobs yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


MEDIA_CLEANUP_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Media Cleanup</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; word-break: break-word; }
        button { background: #e45d68; border: 0; border-radius: 7px; color: white; cursor: pointer; font-weight: bold; padding: 8px 10px; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 12px; text-align: center; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        @media (max-width: 760px) {
            body { padding: 12px; }
            table, thead, tbody, tr, th, td { display: block; }
            thead { display: none; }
            tr { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px 0; }
            th, td { border-bottom: 0; padding: 6px 0; }
            button { margin-top: 6px; width: 100%; }
        }
    </style>
</head>
<body>
<main>
    <h1>Media Cleanup</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
        <a href="{{ url_for('admin_analytics', key=admin_key) }}">Analytics</a>
        <a href="{{ url_for('admin_jobs', key=admin_key) }}">Jobs</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    {% if notice %}<div class="notice">{{ notice }}</div>{% endif %}

    <section class="panel">
        <h2>Summary</h2>
        <p>
            Orphaned files: <code>{{ report.orphaned_total }}</code> |
            Missing referenced files: <code>{{ report.missing_total }}</code> |
            Oversized files: <code>{{ report.oversized_total }}</code>
        </p>
        <form method="post" onsubmit="return confirm('Delete all listed orphaned files? This cannot be undone.');">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <button type="submit" name="action" value="delete_orphans">Delete Orphaned Files</button>
            <button type="submit" name="action" value="generate_thumbnails">Generate Missing Thumbnails</button>
            <button type="submit" name="action" value="rebuild_media_fingerprints">Rebuild Duplicate Index</button>
            <button type="submit" name="action" value="prune_backed_up_originals" onclick="return confirm('Prune old backed-up originals for all safe servers? Thumbnails stay local.');">Prune Backed-Up Originals</button>
        </form>
    </section>

    <section class="panel">
        <h2>Media Quarantine</h2>
        <table>
            <thead><tr><th scope="col">ID</th><th scope="col">Submission</th><th scope="col">File</th><th scope="col">Reason</th><th scope="col">Status</th><th scope="col">Created</th><th scope="col">Actions</th></tr></thead>
            <tbody>
                {% for item in quarantine_items %}
                    <tr>
                        <td>{{ item.id }}</td>
                        <td><a href="{{ url_for('index', key=admin_key, q=item.submission_id, guild_id=item.guild_id or 'all') }}">#{{ item.submission_id }}</a></td>
                        <td><code>{{ item.media_name or item.original_path }}</code></td>
                        <td>{{ item.reason }}</td>
                        <td><code>{{ item.status }}</code></td>
                        <td>{{ item.created_at }}</td>
                        <td>
                            {% if item.status == "quarantined" %}
                                <form method="post">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="quarantine_id" value="{{ item.id }}">
                                    <button type="submit" name="action" value="restore_quarantine">Restore</button>
                                    <button type="submit" name="action" value="delete_quarantine" onclick="return confirm('Delete this quarantined file?');">Delete</button>
                                </form>
                            {% else %}
                                <span class="muted">Resolved</span>
                            {% endif %}
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="7" class="muted">No quarantined media.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Per-Server Storage</h2>
        <table>
            <thead>
                <tr>
                    <th scope="col">Server</th>
                    <th scope="col">Originals</th>
                    <th scope="col">Thumbnails</th>
                    <th scope="col">Limit</th>
                    <th scope="col">Oldest</th>
                    <th scope="col">Backup</th>
                    <th scope="col">Actions</th>
                </tr>
            </thead>
            <tbody>
                {% for row in guild_storage_rows %}
                    <tr>
                        <td>{{ row.name }}<br><code>{{ row.guild_id }}</code></td>
                        <td>{{ row.size_label }}<br><span class="muted">{{ row.files }} file(s)</span></td>
                        <td>{{ row.thumbnail_size_label }}<br><span class="muted">{{ row.thumbnail_files }} file(s)</span></td>
                        <td>{{ row.limit_label }}{% if row.limit_percent %}<br><span class="muted">{{ row.limit_percent }}%</span>{% endif %}</td>
                        <td>{{ row.oldest }}</td>
                        <td>
                            {% if row.safe_to_prune %}
                                <strong>Safe to prune</strong>
                            {% else %}
                                <span class="muted">Not safe yet</span>
                            {% endif %}
                            <br><code>{{ row.backup.remote or "No remote" }}</code>
                            {% if row.backup.last_success_at %}<br><span class="muted">{{ row.backup.last_success_at }}</span>{% endif %}
                        </td>
                        <td>
                            <form method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="guild_id" value="{{ row.guild_id }}">
                                <button type="submit" name="action" value="restore_guild_media">Restore</button>
                                <button type="submit" name="action" value="prune_guild_originals" onclick="return confirm('Prune old backed-up originals for this server?');">Prune</button>
                            </form>
                            {% if row.restore_command %}
                                <p class="muted"><code>{{ row.restore_command }}</code></p>
                            {% endif %}
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="7" class="muted">No configured servers found.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    {% for title, rows, total in [
        ("Orphaned Files", report.orphaned, report.orphaned_total),
        ("Missing References", report.missing, report.missing_total),
        ("Oversized Files", report.oversized, report.oversized_total)
    ] %}
        <section class="panel">
            <h2>{{ title }}</h2>
            <p class="muted">Showing up to {{ rows|length }} of {{ total }}.</p>
            <table>
                <thead><tr><th scope="col">Path</th><th scope="col">Size</th></tr></thead>
                <tbody>
                    {% for row in rows %}
                        <tr><td><code>{{ row.relative }}</code></td><td>{{ row.size_label }}</td></tr>
                    {% else %}
                        <tr><td colspan="2" class="muted">Nothing found.</td></tr>
                    {% endfor %}
                </tbody>
            </table>
        </section>
    {% endfor %}
</main>
</body>
</html>
"""


JOBS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Jobs</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; word-break: break-word; }
        .queued { color: #ffd75e; }
        .running { color: var(--ui-link, #7c9cff); }
        .complete { color: var(--ui-success-text, #63c174); }
        .failed { color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        @media (max-width: 760px) {
            body { padding: 12px; }
            table, thead, tbody, tr, th, td { display: block; }
            thead { display: none; }
            tr { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px 0; }
            th, td { border-bottom: 0; padding: 6px 0; }
        }
    </style>
</head>
<body>
<main>
    <h1>Background Jobs</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_privacy', key=admin_key) }}">Privacy</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <h2>Recent Work</h2>
        <p class="muted">Long-running maintenance tasks are tracked here so the dashboard stays responsive.</p>
        <table>
            <thead>
                <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Job</th>
                    <th scope="col">Server</th>
                    <th scope="col">Status</th>
                    <th scope="col">Requested By</th>
                    <th scope="col">Created</th>
                    <th scope="col">Finished</th>
                    <th scope="col">Result / Error</th>
                </tr>
            </thead>
            <tbody>
                {% for job in jobs %}
                    <tr>
                        <td><code>#{{ job.id }}</code></td>
                        <td>{{ job.label }}<br><code>{{ job.job_type }}</code></td>
                        <td><code>{{ job.guild_id or "all" }}</code></td>
                        <td class="{{ job.status }}">{{ job.status }}</td>
                        <td>{{ job.requested_by_name or job.requested_by or "unknown" }}</td>
                        <td>{{ job.created_at or "" }}</td>
                        <td>{{ job.finished_at or "" }}</td>
                        <td>
                            {% if job.error %}
                                <span class="failed">{{ job.error }}</span>
                            {% elif job.result %}
                                <code>{{ job.result }}</code>
                            {% else %}
                                <span class="muted">{{ job.payload }}</span>
                            {% endif %}
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="8" class="muted">No background jobs yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


PRIVACY_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Privacy Tools</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, select, button, textarea { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .danger { background: #e45d68; color: white; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 12px; text-align: center; }
        .notice.error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        @media (max-width: 760px) {
            body { padding: 12px; }
            input, select, button { box-sizing: border-box; width: 100%; }
            table, thead, tbody, tr, th, td { display: block; }
            thead { display: none; }
            tr { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px 0; }
            th, td { border-bottom: 0; padding: 6px 0; }
        }
    </style>
</head>
<body>
<main>
    <h1>Privacy Tools</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_jobs', key=admin_key) }}">Jobs</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}

    <section class="panel">
        <h2>User Data Request</h2>
        <p class="muted">Exports and deletes are scoped to one Discord server. Deleting removes submissions, local media, duplicate fingerprints, points, correct guesses, and cooldown rows for that user.</p>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <table>
                <tbody>
                    <tr><th scope="row">Server</th><td>
                        <select aria-label="Server" name="guild_id">
                            {% for guild in guild_options %}
                                <option value="{{ guild.id }}">{{ guild.name }} ({{ guild.id }})</option>
                            {% endfor %}
                        </select>
                    </td></tr>
                    <tr><th scope="row">User ID</th><td><input aria-label="User ID" name="user_id" placeholder="Discord user ID" required></td></tr>
                    <tr><th scope="row">Delete confirmation</th><td><input aria-label="Delete confirmation" name="confirm_delete" placeholder="Type DELETE before deleting"></td></tr>
                </tbody>
            </table>
            <button type="submit" name="action" value="export">Export User Data</button>
            <button class="danger" type="submit" name="action" value="delete" onclick="return confirm('Delete this user data from the selected server?');">Delete User Data</button>
        </form>
    </section>


    {% if can_purge_server %}
    <section class="panel">
        <h2>Server Owner Purge</h2>
        <p class="muted">Deletes all submissions, game points, lockouts, reports, and non-admin dashboard users scoped to one server. Admin, Server Owner, and Bot Owner accounts are preserved.</p>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="purge_server">
            <table><tbody>
                <tr><th scope="row">Server</th><td><select aria-label="Server" name="guild_id">
                    {% for guild in guild_options %}
                        <option value="{{ guild.id }}">{{ guild.name }} ({{ guild.id }})</option>
                    {% endfor %}
                </select></td></tr>
                <tr><th scope="row">Confirmation</th><td><input aria-label="Confirmation" name="confirm_purge" placeholder="Type PURGE SERVER"></td></tr>
            </tbody></table>
            <button class="danger" type="submit" onclick="return confirm('Permanently purge this server section?');">Purge Server Section</button>
        </form>
    </section>
    {% endif %}

    <section class="panel">
        <h2>Recent Privacy Actions</h2>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">User</th><th scope="col">Action</th><th scope="col">Actor</th><th scope="col">Details</th><th scope="col">Created</th></tr></thead>
            <tbody>
                {% for action in actions %}
                    <tr>
                        <td><code>{{ action.guild_id }}</code></td>
                        <td><code>{{ action.user_id }}</code></td>
                        <td>{{ action.action }}</td>
                        <td>{{ action.actor_username }}</td>
                        <td><code>{{ action.details_json }}</code></td>
                        <td>{{ action.created_at }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No privacy actions have been recorded yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


ANALYTICS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Analytics</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; }
        select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Analytics</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_monthly_report', key=admin_key) }}">Monthly Report</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <form method="get">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <select name="guild_id">
                <option value="all">All available servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
            <button type="submit">Filter</button>
        </form>
    </section>

    <section class="grid">
        {% for label, value in totals.items() %}
            <div class="panel"><h2>{{ label }}</h2><p><code>{{ value }}</code></p></div>
        {% endfor %}
    </section>

    <section class="grid">
        <div class="panel">
            <h2>Submissions By Month</h2>
            <table><tbody>
                {% for row in submissions_by_month %}
                    <tr><td>{{ row.month }}</td><td>{{ row.count }}</td></tr>
                {% else %}<tr><td colspan="2" class="muted">No submissions yet.</td></tr>{% endfor %}
            </tbody></table>
        </div>
        <div class="panel">
            <h2>Top Categories</h2>
            <table><tbody>
                {% for row in top_categories %}
                    <tr><td>{{ row.category or "Uncategorized" }}</td><td>{{ row.count }}</td></tr>
                {% else %}<tr><td colspan="2" class="muted">No categories yet.</td></tr>{% endfor %}
            </tbody></table>
        </div>
        <div class="panel">
            <h2>Top Submitters</h2>
            <table><tbody>
                {% for row in top_submitters %}
                    <tr><td>{{ row.username }}</td><td>{{ row.count }}</td></tr>
                {% else %}<tr><td colspan="2" class="muted">No submitters yet.</td></tr>{% endfor %}
            </tbody></table>
        </div>
        <div class="panel">
            <h2>Recent Game Answers</h2>
            <table>
                <thead><tr><th scope="col">Answer</th><th scope="col">Category</th><th scope="col">Source</th><th scope="col">Used</th></tr></thead>
                <tbody>
                    {% for row in answer_history %}
                        <tr><td>{{ row.answer_display }}</td><td>{{ row.category or "-" }}</td><td>{{ row.source }}</td><td>{{ row.created_at }}</td></tr>
                    {% else %}<tr><td colspan="4" class="muted">No game answers recorded yet.</td></tr>{% endfor %}
                </tbody>
            </table>
        </div>
    </section>
</main>
</body>
</html>
"""


MONTHLY_REPORT_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Monthly Report</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav, form { display: flex; flex-wrap: wrap; gap: 14px; justify-content: center; margin-bottom: 24px; }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        select, input, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Monthly Report</h1>
    <nav>
        <a href="{{ url_for('admin_analytics', key=admin_key) }}">Analytics</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <form method="get">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <select name="guild_id">
                <option value="all">All available servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
            <input name="month" value="{{ month }}" pattern="\\d{4}-\\d{2}" placeholder="YYYY-MM">
            <button type="submit">View Report</button>
            <a href="{{ url_for('export_monthly_report', key=admin_key, guild_id=selected_guild_id or 'all', month=month) }}">Download CSV</a>
        </form>
    </section>
    <section class="grid">
        {% for label, value in totals.items() %}
            <div class="panel"><h2>{{ label }}</h2><p><code>{{ value }}</code></p></div>
        {% endfor %}
    </section>
    <section class="grid">
        <div class="panel">
            <h2>Top Submissions</h2>
            <table>
                <thead><tr><th scope="col">Rank</th><th scope="col">User</th><th scope="col">Category</th><th scope="col">Votes</th><th scope="col">Submission</th></tr></thead>
                <tbody>
                    {% for row in top_submissions %}
                        <tr><td>{{ loop.index }}</td><td>{{ row.username }}</td><td>{{ row.category or "Uncategorized" }}</td><td>{{ row.stars }}</td><td><a href="{{ url_for('index', key=admin_key, q=row.id, guild_id=row.guild_id or 'all') }}">#{{ row.id }}</a></td></tr>
                    {% else %}<tr><td colspan="5" class="muted">No submissions for this month.</td></tr>{% endfor %}
                </tbody>
            </table>
        </div>
        <div class="panel">
            <h2>Top Guessers</h2>
            <table>
                <thead><tr><th scope="col">Rank</th><th scope="col">User</th><th scope="col">Points</th><th scope="col">Server</th></tr></thead>
                <tbody>
                    {% for row in top_guessers %}
                        <tr><td>{{ loop.index }}</td><td>{{ row.username }}</td><td>{{ row.points }}</td><td>{{ guild_names.get(row.guild_id, row.guild_id) }}</td></tr>
                    {% else %}<tr><td colspan="4" class="muted">No guessing points for this month.</td></tr>{% endfor %}
                </tbody>
            </table>
        </div>
    </section>
    <section class="panel">
        <h2>Activity</h2>
        <table>
            <thead><tr><th scope="col">Metric</th><th scope="col">Value</th></tr></thead>
            <tbody>
                {% for row in activity %}
                    <tr><td>{{ row.label }}</td><td>{{ row.value }}</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


POLLS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Polls</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 16px 0; padding: 16px; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, textarea, select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; font-size: 1rem; padding: 8px 10px; width: 100%; }
        button { background: #4f46e5; color: white; cursor: pointer; font-weight: bold; margin-top: 8px; }
        .inline { display: inline; }
        .inline button { width: auto; }
        .muted { color: var(--ui-muted, #a8adb8); }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 12px; }
        .error { border-color: #e45d68; }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Polls</h1>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    <section class="panel">
        <form class="filters" method="get">
            <label>When
                <select name="when">
                    <option value="upcoming" {% if selected_when == 'upcoming' %}selected{% endif %}>Upcoming</option>
                    <option value="this_week" {% if selected_when == 'this_week' %}selected{% endif %}>This week</option>
                    <option value="this_month" {% if selected_when == 'this_month' %}selected{% endif %}>This month</option>
                    <option value="past" {% if selected_when == 'past' %}selected{% endif %}>Past</option>
                    <option value="all" {% if selected_when == 'all' %}selected{% endif %}>All</option>
                </select>
            </label>
            <label>Tag
                <select name="tag">
                    <option value="">All tags</option>
                    {% for tag in tags %}<option value="{{ tag }}" {% if tag == selected_tag %}selected{% endif %}>{{ tag }}</option>{% endfor %}
                </select>
            </label>
            <button type="submit">Filter</button>
        </form>
    </section>
    <section class="panel">
        <h2>Create Poll</h2>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="create_poll">
            <p><label>Server</label><select name="guild_id">
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}">{{ guild.name }} ({{ guild.id }})</option>
                {% endfor %}
            </select></p>
            <p><label>Question</label><input name="question" maxlength="240" required></p>
            <p><label>Options</label><textarea name="options" rows="5" placeholder="One option per line, or separate with |" required></textarea></p>
            <p><label>Channel ID <span class="muted">(optional, for Discord-posted polls)</span></label><input name="channel_id" inputmode="numeric"></p>
            <button type="submit">Create Poll</button>
        </form>
    </section>
    <section class="panel">
        <h2>Manage Polls</h2>
        <table>
            <thead><tr><th scope="col">ID</th><th scope="col">Server</th><th scope="col">Question</th><th scope="col">Status</th><th scope="col">Results</th><th scope="col">Actions</th></tr></thead>
            <tbody>
                {% for poll in polls %}
                    <tr>
                        <td><code>{{ poll.id }}</code></td>
                        <td>{{ guild_names.get(poll.guild_id, poll.guild_id) }}</td>
                        <td>{{ poll.question }}<br><span class="muted">Created {{ poll.created_at }} by {{ poll.created_by_name or poll.created_by }}</span></td>
                        <td>{{ poll.status }}</td>
                        <td>
                            {% for option in poll.summary %}
                                <div>{{ option.number }}. {{ option.label }} - {{ option.votes }} vote(s), {{ option.percent }}%</div>
                            {% endfor %}
                            <span class="muted">{{ poll.total_votes }} total vote(s)</span>
                        </td>
                        <td>
                            {% if poll.status == "active" %}
                                <form class="inline" method="post">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="close_poll">
                                    <input type="hidden" name="poll_id" value="{{ poll.id }}">
                                    <button type="submit">Close</button>
                                </form>
                            {% else %}
                                <form class="inline" method="post">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action" value="reopen_poll">
                                    <input type="hidden" name="poll_id" value="{{ poll.id }}">
                                    <button type="submit">Reopen</button>
                                </form>
                            {% endif %}
                            <form class="inline" method="post" onsubmit="return confirm('Delete this poll and its votes?');">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="delete_poll">
                                <input type="hidden" name="poll_id" value="{{ poll.id }}">
                                <button type="submit">Delete</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No polls yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


RELEASES_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Release Channel</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Release Channel</h1>
    <nav>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_production_health', key=admin_key) }}">Health Score</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    {% if notice %}<div class="notice {{ 'bad' if error else 'ok' }}">{{ notice }}</div>{% endif %}
    <section class="panel">
        <h2>Installed And Available</h2>
        <table>
            <tbody>
                <tr><th>Installed release</th><td><code>{{ release_status.installed }}</code></td></tr>
                <tr><th>Configured update tag</th><td><code>{{ release_status.configured_tag }}</code></td></tr>
                <tr><th>User/fork repository</th><td><code>{{ release_status.repo }}</code></td></tr>
                <tr><th>Original repository</th><td><code>{{ release_status.original_repo }}</code></td></tr>
                <tr><th>Latest official</th><td><code>{{ release_status.official.tag }}</code>{% if release_status.official.published_at %} ({{ release_status.official.published_at }}){% endif %}</td></tr>
                <tr><th>Latest experimental</th><td><code>{{ release_status.experimental.tag }}</code>{% if release_status.experimental.published_at %} ({{ release_status.experimental.published_at }}){% endif %}</td></tr>
                {% if release_status.error %}<tr><th>Release check</th><td class="bad">{{ release_status.error }}</td></tr>{% endif %}
            </tbody>
        </table>
        <form method="post" style="margin-top: 12px;">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="test_release_notification">
            <button type="submit">Send Test Release Notification</button>
        </form>
    </section>
    <section class="panel">
        <h2>Update Commands</h2>
        {% if release_status.configured_tag == "latest-experimental" %}
            <p class="bad">This install is tracking the experimental channel. Use it for validation before promoting a build to official.</p>
        {% elif release_status.configured_tag == "latest-official" or release_status.configured_tag in ["Version 3", "version-3"] %}
            <p class="ok">This install is tracking the official channel.</p>
        {% else %}
            <p class="muted">This install is pinned to an explicit release. That is safest when you need repeatable deploys.</p>
        {% endif %}
        <p>Stable official channel:</p>
        <p><code>sudo sdac-update latest-official</code></p>
        <p>Version 3 alias:</p>
        <p><code>sudo sdac-update "Version 3"</code></p>
        <p>Last Version 2 official:</p>
        <p><code>sudo sdac-update "Version 2"</code></p>
        <p>Exact release:</p>
        <p><code>sudo sdac-update 3.1.0</code></p>
        <p>Experimental test channel:</p>
        <p><code>sudo sdac-update latest-experimental</code></p>
        <p class="muted">Recommendation: run <code>latest-experimental</code> only on a test/verification server, then update production with <code>latest-official</code> after the release is promoted.</p>
    </section>
    <section class="panel">
        <h2>Recent Experimental Versions</h2>
        <table>
            <thead><tr><th scope="col">Version</th><th scope="col">Published</th><th scope="col">Type</th></tr></thead>
            <tbody>
                {% for release in recent_releases %}
                    <tr>
                        <td>{% if release.url %}<a href="{{ release.url }}">{{ release.name }}</a>{% else %}{{ release.name }}{% endif %}<br><code>{{ release.tag }}</code></td>
                        <td>{{ release.published_at or "Unknown" }}</td>
                        <td>{{ "Experimental" if release.prerelease else "Official" }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="3" class="muted">No recent release list available. Check GitHub credentials/network access.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    <section class="panel">
        <h2>Latest Patch Notes</h2>
        {% if latest_patch_notes %}
            <pre>{{ latest_patch_notes }}</pre>
        {% else %}
            <p class="muted">No local release notes found.</p>
        {% endif %}
    </section>
    <section class="panel">
        <h2>Rollback</h2>
        <p>
            The updater can restore the latest deploy snapshot with:
            <code>sudo sdac-update rollback</code>
        </p>
        <p>Rollback to a known release:</p>
        <p><code>sudo sdac-update 3.0.14</code></p>
        <p><code>sudo sdac-update 3.0.13</code></p>
        <p><code>sudo sdac-update 3.0.12</code></p>
        <p>Run server diagnostics after any rollback or update:</p>
        <p><code>sudo sana-doctor</code></p>
        <p class="muted">
            You can also queue rollback from Maintenance. The dashboard service
            user must have permission to restart the SDAC systemd services.
        </p>
        <table>
            <thead><tr><th scope="col">Snapshot</th><th scope="col">Modified</th></tr></thead>
            <tbody>
                {% for snapshot in snapshots %}
                    <tr><td><code>{{ snapshot.name }}</code></td><td>{{ snapshot.modified }}</td></tr>
                {% else %}
                    <tr><td colspan="2" class="muted">No deploy snapshots found yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


GO_LIVE_CHECKLIST_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Go Live Checklist</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(min(220px, 100%), 1fr)); }
        .metric { background: var(--ui-surface, #111318); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; padding: 14px; }
        .metric strong { display: block; font-size: 1.7rem; }
        .metric span { color: var(--ui-muted, #a8adb8); display: block; font-size: .75rem; font-weight: 800; text-transform: uppercase; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .warn { color: #f5c451; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); overflow-wrap: anywhere; }
        ul { margin: 0; padding-left: 1.2rem; }
        li + li { margin-top: 4px; }
    </style>
</head>
<body>
<main>
    <h1>Go Live Checklist</h1>
    <nav>
        <a href="{{ url_for('admin_releases', key=admin_key) }}">Releases</a>
        <a href="{{ url_for('admin_release_checklist', key=admin_key) }}">Release Checklist</a>
        <a href="{{ url_for('admin_production_health', key=admin_key) }}">Production Health</a>
        <a href="{{ url_for('admin_oauth_diagnostics', key=admin_key) }}">OAuth Diagnostics</a>
        <a href="{{ url_for('admin_install_doctor', key=admin_key) }}">Install Doctor</a>
        <a href="{{ url_for('bot_invite') }}">Invite Flow</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <div class="grid">
            <div class="metric"><strong>{{ ready_count }} / {{ total_count }}</strong><span>Ready Checks</span></div>
            <div class="metric"><strong>{{ blocker_count }}</strong><span>Launch Blockers</span></div>
            <div class="metric"><strong>{{ warning_count }}</strong><span>Warnings</span></div>
            <div class="metric"><strong>{{ launch_state }}</strong><span>Launch State</span></div>
        </div>
        <p class="muted">Use this page as the final gate before promoting an experimental build to official or inviting public servers.</p>
    </section>
    <section class="panel">
        <h2>Checklist</h2>
        <table>
            <thead><tr><th scope="col">Area</th><th scope="col">Status</th><th scope="col">Details</th><th scope="col">Next Step</th></tr></thead>
            <tbody>
                {% for item in checklist %}
                    <tr>
                        <td>{{ item.label }}</td>
                        <td class="{{ 'ok' if item.ok else ('warn' if item.severity == 'warning' else 'bad') }}">{{ item.state }}</td>
                        <td>{{ item.detail }}</td>
                        <td>{{ item.next_step }}</td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    <section class="panel">
        <h2>Manual Live Test Path</h2>
        <ul>
            {% for step in manual_steps %}
                <li>{{ step }}</li>
            {% endfor %}
        </ul>
    </section>
    <section class="panel">
        <h2>Release Channels</h2>
        <p>Installed: <code>{{ release.installed_version }}</code></p>
        <p>Latest experimental: <code>{{ release.experimental_version }}</code></p>
        <p>Latest official: <code>{{ release.official_version }}</code></p>
        <p>Configured update tag: <code>{{ release.configured_tag }}</code></p>
    </section>
</main>
</body>
</html>
"""


RELEASE_CHECKLIST_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Release Checklist</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .warn { color: #f5c451; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); overflow-wrap: anywhere; }
    </style>
</head>
<body>
<main>
    <h1>Release Checklist</h1>
    <nav>
        <a href="{{ url_for('admin_releases', key=admin_key) }}">Releases</a>
        <a href="{{ url_for('admin_production_health', key=admin_key) }}">Production Health</a>
        <a href="{{ url_for('admin_oauth_diagnostics', key=admin_key) }}">OAuth Diagnostics</a>
        <a href="{{ url_for('admin_install_doctor', key=admin_key) }}">Install Doctor</a>
        <a href="{{ url_for('bot_invite') }}">Invite Flow</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <h2>Ready Score: {{ score }} / {{ max_score }}</h2>
        <p class="muted">Use this before promoting an experimental build to an official or full release.</p>
        <table>
            <thead><tr><th scope="col">Area</th><th scope="col">Status</th><th scope="col">What To Check</th></tr></thead>
            <tbody>
                {% for item in checklist %}
                    <tr>
                        <td>{{ item.label }}</td>
                        <td class="{{ 'ok' if item.ok else ('warn' if item.warning else 'bad') }}">{{ item.state }}</td>
                        <td>{{ item.detail }}</td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    <section class="panel">
        <h2>Release Channels</h2>
        <p>Installed: <code>{{ release.installed_version }}</code></p>
        <p>Latest experimental: <code>{{ release.experimental_version }}</code></p>
        <p>Latest official: <code>{{ release.official_version }}</code></p>
        <p>Configured update tag: <code>{{ release.configured_tag }}</code></p>
    </section>
</main>
</body>
</html>
"""


CONFIG_DIFF_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Preview Server Config Import</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .notice { background: #223057; border: 1px solid #4d6ee8; border-radius: 10px; padding: 12px; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        pre { background: var(--ui-surface, #111318); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0; max-height: 220px; overflow: auto; padding: 8px; white-space: pre-wrap; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        button { background: #2f6fed; border: 0; border-radius: 8px; color: white; cursor: pointer; margin: 6px; padding: 10px 14px; }
        .secondary { background: #3b3f4a; }
    </style>
</head>
<body>
<main>
    <h1>Preview Config Import</h1>
    <nav>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Back to Settings</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <h2>{{ guild_name }} ({{ guild_id }})</h2>
        <p class="notice">
            Review the changed fields before importing. Confirming replaces this server's SDAC config with the imported server config.
        </p>
        <p class="muted">Source export guild: <code>{{ source_guild_id or "unknown" }}</code></p>
        <form method="post" action="{{ url_for('admin_import_guild_config') }}">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="guild_id" value="{{ guild_id }}">
            <input type="hidden" name="confirm_import" value="1">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <textarea name="config_json" hidden>{{ normalized_json }}</textarea>
            <button type="submit" onclick="return confirm('Import this server config now?');">Confirm Import</button>
            <a class="secondary" href="{{ url_for('admin_settings', key=admin_key) }}">Cancel</a>
        </form>
    </section>
    <section class="panel">
        <h2>Changes</h2>
        <table>
            <thead><tr><th scope="col">Field</th><th scope="col">Current</th><th scope="col">Imported</th></tr></thead>
            <tbody>
                {% for row in diff_rows %}
                    <tr>
                        <td><code>{{ row.path }}</code></td>
                        <td><pre>{{ row.old }}</pre></td>
                        <td><pre>{{ row.new }}</pre></td>
                    </tr>
                {% else %}
                    <tr><td colspan="3" class="muted">No changes detected. You can still confirm to normalize defaults.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


INSTALL_DOCTOR_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Install Doctor</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Install Doctor</h1>
    <nav>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_releases', key=admin_key) }}">Releases</a>
        <a href="{{ url_for('admin_health', key=admin_key) }}">Health JSON</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <h2>Score: {{ report.score }} / {{ report.max_score }}</h2>
        <table>
            <thead><tr><th scope="col">Check</th><th scope="col">Status</th><th scope="col">Details</th></tr></thead>
            <tbody>
                {% for check in report.checks %}
                    <tr>
                        <td>{{ check.label }}</td>
                        <td class="{{ 'ok' if check.ok else 'bad' }}">{{ "OK" if check.ok else "Needs attention" }}</td>
                        <td>{{ check.details }}</td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


APPROVALS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Admin Approvals</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav, form.filters { display: flex; flex-wrap: wrap; gap: 14px; justify-content: center; margin-bottom: 24px; }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        button, select { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .danger { background: #e45d68; color: white; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 12px; text-align: center; }
        .notice.error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Admin Approvals</h1>
    <nav>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_privacy', key=admin_key) }}">Privacy</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    <section class="panel">
        <form class="filters" method="get">
            <label>When
                <select name="when">
                    <option value="upcoming" {% if selected_when == 'upcoming' %}selected{% endif %}>Upcoming</option>
                    <option value="this_week" {% if selected_when == 'this_week' %}selected{% endif %}>This week</option>
                    <option value="this_month" {% if selected_when == 'this_month' %}selected{% endif %}>This month</option>
                    <option value="past" {% if selected_when == 'past' %}selected{% endif %}>Past</option>
                    <option value="all" {% if selected_when == 'all' %}selected{% endif %}>All</option>
                </select>
            </label>
            <label>Tag
                <select name="tag">
                    <option value="">All tags</option>
                    {% for tag in tags %}<option value="{{ tag }}" {% if tag == selected_tag %}selected{% endif %}>{{ tag }}</option>{% endfor %}
                </select>
            </label>
            <button type="submit">Filter</button>
        </form>
    </section>
    <section class="panel">
        <form class="filters" method="get">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <select name="status">
                {% for option in ["pending", "complete", "denied", "failed", "all"] %}
                    <option value="{{ option }}" {% if selected_status == option %}selected{% endif %}>{{ option }}</option>
                {% endfor %}
            </select>
            <button type="submit">Filter</button>
        </form>
        <p class="muted">
            When two-admin approval is enabled in Settings, dangerous actions
            are queued here and must be approved by a different dashboard admin.
        </p>
        <table>
            <thead><tr><th scope="col">ID</th><th scope="col">Action</th><th scope="col">Target</th><th scope="col">Requested By</th><th scope="col">Status</th><th scope="col">Payload</th><th scope="col">Result</th><th scope="col">Actions</th></tr></thead>
            <tbody>
                {% for item in actions %}
                    <tr>
                        <td>{{ item.id }}</td>
                        <td><code>{{ item.action_type }}</code></td>
                        <td>{{ item.target_type }}<br><code>{{ item.target_id }}</code></td>
                        <td>{{ item.requested_by_name }}<br><span class="muted">{{ item.created_at }}</span></td>
                        <td><code>{{ item.status }}</code></td>
                        <td><code>{{ item.payload }}</code></td>
                        <td>{{ item.result_text or "" }}</td>
                        <td>
                            {% if item.status == "pending" %}
                                <form method="post">
                                    <input type="hidden" name="key" value="{{ admin_key }}">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                    <input type="hidden" name="action_id" value="{{ item.id }}">
                                    <button name="decision" value="approve" type="submit">Approve</button>
                                    <button class="danger" name="decision" value="deny" type="submit">Deny</button>
                                </form>
                            {% else %}
                                <span class="muted">Resolved</span>
                            {% endif %}
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="8" class="muted">No matching approval actions.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


ADMIN_OVERVIEW_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Admin Home</title>
    <style>
        body { background: var(--ui-raised, #0f172a); color: var(--ui-text, #f8fafc); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 1180px); }
        .toolbar { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; margin: 16px 0; }
        select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; padding: 8px 10px; }
        button { background: #4f46e5; color: white; cursor: pointer; font-weight: bold; }
        .muted { color: var(--ui-muted, #94a3b8); }
    </style>
</head>
<body>
<main>
    <h1>Admin Home</h1>
    <p class="muted">Viewing: {{ selected_guild_name }}</p>
    <form class="toolbar" method="get" action="{{ url_for('admin_overview') }}">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <select name="guild_id" aria-label="Discord server">
            <option value="all">All Discord Servers</option>
            {% for guild in guild_options %}
                <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
            {% endfor %}
        </select>
        <select name="metric_range" aria-label="Submission range">
            {% for range_key, range_label in dashboard_ranges %}
                <option value="{{ range_key }}" {% if dashboard_summary.range_key == range_key %}selected{% endif %}>{{ range_label }}</option>
            {% endfor %}
        </select>
        <button type="submit">Refresh</button>
    </form>
    <section class="sdac-dashboard-panel">
        <h2>Overview</h2>
        <div class="sdac-range-tabs">
            {% for range_key, range_label in dashboard_ranges %}
                <a class="{{ 'active' if dashboard_summary.range_key == range_key else '' }}" href="{{ url_for('admin_overview', key=admin_key, guild_id=selected_guild_id or 'all', metric_range=range_key) }}">{{ range_label }}</a>
            {% endfor %}
        </div>
        <div class="sdac-dashboard-grid">
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.total_users }}</strong><span>Known Users</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.submission_count }}</strong><span>Submissions</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.pending }}</strong><span>Pending Review</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.posted }}</strong><span>Posted</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.active_games }}</strong><span>Active Games</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.open_reports }}</strong><span>Open Reports</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.lockouts }}</strong><span>Active Lockouts</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.db_size }}</strong><span>Database</span></div>
        </div>
        <div class="sdac-dashboard-grid">
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.last_restart }}</strong><span>Last Server Restart</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.last_backup }}</strong><span>Last Server Backup</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.media_size }}</strong><span>Media Storage</span></div>
            <div class="sdac-dashboard-card"><strong>{{ dashboard_summary.bot_heartbeat }}</strong><span>Bot Heartbeat</span></div>
        </div>
    </section>
</main>
</body>
</html>
"""


STAFF_HOME_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ mode.title }}</title>
    <style>
        body { background: var(--ui-raised, #0f172a); color: var(--ui-text, #f8fafc); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 1180px); }
        .hero { border-bottom: 1px solid var(--ui-border, #30333b); margin-bottom: 18px; padding-bottom: 16px; }
        .eyebrow { color: #38bdf8; font-size: 0.78rem; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }
        h1 { margin: 6px 0 8px; }
        h2 { margin: 0 0 12px; }
        .muted { color: var(--ui-muted, #94a3b8); }
        .toolbar { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }
        select, button, .button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; font-size: 1rem; padding: 8px 10px; }
        select { background: var(--ui-raised, #111827); color: var(--ui-text, #f8fafc); min-width: 240px; }
        button, .button { background: #4f46e5; color: #fff; cursor: pointer; display: inline-block; font-weight: 800; text-decoration: none; }
        .button.secondary { background: var(--ui-raised, #1f2937); }
        .button.danger { background: #be123c; }
        .grid { display: grid; gap: 14px; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); margin: 14px 0; }
        .panel { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 16px 0; padding: 16px; }
        .card { background: var(--ui-raised, #0b1220); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; min-height: 92px; padding: 14px; }
        .card strong { display: block; font-size: 1.65rem; line-height: 1.1; }
        .card span { color: var(--ui-muted, #94a3b8); display: block; font-size: .75rem; font-weight: 800; margin-top: 6px; text-transform: uppercase; }
        .status { border-left: 4px solid #38bdf8; }
        .status.warn { border-left-color: #f59e0b; }
        .status.danger { border-left-color: #fb7185; }
        .action-list { display: grid; gap: 10px; }
        .action { align-items: center; background: var(--ui-raised, #0b1220); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; display: grid; gap: 10px; grid-template-columns: minmax(0, 1fr) auto; padding: 12px; }
        .action h3 { font-size: 1rem; margin: 0 0 4px; }
        .action p { margin: 0; }
        @media (max-width: 720px) {
            body { padding: 16px; }
            .action { grid-template-columns: 1fr; }
            select, button, .button { width: 100%; }
        }
    </style>
</head>
<body>
<main>
    <section class="hero">
        <div class="eyebrow">{{ mode.eyebrow }}</div>
        <h1>{{ mode.title }}</h1>
        <p class="muted">{{ mode.summary }}</p>
        <form class="toolbar" method="get" action="{{ url_for(request.endpoint) }}">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <select name="guild_id" aria-label="Discord server">
                <option value="all">All Allowed Servers</option>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>
                {% endfor %}
            </select>
            <button type="submit">Open</button>
            <a class="button secondary" href="{{ url_for('admin_overview', key=admin_key, guild_id=selected_guild_id or 'all') }}">Metrics</a>
        </form>
        <p class="muted">Viewing: {{ selected_guild_name }}</p>
    </section>

    {% if release_banner %}
    <section class="panel">
        <h2>Release Banner</h2>
        <dl class="sdac-stats">
            <div><dt>Running version</dt><dd>{{ release_banner.installed }}</dd></div>
            <div><dt>Latest experimental</dt><dd>{{ release_banner.experimental }}</dd></div>
            <div><dt>Latest official</dt><dd>{{ release_banner.official }}</dd></div>
        </dl>
        <p class="muted">{{ release_banner.detail }}</p>
    </section>
    {% endif %}

    <section class="panel">
        <h2>At A Glance</h2>
        <dl class="sdac-stats">
            {% for card in cards %}
                <div><dt>{{ card.label }}</dt><dd>{% if card.url %}<a href="{{ card.url }}">{{ card.value }}</a>{% else %}{{ card.value }}{% endif %}{% if card.note %} <small>{{ card.note }}</small>{% endif %}</dd></div>
            {% endfor %}
        </dl>
    </section>

    <section class="panel">
        <h2>What Needs Attention</h2>
        <div class="grid">
            {% for item in status_items %}
                <div class="card status {{ item.severity }}">
                    <strong>{{ item.state }}</strong>
                    <span>{{ item.label }}</span>
                    <p class="muted">{{ item.detail }}</p>
                    {% if item.url %}<a class="button secondary" href="{{ item.url }}">{{ item.cta or 'Fix' }}</a>{% endif %}
                </div>
            {% endfor %}
        </div>
    </section>

    <section class="panel">
        <h2>Quick Actions</h2>
        <div class="action-list">
            {% for action in actions %}
                <div class="action">
                    <div>
                        <h3>{{ action.label }}</h3>
                        <p class="muted">{{ action.detail }}</p>
                    </div>
                    <a class="button {{ action.style }}" href="{{ action.url }}">Open</a>
                </div>
            {% endfor %}
        </div>
    </section>
</main>
</body>
</html>
"""


RELEASE_CENTER_BODY = """
<section class="panel">
    <h2>Release Center</h2>
    <div class="grid">
        <div class="metric"><strong>{{ release.installed_version or release.installed or 'development' }}</strong><span>Installed</span></div>
        <div class="metric"><strong>{{ release.experimental_version or 'unknown' }}</strong><span>Latest Experimental</span></div>
        <div class="metric"><strong>{{ release.official_version or 'unknown' }}</strong><span>Latest Official</span></div>
        <div class="metric"><strong>{{ ready_count }} / {{ total_count }}</strong><span>Ready Checks</span></div>
    </div>
</section>
<section class="panel">
    <h2>Dashboard Safe Mode</h2>
    <p class="muted">Safe mode ignores custom dashboard theme/layout settings and uses defaults until turned off.</p>
    <p>Status: <strong class="{{ 'bad' if safe_mode.enabled else 'ok' }}">{{ 'Enabled' if safe_mode.enabled else 'Off' }}</strong></p>
    {% if safe_mode.reason %}<p>Reason: {{ safe_mode.reason }}</p>{% endif %}
    <form method="post" action="{{ url_for('admin_dashboard_safe_mode', key=admin_key) }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="enabled" value="{{ '0' if safe_mode.enabled else '1' }}">
        <label>Reason<input name="reason" value="{{ safe_mode.reason }}" placeholder="Optional note for audit/support"></label>
        <button type="submit">{{ 'Turn Safe Mode Off' if safe_mode.enabled else 'Turn Safe Mode On' }}</button>
    </form>
</section>
<section class="panel">
    <h2>Release Tools</h2>
    <div class="action-list">
        {% for tool in tools %}
            <div class="action"><div><h3>{{ tool.label }}</h3><p class="muted">{{ tool.detail }}</p></div><a class="button {{ tool.style }}" href="{{ tool.url }}">Open</a></div>
        {% endfor %}
    </div>
</section>
<section class="panel">
    <h2>Launch Checks</h2>
    <table>
        <thead><tr><th scope="col">Area</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead>
        <tbody>
            {% for item in checklist %}
                <tr><td>{{ item.label }}</td><td class="{{ 'ok' if item.ok else ('warn' if item.severity == 'warning' else 'bad') }}">{{ item.state }}</td><td>{{ item.detail }}</td></tr>
            {% endfor %}
        </tbody>
    </table>
</section>
<section class="panel">
    <h2>One-Line New Server Install</h2>
    <p class="muted">Paste this into a fresh Linux server. The downloaded installer is checksum-verified before it runs, then prompts securely for the Discord token and first website owner password.</p>
    <pre id="sdac-one-line-install">bash -c "$(curl --proto '=https' --tlsv1.2 -fsSL https://github.com/BaytaeTistear/SDAC-Bot/releases/download/latest-experimental/sana-install)"</pre>
    <button type="button" onclick="navigator.clipboard.writeText(document.getElementById('sdac-one-line-install').textContent.trim())">Copy Install Command</button>
</section>
<section class="panel">
    <h2>Update Commands</h2>
    <p><code>sana-update latest-experimental</code></p>
    <p><code>sana-update latest-official</code></p>
    <p><code>sana-update {{ release.experimental_version or '4.x.x' }}</code></p>
</section>
"""


SETUP_WIZARD_BODY = """
<section class="panel">
    <h2>Guided Setup Wizard</h2>
    <p class="muted">Use this as the first-run path for a server owner. Each step points to the page that fixes the missing piece.</p>
    <form method="get" class="toolbar">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <select name="guild_id">
            {% for guild in guild_options %}<option value="{{ guild.id }}" {% if selected_guild_id == guild.id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
        </select>
        <button type="submit">Open Server</button>
    </form>
</section>
<section class="panel">
    <h2>Steps</h2>
    <div class="action-list">
        {% for step in steps %}
            <div class="action"><div><h3>{{ step.label }}</h3><p class="muted">{{ step.detail }}</p><p>Status: <strong class="{{ 'ok' if step.ok else 'warn' }}">{{ 'Ready' if step.ok else 'Needs setup' }}</strong></p></div><a class="button {{ step.style }}" href="{{ step.url }}">{{ step.cta }}</a></div>
        {% endfor %}
    </div>
</section>
"""


MODERATOR_WORKSPACE_BODY = """
<section class="panel">
    <h2>Moderator Workspace</h2>
    <div class="grid">
        <div class="metric"><strong>{{ summary.pending }}</strong><span>Needs Review</span></div>
        <div class="metric"><strong>{{ summary.open_reports }}</strong><span>Reports</span></div>
        <div class="metric"><strong>{{ quarantine_count }}</strong><span>Quarantine</span></div>
        <div class="metric"><strong>{{ removals }}</strong><span>Recent Removals</span></div>
    </div>
</section>
<section class="panel">
    <h2>Review Queues</h2>
    <p class="muted">Pending work across the site's member content. Counts follow the selected server.</p>
    <div class="action-list">
        {% for queue in review_queues %}
            <div class="action"><div><h3>{{ queue.label }} <span class="muted">({{ queue.count }})</span></h3><p class="muted">{{ queue.detail }}</p></div><a class="button {{ queue.style }}" href="{{ queue.url }}">Review</a></div>
        {% endfor %}
    </div>
</section>
<section class="panel">
    <h2>Next Actions</h2>
    <div class="action-list">
        {% for action in actions %}
            <div class="action"><div><h3>{{ action.label }}</h3><p class="muted">{{ action.detail }}</p></div><a class="button {{ action.style }}" href="{{ action.url }}">Open</a></div>
        {% endfor %}
    </div>
</section>
<section class="panel">
    <h2>Removal Reasons</h2>
    <div class="grid">
        {% for key, label in removal_reasons %}<div class="card"><strong>{{ label }}</strong><span>{{ key }}</span></div>{% endfor %}
    </div>
</section>
"""


SUPPORT_REPORT_BODY = """
<section class="panel">
    <h2>Report A Problem</h2>
    <p class="muted">Copy this support bundle into GitHub, Discord support, or a bug report. It avoids secrets and focuses on page/app state.</p>
    <pre>{{ support_text }}</pre>
</section>
<section class="panel">
    <h2>Useful Actions</h2>
    <div class="toolbar">
        <a class="button" href="{{ url_for('admin_ui_health', key=admin_key) }}">UI Health</a>
        <a class="button" href="{{ url_for('admin_release_center', key=admin_key) }}">Release Center</a>
        <a class="button" href="{{ url_for('admin_install_doctor', key=admin_key) }}">Install Doctor</a>
    </div>
</section>
"""


ADMIN_SIMPLE_TOOLS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body { background: var(--ui-raised, #0f172a); color: var(--ui-text, #f8fafc); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 1180px); }
        a { color: #7dd3fc; }
        nav, .toolbar { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; margin: 14px 0; }
        .panel { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 16px 0; padding: 16px; }
        .grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
        .card { background: var(--ui-raised, #0b1220); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; padding: 14px; }
        .card strong { display: block; font-size: 1.4rem; }
        .muted { color: var(--ui-muted, #94a3b8); }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .warn { color: #fbbf24; font-weight: bold; }
        .bad { color: #fb7185; font-weight: bold; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, select, textarea, button { background: var(--ui-raised, #1f2937); border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; color: var(--ui-text, #f8fafc); font-size: 1rem; padding: 8px 10px; }
        textarea { min-height: 76px; width: 100%; }
        button, .button { background: #4f46e5; color: white; cursor: pointer; display: inline-block; font-weight: bold; text-decoration: none; }
        .button.secondary, button.secondary { background: var(--ui-raised, #1f2937); }
        .button.danger, button.danger { background: #be123c; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 14px; padding: 12px; }
        code { color: var(--ui-text, #cdd7ff); }
        @media (max-width: 760px) { body { padding: 16px; } input, select, textarea, button, .button { width: 100%; } }
    </style>
</head>
<body>
<main>
    <h1>{{ title }}</h1>
    <p class="muted">{{ subtitle }}</p>
    <nav>
        <a href="{{ url_for('admin_staff_home', key=admin_key) }}">Staff Home</a>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
        <a href="{{ url_for('admin_setup_checklist') }}">Setup Checklist</a>
        <a href="{{ url_for('admin_category_manager', key=admin_key) }}">Categories</a>
        <a href="{{ url_for('admin_permission_health', key=admin_key) }}">Permissions</a>
        <a href="{{ url_for('admin_global_control', key=admin_key) }}">Global Control</a>
        <a href="{{ url_for('admin_config_history', key=admin_key) }}">Config History</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit</a>
    </nav>
    {% if notice %}<div class="notice {{ 'bad' if error else '' }}">{{ notice }}</div>{% endif %}
    {{ body | safe }}
</main>
</body>
</html>
"""


THEME_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Theme</title>
    <style>
        body { background: var(--ui-raised, #0f172a); color: var(--ui-text, #f8fafc); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 960px); }
        .panel { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 16px 0; padding: 16px; }
        .grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
        label { display: block; font-weight: bold; margin: 10px 0 6px; }
        input, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; font-size: 1rem; padding: 10px; width: 100%; }
        input[type="color"] { appearance: auto; background: transparent; height: 46px; padding: 4px; }
        input[type="color"]::-webkit-color-swatch-wrapper { padding: 0; }
        input[type="color"]::-webkit-color-swatch { border: 0; border-radius: 5px; }
        .color-field { background: var(--ui-raised, #0b1220); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; padding: 12px; }
        .color-field label { align-items: center; display: flex; justify-content: space-between; margin-top: 0; }
        .color-field code { color: var(--ui-muted, #cbd5e1); font-size: .75rem; font-weight: 700; }
        .color-field .use-color { font-weight: normal; justify-content: flex-start; gap: 8px; margin: 8px 0 0; }
        .color-field .use-color input { width: auto; }
        input[type="file"] { background: var(--ui-input-bg, #2b3038); color: var(--ui-text, #e5e7eb); }
        input[type="file"]::file-selector-button { background: var(--ui-raised, #3b424c); border: 0; border-radius: 6px; color: var(--ui-text, #f8fafc); cursor: pointer; font-weight: bold; margin-right: 10px; padding: 8px 10px; }
        button { background: #4f46e5; color: white; cursor: pointer; font-weight: bold; margin-top: 16px; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 14px; padding: 12px; }
        .preview { min-height: 180px; border-radius: 8px; padding: 18px; background: var(--sdac-bg); background-image: var(--sdac-theme-image, linear-gradient(135deg, var(--sdac-primary), var(--sdac-secondary))); background-size: cover; }
        .muted { color: var(--ui-muted, #94a3b8); }
        .layout-workbench { background: #020617; border: 1px solid var(--ui-border, #30333b); border-radius: 8px; box-sizing: border-box; display: block; height: min(78vh, 820px); margin-top: 12px; width: 100%; }
    </style>
</head>
<body>
<main>
    <h1>Theme</h1>
    <p class="mode">Want a ready-made look? Try <a href="{{ url_for('admin_theme_presets', key=admin_key) }}">Theme Presets</a>. Spacing and sizes are in the layout editor at the bottom of this page.</p>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    <section class="panel">
        <h2>Dashboard Colors</h2>
        <form method="post" enctype="multipart/form-data">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <div class="grid">
                {% for key, label in color_fields %}
                    <div class="color-field">
                        <label for="{{ key }}">{{ label }} <code>{{ theme[key] if key in theme.overrides else 'page colour' }}</code></label>
                        <input id="{{ key }}" name="{{ key }}" type="color" value="{{ theme[key] }}" data-theme-color="{{ key }}">
                        <label class="use-color"><input type="checkbox" name="use_{{ key }}" value="1" {% if key in theme.overrides %}checked{% endif %}> Use this colour</label>
                    </div>
                {% endfor %}
            </div>
            <p class="muted">Ticked colours replace the website's own colours in both light and dark mode. Untick a colour to go back to the normal look for it.</p>
            <label for="background_image">Background Image URL</label>
            <input id="background_image" name="background_image" value="{{ theme.background_image }}" placeholder="https://... or uploaded file below">
            <label for="background_file">Upload Background Image</label>
            <input id="background_file" name="background_file" type="file" accept="image/png,image/jpeg,image/gif,image/webp">
            <button type="submit">Save Theme</button>
        </form>
    </section>
    <section class="panel">
        <h2>Live Theme Preview</h2>
        <div class="preview">
            <div class="sdac-dashboard-grid">
                <div class="sdac-dashboard-card"><strong>128</strong><span>Submissions</span></div>
                <div class="sdac-dashboard-card"><strong>42</strong><span>Users</span></div>
            </div>
        </div>
    </section>
    <section class="panel">
        <h2>Full Layout Workbench</h2>
        <p class="muted">Use the embedded layout editor below to manage object position, card sizing, sidebar width, spacing, background placement, and density while staying on the Theme page.</p>
        <iframe class="layout-workbench" src="{{ url_for('admin_layout', key=admin_key, embed=1) }}" title="Sana-Chan layout workbench"></iframe>
    </section>
</main>
<script>
document.querySelectorAll('[data-theme-color]').forEach(function (input) {
    input.addEventListener('input', function () {
        var box = input.closest('.color-field').querySelector('input[type="checkbox"]');
        if (box) box.checked = true;
    });
});
</script>
</body>
</html>
"""


LAYOUT_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Layout</title>
    <style>
        body { background: var(--ui-raised, #0f172a); color: var(--ui-text, #f8fafc); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { margin: 0 auto; width: min(100%, 1180px); }
        .panel { background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 16px 0; padding: 16px; }
        .grid { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
        label { display: block; font-weight: bold; margin: 10px 0 6px; }
        input, select, button { background: var(--ui-raised, #1f2937); border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; color: var(--ui-text, #f8fafc); font-size: 1rem; padding: 10px; width: 100%; }
        button { background: #4f46e5; color: white; cursor: pointer; font-weight: bold; margin-top: 16px; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 14px; padding: 12px; }
        .editor-shell { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr) minmax(320px, 360px); }
        .site-layout-panel { display: none; }
        .preview {
            --preview-content-width: min(calc(100% - var(--preview-sidebar-width) - 32px), calc(var(--sdac-content-width) * .52));
            --preview-grid-min: calc(var(--sdac-grid-min) * .54);
            --preview-sidebar-width: calc(var(--sdac-sidebar-width) * .62);
            background: var(--sdac-bg);
            border-radius: var(--sdac-card-radius);
            min-height: 440px;
            overflow: hidden;
            padding: 0;
            position: relative;
        }
        .preview::before { content: ""; position: absolute; inset: 0; background-image: var(--sdac-theme-image, linear-gradient(135deg, var(--sdac-primary), var(--sdac-secondary))); background-position: var(--sdac-bg-position); background-size: cover; opacity: var(--sdac-theme-image-opacity); pointer-events: none; }
        .preview-shell { display: flex; min-height: 440px; position: relative; z-index: 1; }
        .preview-sidebar {
            background: linear-gradient(180deg, var(--sdac-sidebar-bg), color-mix(in srgb, var(--sdac-sidebar-bg) 88%, #020617));
            border-right: 1px solid var(--sdac-border);
            box-sizing: border-box;
            flex: 0 0 var(--preview-sidebar-width);
            padding: calc(var(--sdac-panel-padding) * .78);
            transition: flex-basis .18s ease, padding .18s ease;
        }
        .preview-sidebar strong { display: block; font-size: 1rem; margin-bottom: 8px; }
        .preview-sidebar span { color: var(--sdac-muted); display: block; font-size: .75rem; margin-bottom: var(--sdac-layout-gap); }
        .preview-nav-line { background: color-mix(in srgb, var(--sdac-text) 14%, transparent); border-radius: var(--sdac-card-radius); height: 18px; margin: 8px 0; }
        .preview-nav-line.active { background: linear-gradient(90deg, var(--sdac-primary), var(--sdac-secondary)); }
        .preview-menu-actions { display: flex; gap: 8px; left: min(calc(var(--preview-sidebar-width) + 12px), calc(100% - 160px)); position: absolute; top: 12px; transition: left .18s ease; z-index: 2; }
        .preview-menu-button {
            background: linear-gradient(90deg, var(--sdac-primary), var(--sdac-secondary));
            border: 1px solid var(--sdac-border);
            border-radius: var(--sdac-card-radius);
            box-shadow: 0 10px 26px rgba(2, 6, 23, .26);
            color: #fff;
            font-size: .75rem;
            font-weight: 850;
            left: auto;
            padding: 8px 12px;
            position: relative;
            top: auto;
            transition: left .18s ease, border-radius .18s ease;
            z-index: 2;
        }
        .preview[data-menu-alignment="page_left"] .preview-menu-button,
        .preview[data-menu-alignment="viewport_left"] .preview-menu-button { left: 12px; }
        .preview-content {
            box-sizing: border-box;
            margin: 0 auto;
            max-width: var(--preview-content-width);
            padding: calc(var(--sdac-panel-padding) * 2.2) var(--sdac-panel-padding) var(--sdac-panel-padding);
            transition: max-width .18s ease, padding .18s ease;
            width: 100%;
        }
        .preview-heading { font-size: 1.25rem; font-weight: 850; margin-bottom: var(--sdac-layout-gap); }
        .preview-filter { border: 1px solid var(--sdac-border); border-radius: var(--sdac-card-radius); margin-bottom: var(--sdac-layout-gap); padding: calc(var(--sdac-panel-padding) * .55); text-align: center; }
        .preview-inner { align-items: stretch; display: grid; gap: var(--sdac-layout-gap); grid-template-columns: repeat(12, minmax(0, 1fr)); position: relative; }
        .preview-card { background: var(--sdac-surface); border: 1px solid var(--sdac-border); border-radius: var(--sdac-card-radius); cursor: grab; min-height: 104px; padding: var(--sdac-panel-padding); user-select: none; }
        .preview-card:active { cursor: grabbing; }
        .preview-card.is-selected { outline: 2px solid var(--sdac-accent); outline-offset: 2px; }
        .preview-card.is-dragging { opacity: .42; }
        .preview-card strong { display: block; font-size: var(--item-font-size, 1.6rem); line-height: 1.1; }
        .preview-card span { color: var(--sdac-muted); display: block; font-size: .75rem; font-weight: 750; margin-top: 6px; text-transform: uppercase; }
        .preview-card[data-width="small"] { grid-column: span 3; }
        .preview-card[data-width="medium"] { grid-column: span 4; }
        .preview-card[data-width="wide"] { grid-column: span 6; }
        .preview-card[data-width="full"] { grid-column: span 12; }
        .preview-card[data-tone="primary"] { background: color-mix(in srgb, var(--sdac-primary) 24%, var(--sdac-surface)); }
        .preview-card[data-tone="secondary"] { background: color-mix(in srgb, var(--sdac-secondary) 22%, var(--sdac-surface)); }
        .preview-card[data-tone="accent"] { background: color-mix(in srgb, var(--sdac-accent) 24%, var(--sdac-surface)); }
        .preview-card[data-visible="false"] { opacity: .42; }
        .preview-editable-control.is-selected,
        .preview-card.is-selected { outline: 2px solid var(--sdac-accent); outline-offset: 2px; }
        .preview-card[data-locked="true"],
        .preview-editable-control[data-locked="true"] { cursor: not-allowed; }
        .preview-card[data-locked="true"]::after { content: "Locked"; color: var(--sdac-muted); display: block; font-size: .75rem; font-weight: 800; margin-top: 10px; }
        .item-list { display: grid; gap: 8px; margin: 10px 0 14px; }
        .item-list button { align-items: center; background: var(--ui-raised, #111827); border: 1px solid var(--ui-border, #30333b); display: flex; justify-content: space-between; margin: 0; text-align: left; }
        .item-list button.is-selected { background: linear-gradient(90deg, var(--sdac-primary), var(--sdac-secondary)); }
        .item-list small { color: var(--ui-muted, #cbd5e1); font-weight: 700; }
        .property-actions { display: grid; gap: 8px; grid-template-columns: 1fr 1fr; }
        .property-actions button { margin-top: 0; }
        .lock-row { align-items: center; display: flex; gap: 8px; margin: 10px 0; }
        .lock-row input { width: auto; }
        .preview-grid-demo { display: grid; gap: var(--sdac-layout-gap); grid-template-columns: repeat(auto-fit, minmax(max(70px, var(--preview-grid-min)), 1fr)); margin-top: var(--sdac-layout-gap); }
        .preview-grid-demo div { background: color-mix(in srgb, var(--sdac-secondary) 14%, var(--sdac-surface)); border: 1px solid var(--sdac-border); border-radius: var(--sdac-card-radius); min-height: 44px; padding: calc(var(--sdac-panel-padding) * .48); }
        .preview[data-density="compact"] { --sdac-layout-gap: 8px; }
        .preview[data-density="comfortable"] { --sdac-layout-gap: 14px; }
        .preview[data-density="spacious"] { --sdac-layout-gap: 20px; }
        .property-panel { align-self: start; background: var(--ui-raised, #0b1220); border: 1px solid var(--ui-border, #30333b); border-radius: 8px; max-height: min(86vh, 900px); overflow: auto; padding: 14px; position: sticky; top: 14px; }
        .property-panel .grid { grid-template-columns: 1fr; }
        .property-section { border-top: 1px solid var(--ui-border, #30333b); margin-top: 14px; padding-top: 14px; }
        .property-panel h3 { margin: 0 0 8px; }
        .muted { color: var(--ui-muted, #94a3b8); }
        @media (max-width: 900px) {
            .editor-shell { grid-template-columns: 1fr; }
            .property-panel { position: static; }
            .preview { --preview-content-width: 100%; --preview-sidebar-width: min(calc(var(--sdac-sidebar-width) * .62), 62%); }
            .preview-card[data-width] { grid-column: span 12; }
        }
    </style>
</head>
<body>
<main>
    <h1>Layout</h1>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    <section class="panel site-layout-panel">
        <h2>Site Layout</h2>
        <form id="layout-form" method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <div class="grid">
                <div><label for="content_width">Content Width</label><input id="content_width" name="content_width" type="number" min="840" max="1600" value="{{ layout.content_width }}"></div>
                <div><label for="sidebar_width">Sidebar Width</label><input id="sidebar_width" name="sidebar_width" type="number" min="220" max="360" value="{{ layout.sidebar_width }}"></div>
                <div><label for="card_radius">Card Radius</label><input id="card_radius" name="card_radius" type="number" min="0" max="24" value="{{ layout.card_radius }}"></div>
                <div><label for="panel_padding">Panel Padding</label><input id="panel_padding" name="panel_padding" type="number" min="10" max="34" value="{{ layout.panel_padding }}"></div>
                <div><label for="grid_min_width">Card Grid Minimum</label><input id="grid_min_width" name="grid_min_width" type="number" min="150" max="360" value="{{ layout.grid_min_width }}"></div>
                <div><label for="background_opacity">Background Image Opacity</label><input id="background_opacity" name="background_opacity" type="number" min="0" max="60" value="{{ layout.background_opacity }}"></div>
                <div>
                    <label for="menu_button_alignment">Menu Button Alignment</label>
                    <select id="menu_button_alignment" name="menu_button_alignment">
                        {% for value, label in menu_button_alignments %}
                            <option value="{{ value }}" {% if layout.menu_button_alignment == value %}selected{% endif %}>{{ label }}</option>
                        {% endfor %}
                    </select>
                </div>
                <div>
                    <label for="background_position">Background Position</label>
                    <select id="background_position" name="background_position">
                        {% for value, label in background_positions %}
                            <option value="{{ value }}" {% if layout.background_position == value %}selected{% endif %}>{{ label }}</option>
                        {% endfor %}
                    </select>
                </div>
                <div>
                    <label for="density">Density</label>
                    <select id="density" name="density">
                        {% for value, label in densities %}
                            <option value="{{ value }}" {% if layout.density == value %}selected{% endif %}>{{ label }}</option>
                        {% endfor %}
                    </select>
                </div>
            </div>
            <input id="item_order" name="item_order" type="hidden" value="{{ layout.item_order }}">
            <input id="item_properties" name="item_properties" type="hidden" value='{{ item_properties_json | safe }}'>
            <button type="submit">Save Layout</button>
        </form>
    </section>
    <section class="panel">
        <h2>Visual Test Environment</h2>
        <div class="editor-shell">
            <div class="preview" id="layout-preview-frame" data-density="{{ layout.density }}" data-menu-alignment="{{ layout.menu_button_alignment }}">
                <div class="preview-menu-actions">
                    {% for item in layout_items %}{% if item.id == "menu_button" %}<div class="preview-menu-button preview-editable-control" data-id="{{ item.id }}" data-tone="{{ item.tone }}" data-font-size="{{ item.font_size }}" data-locked="{{ 'true' if item.locked else 'false' }}">{{ item.value }}</div>{% endif %}{% endfor %}
                    {% for item in layout_items %}{% if item.id == "home_button" %}<div class="preview-menu-button preview-editable-control" data-id="{{ item.id }}" data-tone="{{ item.tone }}" data-font-size="{{ item.font_size }}" data-locked="{{ 'true' if item.locked else 'false' }}">{{ item.value }}</div>{% endif %}{% endfor %}
                </div>
                <div class="preview-shell">
                    <aside class="preview-sidebar">
                        <strong>Sana-Chan Admin</strong>
                        <span>Server Owner</span>
                        <div class="preview-nav-line active"></div>
                        <div class="preview-nav-line"></div>
                        <div class="preview-nav-line"></div>
                        <div class="preview-nav-line"></div>
                    </aside>
                    <div class="preview-content">
                        <div class="preview-heading">Sana-Chan Dashboard</div>
                        <div class="preview-filter">Filters</div>
                        <div class="preview-inner" id="layout-preview">
                            {% for item in layout_items %}
                                {% if item.id not in ("menu_button", "home_button") %}
                                <div class="preview-card"
                                     draggable="true"
                                     data-id="{{ item.id }}"
                                     data-width="{{ item.width }}"
                                     data-tone="{{ item.tone }}"
                                     data-visible="{{ 'true' if item.visible else 'false' }}"
                                     data-font-size="{{ item.font_size }}"
                                     data-locked="{{ 'true' if item.locked else 'false' }}">
                                    <strong>{{ item.value }}</strong>
                                    <span>{{ item.label }}</span>
                                </div>
                                                            {% endif %}
                            {% endfor %}
                        </div>
                        <div class="preview-grid-demo" aria-hidden="true">
                            <div></div>
                            <div></div>
                            <div></div>
                            <div></div>
                        </div>
                    </div>
                </div>
            </div>
            <aside class="property-panel">
                <h3>Editable Items</h3>
                <p class="muted" id="selected-help">Select an item here or click it in the preview. Use Move buttons if drag is awkward.</p>
                <div class="item-list" id="layout-item-list"></div>
                <div class="property-actions">
                    <button id="move-up" type="button" disabled>Move Up</button>
                    <button id="move-down" type="button" disabled>Move Down</button>
                </div>
                <h3 id="selected-title">Select an item</h3>
                <label for="prop_label">Text Label</label>
                <input id="prop_label" disabled>
                <label for="prop_value">Main Text / Number</label>
                <input id="prop_value" disabled>
                <label for="prop_font_size">Font Size</label>
                <select id="prop_font_size" disabled>
                    <option value="small">Small</option>
                    <option value="normal">Normal</option>
                    <option value="large">Large</option>
                    <option value="display">Display</option>
                </select>
                <label for="prop_width">Object Size</label>
                <select id="prop_width" disabled>
                    <option value="small">Small</option>
                    <option value="medium">Medium</option>
                    <option value="wide">Wide</option>
                    <option value="full">Full Width</option>
                </select>
                <label for="prop_tone">Color Style</label>
                <select id="prop_tone" disabled>
                    <option value="surface">Surface</option>
                    <option value="primary">Primary</option>
                    <option value="secondary">Secondary</option>
                    <option value="accent">Accent</option>
                </select>
                <label class="lock-row"><input id="prop_visible" type="checkbox" disabled> Visible</label>
                <label class="lock-row"><input id="prop_locked" type="checkbox" disabled> Locked</label>
                <button id="reset-item" type="button" disabled>Reset Selected Item</button>
                <button id="reset-layout" type="button">Reset Test Layout</button>
            </aside>
        </div>
        <script>
        (function () {
            const defaults = {{ item_defaults_json | safe }};
            const previewFrame = document.getElementById("layout-preview-frame");
            const preview = document.getElementById("layout-preview");
            const propertyPanel = document.querySelector(".property-panel");
            const layoutForm = document.getElementById("layout-form");
            const siteLayoutPanel = document.querySelector(".site-layout-panel");
            const orderInput = document.getElementById("item_order");
            const propertiesInput = document.getElementById("item_properties");
            const labelInput = document.getElementById("prop_label");
            const valueInput = document.getElementById("prop_value");
            const widthInput = document.getElementById("prop_width");
            const fontSizeInput = document.getElementById("prop_font_size");
            const toneInput = document.getElementById("prop_tone");
            const visibleInput = document.getElementById("prop_visible");
            const lockedInput = document.getElementById("prop_locked");
            const itemList = document.getElementById("layout-item-list");
            const moveUpButton = document.getElementById("move-up");
            const moveDownButton = document.getElementById("move-down");
            const selectedTitle = document.getElementById("selected-title");
            const selectedHelp = document.getElementById("selected-help");
            const resetItem = document.getElementById("reset-item");
            const editableControls = [labelInput, valueInput, widthInput, fontSizeInput, toneInput, visibleInput, lockedInput, resetItem, moveUpButton, moveDownButton];
            const fontSizes = { small: "1.25rem", normal: "1.6rem", large: "2rem", display: "2.35rem" };
            let selected = null;
            let dragging = null;
            let properties = {};
            try { properties = JSON.parse(propertiesInput.value || "{}"); } catch (error) { properties = {}; }
            const layoutControls = {
                contentWidth: document.getElementById("content_width"),
                sidebarWidth: document.getElementById("sidebar_width"),
                cardRadius: document.getElementById("card_radius"),
                panelPadding: document.getElementById("panel_padding"),
                gridMinWidth: document.getElementById("grid_min_width"),
                backgroundOpacity: document.getElementById("background_opacity"),
                menuButtonAlignment: document.getElementById("menu_button_alignment"),
                backgroundPosition: document.getElementById("background_position"),
                density: document.getElementById("density")
            };

            function numberValue(input, fallback, min, max) {
                const parsed = parseInt(input.value, 10);
                if (Number.isNaN(parsed)) return fallback;
                return Math.max(min, Math.min(max, parsed));
            }

            function updateLayoutPreview() {
                previewFrame.style.setProperty("--sdac-content-width", numberValue(layoutControls.contentWidth, 1220, 840, 1600) + "px");
                previewFrame.style.setProperty("--sdac-sidebar-width", numberValue(layoutControls.sidebarWidth, 260, 220, 360) + "px");
                previewFrame.style.setProperty("--sdac-card-radius", numberValue(layoutControls.cardRadius, 8, 0, 24) + "px");
                previewFrame.style.setProperty("--sdac-panel-padding", numberValue(layoutControls.panelPadding, 16, 10, 34) + "px");
                previewFrame.style.setProperty("--sdac-grid-min", numberValue(layoutControls.gridMinWidth, 190, 150, 360) + "px");
                previewFrame.style.setProperty("--sdac-theme-image-opacity", (numberValue(layoutControls.backgroundOpacity, 18, 0, 60) / 100).toFixed(2));
                previewFrame.style.setProperty("--sdac-bg-position", layoutControls.backgroundPosition.value || "center");
                previewFrame.dataset.menuAlignment = layoutControls.menuButtonAlignment.value || "sidebar_edge";
                previewFrame.dataset.density = layoutControls.density.value || "comfortable";
            }

            function cards() {
                return Array.from(previewFrame.querySelectorAll(".preview-editable-control, .preview-card"));
            }

            function isPreviewCard(card) {
                return card && card.classList.contains("preview-card");
            }

            function itemDefaults(id) {
                return defaults.find((item) => item.id === id) || {};
            }

            function itemProps(id) {
                return Object.assign({}, itemDefaults(id), properties[id] || {});
            }

            function syncHiddenInputs() {
                orderInput.value = cards().map((card) => card.dataset.id).join(",");
                propertiesInput.value = JSON.stringify(properties);
            }

            function applyCard(card) {
                const props = itemProps(card.dataset.id);
                card.dataset.width = props.width || "medium";
                card.dataset.tone = props.tone || "surface";
                card.dataset.visible = props.visible === false ? "false" : "true";
                card.dataset.fontSize = props.font_size || "normal";
                card.dataset.locked = props.locked === true ? "true" : "false";
                card.draggable = isPreviewCard(card) && props.locked !== true;
                card.style.setProperty("--item-font-size", fontSizes[props.font_size || "normal"] || fontSizes.normal);
                if (isPreviewCard(card)) {
                    card.querySelector("strong").textContent = props.value || "";
                    card.querySelector("span").textContent = props.label || "";
                } else {
                    card.textContent = props.value || props.label || "";
                }
            }

            function renderItemList() {
                itemList.innerHTML = "";
                cards().forEach((card, index) => {
                    const props = itemProps(card.dataset.id);
                    const button = document.createElement("button");
                    button.type = "button";
                    button.className = card === selected ? "is-selected" : "";
                    button.dataset.id = card.dataset.id;
                    button.innerHTML = "<span>" + (props.label || card.dataset.id) + "</span><small>" + (props.locked ? "Locked" : "Item " + (index + 1)) + "</small>";
                    button.addEventListener("click", () => selectCard(card));
                    itemList.appendChild(button);
                });
            }

            function applyAll() {
                cards().forEach(applyCard);
                renderItemList();
                syncHiddenInputs();
            }

            function selectCard(card) {
                selected = card;
                cards().forEach((item) => item.classList.toggle("is-selected", item === card));
                const props = itemProps(card.dataset.id);
                selectedTitle.textContent = props.label || "Selected item";
                selectedHelp.textContent = "Editing " + card.dataset.id + ". Change text, font, size, lock state, or order from this panel.";
                editableControls.forEach((input) => input.disabled = false);
                labelInput.value = props.label || "";
                valueInput.value = props.value || "";
                widthInput.value = props.width || "medium";
                fontSizeInput.value = props.font_size || "normal";
                toneInput.value = props.tone || "surface";
                visibleInput.checked = props.visible !== false;
                lockedInput.checked = props.locked === true;
                const cardList = Array.from(preview.querySelectorAll(".preview-card"));
                const index = cardList.indexOf(card);
                const canMove = isPreviewCard(card) && props.locked !== true;
                moveUpButton.disabled = !canMove || index <= 0;
                moveDownButton.disabled = !canMove || index >= cardList.length - 1;
                renderItemList();
            }

            function updateSelected() {
                if (!selected) return;
                const id = selected.dataset.id;
                properties[id] = {
                    label: labelInput.value.trim() || itemDefaults(id).label,
                    value: valueInput.value.trim() || itemDefaults(id).value,
                    width: widthInput.value,
                    font_size: fontSizeInput.value,
                    tone: toneInput.value,
                    visible: visibleInput.checked,
                    locked: lockedInput.checked
                };
                applyCard(selected);
                syncHiddenInputs();
                selectCard(selected);
            }

            function dragAfterElement(y) {
                return cards().filter((card) => card !== dragging).reduce((closest, child) => {
                    const box = child.getBoundingClientRect();
                    const offset = y - box.top - box.height / 2;
                    if (offset < 0 && offset > closest.offset) {
                        return { offset: offset, element: child };
                    }
                    return closest;
                }, { offset: Number.NEGATIVE_INFINITY, element: null }).element;
            }

            function moveSelected(direction) {
                if (!selected || selected.dataset.locked === "true" || !isPreviewCard(selected)) return;
                const list = Array.from(preview.querySelectorAll(".preview-card"));
                const index = list.indexOf(selected);
                const targetIndex = index + direction;
                if (targetIndex < 0 || targetIndex >= list.length) return;
                if (direction < 0) preview.insertBefore(selected, list[targetIndex]);
                else preview.insertBefore(list[targetIndex], selected);
                syncHiddenInputs();
                selectCard(selected);
            }

            previewFrame.addEventListener("click", (event) => {
                const card = event.target.closest(".preview-editable-control, .preview-card");
                if (card) selectCard(card);
            });
            preview.addEventListener("dragstart", (event) => {
                dragging = event.target.closest(".preview-card");
                if (!dragging || dragging.dataset.locked === "true") {
                    event.preventDefault();
                    dragging = null;
                    return;
                }
                dragging.classList.add("is-dragging");
                event.dataTransfer.effectAllowed = "move";
            });
            preview.addEventListener("dragover", (event) => {
                event.preventDefault();
                if (!dragging) return;
                const after = dragAfterElement(event.clientY);
                if (after == null) preview.appendChild(dragging);
                else preview.insertBefore(dragging, after);
                syncHiddenInputs();
                renderItemList();
            });
            preview.addEventListener("dragend", () => {
                if (dragging) dragging.classList.remove("is-dragging");
                dragging = null;
                syncHiddenInputs();
                renderItemList();
            });
            [labelInput, valueInput, widthInput, fontSizeInput, toneInput, visibleInput, lockedInput].forEach((input) => {
                input.addEventListener("input", updateSelected);
                input.addEventListener("change", updateSelected);
            });
            moveUpButton.addEventListener("click", () => moveSelected(-1));
            moveDownButton.addEventListener("click", () => moveSelected(1));
            resetItem.addEventListener("click", () => {
                if (!selected) return;
                delete properties[selected.dataset.id];
                applyCard(selected);
                selectCard(selected);
                syncHiddenInputs();
            });
            document.getElementById("reset-layout").addEventListener("click", () => {
                properties = {};
                defaults.forEach((item) => {
                    const card = preview.querySelector('[data-id="' + item.id + '"]');
                    if (card) preview.appendChild(card);
                });
                selected = null;
                cards().forEach((item) => item.classList.remove("is-selected"));
                selectedTitle.textContent = "Select an item";
                selectedHelp.textContent = "Select an item here or click it in the preview. Use Move buttons if drag is awkward.";
                editableControls.forEach((input) => input.disabled = true);
                applyAll();
            });
            function moveLayoutControlsIntoSidebar() {
                if (!siteLayoutPanel || !propertyPanel || !layoutForm) return;
                const layoutGrid = siteLayoutPanel.querySelector(".grid");
                const saveButton = siteLayoutPanel.querySelector('button[type="submit"]');
                if (!layoutGrid || document.getElementById("right-layout-controls")) return;
                const section = document.createElement("div");
                section.className = "property-section";
                section.id = "right-layout-controls";
                const heading = document.createElement("h3");
                heading.textContent = "Page Layout";
                section.appendChild(heading);
                section.appendChild(layoutGrid);
                if (saveButton) section.appendChild(saveButton);
                section.querySelectorAll("input, select, button").forEach((control) => control.setAttribute("form", "layout-form"));
                propertyPanel.insertBefore(section, propertyPanel.firstChild);
            }
            Object.values(layoutControls).forEach((input) => {
                input.addEventListener("input", updateLayoutPreview);
                input.addEventListener("change", updateLayoutPreview);
            });
            moveLayoutControlsIntoSidebar();
            updateLayoutPreview();
            applyAll();
        }());
        </script>
    </section>
</main>
</body>
</html>
"""


OWNER_PORTAL_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Owner Portal</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .server { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; margin: 16px 0; padding: 16px; }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, button, textarea { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; margin: 4px 0; padding: 8px 10px; width: min(100%, 560px); }
        textarea { min-height: 76px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; width: auto; }
        .danger { background: #e45d68; color: #19080b; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0 auto 16px; padding: 12px; }
        .muted { color: var(--ui-muted, #a8adb8); }
        .bad { color: #e45d68; font-weight: bold; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Server Owner Portal</h1>
    <nav>
        <a href="{{ url_for('admin_onboarding', key=admin_key) }}">Onboarding</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_media_cleanup', key=admin_key) }}">Media</a>
        <a href="{{ url_for('admin_server_health_cards', key=admin_key) }}">Server Health</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    {% if notice %}<div class="notice">{{ notice }}</div>{% endif %}
    {% for server in servers %}
        <article class="server">
            <h2>{{ server.name }} <span class="muted">({{ server.id }})</span></h2>
            <table>
                <tbody>
                    <tr><th>Bot access</th><td>
                        {% if server.bot_access_disabled %}
                            <span class="bad">Disabled</span><br>
                            Reason: {{ server.bot_access_reason or "No reason provided." }}<br>
                            Contact: {{ server.bot_access_contact or "No contact provided." }}
                        {% else %}
                            <span class="ok">Enabled</span>
                        {% endif %}
                    </td></tr>
                    <tr><th>Setup score</th><td>{{ server.health }}%</td></tr>
                    <tr><th>Storage</th><td>{{ server.forecast.current if server.forecast else "Unknown" }}; {{ server.forecast.forecast if server.forecast else "No forecast yet." }}</td></tr>
                    <tr><th>Backup</th><td>
                        Enabled: <code>{{ "Yes" if server.backup.enabled else "No" }}</code><br>
                        Remote: <code>{{ server.backup.remote or "Not set" }}</code><br>
                        Last status: <code>{{ server.backup.last_status or "Unknown" }}</code>
                    </td></tr>
                    <tr><th>Quick commands</th><td>
                        {% for command in server.commands %}<code>{{ command }}</code>{% if not loop.last %}<br>{% endif %}{% endfor %}
                    </td></tr>
                    <tr><th>Invite link</th><td>
                        {% if server.invite_url %}<a href="{{ server.invite_url }}" target="_blank">Invite/Re-authorize SDAC</a>{% else %}<span class="muted">Set bot client ID to show invite link.</span>{% endif %}
                    </td></tr>
                    {% if can_manage_bot_access %}
                        <tr><th>Bot Owner Access Control</th><td>
                            <form method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="guild_id" value="{{ server.id }}">
                                <label>Contact details shown in Discord/dashboard</label><br>
                                <input name="contact" value="{{ server.bot_access_contact }}" placeholder="Discord username, email, support server, or website"><br>
                                <label>Reason shown to this server</label><br>
                                <textarea name="reason" placeholder="Why access is disabled or restored">{{ server.bot_access_reason }}</textarea><br>
                                {% if server.bot_access_disabled %}
                                    <button name="action" value="enable_bot_access" type="submit">Restore Access</button>
                                {% else %}
                                    <button class="danger" name="action" value="disable_bot_access" type="submit" onclick="return confirm('Disable SDAC access for this server?');">Remove Access</button>
                                {% endif %}
                            </form>
                        </td></tr>
                    {% endif %}
                </tbody>
            </table>
        </article>
    {% else %}
        <p class="muted">No servers are available to this dashboard admin.</p>
    {% endfor %}
</main>
</body>
</html>
"""


SERVER_HEALTH_CARDS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Server Health Cards</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1200px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }
        .card { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; padding: 16px; }
        .health-metric { display: grid; gap: 10px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 8.5rem), 1fr)); }
        .health-pill { background: var(--ui-surface, #111318); border: 1px solid var(--ui-border, #30333b); border-radius: 10px; display: grid; gap: 4px; grid-template-columns: minmax(0, 1fr); min-height: 0; padding: 10px; }
        .health-pill strong, .health-pill span { min-width: 0; overflow-wrap: anywhere; white-space: normal; }
        .health-pill .health-value { font-size: 1.25rem; font-weight: 850; line-height: 1.1; }
        .health-pill .muted { line-height: 1.2; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); overflow-wrap: anywhere; }
    </style>
</head>
<body>
<main>
    <h1>Server Health Cards</h1>
    <nav>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_owner_portal', key=admin_key) }}">Owner Portal</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
        <a href="{{ url_for('admin_health', key=admin_key) }}">Health JSON</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="grid">
        <article class="card">
            <h2>Service Logs</h2>
            <p>Last bot logs:</p>
            <p><code>sudo journalctl -u sdac-bot -n 80 --no-pager</code></p>
            <p>Follow bot logs live:</p>
            <p><code>sudo journalctl -u sdac-bot -f</code></p>
            <p>Service status:</p>
            <p><code>sudo systemctl status sdac-bot --no-pager</code></p>
            <p>Full server doctor:</p>
            <p><code>sudo sana-doctor</code></p>
        </article>
        {% for row in servers %}
            <article class="card">
                <h2>{{ row.name }}</h2>
                <p class="muted"><code>{{ row.guild_id }}</code></p>
                <div class="health-metric">
                    <div class="health-pill">
                        <strong>Setup</strong><br>
                        <span class="health-value {{ 'ok' if row.setup_score >= 80 else 'bad' }}">{{ row.setup_score }}%</span>
                    </div>
                    <div class="health-pill">
                        <strong>Storage</strong><br>
                        <span class="health-value">{{ row.storage.current if row.storage else "Unknown" }}</span>
                        <span class="muted">{{ row.storage.forecast if row.storage else "No forecast" }}</span>
                    </div>
                    <div class="health-pill">
                        <strong>Submissions</strong><br>
                        <span class="health-value">{{ row.submissions }} total</span>
                        <span class="muted">{{ row.pending_submissions }} pending</span>
                    </div>
                    <div class="health-pill">
                        <strong>Games</strong><br>
                        <span class="health-value">{{ row.active_games }} active</span>
                        <span class="muted">{{ row.scheduled_games }} scheduled</span>
                    </div>
                    <div class="health-pill">
                        <strong>Library</strong><br>
                        <span class="health-value">{{ row.enabled_library_items }} enabled</span>
                        <span class="muted">{{ row.library_items }} total</span>
                    </div>
                    <div class="health-pill">
                        <strong>Achievements</strong><br>
                        <span class="health-value">{{ row.achievements }} awarded</span>
                    </div>
                </div>
                <p>
                    Backup:
                    <span class="{{ 'ok' if row.backup.enabled and row.backup.remote else 'bad' }}">
                        {{ "configured" if row.backup.enabled and row.backup.remote else "needs setup" }}
                    </span><br>
                    Remote: <code>{{ row.backup.remote or "Not set" }}</code><br>
                    Last archive: <code>{{ row.last_archive.status or "None" }}</code>
                    {% if row.last_archive.created_at %} at {{ row.last_archive.created_at }}{% endif %}
                </p>
                <p class="muted">
                    Useful Discord commands:
                    <code>/setupchecklist</code>,
                    <code>/backupstatus</code>,
                    <code>/scheduledgames</code>
                </p>
            </article>
        {% else %}
            <p class="muted">No servers are available to this dashboard admin.</p>
        {% endfor %}
    </section>
</main>
</body>
</html>
"""


PUBLIC_STATS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Public Stats</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Sana-Chan Public Stats</h1>
    <nav>
        <a href="{{ url_for('index') }}">Submissions</a>
        <a href="{{ url_for('servers') }}">Servers</a>
        <a href="{{ url_for('bot_invite') }}">Invite bot</a>
        <a href="{{ url_for('guessing_leaderboard') }}">Guessing leaderboard</a>
        <a href="{{ url_for('achievements') }}">Achievements</a>
    </nav>
    <section class="grid">
        {% for label, value in totals.items() %}
            <div class="panel"><h2>{{ label }}</h2><p><code>{{ value }}</code></p></div>
        {% endfor %}
    </section>
    <section class="panel">
        <h2>Top Servers</h2>
        <table>
            <thead><tr><th scope="col">Server</th><th scope="col">Submissions</th><th scope="col">Guess Points</th></tr></thead>
            <tbody>
                {% for row in servers %}
                    <tr>
                        <td><a href="{{ url_for('server_profile', guild_id=row.id) }}">{{ row.name }}</a></td>
                        <td>{{ row.submissions }}</td>
                        <td>{{ row.guess_points }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="3" class="muted">No public servers yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    <section class="panel">
        <h2>Monthly Winners</h2>
        <table>
            <thead><tr><th scope="col">Month</th><th scope="col">User</th><th scope="col">Points</th></tr></thead>
            <tbody>
                {% for row in winners %}
                    <tr><td>{{ row.month }}</td><td>{{ row.username }}</td><td>{{ row.points }}</td></tr>
                {% else %}
                    <tr><td colspan="3" class="muted">No winners yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


PRODUCTION_HEALTH_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Production Health</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .bad { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Production Health</h1>
    <nav>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_health', key=admin_key) }}">Health JSON</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    <section class="panel">
        <h2>Score: {{ score }} / {{ max_score }}</h2>
        <table>
            <thead><tr><th scope="col">Check</th><th scope="col">Status</th><th scope="col">Details</th></tr></thead>
            <tbody>
                {% for check in checks %}
                    <tr>
                        <td>{{ check.label }}</td>
                        <td class="{{ 'ok' if check.ok else 'bad' }}">{{ "OK" if check.ok else "Needs attention" }}</td>
                        <td>{{ check.details }}</td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
    <section class="panel">
        <h2>Free Offsite Backup Options</h2>
        <ul>
            {% for option in free_backup_options %}
                <li><strong>{{ option.name }}</strong>: {{ option.details }}</li>
            {% endfor %}
        </ul>
    </section>
</main>
</body>
</html>
"""


MODERATION_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Moderation</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0 auto 20px; padding: 12px; text-align: center; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
        img, video { max-height: 110px; max-width: 180px; }
    </style>
</head>
<body>
<main>
    <h1>Moderation</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
        <a href="{{ url_for('admin_seasons', key=admin_key) }}">Seasons</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>

    {% if notice %}
        <div class="notice">{{ notice }}</div>
    {% endif %}

    <section class="panel">
        <h2>Open Submission Reports</h2>
        <form id="bulk-report-form" method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="bulk_resolve_reports">
            <input name="admin_notes" placeholder="Bulk review notes">
            <button type="submit">Mark Selected Reviewed</button>
        </form>
        <table>
            <thead><tr><th scope="col">Select</th><th scope="col">Report</th><th scope="col">Submission</th><th scope="col">Server</th><th scope="col">Reporter</th><th scope="col">Reason</th><th scope="col">Created</th><th scope="col">Action</th></tr></thead>
            <tbody>
                {% for report in reports %}
                    <tr>
                        <td><input form="bulk-report-form" type="checkbox" name="report_ids" value="{{ report.id }}"></td>
                        <td>{{ report.id }}</td>
                        <td><a href="{{ url_for('index', key=admin_key, q=report.submission_id, guild_id=report.guild_id or 'all') }}">{{ report.submission_id }}</a></td>
                        <td>{{ guild_names.get(report.guild_id, report.guild_id) }}</td>
                        <td>{{ report.reporter_name }}</td>
                        <td>{{ report.reason }}</td>
                        <td>{{ report.created_at }}</td>
                        <td>
                            <form method="post">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="action" value="resolve_report">
                                <input type="hidden" name="report_id" value="{{ report.id }}">
                                <input name="admin_notes" placeholder="Notes">
                                <button type="submit">Mark Reviewed</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="8" class="muted">No open reports.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Review Queue</h2>
        <table>
            <thead><tr><th scope="col">ID</th><th scope="col">Server</th><th scope="col">Status</th><th scope="col">User</th><th scope="col">Category</th><th scope="col">Media</th><th scope="col">Text</th><th scope="col">Created</th><th scope="col">Actions</th></tr></thead>
            <tbody>
                {% for post in pending_posts %}
                    <tr>
                        <td><a href="{{ url_for('index', key=admin_key, status='pending', q=post.id) }}">{{ post.id }}</a></td>
                        <td>{{ guild_names.get(post.guild_id, post.guild_id) }}</td>
                        <td><code>{{ post.status }}</code></td>
                        <td>{{ post.username }}</td>
                        <td>{{ post.category }}</td>
                        <td>
                            {% for item in post.media[:2] %}
                                {% if item.type == "image" %}
                                    <img src="{{ item.url }}" alt="{{ item.name }}">
                                {% elif item.type == "video" %}
                                    <video controls src="{{ item.url }}"></video>
                                {% elif item.type == "audio" %}
                                    <audio controls src="{{ item.url }}"></audio>
                                {% else %}
                                    <a href="{{ item.url }}">{{ item.name }}</a>
                                {% endif %}
                            {% else %}
                                <span class="muted">No media found</span>
                            {% endfor %}
                        </td>
                        <td>{{ post.message_text or "" }}</td>
                        <td>{{ post.created_at or post.submitted_at }}</td>
                        <td>
                            <form method="post" action="{{ url_for('set_submission_status', submission_id=post.id, key=admin_key, status='pending') }}">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <input type="hidden" name="new_status" value="posted">
                                <button type="submit">Post</button>
                            </form>
                            <form class="remove-controls" method="post" action="{{ url_for('delete_submission', submission_id=post.id, key=admin_key, status='pending') }}">
                                <input type="hidden" name="key" value="{{ admin_key }}">
                                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                                <span>Remove because</span>
                                <select name="reason_preset" aria-label="Removal reason">
                                    <option value="policy" selected>Server policy</option>
                                    {% for value, label in removal_reasons if value != "policy" %}<option value="{{ value }}">{{ label }}</option>{% endfor %}
                                </select>
                                <input name="reason" placeholder="Audit note (optional)" aria-label="Removal audit note">
                                <button class="danger" type="submit">Remove</button>
                            </form>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="9" class="muted">No submissions need review.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    <section class="panel">
        <h2>Recent Moderation History</h2>
        <table>
            <thead><tr><th scope="col">Submission</th><th scope="col">Server</th><th scope="col">Action</th><th scope="col">Actor</th><th scope="col">Details</th><th scope="col">Created</th></tr></thead>
            <tbody>
                {% for row in history %}
                    <tr>
                        <td>{{ row.submission_id }}</td>
                        <td>{{ guild_names.get(row.guild_id, row.guild_id) }}</td>
                        <td><code>{{ row.action }}</code></td>
                        <td>{{ row.actor_username }}</td>
                        <td>{{ row.details }}</td>
                        <td>{{ row.created_at }}</td>
                    </tr>
                {% else %}
                    <tr><td colspan="6" class="muted">No moderation history yet.</td></tr>
                {% endfor %}
            </tbody>
        </table>
    </section>
</main>
</body>
</html>
"""


REMOVAL_REASONS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Removal Reasons</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 61rem); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .reason-grid { display: grid; gap: clamp(0.6rem, 1.5vw, 0.75rem); grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); }
        .reason-card { border: 1px solid var(--ui-border, #30333b); border-radius: 0.65rem; padding: clamp(0.75rem, 1.7vw, 0.9rem); }
        code { color: var(--ui-text, #cdd7ff); }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>Removal Reasons</h1>
    <nav>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Review Queue</a>
        <a href="{{ url_for('index', key=admin_key, status='posted') }}">Submissions</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
    </nav>

    <section class="panel">
        <h2>Preset Reasons</h2>
        <p class="muted">These presets appear in removal forms on the gallery and review queue. They keep moderation history and audit rows consistent.</p>
        <div class="reason-grid">
            {% for value, label in removal_reasons %}
                <div class="reason-card">
                    <strong>{{ label }}</strong><br>
                    <code>{{ value }}</code>
                </div>
            {% endfor %}
        </div>
    </section>

    <section class="panel">
        <h2>Where To Use Them</h2>
        <p>Use <a href="{{ url_for('admin_moderation', key=admin_key) }}">Review Queue</a> for pending or needs-review submissions.</p>
        <p>Use <a href="{{ url_for('index', key=admin_key, status='posted') }}">Submissions</a> to remove already-posted gallery items.</p>
        <p class="muted">Choose <code>custom</code> when the preset does not fit, then add an audit note.</p>
    </section>
</main>
</body>
</html>
"""


ONBOARDING_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Server Onboarding</title>
    <style>
        body {
            background: var(--ui-bg, #101114);
            color: var(--ui-text, #f4f5f7);
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 24px;
        }
        main { margin: 0 auto; width: min(100%, 1000px); }
        h1 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav {
            display: flex;
            gap: 14px;
            justify-content: center;
            margin-bottom: 24px;
        }
        .server {
            background: var(--ui-surface, #1b1d22);
            border: 1px solid var(--ui-border, #30333b);
            border-radius: 12px;
            margin: 16px 0;
            padding: 16px;
        }
        table {
            border-collapse: collapse;
            width: 100%;
        }
        th, td {
            border-bottom: 1px solid var(--ui-border, #30333b);
            padding: 10px;
            text-align: left;
            vertical-align: top;
        }
        .ok { color: var(--ui-success-text, #63c174); font-weight: bold; }
        .missing { color: #e45d68; font-weight: bold; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Server Onboarding</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
        <a href="{{ url_for('admin_seasons', key=admin_key) }}">Seasons</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
        <a href="{{ url_for('audit_log', key=admin_key) }}">Audit log</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>

    <section class="server">
        <h2>New Server Setup Link</h2>
        {% if invite_url %}
            <p><a href="{{ invite_url }}" target="_blank">Invite Sana-Chan Bot to a Discord server</a></p>
        {% else %}
            <p class="muted">
                Set <code>SDAC_BOT_CLIENT_ID</code> or <code>DISCORD_CLIENT_ID</code>
                to show a ready-to-use bot invite link here.
            </p>
        {% endif %}
        <ol>
            <li>Invite the bot with bot and application command scopes.</li>
            <li>Grant the bot channel permissions.</li>
            <li>Run <code>/setup</code> in Discord.</li>
            <li>Run <code>/setuptest</code> or <code>/diagnose</code>.</li>
        </ol>
    </section>

    <section class="server">
        <h2>Setup Templates</h2>
        <table>
            <thead><tr><th scope="col">Template</th><th scope="col">Best For</th><th scope="col">How To Apply</th></tr></thead>
            <tbody>
                {% for template in setup_templates %}
                    <tr>
                        <td>{{ template.label }}</td>
                        <td>{{ template.description }}</td>
                        <td><code>{{ template.command }}</code></td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    </section>

    {% for server in servers %}
        <article class="server">
            <h2>{{ server.name }} <span class="muted">({{ server.id }})</span></h2>
            {% if server.guild_name != server.name or server.brand_logo_url %}
                <p>
                    Discord name: <code>{{ server.guild_name }}</code>
                    &middot; Accent: <code>{{ server.brand_accent }}</code>
                    {% if server.brand_logo_url %}&middot; Logo: <a href="{{ server.brand_logo_url }}" target="_blank">open</a>{% endif %}
                </p>
            {% endif %}
            <p>
                Setup health: <strong>{{ server.health_score }}%</strong>
                &middot; {{ server.complete_count }} of {{ server.total_count }} required item(s) complete
                &middot; {{ server.optional_complete_count }} of {{ server.optional_total_count }} recommended item(s) complete
            </p>
            {% if server.last_setup_test %}
                <p>
                    Last setup test:
                    <strong class="{{ 'ok' if server.last_setup_test.status == 'passed' else 'missing' }}">{{ server.last_setup_test.status }}</strong>
                    &middot; {{ server.last_setup_test.summary }}
                    &middot; {{ server.last_setup_test.created_at }}
                    &middot; by {{ server.last_setup_test.actor_username or "unknown" }}
                </p>
            {% else %}
                <p class="muted">No saved setup test yet. Run <code>/setuptest</code> or <code>/diagnose</code> in Discord.</p>
            {% endif %}
            <table>
                <thead>
                    <tr>
                        <th scope="col">Status</th>
                        <th scope="col">Item</th>
                        <th scope="col">How to fix</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in server["items"] %}
                        <tr>
                            <td class="{{ 'ok' if item.ok else 'missing' }}">{{ 'OK' if item.ok else 'Missing' }}</td>
                            <td>{{ item.label }}{% if item.optional %}<br><span class="muted">Recommended</span>{% endif %}</td>
                            <td><code>{{ item.fix }}</code></td>
                        </tr>
                    {% endfor %}
                </tbody>
            </table>
            <h3>Quick Setup Wizard</h3>
            <ol>
                {% for command in server.command_steps %}
                    <li><code>{{ command }}</code></li>
                {% endfor %}
            </ol>
        </article>
    {% else %}
        <p>No Discord servers are configured yet. Invite the bot and let it start once, then refresh this page.</p>
    {% endfor %}
</main>
</body>
</html>
"""


ABOUT_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>About Sana-Chan Bot</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 900px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }
        code { color: var(--ui-text, #cdd7ff); }
        .muted { color: var(--ui-muted, #a8adb8); }
        li { margin: 8px 0; }
    </style>
</head>
<body>
<main>
    <h1>About Sana-Chan Bot</h1>
    <nav>
        <a href="{{ url_for('index') }}">Submissions</a>
        <a href="{{ url_for('servers') }}">Servers</a>
        <a href="{{ url_for('public_stats') }}">Stats</a>
        <a href="{{ url_for('bot_invite') }}">Invite bot</a>
        <a href="{{ url_for('setup_guide') }}">Setup guide</a>
        <a href="{{ app_info.github_url }}" target="_blank" rel="noopener">GitHub</a>
        <a href="{{ app_info.wiki_url }}" target="_blank" rel="noopener">Wiki</a>
    </nav>

    <section class="panel">
        <h2>What It Does</h2>
        <p>
            Sana-Chan Bot lets Discord communities collect media submissions,
            repost them into organized category channels, vote on favorites,
            and run media guessing games with monthly and cross-server rankings.
        </p>
        <p>
            It includes a web dashboard for approvals, moderation, game-library
            management, analytics, backups, privacy tools, setup health, and
            production maintenance.
        </p>
    </section>

    <section class="grid">
        <div class="panel">
            <h2>Discord Commands</h2>
            <ul>
                <li><code>/sana</code> opens the mobile-friendly control center.</li>
                <li><code>/submit</code> starts a guided media submission.</li>
                <li><code>/guess</code> and <code>/hint</code> handle active guessing games.</li>
                <li>Admins use <code>/sana</code> setup panels for setup, sync, checks, backups, and moderation.</li>
            </ul>
        </div>
        <div class="panel">
            <h2>Dashboard</h2>
            <ul>
                <li>Public gallery, stats, leaderboards, and server pages.</li>
                <li>Admin review, moderation, audit log, reports, jobs, and privacy actions.</li>
                <li>Release channel, backups, storage forecast, and production checks.</li>
            </ul>
        </div>
    </section>

    <section class="panel">
        <h2>Add It To A Server</h2>
        {% if invite_url %}
            <p><a href="{{ invite_url }}" target="_blank">Invite Sana-Chan Bot with the required permissions</a></p>
        {% else %}
            <p class="muted">
                The invite link is not configured yet. Set
                <code>SDAC_BOT_CLIENT_ID</code> or <code>DISCORD_CLIENT_ID</code>
                on the host.
            </p>
        {% endif %}
        <ol>
            <li>Invite the bot with the bot and application command scopes.</li>
            <li>Run <code>/sana</code> in Discord.</li>
            <li>Open Setup, choose the required channels/categories, and optionally set the bot name, bot image, and custom command name.</li>
            <li>Use Sync Commands if Discord needs to refresh slash commands.</li>
            <li>Open the dashboard onboarding page if you want a browser checklist.</li>
        </ol>
    </section>
</main>
</body>
</html>
"""


BOT_INVITE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Invite {{ app_info.name }}</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 940px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }
        .button { background: linear-gradient(90deg, #4f46e5, #06b6d4); border-radius: 8px; color: #fff; display: inline-block; font-weight: 800; padding: 12px 16px; text-decoration: none; }
        code { color: var(--ui-text, #cdd7ff); overflow-wrap: anywhere; }
        .muted { color: var(--ui-muted, #a8adb8); }
        li { margin: 8px 0; }
    </style>
</head>
<body>
<main>
    <h1>Invite {{ app_info.name }}</h1>
    <nav>
        <a href="{{ url_for('index') }}">Gallery</a>
        <a href="{{ url_for('about') }}">About</a>
        <a href="{{ url_for('bot_invite') }}">Invite bot</a>
        <a href="{{ url_for('setup_guide') }}">Setup guide</a>
        <a href="{{ app_info.github_url }}" target="_blank" rel="noopener">GitHub</a>
    </nav>

    <section class="panel">
        <h2>Install Sana-Chan In Discord</h2>
        <p>{{ app_info.tagline }}</p>
        {% if app_info.invite_url %}
            <p><a class="button" href="{{ app_info.invite_url }}" target="_blank" rel="noopener">Invite Sana-Chan Bot</a></p>
            <p class="muted"><code>{{ app_info.invite_url }}</code></p>
        {% else %}
            <p class="muted">The public invite link is not configured yet. Set <code>SDAC_BOT_CLIENT_ID</code> or <code>DISCORD_CLIENT_ID</code> on the host.</p>
        {% endif %}
    </section>

    <section class="panel">
        <h2>Readiness Flow</h2>
        <div class="grid">
            {% for item in invite_readiness %}
                <div class="panel">
                    <strong>{{ item.state }}</strong>
                    <p>{{ item.label }}</p>
                    <p class="muted">{{ item.detail }}</p>
                </div>
            {% endfor %}
        </div>
    </section>

    <section class="grid">
        <div class="panel">
            <h2>OAuth Details</h2>
            <ul>
                <li>Client ID: <code>{{ app_info.client_id or "Not configured" }}</code></li>
                <li>Scopes: <code>{{ "bot applications.commands" }}</code></li>
                <li>Permissions: <code>{{ app_info.permissions }}</code></li>
            </ul>
        </div>
        <div class="panel">
            <h2>Required Access</h2>
            <ul>
                <li>Send Messages, Embed Links, Attach Files, Read Message History.</li>
                <li>Manage Messages for moderation cleanup workflows.</li>
                <li>Channel-specific access to submit, approval, repost, game, and error channels.</li>
            </ul>
        </div>
    </section>

    <section class="panel">
        <h2>Guided Setup Flow</h2>
        <ol>
            <li>Invite the bot with the link above.</li>
            <li>In Discord, run <code>/sana</code> to open the guided control center.</li>
            <li>Choose Setup and confirm submit, approval, repost, game, and error channels.</li>
            <li>Optionally choose the server command name, bot display name, and bot image.</li>
            <li>Run Sync Commands if Discord has stale slash commands.</li>
            <li>Open <a href="{{ url_for('admin_setup_checklist') }}">Setup Checklist</a> and <a href="{{ url_for('admin_release_checklist') }}">Release Checklist</a> before launch.</li>
        </ol>
    </section>

    <section class="panel">
        <h2>Public Links</h2>
        <ul>
            {% if app_info.support_url %}<li><a href="{{ app_info.support_url }}" target="_blank" rel="noopener">Support server</a></li>{% endif %}
            {% if app_info.privacy_url %}<li><a href="{{ app_info.privacy_url }}" target="_blank" rel="noopener">Privacy policy</a></li>{% endif %}
            {% if app_info.terms_url %}<li><a href="{{ app_info.terms_url }}" target="_blank" rel="noopener">Terms of service</a></li>{% endif %}
            <li><a href="{{ app_info.github_url }}" target="_blank" rel="noopener">Source and releases</a></li>
            <li><a href="{{ app_info.wiki_url }}" target="_blank" rel="noopener">Wiki and setup docs</a></li>
        </ul>
    </section>
</main>
</body>
</html>
"""


PUBLIC_POLICY_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{{ title }}</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 860px); }
        a { color: var(--ui-link, #7c9cff); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>{{ title }}</h1>
    <section class="panel">
        <p>{{ body }}</p>
        <p class="muted">Set <code>{{ env_var }}</code> to point this page to your final hosted policy before a public full release.</p>
        <p><a href="{{ url_for('bot_invite') }}">Back to invite page</a></p>
    </section>
</main>
</body>
</html>
"""


SETUP_GUIDE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Setup Guide</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 900px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        li { margin: 8px 0; }
        code { color: var(--ui-text, #cdd7ff); }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
</head>
<body>
<main>
    <h1>Set Up Sana-Chan In Your Discord</h1>
    <nav>
        <a href="{{ url_for('index') }}">Gallery</a>
        <a href="{{ url_for('servers') }}">Servers</a>
        <a href="{{ url_for('bot_invite') }}">Invite bot</a>
        <a href="{{ url_for('guessing_leaderboard') }}">Guessing leaderboard</a>
    </nav>
    <section class="panel">
        <h2>Fast Path</h2>
        {% if invite_url %}
            <p><a href="{{ invite_url }}" target="_blank" rel="noopener">Invite Sana-Chan Bot</a></p>
        {% else %}
            <p class="muted">The bot invite link is not configured on this dashboard yet.</p>
        {% endif %}
        <ol>
            <li>Invite the bot with <code>bot</code> and <code>applications.commands</code> scopes.</li>
            <li>In Discord, run <code>/sana</code> and choose Setup.</li>
            <li>Run <code>/repairpermissions</code> to see if Sana is missing access to a channel.</li>
            <li>In <code>/sana</code>, choose Setup, then Run Setup Test, to confirm the database, folders, channels, and slash commands are healthy.</li>
            <li>Use <code>/submit category</code> for submissions and <code>/startgame</code> / <code>/guess</code> for guessing games.</li>
        </ol>
    </section>
    <section class="panel">
        <h2>Recommended Channels</h2>
        <ol>
            <li>Submit channel: where users start <code>/submit</code>.</li>
            <li>Category channels: where approved submissions are reposted.</li>
            <li>Approval channel: optional queue for admin review.</li>
            <li>Game summary channel: optional place for daily/monthly guessing results.</li>
            <li>Error channel: private admin channel for bot alerts.</li>
        </ol>
    </section>
    <section class="panel">
        <h2>Admin Commands</h2>
        <p>
            The Discord setup wizard writes the same config as the dashboard.
            If a server is already configured elsewhere, an owner can also export/import
            that server config from the dashboard Settings page.
        </p>
        <p>They are all in <code>/sana</code>, under Setup and Moderation.</p>
    </section>
</main>
</body>
</html>
"""


SEASONS_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Game Seasons</title>
    <style>
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: clamp(1rem, 3vw, 1.5rem); }
        main { margin: 0 auto; width: min(100%, 1100px); }
        h1, h2 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        nav { display: flex; flex-wrap: wrap; gap: clamp(0.6rem, 1.5vw, 0.9rem); justify-content: center; margin-bottom: clamp(1rem, 3vw, 1.5rem); }
        .panel { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 0.75rem; margin: clamp(0.75rem, 2vw, 1rem) 0; padding: clamp(0.85rem, 2vw, 1rem); }
        table { border-collapse: collapse; width: 100%; }
        th, td { border-bottom: 1px solid var(--ui-border, #30333b); padding: 10px; text-align: left; vertical-align: top; }
        input, select, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; font-size: 1rem; padding: 8px 10px; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin: 0 auto 20px; padding: 12px; text-align: center; }
        .muted { color: var(--ui-muted, #a8adb8); }
        code { color: var(--ui-text, #cdd7ff); }
    </style>
</head>
<body>
<main>
    <h1>Game Seasons</h1>
    <nav>
        <a href="{{ url_for('index', key=admin_key) }}">Submissions</a>
        <a href="{{ url_for('admin_settings', key=admin_key) }}">Settings</a>
        <a href="{{ url_for('admin_game_library', key=admin_key) }}">Game Library</a>
        <a href="{{ url_for('admin_moderation', key=admin_key) }}">Moderation</a>
        <a href="{{ url_for('admin_maintenance', key=admin_key) }}">Maintenance</a>
        <a href="{{ url_for('admin_logout') }}">Log out</a>
    </nav>
    {% if notice %}<div class="notice">{{ notice }}</div>{% endif %}

    <section class="panel">
        <h2>Create Season</h2>
        <form method="post">
            <input type="hidden" name="key" value="{{ admin_key }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="action" value="create_season">
            <select name="guild_id" required>
                {% for guild in guild_options %}
                    <option value="{{ guild.id }}">{{ guild.name }}</option>
                {% endfor %}
            </select>
            <input name="name" maxlength="120" placeholder="Summer Season" required>
            <input name="starts_at" placeholder="2026-07-01">
            <input name="ends_at" placeholder="2026-07-31">
            <button type="submit">Create Season</button>
        </form>
    </section>

    {% for season in seasons %}
        <section class="panel">
            <h2>{{ season.name }} <span class="muted">({{ season.status }})</span></h2>
            <p>
                {{ season.guild_name }} &middot;
                <code>{{ season.starts_at }}</code> to <code>{{ season.ends_at }}</code>
                {% if season.winner_username %}
                    &middot; Winner: <strong>{{ season.winner_username }}</strong> ({{ season.winner_points }})
                {% endif %}
            </p>
            <form method="post">
                <input type="hidden" name="key" value="{{ admin_key }}">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <input type="hidden" name="action" value="close_season">
                <input type="hidden" name="season_id" value="{{ season.id }}">
                <button type="submit">Close And Archive Winner</button>
            </form>
            <table>
                <thead><tr><th scope="col">Rank</th><th scope="col">User</th><th scope="col">Correct Guesses</th></tr></thead>
                <tbody>
                    {% for row in season.leaderboard %}
                        <tr><td>{{ loop.index }}</td><td>{{ row.username }}</td><td>{{ row.points }}</td></tr>
                    {% else %}
                        <tr><td colspan="3" class="muted">No correct guesses in this season window yet.</td></tr>
                    {% endfor %}
                </tbody>
            </table>
        </section>
    {% else %}
        <p class="muted">No seasons have been created yet.</p>
    {% endfor %}
</main>
</body>
</html>
"""


LIVE_STATUS_BODY = """
<section class="panel">
    <h2>Service Status</h2>
    <div class="grid">
        {% for item in status_items %}
            <div class="stat"><strong>{{ item.value }}</strong><span>{{ item.label }}</span><p class="muted">{{ item.detail }}</p></div>
        {% endfor %}
    </div>
</section>
<section class="panel">
    <h2>Launch Shortcuts</h2>
    <div class="actions">
        <a class="button" href="{{ url_for('admin_scheduled_games_page', key=admin_key) }}">Scheduled Games</a>
        <a class="button" href="{{ url_for('admin_game_library', key=admin_key) }}">Imports</a>
        <a class="button" href="{{ url_for('admin_backup_exports', key=admin_key) }}">Backups / Exports</a>
        <a class="button" href="{{ url_for('admin_release_checklist', key=admin_key) }}">Release Checklist</a>
        <a class="button" href="{{ url_for('admin_health', key=admin_key) }}">Health JSON</a>
    </div>
</section>
<section class="panel">
    <h2>Next Scheduled Games</h2>
    <table><thead><tr><th scope="col">ID</th><th scope="col">Server</th><th scope="col">Channel</th><th scope="col">Status</th><th scope="col">Starts</th><th scope="col">Details</th></tr></thead><tbody>
        {% for row in scheduled_rows %}
            <tr><td>#{{ row.id }}</td><td>{{ row.guild_name }}</td><td>{{ row.channel_id }}</td><td>{{ row.status }}</td><td>{{ row.starts_at }}</td><td>{{ row.detail }}</td></tr>
        {% else %}
            <tr><td colspan="6" class="muted">No queued or running scheduled games.</td></tr>
        {% endfor %}
    </tbody></table>
</section>
"""


BACKUP_EXPORTS_BODY = """
<section class="panel">
    <h2>Download Exports</h2>
    <div class="actions">
        <a class="button" href="{{ url_for('export_submissions', key=admin_key) }}">Submissions CSV</a>
        <a class="button" href="{{ url_for('export_guessing', key=admin_key) }}">Guessing CSV</a>
        <a class="button" href="{{ url_for('admin_export_support_manifest', key=admin_key) }}">Support Manifest JSON</a>
    </div>
</section>
<section class="panel">
    <h2>Database Backups</h2>
    <table><thead><tr><th scope="col">Name</th><th scope="col">Size</th><th scope="col">Modified</th><th scope="col">Download</th></tr></thead><tbody>
    {% for backup in backups %}
        <tr><td><code>{{ backup.name }}</code></td><td>{{ backup.size }}</td><td>{{ backup.modified }}</td><td><a href="{{ url_for('download_backup', name=backup.name, key=admin_key) }}">Download</a></td></tr>
    {% else %}
        <tr><td colspan="4" class="muted">No database backups found.</td></tr>
    {% endfor %}
    </tbody></table>
</section>
"""


COMMUNITY_LISTING_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan {{ labels.title }}</title>
    <style>
        :root { --bg: #071324; --panel: rgba(13, 25, 45, 0.92); --border: #24436f; --text: #f4f7ff; --muted: #aebbd1; --accent: #18d5ff; --accent2: #8b5cff; --danger: #ff5c7a; }
        * { box-sizing: border-box; }
        body { margin: 0; min-height: 100vh; min-height: 100dvh; background: radial-gradient(circle at 80% 0%, rgba(139, 92, 255, 0.18), transparent 34rem), var(--ui-bg, #071324); color: var(--text); font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
        main { width: min(92vw, 76rem); margin: 0 auto; padding: clamp(0.85rem, 2.5vw, 2rem); }
        h1 { margin: 0 0 0.45rem; font-size: clamp(2rem, 5vw, 4rem); }
        h2 { margin: 0 0 1rem; }
        a { color: var(--accent); }
        .muted { color: var(--muted); }
        .hero, .panel, .card { border: 1px solid var(--border); background: var(--panel); border-radius: 0.75rem; box-shadow: 0 1.5rem 4rem rgba(0, 0, 0, 0.22); }
        .hero { padding: clamp(1rem, 3vw, 2rem); margin-bottom: 1rem; }
        .panel { padding: clamp(1rem, 2vw, 1.25rem); margin: 1rem 0; }
        .grid { display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr)); }
        .card { padding: 1rem; }
        .card h3 { margin: 0 0 0.35rem; }
        .meta, .actions { display: flex; flex-wrap: wrap; gap: 0.45rem; margin: 0.75rem 0; }
        .meta { color: #dce7ff; font-size: 0.95rem; }
        .meta-item { display: inline; }
        .meta-item + .meta-item::before { color: var(--muted); content: " / "; }
        .meta-item.featured { color: var(--accent); font-weight: 800; }
        .filters { align-items: end; display: grid; gap: 0.75rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); }
        .empty-state { border: 1px dashed var(--border); border-radius: 0.75rem; padding: 1rem; text-align: center; }
        label { color: #b9c7dc; display: grid; font-size: 0.94rem; gap: 0.45rem; font-weight: 700; letter-spacing: 0; }
        input, textarea, select { width: 100%; min-height: 2.65rem; border: 1px solid var(--border); border-radius: 0.55rem; background: var(--ui-raised, #081122); color: var(--text); padding: 0.75rem 0.85rem; font: inherit; }
        input::placeholder, textarea::placeholder { color: #748299; opacity: 1; }
        select[data-placeholder="true"], input[type="datetime-local"][data-placeholder="true"] { color: #748299; }
        select option { background: var(--ui-raised, #081122); color: var(--text); }
        textarea { min-height: 7rem; resize: vertical; }
        button { border: 0; border-radius: 0.55rem; padding: 0.8rem 1rem; color: white; font: inherit; font-weight: 800; cursor: pointer; background: linear-gradient(100deg, var(--accent2), var(--accent)); }
        .form-grid { display: grid; gap: 1rem; grid-template-columns: repeat(2, minmax(0, 1fr)); max-width: 54rem; }
        .wizard-step { border: 1px solid var(--border); border-radius: 0.7rem; padding: 1rem; grid-column: 1 / -1; }
        .wizard-step[hidden] { display: none; }
        .wizard-step h3 { margin: 0 0 .35rem; }
        .wizard-progress { color: var(--muted); margin: .25rem 0 1rem; }
        .wizard-actions { display: flex; gap: .65rem; flex-wrap: wrap; grid-column: 1 / -1; }
        .repeat-grid { display: grid; gap: .7rem; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); margin-top: .7rem; }
        .wide { grid-column: 1 / -1; }
        .notice { border: 1px solid var(--border); border-radius: 0.55rem; padding: 0.8rem; margin: 0 0 1rem; text-align: center; }
        .notice.error { border-color: var(--danger); }
        .rsvp-list { margin: 0.4rem 0 0.8rem; color: var(--muted); }
        .rsvp-list summary { color: var(--accent); cursor: pointer; font-weight: 800; }
        .rsvp-list ul { margin: 0.45rem 0 0; padding-left: 1.2rem; }
        @media (max-width: 44rem) {
            main { width: min(98vw, 76rem); padding: 0.55rem; }
            .hero { padding: 1rem; }
            .panel { margin: 0.65rem 0; padding: 0.8rem; }
            .grid { gap: 0.75rem; }
            .form-grid { grid-template-columns: minmax(0, 1fr); }
            .card { padding: 0.85rem; }
            .card .meta { border-left: 2px solid var(--border); display: block; line-height: 1.45; margin: 0.65rem 0; padding-left: 0.7rem; }
        }
    </style>
</head>
<body>
<main>
    <section class="hero">
        <p class="muted">Sana-Chan Community</p>
        <h1>{{ labels.title }}</h1>
        <p>{{ labels.intro }}</p>
        {% if selected_guild_name %}<p class="muted">Viewing {{ selected_guild_name }}</p>{% endif %}
    </section>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    <section class="panel">
        <form class="filters" method="get">
            <label>Server
                <select name="guild_id">
                    <option value="all" {% if not selected_guild_id %}selected{% endif %}>All Allowed Servers</option>
                    {% for guild in guild_options %}<option value="{{ guild.id }}" {% if guild.id == selected_guild_id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
                </select>
            </label>
            <label>When
                <select name="when">
                    <option value="upcoming" {% if selected_when == 'upcoming' %}selected{% endif %}>Upcoming</option>
                    <option value="this_week" {% if selected_when == 'this_week' %}selected{% endif %}>This week</option>
                    <option value="this_month" {% if selected_when == 'this_month' %}selected{% endif %}>This month</option>
                    <option value="past" {% if selected_when == 'past' %}selected{% endif %}>Past</option>
                    <option value="all" {% if selected_when == 'all' %}selected{% endif %}>All</option>
                </select>
            </label>
            <label>Tag
                <select name="tag" data-placeholder="{{ 'true' if not selected_tag else 'false' }}">
                    <option value="">All tags</option>
                    {% for tag in tags %}<option value="{{ tag }}" {% if tag == selected_tag %}selected{% endif %}>{{ tag }}</option>{% endfor %}
                </select>
            </label>
            <button type="submit">Filter</button>
        </form>
    </section>
    <section class="panel">
        <h2>Approved {{ labels.title }}</h2>
        {% if posts %}
            <div class="grid">
            {% for post in posts %}
                <article class="card">
                    <h3>{{ post.title }}</h3>
                    <div class="meta">
                        <span class="meta-item">{{ post.category }}</span>
                        {% if post.is_featured %}<span class="meta-item featured">Featured</span>{% endif %}
                        {% if post.tags %}<span class="meta-item">{{ post.tags }}</span>{% endif %}
                        {% if post.starts_at_label %}<span class="meta-item">{{ post.starts_at_label }}</span>{% endif %}
                        {% if post.location %}<span class="meta-item">{{ post.location }}</span>{% endif %}
                        {% if post.guild_name %}<span class="meta-item">{{ post.guild_name }}</span>{% endif %}
                        <span class="meta-item">{{ post.rsvp_count }} attending</span>
                    </div>
                    {% if post.can_view_rsvp_names %}
                        <details class="rsvp-list">
                            <summary>View attendee names</summary>
                            {% if post.rsvp_names %}
                                <ul>{% for name in post.rsvp_names %}<li>{{ name }}</li>{% endfor %}</ul>
                            {% else %}
                                <p class="muted">No attendees have RSVP'd yet.</p>
                            {% endif %}
                        </details>
                    {% endif %}
                    <p>{{ post.description }}</p>
                    {% if post.host_name %}<p class="muted">Hosted/promoted by {{ post.host_name }}</p>{% endif %}
                    <div class="actions">
                        {% if post.starts_at %}<a href="{{ url_for('community_calendar_ics', post_type=labels.singular|lower, post_id=post.id) }}">Add to calendar</a>{% endif %}
                        {% if post.rsvp_url %}<a href="{{ post.rsvp_url }}" target="_blank" rel="noopener noreferrer">RSVP in Discord</a>{% endif %}
                        {% if post.contact_url %}<a href="{{ post.contact_url }}" rel="noopener noreferrer">More information</a>{% endif %}
                        <a href="mailto:?subject=Report Sana-Chan {{ labels.singular }}&body=Please review {{ labels.singular }} #{{ post.id }}: {{ post.title }}">Report this {{ labels.singular | lower }}</a>
                    </div>
                </article>
            {% endfor %}
            </div>
        {% else %}
            <div class="empty-state">
                <p class="muted">No approved {{ labels.title | lower }} match this filter yet.</p>
                {% if can_submit %}<a href="#submit">Create the first {{ labels.singular | lower }}</a>{% endif %}
            </div>
        {% endif %}
    </section>
    <section class="panel">
        {% if can_submit %}
            <h2>Submit {{ labels.singular }}</h2>
            <p class="muted">{{ labels.submit_help }} Follow the three steps below. A moderator reviews the listing before it is announced.</p>
            <form id="submit" method="post" class="form-grid">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <fieldset class="wizard-step" data-wizard-step="1"><h3>Step 1 · Event basics</h3><p class="wizard-progress">Tell people what the event is and where it will happen.</p>
                    <label>Title<input name="title" maxlength="140" required placeholder="Convention, game night, watch party, tournament..."></label>
                    <label>{{ labels.host_label }}<input name="host_name" maxlength="140" placeholder="Community, organizer, or host"></label>
                    <label>Location<input name="location" maxlength="180" placeholder="City, venue, Discord, or online"></label>
                    <label>Server<select name="guild_id" required>{% for guild in guild_options %}<option value="{{ guild.id }}" {% if guild.id == selected_guild_id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}</select></label>
                    <label>Tag<select name="tag" data-placeholder="true"><option value="">Pick a tag</option>{% for tag in tags %}<option value="{{ tag }}">{{ tag }}</option>{% endfor %}</select></label>
                </fieldset>
                <fieldset class="wizard-step" data-wizard-step="2" hidden><h3>Step 2 · Timing</h3><p class="wizard-progress">Set the event time, then optionally choose up to five reminder announcements. Times use your device's local time.</p>
                    <label>Starts<input type="datetime-local" name="starts_at_local" data-utc-target="starts_at" data-placeholder="true"><input type="hidden" name="starts_at"></label>
                    <label>Ends<input type="datetime-local" name="ends_at_local" data-utc-target="ends_at" data-placeholder="true"><input type="hidden" name="ends_at"></label>
                    <strong>Optional reminders · choose up to five dates and times</strong>
                    <div class="repeat-grid">{% for index in range(1, 6) %}<label>Reminder {{ index }}<input type="datetime-local" name="repeat_time_local_{{ index }}" data-repeat-local="{{ index }}" data-placeholder="true"><input type="hidden" name="repeat_time_{{ index }}"></label>{% endfor %}</div>
                </fieldset>
                <fieldset class="wizard-step" data-wizard-step="3" hidden><h3>Step 3 · Details and review</h3><p class="wizard-progress">Add the useful details for attendees, review your choices, then send it to moderators.</p>
                    <label>Info link<input name="contact_url" maxlength="300" placeholder="https://..."></label>
                    <label>Your name<input name="submitter_name" maxlength="120" placeholder="Shown to reviewers"></label>
                    <label>Contact for admins<input name="submitter_contact" maxlength="180" placeholder="Discord handle, email, or best way to reach you"></label>
                    <label>Description<textarea name="description" maxlength="3000" required placeholder="What is it, who is it for, and what should people know?"></textarea></label>
                </fieldset>
                {% if turnstile_site_key %}<div class="cf-turnstile wide" data-sitekey="{{ turnstile_site_key }}"></div>{% endif %}
                <div class="wizard-actions"><button type="button" data-wizard-back hidden>Back</button><button type="button" data-wizard-next>Continue</button><button type="submit" data-wizard-submit hidden>Send For Admin Approval</button><span class="wizard-progress" data-wizard-count>Step 1 of 3</span></div>
            </form>
        {% else %}
            <h2>Submit {{ labels.singular }}</h2>
            <div class="empty-state">
                <p class="muted">Sign in with Discord or refresh your server access before submitting. Sana-Chan only accepts {{ labels.title | lower }} for servers you can select here.</p>
            </div>
        {% endif %}
    </section>
</main>
<script>
document.querySelectorAll("select, input[type='datetime-local']").forEach((field) => {
    const syncPlaceholderState = () => {
        field.dataset.placeholder = field.value ? "false" : "true";
    };
    syncPlaceholderState();
    field.addEventListener("change", syncPlaceholderState);
    field.addEventListener("input", syncPlaceholderState);
});
const submitWizard = document.querySelector("#submit");
if (submitWizard) {
    const steps = [...submitWizard.querySelectorAll("[data-wizard-step]")];
    const back = submitWizard.querySelector("[data-wizard-back]");
    const next = submitWizard.querySelector("[data-wizard-next]");
    const send = submitWizard.querySelector("[data-wizard-submit]");
    const count = submitWizard.querySelector("[data-wizard-count]");
    let current = 0;
    const showStep = () => {
        steps.forEach((step, index) => { step.hidden = index !== current; });
        back.hidden = current === 0;
        next.hidden = current === steps.length - 1;
        send.hidden = current !== steps.length - 1;
        count.textContent = `Step ${current + 1} of ${steps.length}`;
        steps[current].scrollIntoView({ behavior: "smooth", block: "start" });
    };
    const validateStep = () => {
        const fields = [...steps[current].querySelectorAll("input,select,textarea")];
        const invalid = fields.find((field) => !field.checkValidity());
        if (invalid) { invalid.reportValidity(); return false; }
        return true;
    };
    next.addEventListener("click", () => { if (validateStep() && current < steps.length - 1) { current += 1; showStep(); } });
    back.addEventListener("click", () => { if (current > 0) { current -= 1; showStep(); } });
    submitWizard.addEventListener("submit", (event) => {
        submitWizard.querySelectorAll("[data-utc-target]").forEach((field) => {
            const target = submitWizard.querySelector(`[name="${field.dataset.utcTarget}"]`);
            target.value = field.value ? new Date(field.value).toISOString() : "";
        });
        submitWizard.querySelectorAll("[data-repeat-local]").forEach((field) => {
            const target = submitWizard.querySelector(`[name="repeat_time_${field.dataset.repeatLocal}"]`);
            target.value = field.value ? new Date(field.value).toISOString() : "";
        });
        for (let index = 0; index < steps.length; index += 1) {
            current = index;
            if (!validateStep()) { event.preventDefault(); showStep(); return; }
        }
    });
    showStep();
}
</script>
</body>
</html>
"""


COMMUNITY_APPROVAL_BODY = """
<section class="panel">
    <details>
        <summary>What can I do here?</summary>
        <p class="muted">Review pending Events and Meetups, mark strong listings as featured, use a preset reason when rejecting, and keep public pages clean before launch. Use `/sana` -> Events -> Discord Posting Setup to choose whether approved Events and Meetups announce in Discord.</p>
    </details>
    <form class="actions" method="get" action="{{ url_for('admin_community_submissions') }}">
        <input type="hidden" name="key" value="{{ admin_key }}">
        <label>Status
            <select name="status">
                {% for option in status_options %}<option value="{{ option }}" {% if option == selected_status %}selected{% endif %}>{{ option.title() }}</option>{% endfor %}
            </select>
        </label>
        <label>Category
            <select name="post_type">
                <option value="all" {% if selected_type == 'all' %}selected{% endif %}>All</option>
                <option value="event" {% if selected_type == 'event' %}selected{% endif %}>Events</option>
                <option value="meetup" {% if selected_type == 'meetup' %}selected{% endif %}>Meetups</option>
            </select>
        </label>
        <button type="submit">Filter</button>
    </form>
</section>
<section class="panel">
    <h2>Submitted Events And Meetups</h2>
    <table>
        <thead><tr><th scope="col">ID</th><th scope="col">Category</th><th scope="col">Details</th><th scope="col">Submitter</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
        <tbody>
            {% for post in posts %}
                <tr>
                    <td>#{{ post.id }}</td>
                    <td>{{ post.category }}</td>
                    <td>
                        <strong>{{ post.title }}</strong><br>
                        <span class="muted">{{ post.description }}</span><br>
                        {% for finding in post.safety_findings %}<span class="pill">Safety: {{ finding }}</span>{% endfor %}
                        {% if post.starts_at_label %}<span class="pill">{{ post.starts_at_label }}</span>{% endif %}
                        {% if post.repeat_times_label %}<br><span class="muted">Requested reminder times (UTC): {{ post.repeat_times_label }}</span>{% endif %}
                        {% if post.location %}<span class="pill">{{ post.location }}</span>{% endif %}
                        {% if post.guild_name %}<span class="pill">{{ post.guild_name }}</span>{% endif %}
                        {% if post.contact_url %}<br><a href="{{ post.contact_url }}" rel="noopener noreferrer">Info link</a>{% endif %}
                    </td>
                    <td>{{ post.submitter_name or 'Unknown' }}<br><span class="muted">{{ post.submitter_contact or 'No contact' }}</span></td>
                    <td>{{ post.status.title() }}<br><span class="muted">{{ post.created_at_label }}</span></td>
                    <td>
                        <form class="stack" method="post">
                            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                            <input type="hidden" name="post_id" value="{{ post.id }}">
                            <select name="review_preset"><option value="">Reason preset</option>{% for reason in reason_presets %}<option value="{{ reason }}">{{ reason }}</option>{% endfor %}</select>
                            <input name="review_notes" placeholder="Review notes" value="{{ post.review_notes or '' }}">
                            <label><input type="checkbox" name="is_featured" value="1" {% if post.is_featured %}checked{% endif %}> Featured</label>
                            {% if post.status in ['pending', 'quarantined', 'approved'] %}
                            <label>Optional RSVP reaction role
                                <select name="reaction_role_id">
                                    <option value="">No reaction-role post</option>
                                    {% for role in post.reaction_role_options %}<option value="{{ role.id }}">🎟️ {{ role.name }}</option>{% endfor %}
                                </select>
                            </label>
                            {% if not post.reaction_role_options %}<span class="muted">No assignable roles found. Sana needs Manage Roles, and its highest role must be above the role you want to assign.</span>{% endif %}
                            {% if post.status == 'approved' %}<span class="muted">Choose a role and create its RSVP post for this approved listing.</span>{% else %}<span class="muted">Choose a role to create its RSVP post when this listing is approved.</span>{% endif %}
                            <span class="muted">The post uses the configured Events/Meetups announcement channel from /sana → Events.</span>
                            {% endif %}
                            {% if post.status in ['pending', 'quarantined'] %}
                            <button name="action" value="approve" type="submit">Approve</button>
                            <button name="action" value="reject" type="submit">Reject</button>
                            {% elif post.status == 'approved' %}
                            <button name="action" value="post_rsvp_role" type="submit">Create RSVP Role Post</button>
                            {% endif %}
                            <button name="action" value="resend_email" type="submit">Resend Email</button>
                            <button name="action" value="delete" type="submit" onclick="return confirm('Delete this community submission?')">Delete</button>
                        </form>
                    </td>
                </tr>
            {% else %}
                <tr><td colspan="6" class="muted">No community submissions match this filter. Try Status: All, or share the public Events/Meetups links to invite new submissions.</td></tr>
            {% endfor %}
        </tbody>
    </table>
</section>
"""


COMMUNITY_QUOTES_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Sana-Chan Community Quotes</title>
    <style>
        :root { --bg: #071324; --panel: rgba(13, 25, 45, 0.92); --border: #24436f; --text: #f4f7ff; --muted: #aebbd1; --accent: #18d5ff; --accent2: #8b5cff; --danger: #ff5c7a; }
        * { box-sizing: border-box; }
        body { margin: 0; min-height: 100vh; min-height: 100dvh; background: radial-gradient(circle at 80% 0%, rgba(139, 92, 255, 0.18), transparent 34rem), var(--bg); color: var(--text); font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
        main { width: min(92vw, 76rem); margin: 0 auto; padding: clamp(0.85rem, 2.5vw, 2rem); }
        h1 { margin: 0 0 0.45rem; font-size: clamp(2rem, 5vw, 4rem); }
        h2 { margin: 0 0 1rem; }
        .muted { color: var(--muted); }
        .hero, .panel, .quote-card { border: 1px solid var(--border); background: var(--panel); border-radius: 0.75rem; box-shadow: 0 1.5rem 4rem rgba(0, 0, 0, 0.22); }
        .hero { padding: clamp(1rem, 3vw, 2rem); margin-bottom: 1rem; }
        .panel { padding: clamp(1rem, 2vw, 1.25rem); margin: 1rem 0; }
        .grid { display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); }
        .quote-card { padding: 1.1rem; }
        .quote-text { font-size: 1.08rem; line-height: 1.6; margin: 0 0 0.8rem; white-space: pre-wrap; }
        .speaker { color: var(--accent); font-weight: 800; margin: 0; }
        .filters, .form-grid { display: grid; gap: 0.85rem; grid-template-columns: minmax(0, 1fr); max-width: 48rem; }
        .filters { align-items: end; grid-template-columns: minmax(0, 1fr) auto; max-width: none; }
        label { color: #b9c7dc; display: grid; font-size: 0.94rem; gap: 0.45rem; font-weight: 700; }
        input, textarea, select { width: 100%; min-height: 2.65rem; border: 1px solid var(--border); border-radius: 0.55rem; background: var(--ui-raised, #081122); color: var(--text); padding: 0.75rem 0.85rem; font: inherit; }
        input:focus-visible, textarea:focus-visible, select:focus-visible, button:focus-visible, a:focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }
        textarea { min-height: 8rem; resize: vertical; }
        button { border: 0; border-radius: 0.55rem; padding: 0.8rem 1rem; color: white; font: inherit; font-weight: 800; cursor: pointer; background: linear-gradient(100deg, var(--accent2), var(--accent)); }
        .notice, .empty-state { border: 1px solid var(--border); border-radius: 0.55rem; padding: 0.9rem; }
        .notice.error { border-color: var(--danger); }
        @media (max-width: 44rem) {
            main { width: min(98vw, 76rem); padding: 0.55rem; }
            .filters { grid-template-columns: 1fr; }
        }
    </style>
</head>
<body>
<main>
    <section class="hero">
        <p class="muted">Sana-Chan Community</p>
        <h1>Quotes</h1>
        <p>Save memorable quotes and the people who said them. Every submission is reviewed before it can appear here or be selected for the daily Discord quote.</p>
        {% if selected_guild_name %}<p class="muted">Viewing {{ selected_guild_name }}</p>{% endif %}
    </section>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}" role="{{ 'alert' if error else 'status' }}" aria-live="polite">{{ notice }}</div>{% endif %}
    <section class="panel">
        <form class="filters" method="get">
            <label>Server
                <select name="guild_id">
                    <option value="all" {% if not selected_guild_id %}selected{% endif %}>All Allowed Servers</option>
                    {% for guild in guild_options %}<option value="{{ guild.id }}" {% if guild.id == selected_guild_id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
                </select>
            </label>
            <button type="submit">Filter</button>
        </form>
    </section>
    <section class="panel">
        <h2>Approved Quotes</h2>
        {% if quotes %}
            <div class="grid">
                {% for quote in quotes %}
                    <article class="quote-card">
                        <p class="quote-text">“{{ quote.quote_text }}”</p>
                        <p class="speaker">— {{ quote.speaker }}</p>
                        {% if quote.category %}<p class="muted">{{ quote.category }}</p>{% endif %}
                        {% if quote.source_text %}<p class="muted">Source: {{ quote.source_text }}</p>{% endif %}
                        {% if quote.context_text %}<p class="muted">Context: {{ quote.context_text }}</p>{% endif %}
                        {% if quote.guild_name %}<p class="muted">{{ quote.guild_name }}</p>{% endif %}
                        <p class="muted">Community score: {{ quote.score }} from {{ quote.vote_count }} vote{{ '' if quote.vote_count == 1 else 's' }}</p>
                        {% if account_logged_in %}<form method="post" action="{{ url_for('vote_community_quote', quote_id=quote.id) }}"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="next" value="{{ request.full_path }}"><button name="vote" value="1" type="submit">{{ '✓ ' if quote.my_vote == 1 else '' }}Helpful</button> <button name="vote" value="-1" type="submit">{{ '✓ ' if quote.my_vote == -1 else '' }}Not for me</button></form>{% else %}<p class="muted"><a href="{{ url_for('account_login', next=request.full_path) }}">Sign in to vote</a></p>{% endif %}
                    </article>
                {% endfor %}
            </div>
        {% else %}
            <div class="empty-state"><p class="muted">No approved quotes match this server yet.</p></div>
        {% endif %}
    </section>
    <section class="panel" id="my-quotes">
        <h2>My Quote Status</h2>
        {% if account_logged_in %}
            {% if my_quotes %}
                <div class="grid">
                {% for quote in my_quotes %}
                    <article class="quote-card">
                        <p class="quote-text">“{{ quote.quote_text }}”</p>
                        <p class="speaker">— {{ quote.speaker }}</p>
                        <p class="muted">Status: {{ quote.status.title() }}{% if quote.review_notes %} · {{ quote.review_notes }}{% endif %}</p>
                    </article>
                {% endfor %}
                </div>
            {% else %}<p class="muted">You have not submitted a quote from this Discord account yet.</p>{% endif %}
        {% else %}
            <p class="muted"><a href="{{ url_for('account_login', next=url_for('community_quotes') + '#my-quotes') }}">Sign in with Discord</a> to track review status.</p>
        {% endif %}
    </section>
    <section class="panel" id="submit">
        {% if can_submit %}
            <h2>Submit A Quote</h2>
            <p class="muted">Include the quote itself and the person who said it. A server admin must approve it before Sana-Chan can use it.</p>
            <form method="post" class="form-grid">
                <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                <label>Server
                    <select name="guild_id" required>
                        {% for guild in guild_options %}<option value="{{ guild.id }}" {% if guild.id == selected_guild_id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}
                    </select>
                </label>
                <label>Who said it?
                    <input name="speaker" maxlength="160" required placeholder="Person or character name">
                </label>
                <label>Category
                    <select name="category">{% for category in quote_categories %}<option value="{{ category }}">{{ category }}</option>{% endfor %}</select>
                </label>
                <label>Source
                    <input name="source_text" maxlength="200" placeholder="Episode, event, stream, conversation, or other source">
                </label>
                <label>Context
                    <textarea name="context_text" maxlength="500" placeholder="Optional context that helps reviewers understand the quote"></textarea>
                </label>
                <label>Your name
                    <input name="submitter_name" maxlength="120" placeholder="Optional; shown only to reviewers">
                </label>
                {% if verified_notification_email %}
                <label>Verified email for private status updates
                    <input name="submitter_email" type="email" maxlength="180" autocomplete="email" value="{{ verified_notification_email }}" readonly>
                </label>
                {% else %}
                <p class="muted">For email updates, sign in and verify an email from your account page. Discord-linked submissions can still receive DMs according to account preferences.</p>
                {% endif %}
                <label>Quote
                    <textarea name="quote_text" maxlength="1000" required placeholder="Enter the quote exactly as it should appear"></textarea>
                </label>
                {% if turnstile_site_key %}<div class="cf-turnstile" data-sitekey="{{ turnstile_site_key }}"></div>{% endif %}
                <button type="submit">Send For Admin Approval</button>
            </form>
        {% else %}
            <h2>Submit A Quote</h2>
            <div class="empty-state"><p class="muted">No public server is currently available for quote submissions.</p></div>
        {% endif %}
    </section>
</main>
</body>
</html>
"""


QUOTE_APPROVAL_BODY = """
<section class="panel">
    <form class="actions" method="get" action="{{ url_for('admin_quote_submissions') }}">
        <label>Status
            <select name="status">{% for option in status_options %}<option value="{{ option }}" {% if option == selected_status %}selected{% endif %}>{{ option.title() }}</option>{% endfor %}</select>
        </label>
        <label>Server
            <select name="guild_id"><option value="">All accessible servers</option>{% for guild in guild_options %}<option value="{{ guild.id }}" {% if guild.id == selected_guild_id %}selected{% endif %}>{{ guild.name }}</option>{% endfor %}</select>
        </label>
        <button type="submit">Filter</button>
    </form>
</section>
<section class="panel">
    <h2>Community Quote Review</h2>
    <div style="overflow-x:auto">
    <table>
        <thead><tr><th scope="col">ID</th><th scope="col">Quote</th><th scope="col">Submitter</th><th scope="col">Status</th><th scope="col">Review</th></tr></thead>
        <tbody>
        {% for quote in quotes %}
            <tr>
                <td>#{{ quote.id }}<br><span class="muted">{{ quote.guild_name }}</span></td>
                <td><strong>“{{ quote.quote_text }}”</strong><br>— {{ quote.speaker }}{% if quote.source_text %}<br><span class="muted">Source: {{ quote.source_text }}</span>{% endif %}{% if quote.context_text %}<br><span class="muted">Context: {{ quote.context_text }}</span>{% endif %}</td>
                <td>{{ quote.submitter_name or 'Unknown' }}{% if quote.submitter_user_id %}<br><span class="muted">Discord {{ quote.submitter_user_id }}</span>{% endif %}{% if quote.submitter_email %}<br><span class="muted">{{ quote.submitter_email }}</span>{% endif %}</td>
                <td>{{ quote.status.title() }}<br><span class="muted">{{ quote.created_at }}</span>{% for finding in quote.safety_findings %}<br><span class="pill">Safety: {{ finding }}</span>{% endfor %}</td>
                <td>
                    <form class="stack" method="post">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                        <input type="hidden" name="quote_id" value="{{ quote.id }}">
                        <label>Quote<textarea name="quote_text" maxlength="1000" required>{{ quote.quote_text }}</textarea></label>
                        <label>Speaker<input name="speaker" maxlength="160" required value="{{ quote.speaker }}"></label>
                        <label>Category<select name="category">{% for category in quote_categories %}<option value="{{ category }}" {% if quote.category == category %}selected{% endif %}>{{ category }}</option>{% endfor %}</select></label>
                        <label>Source<input name="source_text" maxlength="200" value="{{ quote.source_text or '' }}"></label>
                        <label>Context<textarea name="context_text" maxlength="500">{{ quote.context_text or '' }}</textarea></label>
                        <label>Review notes<input name="review_notes" maxlength="500" value="{{ quote.review_notes or '' }}"></label>
                        <button name="action" value="approve" type="submit">Approve</button>
                        <button name="action" value="reject" type="submit">Reject</button>
                        {% if quote.status == 'approved' %}<button name="action" value="post_now" type="submit">Post Now</button>{% endif %}
                        <button name="action" value="delete" type="submit" onclick="return confirm('Delete quote #{{ quote.id }}?')">Delete</button>
                    </form>
                </td>
            </tr>
        {% else %}
            <tr><td colspan="5" class="muted">No quotes match this filter.</td></tr>
        {% endfor %}
        </tbody>
    </table>
    </div>
</section>
"""


APP_LOGIN_COMPLETE_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Return to Sana-Chan</title>
  <style>
    body { background: var(--ui-raised, #0f172a); color: var(--ui-text, #f8fafc); font-family: Arial, sans-serif; margin: 0; min-height: 100vh; min-height: 100dvh; display: grid; place-items: center; }
    main { max-width: 480px; padding: 24px; text-align: center; }
    a { background: #2563eb; border-radius: 8px; color: #fff; display: inline-block; font-weight: 700; margin-top: 16px; padding: 12px 16px; text-decoration: none; }
    p { color: #cbd5e1; line-height: 1.5; }
  </style>
</head>
<body>
  <main>
    <h1>Discord login complete</h1>
    <p>Return to the Sana-Chan app to finish signing in.</p>
    <a href="{{ deep_link }}">Open Sana-Chan App</a>
  </main>
  <script>window.location.href = {{ deep_link_json }};</script>
</body>
</html>
"""
