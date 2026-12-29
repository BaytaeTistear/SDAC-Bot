"""The website's Bot servers page (/admin/bot-servers).

Lists every server the bot is in, read live from Discord, and lets the site
owner take the bot out of one without being in that server. Leaving keeps
everything saved for the server, so inviting the bot back picks up where it
left off. Only Full Site Access can open the page.
"""

from flask import abort, redirect, request, url_for


# Discord sends at most this many servers at a time.
PAGE_SIZE = 200

PAGE_TEMPLATE = """
<style>
.bs-wrap { overflow-x: auto; }
.bs-find { margin: 0 0 14px; max-width: 420px; }
.bs-find input { width: 100%; }
.bs-name { overflow-wrap: anywhere; }
</style>
{% if problem %}<p class="notice warning" role="alert">{{ problem }}</p>{% endif %}

{% if leaving %}
<section class="panel" aria-labelledby="bs-confirm">
  <h2 id="bs-confirm" class="bs-name">Remove Sana from {{ leaving.name }}?</h2>
  <p>Server ID <code>{{ leaving.id }}</code>{% if leaving.members is not none %}, about {{ '{:,}'.format(leaving.members) }} members{% endif %}.</p>
  <ul>
    <li>Sana leaves right away and stops doing anything there.</li>
    <li>To bring her back, someone who can manage that server has to invite her again.</li>
    <li>Settings, submissions and levels stay saved on this website.</li>
  </ul>
  <form method="post" action="{{ url_for('admin_bot_servers_leave', guild_id=leaving.id) }}">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <p><label><input type="checkbox" name="sure" value="1" required> Yes, remove Sana from this server</label></p>
    <button type="submit" class="danger">Remove Sana</button>
    <a href="{{ url_for('admin_bot_servers') }}">Cancel</a>
  </form>
</section>
{% elif servers %}
<section aria-labelledby="bs-list">
  <h2 id="bs-list">{{ servers|length }} server{{ '' if servers|length == 1 else 's' }}</h2>
  <p class="bs-find"><label>Find a server <input type="search" id="bs-search" autocomplete="off" placeholder="Name or ID"></label></p>
  <div class="bs-wrap">
  <table>
    <thead><tr><th scope="col">Server</th><th scope="col">Members</th><th scope="col">Remove</th></tr></thead>
    <tbody>
    {% for server in servers %}
      <tr data-server="{{ server.name }} {{ server.id }}">
        <td class="bs-name"><strong>{{ server.name }}</strong><br><code>{{ server.id }}</code></td>
        <td>{% if server.members is not none %}{{ '{:,}'.format(server.members) }} member{{ '' if server.members == 1 else 's' }}{% else %}Unknown{% endif %}</td>
        <td><a href="{{ url_for('admin_bot_servers', leave=server.id) }}" aria-label="Remove Sana from {{ server.name }}">Remove Sana</a></td>
      </tr>
    {% endfor %}
    </tbody>
  </table>
  </div>
  <p id="bs-none" role="status" hidden>No server matches that.</p>
</section>
<script>
(() => {
  const box = document.getElementById("bs-search");
  const plain = (text) => text.normalize("NFKD").replace(/\\p{M}/gu, "").toLowerCase();
  const rows = [...document.querySelectorAll("[data-server]")];
  const filter = () => {
    const words = plain(box.value).split(/\\s+/).filter(Boolean);
    let shown = 0;
    rows.forEach((row) => {
      row.hidden = !words.every((word) => plain(row.dataset.server).includes(word));
      if (!row.hidden) shown += 1;
    });
    document.getElementById("bs-none").hidden = shown > 0;
  };
  box.addEventListener("input", filter);
  filter();
})();
</script>
{% elif not problem %}
<p>Sana isn't in any server yet.</p>
{% endif %}
"""


def server_row(guild):
    members = guild.get("approximate_member_count")
    return {
        "id": str(guild.get("id") or ""),
        "name": str(guild.get("name") or guild.get("id") or ""),
        "members": int(members) if members is not None else None,
    }


def bot_servers(discord_api):
    """(servers, error): every server the bot is in, by name."""
    servers, after = [], "0"
    while True:
        page, error = discord_api("GET", f"/users/@me/guilds?with_counts=true&limit={PAGE_SIZE}&after={after}")
        if error:
            return [], error
        servers.extend(server_row(guild) for guild in page or [])
        if len(page or []) < PAGE_SIZE:
            return sorted(servers, key=lambda server: server["name"].casefold()), ""
        after = servers[-1]["id"]


def register_bot_servers(app, deps):
    """deps: require_admin_login, require_csrf_token, discord_api, database,
    add_admin_audit_log, web_actor, admin_tool_shell."""

    def page(leaving_id="", problem=""):
        servers, error = bot_servers(deps["discord_api"])
        leaving = next((server for server in servers if server["id"] == leaving_id), None)
        if leaving_id and not leaving and not error and not problem:
            problem = "Sana isn't in that server any more."
        return deps["admin_tool_shell"](
            "Bot servers",
            "Every server Sana is in. You can take her out of any of them from here.",
            PAGE_TEMPLATE,
            servers=servers,
            leaving=leaving,
            problem=problem or error,
        )

    def admin_bot_servers():
        response = deps["require_admin_login"]("bot_owner")
        if response:
            return response
        return page(request.args.get("leave", ""))

    def admin_bot_servers_leave(guild_id):
        response = deps["require_admin_login"]("bot_owner")
        if response:
            return response
        deps["require_csrf_token"]()
        guild_id = str(guild_id)
        if request.form.get("sure") != "1":
            return page(guild_id, "Tick the box to confirm first.")
        servers, error = bot_servers(deps["discord_api"])
        if error:
            return page(problem=error)
        server = next((row for row in servers if row["id"] == guild_id), None)
        if server is None:
            abort(404)
        _data, error = deps["discord_api"]("DELETE", f"/users/@me/guilds/{guild_id}")
        if error:
            return page(guild_id, f"Sana couldn't leave {server['name']}. {error}")
        actor_id, actor_name = deps["web_actor"]()
        with deps["database"]() as connection:
            deps["add_admin_audit_log"](
                connection, guild_id, "bot_removed_from_guild", actor_id, actor_name,
                "guild", guild_id, f"Removed the bot from {server['name']} on the website")
        return redirect(url_for("admin_bot_servers", notice=f"Sana left {server['name']}."))

    app.add_url_rule("/admin/bot-servers", "admin_bot_servers", admin_bot_servers)
    app.add_url_rule("/admin/bot-servers/<int:guild_id>/leave", "admin_bot_servers_leave",
                     admin_bot_servers_leave, methods=["POST"])
