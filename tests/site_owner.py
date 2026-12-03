"""Test helper: a real site owner account.

Sana no longer treats a built-in username as the owner, and signed-in sessions
are checked against the database on every page load, so tests that sign in as
an owner need that account to exist.
"""

SITE_OWNER_SQL = (
    """
    INSERT INTO dashboard_admin_users (
        username, password_hash, role, disabled, created_at, updated_at, guild_ids_json
    )
    VALUES (?, 'test-only', 'bot_owner', 0, '2026-01-01T00:00:00+00:00',
            '2026-01-01T00:00:00+00:00', '[]')
    ON CONFLICT(username) DO UPDATE SET role = 'bot_owner', disabled = 0
    """,
    """
    INSERT INTO dashboard_bot_owners (username, source, created_at, updated_at)
    VALUES (?, 'primary', '', '')
    ON CONFLICT(username) DO UPDATE SET source = 'primary'
    """,
)


def ensure_site_owner(dashboard, username="baytae"):
    with dashboard.database() as connection:
        for statement in SITE_OWNER_SQL:
            connection.execute(statement, (username,))
    return username
