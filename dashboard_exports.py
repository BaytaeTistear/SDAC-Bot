"""The website's CSV downloads (/export/...).

Each one needs a staff sign-in and only includes the servers that account
may see. The routes keep their original endpoint names (export_submissions,
export_guessing, export_monthly_report, export_audit).
"""

from contextlib import closing

from flask import request


def register_exports(app, deps):
    """deps: require_admin_login, load_config, admin_scope_filter, connect_db, csv_response, guild_options, current_month_key, monthly_report_data."""
    require_admin_login = deps["require_admin_login"]
    load_config = deps["load_config"]
    admin_scope_filter = deps["admin_scope_filter"]
    connect_db = deps["connect_db"]
    csv_response = deps["csv_response"]
    guild_options = deps["guild_options"]
    current_month_key = deps["current_month_key"]
    monthly_report_data = deps["monthly_report_data"]

    def export_submissions():
        login_response = require_admin_login()
        if login_response:
            return login_response
        config_data = load_config()
        scope_sql, scope_params = admin_scope_filter("guild_id", config_data)
        where_sql = f"WHERE {scope_sql}" if scope_sql else ""
        with closing(connect_db()) as connection:
            rows = connection.execute(f"""
                SELECT id, guild_id, user_id, username, category, stars,
                       status, media_sizes, media_metadata_json,
                       created_at, submitted_at
                FROM submissions
                {where_sql}
                ORDER BY created_at DESC, id DESC
            """, scope_params).fetchall()
        return csv_response(
            "sdac-submissions.csv",
            rows,
            [
                "id",
                "guild_id",
                "user_id",
                "username",
                "category",
                "stars",
                "status",
                "media_sizes",
                "media_metadata_json",
                "created_at",
                "submitted_at",
            ],
        )


    def export_guessing():
        login_response = require_admin_login()
        if login_response:
            return login_response
        config_data = load_config()
        scope_sql, scope_params = admin_scope_filter("guild_id", config_data)
        where_sql = f"WHERE {scope_sql}" if scope_sql else ""
        with closing(connect_db()) as connection:
            rows = connection.execute(f"""
                SELECT guild_id, channel_id, user_id, username, month, points,
                       updated_at
                FROM guess_points
                {where_sql}
                ORDER BY month DESC, points DESC
            """, scope_params).fetchall()
        return csv_response(
            "sdac-guessing.csv",
            rows,
            ["guild_id", "channel_id", "user_id", "username", "month", "points", "updated_at"],
        )


    def export_monthly_report():
        login_response = require_admin_login("admin")
        if login_response:
            return login_response

        config_data = load_config()
        options = guild_options(config_data)
        valid_ids = {option["id"] for option in options}
        requested_guild_id = request.args.get("guild_id", "").strip()
        guild_id = requested_guild_id if requested_guild_id in valid_ids else None
        month = request.args.get("month", current_month_key()).strip()
        report = monthly_report_data(month, guild_id)
        rows = []
        for label, value in report["totals"].items():
            rows.append({
                "section": "summary",
                "rank": "",
                "guild_id": guild_id or "all",
                "label": label,
                "user": "",
                "category": "",
                "value": value,
                "submission_id": "",
                "month": report["month"],
            })
        for rank, row in enumerate(report["top_submissions"], start=1):
            rows.append({
                "section": "top_submission",
                "rank": rank,
                "guild_id": row["guild_id"],
                "label": "votes",
                "user": row["username"],
                "category": row["category"] or "Uncategorized",
                "value": row["stars"],
                "submission_id": row["id"],
                "month": report["month"],
            })
        for rank, row in enumerate(report["top_guessers"], start=1):
            rows.append({
                "section": "top_guesser",
                "rank": rank,
                "guild_id": row["guild_id"],
                "label": "points",
                "user": row["username"],
                "category": "",
                "value": row["points"],
                "submission_id": "",
                "month": report["month"],
            })
        return csv_response(
            f"sdac-monthly-report-{report['month']}.csv",
            rows,
            [
                "section",
                "rank",
                "guild_id",
                "label",
                "user",
                "category",
                "value",
                "submission_id",
                "month",
            ],
        )


    def export_audit():
        login_response = require_admin_login()
        if login_response:
            return login_response
        config_data = load_config()
        scope_sql, scope_params = admin_scope_filter(
            "guild_id",
            config_data,
            include_global=True,
        )
        where_sql = f"WHERE {scope_sql}" if scope_sql else ""
        with closing(connect_db()) as connection:
            rows = connection.execute(f"""
                SELECT guild_id, action, actor_user_id, actor_username,
                       target_type, target_id, details, created_at
                FROM (
                    SELECT id AS sort_id, guild_id, action, actor_user_id, actor_username,
                           target_type, target_id, details, created_at
                    FROM admin_audit_log
                    UNION ALL
                    SELECT id AS sort_id, guild_id, 'moderation_' || action AS action,
                           actor_user_id, actor_username,
                           'submission' AS target_type,
                           CAST(submission_id AS TEXT) AS target_id,
                           details, created_at
                    FROM moderation_history
                    UNION ALL
                    SELECT id AS sort_id, guild_id, 'rate_limit_' || bucket AS action,
                           user_id AS actor_user_id, username AS actor_username,
                           action AS target_type,
                           CAST(retry_after_seconds AS TEXT) AS target_id,
                           details, created_at
                    FROM rate_limit_events
                )
                {where_sql}
                ORDER BY created_at DESC, sort_id DESC
            """, scope_params).fetchall()
        return csv_response(
            "sdac-audit.csv",
            rows,
            ["guild_id", "action", "actor_user_id", "actor_username", "target_type", "target_id", "details", "created_at"],
        )

    app.add_url_rule("/export/submissions.csv", "export_submissions", export_submissions)
    app.add_url_rule("/export/guessing.csv", "export_guessing", export_guessing)
    app.add_url_rule("/export/monthly-report.csv", "export_monthly_report", export_monthly_report)
    app.add_url_rule("/export/audit.csv", "export_audit", export_audit)
