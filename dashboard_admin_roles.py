"""Shared dashboard role constants and pure role helpers."""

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

# The site owner is no longer a built-in username. Owners are the accounts in
# dashboard_bot_owners; the one marked "primary" is the protected main owner
# (created by the installer, or with scripts/reset_admin_login.py --primary-owner).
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


def role_at_least(role, required_role):
    return ROLE_LEVELS[normalize_role(role)] >= ROLE_LEVELS[normalize_role(required_role)]
