"""Moderator dashboard for creating and managing Sana reaction-role panels."""

import json
import re
import emoji as emoji_library
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from flask import Blueprint, abort, redirect, request, url_for

from reaction_roles import (
    CUSTOM_EMOJI_PATTERN,
    NO_EMOJI_PREFIX,
    canonical_reaction_role_emoji,
    ensure_reaction_role_schema,
    no_emoji_key,
)


MAX_OPTIONS = 20
MAX_HEALTH_CHECKS = 25
# Administrator, Kick, Ban, Manage Channels, Manage Server, Manage Messages,
# Manage Roles, Manage Webhooks, Manage Emojis: never hand these out from a panel.
DANGEROUS_PERMISSIONS = sum(1 << bit for bit in (1, 2, 3, 4, 5, 13, 27, 28, 29))

MODE_LABELS = {"multi": "Members can pick several", "single": "Members pick one"}
DISPLAY_LABELS = {"reactions": "Emoji reactions", "buttons": "Buttons", "dropdown": "Dropdown menu"}
PANEL_HINTS = {
    ("reactions", "multi"): "React to get a role. Remove your reaction to give it back.",
    ("reactions", "single"): "React to pick one. Picking another swaps it.",
    ("buttons", "multi"): "Press a button to get a role. Press it again to remove it.",
    ("buttons", "single"): "Press a button to pick one. Picking another swaps it.",
    ("dropdown", "multi"): "Choose a role from the menu to get it. Choose it again to remove it.",
    ("dropdown", "single"): "Choose one role from the menu. Picking another swaps it.",
}


def role_problem(role, guild_id, bot_top):
    """Why Sana cannot hand out this role from a panel, or '' when she can."""
    if role is None:
        return "deleted"
    if role.get("managed"):
        return "belongs to a bot or integration"
    if str(role.get("id")) == str(guild_id):
        return "@everyone"
    if int(role.get("permissions", "0") or 0) & DANGEROUS_PERMISSIONS:
        return "has moderator powers"
    if bot_top >= 0 and int(role.get("position", 0)) >= bot_top:
        return "above Sana's role"
    return ""


def emoji_part(display):
    """The "emoji" part of a button or menu choice: left out when it has none."""
    if not display:
        return {}
    custom = CUSTOM_EMOJI_PATTERN.fullmatch(display)
    if custom:
        return {"emoji": {"id": custom.group(2), "name": custom.group(1)}}
    return {"emoji": {"name": display}}


def build_message_payload(title, description, mode, display_mode, mappings, role_map):
    """The Discord message for a panel. Returns (payload, error)."""
    lines = [f"**{title}**"]
    if description:
        lines.append(description)
    if display_mode == "reactions":
        lines.append("")
        lines.extend(f"{row['display']}  <@&{row['role_id']}>" for row in mappings)
    lines.append(f"-# {PANEL_HINTS[(display_mode, mode)]}")
    content = "\n".join(lines)
    if len(content) > 1900:
        return None, "The panel text is too long. Shorten the title or description."
    components = []
    label_limit = 80 if display_mode == "buttons" else 100
    for row in mappings:
        role_name = role_map.get(row["role_id"], {}).get("name", "Role")
        row["display_label"] = row.get("label") or role_name
        if display_mode != "reactions" and len(row["display_label"]) > label_limit:
            return None, f"Labels must be {label_limit} characters or fewer for {DISPLAY_LABELS[display_mode].lower()}."
    if display_mode == "buttons":
        for offset in range(0, len(mappings), 5):
            components.append({"type": 1, "components": [
                {
                    "type": 2, "style": 1, "label": row["display_label"],
                    **emoji_part(row["display"]),
                    "custom_id": f"sana_rr:{row['role_id']}",
                }
                for row in mappings[offset:offset + 5]
            ]})
    elif display_mode == "dropdown":
        components = [{"type": 1, "components": [{
            "type": 3, "custom_id": "sana_rr:dropdown",
            "placeholder": "Pick a role" if mode == "single" else "Pick roles to add or remove",
            "min_values": 1,
            "max_values": 1 if mode == "single" else len(mappings),
            "options": [
                {
                    "label": row["display_label"],
                    "value": row["role_id"],
                    **emoji_part(row["display"]),
                }
                for row in mappings
            ],
        }]}]
    return {"content": content, "allowed_mentions": {"parse": []}, "components": components}, ""


def create_reaction_roles_blueprint(deps):
    bp = Blueprint("reaction_roles", __name__)

    def api(method, path, payload=None):
        token = deps["TOKEN"]
        if not token:
            return None, "Sana's bot token is not configured for the dashboard."
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        api_request = Request(
            f"https://discord.com/api/v10{path}",
            data=data,
            method=method,
            headers={
                "Authorization": f"Bot {token}",
                "Content-Type": "application/json",
                "User-Agent": "Sana-Dashboard/4.0",
            },
        )
        try:
            with urlopen(api_request, timeout=15) as response:
                raw = response.read().decode("utf-8")
                return (json.loads(raw) if raw else {}), ""
        except HTTPError as error:
            try:
                detail = error.read().decode("utf-8")[:300]
            except Exception:
                detail = ""
            return None, f"Discord returned HTTP {error.code}. {detail}".strip()
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            return None, f"Could not reach Discord: {error}"

    def scoped_guild(guild_id):
        if not guild_id.isdigit() or not deps["can_access"](guild_id):
            abort(403)
        return guild_id

    def dashboard_url(guild_id, notice="", error=False):
        return redirect(url_for(
            "reaction_roles.manage",
            key=deps["ADMIN_KEY"],
            guild_id=guild_id,
            notice=notice,
            error=1 if error else 0,
        ))

    def bot_top_position(guild_id, roles):
        bot_user, _ = api("GET", "/users/@me")
        bot_member = None
        if isinstance(bot_user, dict) and bot_user.get("id"):
            bot_member, _ = api("GET", f"/guilds/{guild_id}/members/{bot_user['id']}")
        bot_role_ids = {str(item) for item in bot_member.get("roles", [])} if isinstance(bot_member, dict) else set()
        return max(
            (int(role.get("position", 0)) for role in roles if str(role.get("id")) in bot_role_ids),
            default=-1,
        )

    def server_emoji_values(emoji_response):
        """Map 'name:id' keys to the full <a:name:id> form so animated emojis stay animated."""
        values = {}
        for item in emoji_response if isinstance(emoji_response, list) else []:
            if isinstance(item, dict) and item.get("id") and item.get("name"):
                prefix = "a" if item.get("animated") else ""
                values[f"{item['name']}:{item['id']}"] = f"<{prefix}:{item['name']}:{item['id']}>"
        return values

    def emoji_display(key, server_values):
        if key.startswith(NO_EMOJI_PREFIX):
            return ""
        if key in server_values:
            return server_values[key]
        custom = re.fullmatch(r"([A-Za-z0-9_]{2,32}):(\d{15,22})", key)
        return f"<:{custom.group(1)}:{custom.group(2)}>" if custom else key

    def stored_options(connection, message_id):
        return connection.execute(
            "SELECT emoji,role_id,label,position FROM reaction_role_options "
            "WHERE message_id = ? ORDER BY position, emoji",
            (message_id,),
        ).fetchall()

    def add_reactions(channel_id, message_id, mappings):
        for row in mappings:
            _, error = api(
                "PUT",
                f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(row['emoji'], safe='')}/@me",
            )
            if error:
                return (
                    f"Sana couldn't add the {row['display']} reaction. She needs Add Reactions "
                    f"(and Use External Emojis for emojis from other servers) in that channel. {error}"
                )
        return ""

    def save_options(connection, message_id, mappings):
        connection.execute("DELETE FROM reaction_role_options WHERE message_id = ?", (message_id,))
        for position, row in enumerate(mappings):
            connection.execute(
                "INSERT INTO reaction_role_options (message_id,emoji,role_id,label,position) VALUES (?,?,?,?,?)",
                (message_id, row["emoji"], row["role_id"], row.get("label", ""), position),
            )

    def handle_delete(guild_id, actor_id, actor_name):
        message_id = request.form.get("message_id", "")
        with deps["database"]() as connection:
            ensure_reaction_role_schema(connection)
            panel = connection.execute(
                "SELECT channel_id FROM reaction_role_panels WHERE message_id = ? AND guild_id = ?",
                (message_id, guild_id),
            ).fetchone()
        if not panel:
            return dashboard_url(guild_id, "That panel was already deleted.", True)
        _, error = api("DELETE", f"/channels/{panel['channel_id']}/messages/{message_id}")
        if error and "HTTP 404" not in error:
            return dashboard_url(guild_id, f"Could not delete the Discord message: {error}", True)
        with deps["database"]() as connection:
            connection.execute("DELETE FROM reaction_role_options WHERE message_id = ?", (message_id,))
            connection.execute("DELETE FROM reaction_role_panels WHERE message_id = ?", (message_id,))
            deps["add_admin_audit_log"](
                connection, guild_id, "reaction_role_panel_deleted", actor_id,
                actor_name, "reaction_role_panel", message_id,
            )
        return dashboard_url(guild_id, "Panel deleted, along with its Discord message.")

    def handle_repost(guild_id, actor_id, actor_name):
        """Post a panel again when its Discord message was deleted, keeping every option."""
        old_id = request.form.get("message_id", "")
        with deps["database"]() as connection:
            ensure_reaction_role_schema(connection)
            panel = connection.execute(
                "SELECT message_id,channel_id,title,description,mode,display_mode FROM reaction_role_panels "
                "WHERE message_id = ? AND guild_id = ?",
                (old_id, guild_id),
            ).fetchone()
            options = stored_options(connection, old_id) if panel else []
        if not panel or not options:
            return dashboard_url(guild_id, "That panel no longer exists.", True)
        roles, role_error = api("GET", f"/guilds/{guild_id}/roles")
        emoji_response, _ = api("GET", f"/guilds/{guild_id}/emojis")
        if role_error or not isinstance(roles, list):
            return dashboard_url(guild_id, "Could not load this server's roles. Check Sana is still in the server.", True)
        role_map = {str(role["id"]): role for role in roles}
        server_values = server_emoji_values(emoji_response)
        mappings = [
            {
                "emoji": option["emoji"],
                "display": emoji_display(option["emoji"], server_values),
                "role_id": str(option["role_id"]),
                "label": option["label"] or "",
            }
            for option in options
        ]
        payload, error = build_message_payload(
            panel["title"], panel["description"], panel["mode"], panel["display_mode"], mappings, role_map,
        )
        if error:
            return dashboard_url(guild_id, error, True)
        message, error = api("POST", f"/channels/{panel['channel_id']}/messages", payload)
        if error or not isinstance(message, dict) or not message.get("id"):
            return dashboard_url(guild_id, f"Could not post the panel again: {error}", True)
        new_id = str(message["id"])
        if panel["display_mode"] == "reactions":
            error = add_reactions(panel["channel_id"], new_id, mappings)
            if error:
                api("DELETE", f"/channels/{panel['channel_id']}/messages/{new_id}")
                return dashboard_url(guild_id, error, True)
        with deps["database"]() as connection:
            connection.execute(
                "INSERT INTO reaction_role_panels (message_id,guild_id,channel_id,title,description,mode,display_mode,created_by,created_at) "
                "SELECT ?,guild_id,channel_id,title,description,mode,display_mode,created_by,created_at "
                "FROM reaction_role_panels WHERE message_id = ?",
                (new_id, old_id),
            )
            save_options(connection, new_id, mappings)
            connection.execute("DELETE FROM reaction_role_options WHERE message_id = ?", (old_id,))
            connection.execute("DELETE FROM reaction_role_panels WHERE message_id = ?", (old_id,))
            deps["add_admin_audit_log"](
                connection, guild_id, "reaction_role_panel_reposted", actor_id,
                actor_name, "reaction_role_panel", new_id, f"replaces {old_id}",
            )
        return dashboard_url(guild_id, "Panel posted again. Members who already had the roles keep them.")

    def handle_save(guild_id, action, actor_id, actor_name):
        editing_panel = None
        old_mappings = []
        if action == "edit":
            message_id = request.form.get("message_id", "").strip()
            with deps["database"]() as connection:
                ensure_reaction_role_schema(connection)
                editing_panel = connection.execute(
                    "SELECT message_id,channel_id,display_mode FROM reaction_role_panels "
                    "WHERE message_id = ? AND guild_id = ?",
                    (message_id, guild_id),
                ).fetchone()
                if editing_panel:
                    old_mappings = stored_options(connection, message_id)
            if not editing_panel:
                return dashboard_url(guild_id, "That panel was deleted, so there's nothing to edit.", True)

        channel_id = request.form.get("channel_id", "")
        if action == "edit" and channel_id != str(editing_panel["channel_id"]):
            return dashboard_url(guild_id, "A panel can't move channels. Delete it and make a new one instead.", True)
        title = request.form.get("title", "").strip()[:100]
        description = request.form.get("description", "").strip()[:500]
        mode = request.form.get("mode", "multi")
        display_mode = request.form.get("display_mode", "reactions")
        if not channel_id.isdigit():
            return dashboard_url(guild_id, "Choose the channel to post the panel in.", True)
        if not title:
            return dashboard_url(guild_id, "Give the panel a title.", True)
        if mode not in MODE_LABELS or display_mode not in DISPLAY_LABELS:
            return dashboard_url(guild_id, "Choose how members pick roles.", True)
        mappings = []
        used_roles = set()
        for index in range(1, MAX_OPTIONS + 1):
            emoji = (
                request.form.get(f"server_emoji_{index}", "").strip()
                or request.form.get(f"unicode_emoji_{index}", "").strip()
            )
            role_id = request.form.get(f"role_{index}", "").strip()
            if not emoji and not role_id:
                continue
            number = len(mappings) + 1
            if not emoji and display_mode == "reactions":
                return dashboard_url(
                    guild_id,
                    f"Choice {number} needs an emoji, because members react with it. "
                    "To leave emojis out, use Buttons or Dropdown menu.",
                    True,
                )
            if not role_id.isdigit():
                return dashboard_url(guild_id, f"Choice {number} needs a role.", True)
            emoji_key = canonical_reaction_role_emoji(emoji) if emoji else no_emoji_key(role_id)
            if not emoji_key or (":" not in emoji_key and len(emoji_key) > 16):
                return dashboard_url(guild_id, f"The emoji on choice {number} isn't one Discord can use.", True)
            if any(row["emoji"] == emoji_key for row in mappings):
                return dashboard_url(guild_id, f"Choice {number} uses an emoji that's already on this panel. Each choice needs its own.", True)
            if role_id in used_roles:
                return dashboard_url(guild_id, f"Choice {number} uses a role that's already on this panel.", True)
            used_roles.add(role_id)
            option_label = request.form.get(f"label_{index}", "").strip()
            if len(option_label) > 100:
                return dashboard_url(guild_id, f"The label on choice {number} is too long (100 characters at most).", True)
            custom_emoji = CUSTOM_EMOJI_PATTERN.fullmatch(emoji)
            mappings.append({
                "emoji": emoji_key,
                "display": emoji,
                "role_id": role_id,
                "label": option_label,
                "custom_id": custom_emoji.group(2) if custom_emoji else "",
            })
        if not mappings:
            return dashboard_url(guild_id, "Add at least one choice and pick the role it gives.", True)

        guild, error = api("GET", f"/guilds/{guild_id}")
        channels, channel_error = api("GET", f"/guilds/{guild_id}/channels")
        roles, role_error = api("GET", f"/guilds/{guild_id}/roles")
        server_emojis, emoji_error = api("GET", f"/guilds/{guild_id}/emojis")
        if error or channel_error or role_error or not isinstance(channels, list) or not isinstance(roles, list):
            return dashboard_url(guild_id, "Could not load this server's roles and channels. Check Sana is still in the server.", True)
        server_emoji_ids = {
            str(item.get("id")) for item in (server_emojis or [])
            if isinstance(item, dict) and item.get("id") and item.get("available") is not False
        } if not emoji_error and isinstance(server_emojis, list) else set()
        if any(row["custom_id"] and row["custom_id"] not in server_emoji_ids for row in mappings):
            return dashboard_url(guild_id, "Use custom emojis from this server's own emoji list.", True)
        selected_channel = next(
            (channel for channel in channels
             if str(channel.get("id")) == channel_id and channel.get("type") in {0, 5}),
            None,
        )
        if not selected_channel:
            return dashboard_url(guild_id, "Choose a text or announcement channel in this server.", True)
        role_map = {str(role["id"]): role for role in roles}
        bot_top = bot_top_position(guild_id, roles)
        for row in mappings:
            role = role_map.get(row["role_id"])
            problem = role_problem(role, guild_id, bot_top)
            if problem == "above Sana's role":
                return dashboard_url(
                    guild_id,
                    f"Sana can't give {role.get('name', 'that role')}: it's above her own role. "
                    "In Discord, open Server Settings → Roles and drag Sana's role above it.",
                    True,
                )
            if problem:
                name = role.get("name", "that role") if role else "A chosen role"
                reasons = {
                    "deleted": "One of the chosen roles was deleted. Pick another role for it.",
                    "belongs to a bot or integration": f"{name} belongs to a bot or integration, so nobody can be given it.",
                    "@everyone": "@everyone can't be on a panel.",
                    "has moderator powers": f"{name} has moderator powers, so members can't give it to themselves.",
                }
                return dashboard_url(guild_id, reasons.get(problem, f"{name} can't be on a panel."), True)

        payload, error = build_message_payload(title, description, mode, display_mode, mappings, role_map)
        if error:
            return dashboard_url(guild_id, error, True)
        if action == "edit":
            message_id = str(editing_panel["message_id"])
            message, error = api("PATCH", f"/channels/{channel_id}/messages/{message_id}", payload)
        else:
            message, error = api("POST", f"/channels/{channel_id}/messages", payload)
        if error or not isinstance(message, dict) or not message.get("id"):
            if action == "edit" and "HTTP 404" in (error or ""):
                return dashboard_url(guild_id, "The Discord message for this panel was deleted. Use “Post it again” below first.", True)
            verb = "update" if action == "edit" else "post"
            return dashboard_url(guild_id, f"Could not {verb} the panel in Discord: {error}", True)
        message_id = str(message["id"])

        if action == "edit" and editing_panel["display_mode"] == "reactions":
            # Only take back reactions that are no longer on the panel, so the
            # order and members' existing reactions stay as they were.
            new_keys = {row["emoji"] for row in mappings} if display_mode == "reactions" else set()
            for old in old_mappings:
                if old["emoji"] in new_keys:
                    continue
                reaction_path = f"/channels/{channel_id}/messages/{message_id}/reactions/{quote(old['emoji'], safe='')}"
                _, removal_error = api("DELETE", reaction_path)
                if removal_error:
                    api("DELETE", f"{reaction_path}/@me")
        if display_mode == "reactions":
            error = add_reactions(channel_id, message_id, mappings)
            if error:
                if action == "create":
                    api("DELETE", f"/channels/{channel_id}/messages/{message_id}")
                    return dashboard_url(guild_id, error, True)
                # Keep the edited panel; save what changed and say what's missing.
                notice_error = error
            else:
                notice_error = ""
        else:
            notice_error = ""

        with deps["database"]() as connection:
            ensure_reaction_role_schema(connection)
            if action == "edit":
                connection.execute(
                    "UPDATE reaction_role_panels SET title=?,description=?,mode=?,display_mode=? "
                    "WHERE message_id=? AND guild_id=?",
                    (title, description, mode, display_mode, message_id, guild_id),
                )
            else:
                connection.execute(
                    "INSERT INTO reaction_role_panels (message_id,guild_id,channel_id,title,description,mode,display_mode,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (message_id, guild_id, channel_id, title, description, mode, display_mode, str(actor_id), deps["utc_now_iso"]()),
                )
            save_options(connection, message_id, mappings)
            deps["add_admin_audit_log"](
                connection, guild_id, "reaction_role_panel_edited" if action == "edit" else "reaction_role_panel_created", actor_id,
                actor_name, "reaction_role_panel", message_id,
                f"{title}; mode={mode}; display={display_mode}; options={len(mappings)}",
            )
        if notice_error:
            return dashboard_url(guild_id, f"Saved, but {notice_error[0].lower()}{notice_error[1:]}", True)
        return dashboard_url(guild_id, "Panel updated in Discord." if action == "edit" else "Panel posted in Discord.")

    @bp.route("/admin/reaction-roles", methods=["GET", "POST"])
    def manage():
        login_response = deps["require_admin_login"]("moderator")
        if login_response:
            return login_response
        config_data = deps["load_config"]()
        options = deps["guild_options"](config_data, minimum_role="moderator")
        allowed_ids = {str(item["id"]) for item in options}
        guild_id = request.values.get("guild_id", "").strip()
        if guild_id not in allowed_ids:
            guild_id = str(options[0]["id"]) if options else ""
        if not guild_id:
            return deps["admin_tool_shell"](
                "Reaction Roles", "Let members pick their own roles.",
                "<p>No moderator-accessible servers are configured for this account.</p>",
            )
        scoped_guild(guild_id)

        if request.method == "POST":
            deps["require_csrf_token"]()
            action = request.form.get("action", "create")
            actor_id, actor_name = deps["web_actor"]()
            if action == "delete":
                return handle_delete(guild_id, actor_id, actor_name)
            if action == "repost":
                return handle_repost(guild_id, actor_id, actor_name)
            if action in {"create", "edit"}:
                return handle_save(guild_id, action, actor_id, actor_name)
            return dashboard_url(guild_id, "Unknown panel action.", True)

        channels, _ = api("GET", f"/guilds/{guild_id}/channels")
        all_roles, _ = api("GET", f"/guilds/{guild_id}/roles")
        emoji_response, emoji_error = api("GET", f"/guilds/{guild_id}/emojis")
        all_roles = all_roles if isinstance(all_roles, list) else []
        channels = sorted(
            (item for item in (channels if isinstance(channels, list) else []) if item.get("type") in {0, 5}),
            key=lambda item: int(item.get("position", 0)),
        )
        channel_names = {str(item["id"]): item.get("name", "") for item in channels}
        bot_top = bot_top_position(guild_id, all_roles) if all_roles else -1
        role_map = {str(role["id"]): role for role in all_roles}
        roles = []
        for role in sorted(all_roles, key=lambda item: -int(item.get("position", 0))):
            if role.get("managed") or str(role.get("id")) == guild_id:
                continue
            roles.append({
                "id": str(role["id"]),
                "name": role.get("name", ""),
                "problem": role_problem(role, guild_id, bot_top),
            })
        blocked_roles = sum(1 for role in roles if role["problem"] == "above Sana's role")

        emojis = []
        fully_qualified = emoji_library.STATUS["fully_qualified"]
        for glyph, metadata in emoji_library.EMOJI_DATA.items():
            if metadata.get("status") != fully_qualified:
                continue
            short_name = str(metadata.get("en", "")).strip(":").replace("_", " ")
            emojis.append({
                "value": glyph,
                "label": short_name or "emoji",
                "image_url": "",
                "category": "Discord defaults",
                "kind": "unicode",
            })
        emojis.sort(key=lambda item: item["label"].casefold())
        server_custom_emojis = []
        if isinstance(emoji_response, list):
            for item in emoji_response:
                if (
                    not isinstance(item, dict) or not item.get("id") or not item.get("name")
                    or item.get("available") is False
                ):
                    continue
                animated = bool(item.get("animated"))
                emoji_id = str(item["id"])
                emoji_name = str(item["name"])
                server_custom_emojis.append({
                    "value": f"<{ 'a' if animated else '' }:{emoji_name}:{emoji_id}>",
                    "label": f":{emoji_name}:" + (" (animated)" if animated else ""),
                    "image_url": f"https://cdn.discordapp.com/emojis/{emoji_id}.{'gif' if animated else 'png'}?size=48",
                    "category": "This server",
                    "kind": "server",
                })
        emojis = server_custom_emojis + emojis
        server_emoji_count = len(server_custom_emojis)
        server_values = server_emoji_values(emoji_response)
        image_for = {item["value"]: item["image_url"] for item in server_custom_emojis}
        helper_text = deps.get("published_page_copy", lambda _guild, _page, _key, default: default)(
            guild_id, "reaction_roles", "helper_text",
            "Pick the role each choice gives.",
        )

        edit_panel = None
        edit_options = []
        panels = []
        with deps["database"]() as connection:
            ensure_reaction_role_schema(connection)
            edit_message_id = request.args.get("edit_message_id", "").strip()
            if edit_message_id:
                edit_panel = connection.execute(
                    "SELECT message_id,channel_id,title,description,mode,display_mode FROM reaction_role_panels "
                    "WHERE message_id = ? AND guild_id = ?",
                    (edit_message_id, guild_id),
                ).fetchone()
                if edit_panel:
                    for option in stored_options(connection, edit_message_id):
                        edit_options.append({
                            "emoji": emoji_display(option["emoji"], server_values),
                            "role_id": str(option["role_id"]),
                            "label": option["label"] or "",
                        })
            panel_rows = connection.execute(
                "SELECT message_id,channel_id,title,description,mode,display_mode,created_at FROM reaction_role_panels "
                "WHERE guild_id = ? ORDER BY created_at DESC",
                (guild_id,),
            ).fetchall()
            for panel in panel_rows:
                choices = []
                for option in stored_options(connection, panel["message_id"]):
                    display = emoji_display(option["emoji"], server_values)
                    role = role_map.get(str(option["role_id"]))
                    choices.append({
                        "emoji": display,
                        "image_url": image_for.get(display, ""),
                        "role_name": role.get("name", "") if role else "Deleted role",
                        "label": option["label"] or "",
                        "problem": role_problem(role, guild_id, bot_top) if all_roles else "",
                    })
                panels.append({
                    "message_id": str(panel["message_id"]),
                    "channel_id": str(panel["channel_id"]),
                    "channel_name": channel_names.get(str(panel["channel_id"]), ""),
                    "title": panel["title"],
                    "mode_label": MODE_LABELS.get(panel["mode"], panel["mode"]),
                    "display_label": DISPLAY_LABELS.get(panel["display_mode"], panel["display_mode"]),
                    "choices": choices,
                    "message_missing": False,
                })
        for panel in panels[:MAX_HEALTH_CHECKS]:
            _, error = api("GET", f"/channels/{panel['channel_id']}/messages/{panel['message_id']}")
            panel["message_missing"] = bool(error and ("HTTP 404" in error or "HTTP 10008" in error))

        body = r"""
        <style>
          .rr-card{padding:16px;border:1px solid var(--ui-border,#3a4a63);border-radius:10px;margin:14px 0;background:var(--ui-raised,transparent)}
          .rr-card h2,.rr-card h3{margin:0 0 4px}
          .rr-sub{margin:0 0 12px;color:var(--ui-muted,#9fb0c8)}
          .rr-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
          .rr-grid label{display:block;font-weight:600}
          .rr-grid input,.rr-grid select,.rr-grid textarea{box-sizing:border-box;width:100%;padding:8px;margin-top:4px}
          .rr-wide{grid-column:1/-1}
          .rr-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px}
          .rr-cards label{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border:1px solid var(--ui-border,#3a4a63);border-radius:8px;cursor:pointer;font-weight:400}
          .rr-cards label:has(input:checked){border-color:#4ac8ef;background:#4ac8ef1f}
          .rr-cards input{width:auto!important;margin:4px 0 0!important}
          .rr-cards strong{display:block}
          .rr-cards small{color:var(--ui-muted,#9fb0c8)}
          .rr-options{display:grid;gap:10px}
          .rr-option{display:grid;grid-template-columns:28px minmax(220px,1fr) minmax(180px,1fr) auto;gap:8px;align-items:center;padding:8px;border:1px solid var(--ui-border,#3a4a63);border-radius:8px}
          .rr-option-num{font-weight:700;text-align:center;color:var(--ui-muted,#9fb0c8)}
          .rr-option-label-wrap{grid-column:2/-1;font-size:.92em}
          .rr-option-label-wrap input{box-sizing:border-box;width:100%;padding:8px;margin-top:4px}
          .rr-option-label-wrap[hidden]{display:none!important}
          .rr-option>select{box-sizing:border-box;width:100%;padding:8px}
          body.sdac-theme .rr-option .rr-remove{width:auto!important;min-height:0!important;margin:0!important;padding:6px 10px!important;background:transparent!important;border:1px solid #c0525a!important;color:#ff9aa1!important}
          html.sdac-light body.sdac-theme .rr-option .rr-remove{color:#a3252f!important}
          .rr-emoji-fields{display:grid;gap:6px}
          .rr-emoji-trigger{display:flex;align-items:center;justify-content:space-between;gap:8px;box-sizing:border-box;width:100%;min-height:42px;padding:6px 10px;text-align:left;cursor:pointer}
          .rr-emoji-trigger img{width:28px;height:28px;object-fit:contain}
          .rr-emoji-unicode{box-sizing:border-box;width:100%;padding:8px}
          .rr-emoji-menu{position:fixed;z-index:99999;display:flex;flex-direction:column;box-sizing:border-box;width:min(360px,calc(100vw - 24px));max-height:min(420px,calc(100vh - 24px));padding:8px;border:1px solid #60718e;border-radius:8px;background:var(--ui-raised, #111827);box-shadow:0 12px 32px #0009}
          .rr-emoji-menu[hidden]{display:none!important}
          .rr-emoji-search{position:relative;z-index:2;flex:0 0 auto;box-sizing:border-box;width:100%;margin:0 0 8px;padding:10px;border:1px solid var(--ui-border, #52627d);border-radius:6px;background:#172238;color:#fff}
          .rr-emoji-list{flex:1 1 auto;min-height:0;overflow:auto}
          .rr-emoji-section{margin:0 0 6px;border:1px solid #34435a;border-radius:6px}
          .rr-emoji-section summary{position:sticky;top:0;z-index:1;padding:8px;background:#1c2b42;color:#fff;font-weight:700;cursor:pointer}
          .rr-emoji-section-items{padding:4px}
          .rr-emoji-item{display:flex;align-items:center;gap:10px;width:100%;padding:8px;border:0;border-radius:5px;background:transparent;color:#fff;text-align:left;cursor:pointer}
          .rr-emoji-item[hidden]{display:none!important}
          .rr-emoji-item:hover,.rr-emoji-item:focus{background:#273b59;outline:2px solid #4ac8ef}
          .rr-emoji-item img{flex:0 0 40px;width:40px;height:40px;object-fit:contain}
          .rr-emoji-glyph{display:grid;flex:0 0 40px;width:40px;height:40px;place-items:center;font-size:30px;line-height:1}
          .rr-emoji-empty{padding:10px;color:#c4d0df}
          .rr-option-controls{display:flex;align-items:center;gap:10px;margin-top:10px}
          .rr-option-count{color:var(--ui-muted,#9fb0c8)}
          .rr-warn{padding:10px 12px;border-radius:8px;border:1px solid #c9a227;background:#c9a2271f;margin:10px 0}
          .rr-bad{padding:10px 12px;border-radius:8px;border:1px solid #c0525a;background:#c0525a1f;margin:8px 0}
          .rr-panel-head{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;justify-content:space-between}
          .rr-tags{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
          .rr-tag{padding:2px 8px;border-radius:999px;border:1px solid var(--ui-border,#3a4a63);font-size:.85em}
          .rr-choice-list{list-style:none;padding:0;margin:8px 0;display:grid;gap:4px}
          .rr-choice-list li{display:flex;gap:8px;align-items:center}
          .rr-choice-list img{width:22px;height:22px;object-fit:contain}
          .rr-choice-problem{color:#ff9aa1;font-weight:600}
          html.sdac-light .rr-choice-problem{color:#a3252f}
          .rr-actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
          .rr-actions form{margin:0}
          @media(max-width:700px){.rr-grid{grid-template-columns:1fr}}
          @media(max-width:620px){.rr-option{grid-template-columns:28px 1fr}.rr-option>select,.rr-option .rr-remove{grid-column:2}.rr-option-label-wrap{grid-column:2}}
        </style>
        <form method="get" action="{{ url_for('reaction_roles.manage') }}" class="rr-grid">
          <input type="hidden" name="key" value="{{ admin_key }}">
          <label>Server<select name="guild_id" onchange="this.form.submit()">{% for item in guild_options %}<option value="{{ item.id }}" {% if item.id|string == guild_id|string %}selected{% endif %}>{{ item.name }}</option>{% endfor %}</select></label>
        </form>
        {% if blocked_roles %}<div class="rr-warn"><strong>{{ blocked_roles }} role{{ '' if blocked_roles == 1 else 's' }} can't be given yet</strong> because {{ 'it is' if blocked_roles == 1 else 'they are' }} above Sana's role. In Discord, open Server Settings → Roles and drag Sana's role higher. Those roles are greyed out below.</div>{% endif %}

        <form method="post" action="{{ url_for('reaction_roles.manage') }}" class="rr-card" id="rr-form">
          <h2>{{ 'Edit “' ~ edit_panel.title ~ '”' if edit_panel else 'Make a new role panel' }}</h2>
          <p class="rr-sub">Sana posts a message members can use to give themselves roles, like colour roles, pings or pronouns.</p>
          <input type="hidden" name="key" value="{{ admin_key }}"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="guild_id" value="{{ guild_id }}">
          {% if edit_panel %}<input type="hidden" name="action" value="edit"><input type="hidden" name="message_id" value="{{ edit_panel.message_id }}">{% endif %}
          <div class="rr-grid">
            <label>Post in<select name="channel_id" required {% if edit_panel %}disabled{% endif %}>{% for channel in channels %}<option value="{{ channel.id }}" {% if edit_panel and edit_panel.channel_id|string == channel.id|string %}selected{% endif %}>#{{ channel.name }}</option>{% endfor %}</select>{% if edit_panel %}<input type="hidden" name="channel_id" value="{{ edit_panel.channel_id }}">{% endif %}</label>
            <label>Title<input name="title" maxlength="100" required placeholder="Pick your roles" value="{{ edit_panel.title if edit_panel else '' }}"></label>
            <label class="rr-wide">Message (optional)<textarea name="description" maxlength="500" rows="2" placeholder="Tell members what these roles are for.">{{ edit_panel.description if edit_panel else '' }}</textarea></label>
          </div>

          <h3>How members pick</h3>
          <div class="rr-cards">
            {% set current_display = edit_panel.display_mode if edit_panel else 'buttons' %}
            <label><input type="radio" name="display_mode" value="buttons" {% if current_display == 'buttons' %}checked{% endif %}><span><strong>Buttons</strong><small>Easiest. Sana privately tells them what changed.</small></span></label>
            <label><input type="radio" name="display_mode" value="dropdown" {% if current_display == 'dropdown' %}checked{% endif %}><span><strong>Dropdown menu</strong><small>Tidy for long lists of roles.</small></span></label>
            <label><input type="radio" name="display_mode" value="reactions" {% if current_display == 'reactions' %}checked{% endif %}><span><strong>Emoji reactions</strong><small>The classic way: react to get a role.</small></span></label>
          </div>
          <h3>How many roles</h3>
          <div class="rr-cards">
            {% set current_mode = edit_panel.mode if edit_panel else 'multi' %}
            <label><input type="radio" name="mode" value="multi" {% if current_mode == 'multi' %}checked{% endif %}><span><strong>As many as they like</strong><small>Good for pings and interests.</small></span></label>
            <label><input type="radio" name="mode" value="single" {% if current_mode == 'single' %}checked{% endif %}><span><strong>Just one</strong><small>Picking another swaps it. Good for colours.</small></span></label>
          </div>

          <h3>Choices</h3>
          <p class="rr-sub">{{ helper_text|e }} <span id="rr-emoji-hint"></span> {% if emoji_error %}Couldn't load this server's own emojis, so only the standard ones are listed.{% elif server_emoji_count %}This server's own emojis are at the top of the list.{% endif %}</p>
          <div class="rr-options" id="rr-options"></div>
          <template id="rr-option-template"><div class="rr-option"><span class="rr-option-num"></span><div class="rr-emoji-fields"><button class="rr-emoji-trigger" type="button" aria-expanded="false"><span class="rr-emoji-trigger-label">Choose emoji</span><img alt="" width="28" height="28" hidden></button><input type="hidden" name="server_emoji___INDEX__"><input class="rr-emoji-unicode" name="unicode_emoji___INDEX__" placeholder="or paste an emoji 😀" aria-label="Emoji for choice __INDEX__"></div><select name="role___INDEX__" aria-label="Role for choice __INDEX__"><option value="">Choose the role it gives</option>{% for role in roles %}<option value="{{ role.id }}" {% if role.problem %}disabled{% endif %}>{{ role.name }}{% if role.problem %} ({{ role.problem }}){% endif %}</option>{% endfor %}</select><button type="button" class="rr-remove" aria-label="Remove this choice">Remove</button><label class="rr-option-label-wrap" hidden>Text on the button or menu (optional)<input class="rr-option-label" name="label___INDEX__" maxlength="100" placeholder="Uses the role name if left empty"></label></div></template>
          <div class="rr-option-controls"><button type="button" id="rr-add-option">+ Add a choice</button><span class="rr-option-count" id="rr-option-count"></span></div>
          <div id="rr-emoji-menu" class="rr-emoji-menu" role="listbox" aria-label="Emojis" hidden></div>
          <p class="rr-actions"><button type="submit">{{ 'Save and update in Discord' if edit_panel else 'Post the panel' }}</button>{% if edit_panel %}<a href="{{ url_for('reaction_roles.manage', key=admin_key, guild_id=guild_id) }}">Cancel</a>{% endif %}</p>
        </form>
        <script type="application/json" id="rr-server-emojis">{{ emojis|tojson }}</script>
        <script type="application/json" id="rr-edit-options">{{ edit_options|tojson }}</script>
        <script>
        (() => {
          const data = JSON.parse(document.getElementById("rr-server-emojis").textContent || "[]");
          const menu = document.getElementById("rr-emoji-menu");
          const options = document.getElementById("rr-options");
          const optionTemplate = document.getElementById("rr-option-template");
          const addOptionButton = document.getElementById("rr-add-option");
          const optionCount = document.getElementById("rr-option-count");
          const maxOptions = {{ max_options }};
          const editOptions = JSON.parse(document.getElementById("rr-edit-options").textContent || "[]");
          const displayRadios = [...document.querySelectorAll('input[name="display_mode"]')];
          const displayValue = () => (displayRadios.find((radio) => radio.checked) || {}).value || "buttons";
          const emojiHint = document.getElementById("rr-emoji-hint");
          // Buttons and menus work without emojis; reactions can't.
          const checkEmojis = () => {
            const needed = displayValue() === "reactions";
            emojiHint.textContent = needed
              ? "Every choice needs an emoji, because members react with it."
              : "Emojis are optional.";
            [...options.children].forEach((row) => {
              const typed = row.querySelector(".rr-emoji-unicode");
              const chosen = typed.value.trim() || row.querySelector('.rr-emoji-fields input[type="hidden"]').value;
              const role = row.querySelector('select[name^="role_"]').value;
              typed.setCustomValidity(needed && role && !chosen
                ? "Add an emoji, or use Buttons or Dropdown menu to leave it out." : "");
              if (!chosen) row.querySelector(".rr-emoji-trigger-label").textContent = needed ? "Choose emoji" : "Choose emoji (optional)";
            });
          };
          const updateLabelVisibility = () => {
            const show = displayValue() !== "reactions";
            options.querySelectorAll(".rr-option-label-wrap").forEach((field) => { field.hidden = !show; });
            checkEmojis();
          };
          const refresh = () => {
            const rows = [...options.children];
            rows.forEach((row, index) => { row.querySelector(".rr-option-num").textContent = String(index + 1); });
            optionCount.textContent = `${rows.length} of ${maxOptions} choices`;
            addOptionButton.disabled = rows.length >= maxOptions;
            rows.forEach((row) => { row.querySelector(".rr-remove").hidden = rows.length === 1; });
            checkEmojis();
          };
          let activeTrigger = null;
          let emojiButtons = [];
          const closeMenu = () => {
            menu.hidden = true;
            if (activeTrigger) activeTrigger.setAttribute("aria-expanded", "false");
            activeTrigger = null;
          };
          const setTrigger = (trigger, emoji, fallback) => {
            trigger.querySelector(".rr-emoji-trigger-label").textContent = emoji
              ? (emoji.image_url ? emoji.label : `${emoji.value} ${emoji.label}`)
              : (fallback || "Choose emoji");
            const preview = trigger.querySelector("img");
            if (emoji && emoji.image_url) {
              preview.src = emoji.image_url;
              preview.alt = emoji.label;
              preview.hidden = false;
            } else {
              preview.removeAttribute("src");
              preview.alt = "";
              preview.hidden = true;
            }
          };
          const filterEmojis = (query) => {
            const value = query.trim().toLocaleLowerCase();
            let visible = 0;
            for (const button of emojiButtons) {
              const matches = !value || button.dataset.search.includes(value);
              button.hidden = !matches;
              if (matches) visible += 1;
            }
            for (const section of menu.querySelectorAll(".rr-emoji-section")) {
              const matches = [...section.querySelectorAll(".rr-emoji-item")].some((button) => !button.hidden);
              section.hidden = !matches;
              if (value && matches) section.open = true;
            }
            const empty = menu.querySelector(".rr-emoji-empty");
            if (empty) empty.hidden = visible !== 0;
          };
          const openMenu = (trigger) => {
            activeTrigger = trigger;
            trigger.setAttribute("aria-expanded", "true");
            menu.replaceChildren();
            const search = document.createElement("input");
            search.className = "rr-emoji-search";
            search.type = "search";
            search.placeholder = "Search emojis";
            search.setAttribute("aria-label", "Search emojis");
            menu.appendChild(search);
            const chosenFields = trigger.closest(".rr-emoji-fields");
            if (chosenFields.querySelector('input[type="hidden"]').value || chosenFields.querySelector(".rr-emoji-unicode").value) {
              const clear = document.createElement("button");
              clear.className = "rr-emoji-item";
              clear.type = "button";
              clear.textContent = "✕ Remove this emoji";
              clear.addEventListener("click", () => {
                chosenFields.querySelector('input[type="hidden"]').value = "";
                chosenFields.querySelector(".rr-emoji-unicode").value = "";
                setTrigger(trigger, null);
                closeMenu();
                checkEmojis();
                trigger.focus();
              });
              menu.appendChild(clear);
            }
            const list = document.createElement("div");
            list.className = "rr-emoji-list";
            menu.appendChild(list);
            emojiButtons = [];
            const sections = new Map();
            for (const emoji of data) {
              const sectionName = emoji.kind === "server" ? "This server's emojis" : "Standard emojis";
              let section = sections.get(sectionName);
              if (!section) {
                section = document.createElement("details");
                section.className = "rr-emoji-section";
                section.open = true;
                const summary = document.createElement("summary");
                summary.textContent = sectionName;
                const items = document.createElement("div");
                items.className = "rr-emoji-section-items";
                section.append(summary, items);
                list.appendChild(section);
                sections.set(sectionName, section);
              }
              const button = document.createElement("button");
              button.className = "rr-emoji-item";
              button.type = "button";
              button.setAttribute("role", "option");
              button.dataset.search = `${emoji.label} ${emoji.value}`.toLocaleLowerCase();
              const icon = document.createElement(emoji.image_url ? "img" : "span");
              if (emoji.image_url) {
                icon.src = emoji.image_url;
                icon.alt = emoji.label;
                icon.loading = "lazy";
              } else {
                icon.className = "rr-emoji-glyph";
                icon.textContent = emoji.value;
                icon.setAttribute("aria-hidden", "true");
              }
              const label = document.createElement("span");
              label.textContent = emoji.image_url ? emoji.label : `${emoji.value} ${emoji.label}`;
              button.append(icon, label);
              button.addEventListener("click", () => {
                const fields = activeTrigger.closest(".rr-emoji-fields");
                fields.querySelector('input[type="hidden"]').value = emoji.value;
                fields.querySelector(".rr-emoji-unicode").value = "";
                setTrigger(activeTrigger, emoji);
                closeMenu();
                checkEmojis();
              });
              section.querySelector(".rr-emoji-section-items").appendChild(button);
              emojiButtons.push(button);
            }
            const empty = document.createElement("div");
            empty.className = "rr-emoji-empty";
            empty.textContent = "No matching emojis.";
            empty.hidden = data.length > 0;
            list.appendChild(empty);
            search.addEventListener("input", () => filterEmojis(search.value));
            const bounds = trigger.getBoundingClientRect();
            const width = Math.min(360, window.innerWidth - 24);
            menu.style.left = `${Math.max(12, Math.min(bounds.left, window.innerWidth - width - 12))}px`;
            menu.hidden = false;
            const menuHeight = menu.getBoundingClientRect().height;
            menu.style.top = `${Math.max(12, Math.min(bounds.bottom + 4, window.innerHeight - menuHeight - 12))}px`;
            // Focusing the search field must not scroll the page: a scroll event
            // would otherwise close this fixed-position picker immediately.
            search.focus({ preventScroll: true });
          };
          const usedIndexes = () => new Set([...options.querySelectorAll('select[name^="role_"]')].map((select) => select.name.slice(5)));
          const addOption = () => {
            if (options.children.length >= maxOptions) return null;
            const used = usedIndexes();
            let index = 1;
            while (used.has(String(index))) index += 1;
            const fragment = optionTemplate.content.cloneNode(true);
            const row = fragment.querySelector(".rr-option");
            for (const field of row.querySelectorAll("[name], [aria-label]")) {
              if (field.name) field.name = field.name.replace("__INDEX__", String(index));
              const ariaLabel = field.getAttribute("aria-label");
              if (ariaLabel) field.setAttribute("aria-label", ariaLabel.replace("__INDEX__", String(index)));
            }
            options.appendChild(fragment);
            const trigger = row.querySelector(".rr-emoji-trigger");
            trigger.addEventListener("click", () => {
              if (activeTrigger === trigger && !menu.hidden) closeMenu();
              else openMenu(trigger);
            });
            row.querySelector(".rr-emoji-unicode").addEventListener("input", () => {
              row.querySelector('.rr-emoji-fields input[type="hidden"]').value = "";
              setTrigger(trigger, null);
              checkEmojis();
            });
            row.querySelector('select[name^="role_"]').addEventListener("change", checkEmojis);
            row.querySelector(".rr-remove").addEventListener("click", () => {
              closeMenu();
              row.remove();
              refresh();
            });
            row.querySelector(".rr-option-label-wrap").hidden = displayValue() === "reactions";
            refresh();
            return row;
          };
          addOptionButton.addEventListener("click", () => {
            const row = addOption();
            if (row) row.querySelector(".rr-emoji-trigger").focus();
          });
          displayRadios.forEach((radio) => radio.addEventListener("change", updateLabelVisibility));
          if (editOptions.length) {
            editOptions.forEach((option) => {
              const row = addOption();
              if (!row) return;
              const customEmoji = /^<a?:[A-Za-z0-9_]{2,32}:\d{15,22}>$/.test(option.emoji);
              const fields = row.querySelector(".rr-emoji-fields");
              fields.querySelector('input[type="hidden"]').value = customEmoji ? option.emoji : "";
              fields.querySelector(".rr-emoji-unicode").value = customEmoji ? "" : option.emoji;
              const emoji = data.find((item) => item.value === option.emoji);
              setTrigger(fields.querySelector(".rr-emoji-trigger"), emoji, option.emoji);
              row.querySelector('select[name^="role_"]').value = option.role_id;
              row.querySelector(".rr-option-label").value = option.label || "";
            });
          } else {
            addOption();
            addOption();
          }
          updateLabelVisibility();
          refresh();
          document.addEventListener("click", (event) => {
            if (menu.hidden || menu.contains(event.target)) return;
            if (event.target instanceof Element && event.target.closest(".rr-emoji-trigger")) return;
            closeMenu();
          });
          document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !menu.hidden) closeMenu();
          });
          window.addEventListener("resize", closeMenu);
          window.addEventListener("scroll", (event) => {
            if (event.target instanceof Node && menu.contains(event.target)) return;
            closeMenu();
          }, true);
        })();
        </script>

        <h2>Your panels</h2>
        {% if panels %}{% for panel in panels %}
        <div class="rr-card">
          <div class="rr-panel-head"><h3>{{ panel.title }}</h3><span class="rr-sub">{% if panel.channel_name %}in #{{ panel.channel_name }}{% else %}channel no longer exists{% endif %}</span></div>
          <div class="rr-tags"><span class="rr-tag">{{ panel.display_label }}</span><span class="rr-tag">{{ panel.mode_label }}</span><span class="rr-tag">{{ panel.choices|length }} choice{{ '' if panel.choices|length == 1 else 's' }}</span></div>
          {% if panel.message_missing %}<div class="rr-bad"><strong>The Discord message was deleted,</strong> so members can't use this panel. Post it again to bring it back with the same choices.</div>{% endif %}
          <ul class="rr-choice-list">{% for choice in panel.choices %}<li>{% if choice.image_url %}<img src="{{ choice.image_url }}" alt="">{% elif choice.emoji %}<span>{{ choice.emoji }}</span>{% endif %}<span>{{ choice.role_name }}{% if choice.label and choice.label != choice.role_name %} <span class="rr-sub">shown as “{{ choice.label }}”</span>{% endif %}</span>{% if choice.problem %}<span class="rr-choice-problem">⚠ can't be given: {{ 'role was deleted' if choice.problem == 'deleted' else choice.problem }}</span>{% endif %}</li>{% endfor %}</ul>
          <div class="rr-actions">
            {% if panel.message_missing %}
            <form method="post" action="{{ url_for('reaction_roles.manage') }}"><input type="hidden" name="key" value="{{ admin_key }}"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="guild_id" value="{{ guild_id }}"><input type="hidden" name="action" value="repost"><input type="hidden" name="message_id" value="{{ panel.message_id }}"><button type="submit">Post it again</button></form>
            {% else %}
            <a href="https://discord.com/channels/{{ guild_id }}/{{ panel.channel_id }}/{{ panel.message_id }}" target="_blank" rel="noopener">Open in Discord</a>
            <a href="{{ url_for('reaction_roles.manage', key=admin_key, guild_id=guild_id, edit_message_id=panel.message_id) }}#rr-form">Edit</a>
            {% endif %}
            <form method="post" action="{{ url_for('reaction_roles.manage') }}" onsubmit="return confirm('Delete this panel and its Discord message? Members keep the roles they already have.')"><input type="hidden" name="key" value="{{ admin_key }}"><input type="hidden" name="csrf_token" value="{{ csrf_token }}"><input type="hidden" name="guild_id" value="{{ guild_id }}"><input type="hidden" name="action" value="delete"><input type="hidden" name="message_id" value="{{ panel.message_id }}"><button type="submit">Delete</button></form>
          </div>
        </div>
        {% endfor %}{% else %}<p>No panels in this server yet. Make one above.</p>{% endif %}
        <p class="rr-sub">Sana needs Manage Roles, View Channel, Send Messages and Read Message History in the panel's channel. Emoji panels also need Add Reactions, and Manage Messages lets “Just one” panels tidy up old reactions. Sana's role must be above every role on a panel.</p>
        """
        return deps["admin_tool_shell"](
            "Reaction Roles", "Let members pick their own roles.", body,
            guild_options=options, guild_id=guild_id, channels=channels, roles=roles,
            panels=panels, emojis=emojis, emoji_error=emoji_error,
            server_emoji_count=server_emoji_count, edit_panel=edit_panel,
            edit_options=edit_options, blocked_roles=blocked_roles,
            helper_text=helper_text, max_options=MAX_OPTIONS,
        )

    return bp
