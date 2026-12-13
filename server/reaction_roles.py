"""Sana reaction-role persistence and Discord reaction event handling."""

import re

import discord

from database_backend import using_postgres


CUSTOM_EMOJI_PATTERN = re.compile(r"<a?:([A-Za-z0-9_]{2,32}):(\d{15,22})>")


def canonical_reaction_role_emoji(emoji):
    """Return one stable key for Unicode and custom Discord reaction emojis."""
    if hasattr(emoji, "id") and getattr(emoji, "id", None):
        return f"{emoji.name}:{emoji.id}"
    value = str(emoji or "").strip()
    custom = CUSTOM_EMOJI_PATTERN.fullmatch(value)
    if custom:
        return f"{custom.group(1)}:{custom.group(2)}"
    return value


def _table_columns(connection, table):
    if using_postgres():
        rows = connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?",
            (table,),
        ).fetchall()
        return {row[0] for row in rows}
    return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}


def ensure_reaction_role_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reaction_role_panels (
            message_id TEXT PRIMARY KEY,
            guild_id TEXT NOT NULL,
            channel_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            mode TEXT NOT NULL DEFAULT 'multi',
            display_mode TEXT NOT NULL DEFAULT 'reactions',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT ''
        )
    """)
    if "display_mode" not in _table_columns(connection, "reaction_role_panels"):
        connection.execute(
            "ALTER TABLE reaction_role_panels ADD COLUMN display_mode TEXT NOT NULL DEFAULT 'reactions'"
        )
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reaction_role_options (
            message_id TEXT NOT NULL,
            emoji TEXT NOT NULL,
            role_id TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (message_id, emoji),
            FOREIGN KEY (message_id) REFERENCES reaction_role_panels(message_id)
                ON DELETE CASCADE
        )
    """)
    existing = _table_columns(connection, "reaction_role_options")
    if "label" not in existing:
        connection.execute(
            "ALTER TABLE reaction_role_options ADD COLUMN label TEXT NOT NULL DEFAULT ''"
        )
    if "position" not in existing:
        connection.execute(
            "ALTER TABLE reaction_role_options ADD COLUMN position INTEGER NOT NULL DEFAULT 0"
        )


def _role_list(roles):
    return ", ".join(f"**{role.name}**" for role in roles)


def describe_role_changes(added, removed):
    """Plain sentence telling a member exactly what changed."""
    parts = []
    if added:
        parts.append(f"You now have {_role_list(added)}.")
    if removed:
        parts.append(f"Removed {_role_list(removed)}.")
    return " ".join(parts) or "No change: your roles were already like that."


async def apply_component_role_selection(interaction, selected_role_ids, database):
    """Apply or toggle roles selected through a panel's buttons or dropdown."""
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message("Use this role panel inside its server.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    message_id = str(interaction.message.id)
    with database() as connection:
        ensure_reaction_role_schema(connection)
        panel = connection.execute(
            "SELECT guild_id, mode FROM reaction_role_panels "
            "WHERE message_id = ? AND enabled = 1", (message_id,),
        ).fetchone()
        allowed = {
            str(row["role_id"])
            for row in connection.execute(
                "SELECT role_id FROM reaction_role_options WHERE message_id = ?", (message_id,),
            ).fetchall()
        }
    if not panel or str(panel["guild_id"]) != str(interaction.guild.id):
        await interaction.followup.send(
            "This role panel isn't active any more. Ask a moderator to set it up again.", ephemeral=True,
        )
        return
    requested = list(dict.fromkeys(str(value) for value in selected_role_ids if str(value) in allowed))
    if not requested:
        await interaction.followup.send(
            "That choice isn't on this panel any more. Ask a moderator to update it.", ephemeral=True,
        )
        return
    member = interaction.user
    bot_member = interaction.guild.me
    if not bot_member or not bot_member.guild_permissions.manage_roles:
        await interaction.followup.send(
            "Sana can't give roles here yet: she needs the Manage Roles permission. Let a moderator know.",
            ephemeral=True,
        )
        return
    roles = [interaction.guild.get_role(int(role_id)) for role_id in allowed]
    roles = [role for role in roles if role and not role.managed and role < bot_member.top_role]
    requested_roles = [interaction.guild.get_role(int(role_id)) for role_id in requested]
    broken = [role for role in requested_roles if not role or role.managed or role >= bot_member.top_role]
    if broken:
        if any(role is None for role in broken):
            text = "That role was deleted. Ask a moderator to update this panel."
        else:
            text = (
                f"Sana can't give {_role_list(broken)} because it's above her own role. "
                "A moderator needs to move Sana's role higher in Server Settings → Roles."
            )
        await interaction.followup.send(text, ephemeral=True)
        return
    to_add, to_remove = [], []
    if panel["mode"] == "single":
        selected = requested_roles[0]
        if selected in member.roles:
            to_remove.append(selected)
        else:
            to_add.append(selected)
        to_remove.extend(role for role in roles if role != selected and role in member.roles)
    else:
        for role in requested_roles:
            (to_remove if role in member.roles else to_add).append(role)
    try:
        if to_remove:
            await member.remove_roles(*to_remove, reason="Role panel choice")
        if to_add:
            await member.add_roles(*to_add, reason="Role panel choice")
    except discord.Forbidden:
        await interaction.followup.send(
            "Discord didn't let Sana change your roles. A moderator should check that Sana's role is above these roles.",
            ephemeral=True,
        )
        return
    except discord.HTTPException:
        await interaction.followup.send("Discord had a hiccup. Please try again in a moment.", ephemeral=True)
        return
    text = describe_role_changes(to_add, to_remove)
    if to_remove and not to_add:
        text += " Choose it again any time to get it back."
    await interaction.followup.send(text, ephemeral=True)


async def _clear_other_reactions(guild, payload, keep_emoji, options):
    """In one-choice panels, take back the member's other reactions so the panel shows their real pick."""
    channel = guild.get_channel_or_thread(payload.channel_id)
    me = guild.me
    if channel is None or me is None:
        return
    if not channel.permissions_for(me).manage_messages:
        return
    message = channel.get_partial_message(payload.message_id)
    member = discord.Object(id=payload.user_id)
    for other in options:
        key = str(other["emoji"])
        if key == keep_emoji:
            continue
        try:
            await message.remove_reaction(key, member)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            continue


async def handle_reaction_role_event(payload, bot, database, remove=False):
    """Apply a configured role when a member adds/removes a panel reaction."""
    if not payload.guild_id or (bot.user and payload.user_id == bot.user.id):
        return
    emoji = canonical_reaction_role_emoji(payload.emoji)
    with database() as connection:
        ensure_reaction_role_schema(connection)
        panel = connection.execute(
            "SELECT guild_id, mode FROM reaction_role_panels "
            "WHERE message_id = ? AND enabled = 1",
            (str(payload.message_id),),
        ).fetchone()
        if not panel or str(panel["guild_id"]) != str(payload.guild_id):
            return
        option = connection.execute(
            "SELECT role_id FROM reaction_role_options "
            "WHERE message_id = ? AND emoji = ?",
            (str(payload.message_id), emoji),
        ).fetchone()
        if not option:
            return
        options = connection.execute(
            "SELECT emoji, role_id FROM reaction_role_options WHERE message_id = ?",
            (str(payload.message_id),),
        ).fetchall() if panel["mode"] == "single" and not remove else []

    guild = bot.get_guild(int(payload.guild_id))
    if not guild:
        return
    member = getattr(payload, "member", None) or guild.get_member(payload.user_id)
    if member is None:
        try:
            member = await guild.fetch_member(payload.user_id)
        except Exception as error:
            print(f"Reaction role could not resolve member {payload.user_id}: {error}", flush=True)
            return
    if getattr(member, "bot", False):
        return
    bot_member = guild.me
    if not bot_member or not bot_member.guild_permissions.manage_roles:
        print(f"Reaction roles need Manage Roles in guild {guild.id}.", flush=True)
        return
    role = guild.get_role(int(option["role_id"]))
    if not role or role.managed or role >= bot_member.top_role:
        print(f"Reaction role target is unavailable or above Sana in guild {guild.id}.", flush=True)
        return
    try:
        if remove:
            if role in member.roles:
                await member.remove_roles(role, reason="Reaction role removed")
            return
        if options:
            others = [
                guild.get_role(int(other["role_id"])) for other in options
                if str(other["role_id"]) != str(role.id)
            ]
            others = [
                item for item in others
                if item and item in member.roles and not item.managed and item < bot_member.top_role
            ]
            if others:
                await member.remove_roles(*others, reason="One-choice reaction role changed")
        if role not in member.roles:
            await member.add_roles(role, reason="Reaction role selected")
    except Exception as error:
        print(f"Could not apply reaction role in guild {guild.id}: {error}", flush=True)
        return
    if options:
        await _clear_other_reactions(guild, payload, emoji, options)
