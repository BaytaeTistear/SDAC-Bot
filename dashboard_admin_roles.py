"""Shared dashboard role constants and pure role helpers.

Where roles are stored (since 4.5.4):

- dashboard_user_server_access: one row per account and server, holding that
  account's role on that server. This is the only place server roles live.
- dashboard_bot_owners: accounts with Full Site Access. The row marked
  "primary" is the protected main owner (created by the installer, or with
  scripts/reset_admin_login.py --primary-owner).
- dashboard_admin_users.role is only a summary for lists and sorting: the
  account's highest role anywhere ("bot_owner" with Full Site Access). It is
  recalculated with summary_role() whenever access changes and is never used
  to grant access on its own.
"""

ROLE_LEVELS = {
    "not_added": -1,
    "user": 0,
    "trusted": 1,
    "moderator": 2,
    "admin": 3,
    "owner": 4,
    "bot_owner": 5,
}

ROLE_LABELS = {
    "not_added": "Not Added",
    "user": "User",
    "trusted": "Trusted User",
    "moderator": "Moderator",
    "admin": "Admin",
    "owner": "Server Owner",
    "bot_owner": "Full Site Access",
}

# Roles an account can hold on one server. Full Site Access is not a server
# role: it is a flag on the account (a dashboard_bot_owners row).
SERVER_ROLES = ("user", "trusted", "moderator", "admin", "owner")

PRIMARY_OWNER_SOURCE = "primary"


def normalize_role(role):
    key = str(role or "").strip().casefold().replace("-", "_")
    if key in {"notadded", "not added", "not_added", "none", "unverified"}:
        key = "not_added"
    if key in {"server_owner", "server owner"}:
        key = "owner"
    if key in {"botowner", "bot owner", "global_owner", "global owner"}:
        key = "bot_owner"
    return key if key in ROLE_LEVELS else "user"


def normalize_server_role(role):
    """A role that can be stored for one server ("not_added" means remove)."""
    role = normalize_role(role)
    if role == "bot_owner":
        return "owner"
    return role


def role_at_least(role, required_role):
    return ROLE_LEVELS[normalize_role(role)] >= ROLE_LEVELS[normalize_role(required_role)]


def highest_role(roles, default="user"):
    best = normalize_role(default)
    for role in roles:
        role = normalize_role(role)
        if ROLE_LEVELS[role] > ROLE_LEVELS[best]:
            best = role
    return best


def summary_role(has_site_access, server_roles, current_role=""):
    """The value kept in dashboard_admin_users.role for an account."""
    if has_site_access:
        return "bot_owner"
    server_roles = [normalize_server_role(role) for role in server_roles]
    server_roles = [role for role in server_roles if role != "not_added"]
    if server_roles:
        return highest_role(server_roles)
    return "not_added" if normalize_role(current_role) == "not_added" else "user"


def server_role_choices(actor_role, target_role, is_self=False):
    """Server roles (plus "not_added" to remove) that an actor holding
    `actor_role` on a server may give an account that holds `target_role`
    there. Empty when the actor may not change that account's role."""
    actor_level = ROLE_LEVELS[normalize_role(actor_role)]
    target_level = ROLE_LEVELS[normalize_role(target_role)]
    if actor_level < ROLE_LEVELS["admin"]:
        return []
    is_owner_level = actor_level >= ROLE_LEVELS["owner"]
    if is_self and not is_owner_level:
        return []
    if not is_owner_level and target_level >= actor_level:
        return []
    choices = ["not_added"]
    for role in SERVER_ROLES:
        if role in {"admin", "owner"} and not is_owner_level:
            continue
        choices.append(role)
    return choices
