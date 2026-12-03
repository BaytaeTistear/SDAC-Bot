"""Forgot-password flow for dashboard accounts and admin logins.

A user enters their username or email at /account/forgot-password. If an active
account with an email on file matches, Sana emails a single-use link that expires
after RESET_TOKEN_MINUTES. Only a SHA-256 hash of the token is stored. The page
always shows the same message, so it cannot be used to find out which usernames
or emails have accounts.

Resetting the password also marks the email as verified (the user proved they
read it) and signs out every other browser that was logged in to that account.
"""

import hashlib
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from flask import Blueprint, redirect, render_template_string, request, session, url_for

RESET_TOKEN_MINUTES = 30
MIN_PASSWORD_LENGTH = 10
MAX_EMAILS_PER_ACCOUNT_PER_HOUR = 3
MAX_REQUESTS_PER_ADDRESS = 5
ADDRESS_WINDOW_SECONDS = 15 * 60
SESSION_STAMP_KEY = "sdac_password_stamp"
# Send in the background so the page answers equally fast whether or not an
# account matched (a slow reply would reveal that an email was sent).
SEND_IN_BACKGROUND = True

NEUTRAL_NOTICE = (
    "If an account with an email on file matches, a password reset link is on its way. "
    "Check your inbox and spam folder. The link expires in 30 minutes."
)

REQUEST_ATTEMPTS = {}


def ensure_password_reset_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            token_hash TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            email TEXT NOT NULL,
            requested_ip TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_password_reset_tokens_user
        ON password_reset_tokens (username, created_at)
    """)
    columns = {
        row[1]
        for row in connection.execute("PRAGMA table_info(dashboard_admin_users)").fetchall()
    }
    if columns and "password_changed_at" not in columns:
        connection.execute(
            "ALTER TABLE dashboard_admin_users ADD COLUMN password_changed_at TEXT NOT NULL DEFAULT ''"
        )


def hash_token(token):
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def utc_now():
    return datetime.now(timezone.utc)


def find_account(connection, identifier):
    value = str(identifier or "").strip().casefold()
    if not value:
        return None
    return connection.execute("""
        SELECT username, email, disabled
        FROM dashboard_admin_users
        WHERE username = ? OR lower(COALESCE(email, '')) = ?
        LIMIT 1
    """, (value, value)).fetchone()


def create_reset_token(connection, username, email, requested_ip="", now=None):
    """Store a new token for username and return the plain token, or None when
    the account already had MAX_EMAILS_PER_ACCOUNT_PER_HOUR links this hour."""
    now = now or utc_now()
    hour_ago = (now - timedelta(hours=1)).isoformat()
    recent = connection.execute(
        "SELECT COUNT(*) FROM password_reset_tokens WHERE username = ? AND created_at >= ?",
        (username, hour_ago),
    ).fetchone()[0]
    if recent >= MAX_EMAILS_PER_ACCOUNT_PER_HOUR:
        return None
    connection.execute(
        "UPDATE password_reset_tokens SET used_at = ? WHERE username = ? AND used_at = ''",
        ("superseded:" + now.isoformat(), username),
    )
    connection.execute(
        "DELETE FROM password_reset_tokens WHERE expires_at < ?",
        ((now - timedelta(days=7)).isoformat(),),
    )
    token = secrets.token_urlsafe(32)
    connection.execute("""
        INSERT INTO password_reset_tokens (
            token_hash, username, email, requested_ip, created_at, expires_at, used_at
        ) VALUES (?, ?, ?, ?, ?, ?, '')
    """, (
        hash_token(token),
        username,
        email,
        str(requested_ip or "")[:100],
        now.isoformat(),
        (now + timedelta(minutes=RESET_TOKEN_MINUTES)).isoformat(),
    ))
    return token


def valid_token_row(connection, token, now=None):
    if not token:
        return None
    now = now or utc_now()
    row = connection.execute("""
        SELECT t.token_hash, t.username, t.email
        FROM password_reset_tokens t
        JOIN dashboard_admin_users u ON u.username = t.username
        WHERE t.token_hash = ?
          AND t.used_at = ''
          AND t.expires_at >= ?
          AND COALESCE(u.disabled, 0) = 0
        LIMIT 1
    """, (hash_token(token), now.isoformat())).fetchone()
    if not row:
        return None
    current = connection.execute(
        "SELECT email FROM dashboard_admin_users WHERE username = ?",
        (row["username"],),
    ).fetchone()
    if not current or str(current["email"] or "").casefold() != str(row["email"] or "").casefold():
        return None  # email changed after the link was sent
    return row


def apply_password_reset(connection, token, password_hash, now=None):
    """Use the token to set a new password. Returns the username, or None."""
    now = now or utc_now()
    row = valid_token_row(connection, token, now)
    if not row:
        return None
    stamp = now.isoformat()
    connection.execute("""
        UPDATE dashboard_admin_users
        SET password_hash = ?, password_changed_at = ?, email_verified = 1, updated_at = ?
        WHERE username = ?
    """, (password_hash, stamp, stamp, row["username"]))
    connection.execute(
        "UPDATE password_reset_tokens SET used_at = ? WHERE username = ? AND used_at = ''",
        (stamp, row["username"]),
    )
    return row["username"]


def address_rate_limited(address, now=None):
    now = now or time.time()
    cutoff = now - ADDRESS_WINDOW_SECONDS
    attempts = [moment for moment in REQUEST_ATTEMPTS.get(address, []) if moment >= cutoff]
    limited = len(attempts) >= MAX_REQUESTS_PER_ADDRESS
    if not limited:
        attempts.append(now)
    REQUEST_ATTEMPTS[address] = attempts
    return limited


def send_reset_email(send_email, recipient, username, body):
    def deliver():
        try:
            send_email(recipient, "Reset your Sana-Chan password", body, "dashboard_user", username)
        except Exception as send_error:
            print(f"Password reset email failed for {username}: {send_error}", flush=True)

    if SEND_IN_BACKGROUND:
        threading.Thread(target=deliver, name="password-reset-email", daemon=True).start()
    else:
        deliver()


PAGE_STYLE = """
    <style>
        :root { color-scheme: dark; }
        body { background: var(--ui-bg, #101114); color: var(--ui-text, #f4f5f7); font-family: Arial, sans-serif; margin: 0; padding: 24px; }
        main { background: var(--ui-surface, #1b1d22); border: 1px solid var(--ui-border, #30333b); border-radius: 12px; margin: 60px auto; padding: 24px; width: min(100%, 440px); }
        h1 { text-align: center; }
        a { color: var(--ui-link, #7c9cff); }
        label { display: block; font-weight: bold; margin: 14px 0 6px; }
        input, button { border: 1px solid var(--ui-border, #30333b); border-radius: 7px; box-sizing: border-box; font-size: 16px; padding: 10px 12px; width: 100%; }
        button { background: var(--ui-primary, #7c9cff); color: var(--ui-on-primary, #0b1020); cursor: pointer; font-weight: bold; margin-top: 18px; }
        .notice { border: 1px solid var(--ui-border, #30333b); border-radius: 8px; margin-bottom: 16px; padding: 10px; text-align: center; }
        .error { border-color: #e45d68; }
        .muted { color: var(--ui-muted, #a8adb8); }
    </style>
"""

FORGOT_PASSWORD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Forgot Password</title>
""" + PAGE_STYLE + """
</head>
<body>
<main>
    <h1>Forgot Password</h1>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    {% if not sent %}
        <p class="muted">Enter your username or email. Sana will email a reset link to the address on file for that account.</p>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="from" value="{{ origin }}">
            <label for="identifier">Username or email</label>
            <input id="identifier" name="identifier" value="{{ identifier }}" autocomplete="username" required autofocus>
            <button type="submit">Email Me a Reset Link</button>
        </form>
        {% if not email_configured %}
            <p class="muted">Email is not set up on this server yet, so reset links cannot be sent. Ask the bot owner to reset your password.</p>
        {% endif %}
    {% endif %}
    <p><a href="{{ back_url }}">Back to login</a></p>
</main>
</body>
</html>
"""

RESET_PASSWORD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="referrer" content="no-referrer">
    <title>Choose a New Password</title>
""" + PAGE_STYLE + """
</head>
<body>
<main>
    <h1>Choose a New Password</h1>
    {% if notice %}<div class="notice {{ 'error' if error else '' }}">{{ notice }}</div>{% endif %}
    {% if valid %}
        <p class="muted">Resetting the password for <strong>{{ username }}</strong>. Other browsers signed in to this account will be signed out.</p>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <input type="hidden" name="token" value="{{ token }}">
            <input type="hidden" name="from" value="{{ origin }}">
            <label for="password">New password</label>
            <input id="password" name="password" type="password" minlength="{{ min_length }}" autocomplete="new-password" required autofocus>
            <label for="confirm_password">Confirm new password</label>
            <input id="confirm_password" name="confirm_password" type="password" minlength="{{ min_length }}" autocomplete="new-password" required>
            <button type="submit">Save New Password</button>
        </form>
    {% else %}
        <p><a href="{{ url_for('password_reset.forgot', **({'from': origin} if origin else {})) }}">Request a new reset link</a></p>
    {% endif %}
    <p><a href="{{ back_url }}">Back to login</a></p>
</main>
</body>
</html>
"""


def create_password_reset_blueprint(deps):
    """deps: ADMIN_KEY, database, get_csrf_token, require_csrf_token,
    send_email(recipient, subject, body, related_type, related_id),
    email_configured(), public_url(), generate_password_hash,
    add_admin_audit_log, remote_address()."""
    bp = Blueprint("password_reset", __name__)

    def origin_value():
        return "admin" if request.values.get("from") == "admin" else ""

    def login_url(origin, **values):
        if origin == "admin":
            return url_for("admin_login", key=deps["ADMIN_KEY"], **values)
        return url_for("account_login", **values)

    def reset_link(token, origin):
        values = {"token": token}
        if origin:
            values["from"] = origin
        base = (deps["public_url"]() or "").rstrip("/")
        if base:
            return base + url_for("password_reset.reset", **values)
        return url_for("password_reset.reset", _external=True, **values)

    def audit(connection, action, username, details):
        deps["add_admin_audit_log"](
            connection, None, action, username or "anonymous", username or "anonymous",
            "dashboard_user", username or "", details,
        )

    @bp.before_app_request
    def sign_out_after_password_change():
        username = session.get("sdac_account_username") or session.get("sdac_admin_username")
        if not username or username == "web-admin":
            return None
        try:
            with deps["database"]() as connection:
                row = connection.execute(
                    "SELECT password_changed_at FROM dashboard_admin_users WHERE username = ?",
                    (str(username).casefold(),),
                ).fetchone()
        except Exception:
            return None
        if not row:
            return None
        current = row["password_changed_at"] or ""
        stamp = session.get(SESSION_STAMP_KEY)
        if stamp is None:
            session[SESSION_STAMP_KEY] = current
            return None
        if stamp != current:
            session.clear()
            return redirect(url_for(
                "account_login",
                notice="Your password was changed. Please log in again.",
                error=1,
            ))
        return None

    @bp.route("/account/forgot-password", methods=["GET", "POST"])
    def forgot():
        origin = origin_value()
        identifier = request.values.get("identifier", "").strip()[:254]
        notice = ""
        error = False
        sent = False
        if request.method == "POST":
            deps["require_csrf_token"]()
            if not deps["email_configured"]():
                notice = "Email is not set up on this server, so a reset link cannot be sent."
                error = True
            elif address_rate_limited(deps["remote_address"]()):
                notice = "Too many reset requests from this network. Try again in 15 minutes."
                error = True
            else:
                token = None
                account = None
                with deps["database"]() as connection:
                    account = find_account(connection, identifier)
                    if account and not int(account["disabled"] or 0) and account["email"]:
                        token = create_reset_token(
                            connection, account["username"], account["email"], deps["remote_address"](),
                        )
                    audit(
                        connection,
                        "password_reset_requested",
                        account["username"] if account else "",
                        "Reset link emailed." if token else "No email sent (no match, no email, disabled or hourly limit).",
                    )
                if token:
                    link = reset_link(token, origin)
                    body = (
                        f"Someone asked to reset the password for the Sana-Chan dashboard account "
                        f"\"{account['username']}\".\n\n"
                        f"Choose a new password here:\n{link}\n\n"
                        f"This link works once and expires in {RESET_TOKEN_MINUTES} minutes.\n"
                        "If you did not ask for this, ignore this email; your password will not change."
                    )
                    send_reset_email(deps["send_email"], account["email"], account["username"], body)
                notice = NEUTRAL_NOTICE
                sent = True
        return render_template_string(
            FORGOT_PASSWORD_HTML,
            back_url=login_url(origin),
            csrf_token=deps["get_csrf_token"](),
            email_configured=deps["email_configured"](),
            error=error,
            identifier=identifier,
            notice=notice,
            origin=origin,
            sent=sent,
        )

    @bp.route("/account/reset-password", methods=["GET", "POST"])
    def reset():
        origin = origin_value()
        token = request.values.get("token", "").strip()[:200]
        with deps["database"]() as connection:
            row = valid_token_row(connection, token)
        notice = ""
        error = False
        if not row:
            notice = "That reset link is invalid, already used or expired."
            error = True
        elif request.method == "POST":
            deps["require_csrf_token"]()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")
            if len(password) < MIN_PASSWORD_LENGTH:
                notice = f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
                error = True
            elif password != confirm:
                notice = "Passwords did not match."
                error = True
            else:
                with deps["database"]() as connection:
                    username = apply_password_reset(
                        connection, token, deps["generate_password_hash"](password),
                    )
                    if username:
                        audit(connection, "password_reset_completed", username, "Password reset with emailed link.")
                if username:
                    session.clear()
                    return redirect(login_url(origin, notice="Password changed. Log in with your new password."))
                notice = "That reset link is invalid, already used or expired."
                error = True
                row = None
        return render_template_string(
            RESET_PASSWORD_HTML,
            back_url=login_url(origin),
            csrf_token=deps["get_csrf_token"](),
            error=error,
            min_length=MIN_PASSWORD_LENGTH,
            notice=notice,
            origin=origin,
            token=token if row else "",
            username=row["username"] if row else "",
            valid=bool(row),
        )

    return bp
