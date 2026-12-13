#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="${SDAC_APP_DIR:-$(pwd)}"
APP_USER="${SDAC_APP_USER:-$(id -un)}"
DASHBOARD_BIND="${SDAC_DASHBOARD_BIND:-127.0.0.1:5000}"
ENV_DIR="${SDAC_ENV_DIR:-/etc/sdac-bot}"
ENV_FILE="${SDAC_ENV_FILE:-$ENV_DIR/sdac.env}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
DEPLOY_BACKUP_ROOT="$APP_DIR/deploy-backups"
DEPLOY_BACKUP_DIR="$DEPLOY_BACKUP_ROOT/$STAMP"
DB_BACKUP_DIR="$APP_DIR/backups"
PYTHON="$APP_DIR/venv/bin/python"

if [[ ! -f "$APP_DIR/bot.py" || ! -f "$APP_DIR/dashboard.py" ]]; then
    echo "Run this script from the SDAC bot folder, or set SDAC_APP_DIR." >&2
    exit 1
fi

if [[ ! -x "$PYTHON" ]]; then
    echo "Virtualenv missing. Run scripts/install_ubuntu.sh first." >&2
    exit 1
fi

if ! id "$APP_USER" >/dev/null 2>&1; then
    echo "Configured app user does not exist: $APP_USER" >&2
    exit 1
fi

mkdir -p "$DEPLOY_BACKUP_DIR" "$DB_BACKUP_DIR"

if [[ ! -f "$ENV_FILE" && "$ENV_FILE" == "/etc/sdac-bot/sdac.env" && -f "/etc/sdac.env" ]]; then
    echo "Migrating legacy environment file /etc/sdac.env to $ENV_FILE"
    sudo mkdir -p "$ENV_DIR"
    sudo install -m 600 -o root -g root "/etc/sdac.env" "$ENV_FILE"
fi

if [[ ! -f "$ENV_FILE" ]]; then
    echo "Environment file not found: $ENV_FILE" >&2
    echo "Run scripts/install_ubuntu.sh or scripts/standardize_env_file.sh first." >&2
    exit 1
fi

previous_backup=""
if [[ -d "$DEPLOY_BACKUP_ROOT" ]]; then
    previous_backup="$(
        find "$DEPLOY_BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d \
            ! -path "$DEPLOY_BACKUP_DIR" | sort | tail -n 1
    )"
fi

echo "Creating deploy snapshot: $DEPLOY_BACKUP_DIR"
for file in \
    bot.py \
    dashboard.py \
    dashboard_account_templates.py \
    dashboard_admin_roles.py \
    dashboard_shell_assets.py \
    dashboard_sidebar.py \
    reaction_roles.py \
    dashboard_reaction_roles.py \
    event_log.py \
    dashboard_event_log.py \
    mod_alerts.py \
    dashboard_custom_pages.py \
    levels.py \
    sana_services.py dashboard_templates.py bot_constants.py bot_menus.py bot_core.py bot_command_helpers.py bot_setup_wizard.py bot_admin_commands.py bot_community_commands.py bot_level_commands.py bot_server_commands.py bot_submit_commands.py bot_game_commands.py bot_scheduled_posts.py \
    dashboard_levels.py \
    dashboard_password_reset.py \
    dashboard_site_editor.py \
    database_schema.py \
    settings_store.py \
    config.py \
    database_migrations.py \
    observability.py \
    requirements.txt \
    requirements-optional.txt \
    HOSTING.md \
    DEPLOY.md \
    PRODUCTION_NEXT.md \
    MONITORING.md \
    POSTGRESQL.md \
    DISCORD_PERMISSIONS.md
do
    if [[ -e "$APP_DIR/$file" ]]; then
        cp -a "$APP_DIR/$file" "$DEPLOY_BACKUP_DIR/"
    fi
done

for directory in scripts systemd nginx; do
    if [[ -d "$APP_DIR/$directory" ]]; then
        mkdir -p "$DEPLOY_BACKUP_DIR/$directory"
        cp -a "$APP_DIR/$directory/." "$DEPLOY_BACKUP_DIR/$directory/"
    fi
done

if [[ -f "$APP_DIR/sdac.db" ]]; then
    echo "Creating database backup with SQLite backup API."
    SDAC_DB_FILE="$APP_DIR/sdac.db" \
    SDAC_DB_BACKUP="$DB_BACKUP_DIR/sdac-pre-update-$STAMP.db" \
    "$PYTHON" - <<'PY'
import os
import sqlite3

source_path = os.environ["SDAC_DB_FILE"]
backup_path = os.environ["SDAC_DB_BACKUP"]
source = sqlite3.connect(source_path)
destination = sqlite3.connect(backup_path)
try:
    with destination:
        source.backup(destination)
finally:
    destination.close()
    source.close()
print(f"Database backup created: {backup_path}")
PY
fi

# Big optional packages are only installed when this server turns their feature
# on in its env file (see requirements-optional.txt for the tags).
install_optional_packages() {
    local python_bin="$1" optional_file="$2" env_file="$3"
    [[ -f "$optional_file" ]] || return 0
    local extras=()
    if sudo grep -qE '^(export[[:space:]]+)?SDAC_DATABASE_URL=.+' "$env_file" 2>/dev/null; then extras+=(postgres); fi
    if sudo grep -qE '^(export[[:space:]]+)?SENTRY_DSN=.+' "$env_file" 2>/dev/null; then extras+=(sentry); fi
    if sudo grep -qiE '^(export[[:space:]]+)?SANA_ARCHIVE_IMPORTS=["'"'"']?(1|true|yes|on)' "$env_file" 2>/dev/null; then extras+=(archives); fi
    local packages=() extra line
    for extra in "${extras[@]}"; do
        while IFS= read -r line; do
            line="${line%%#*}"
            line="${line//[[:space:]]/}"
            [[ -n "$line" ]] && packages+=("$line")
        done < <(grep -E "#[[:space:]]*extra:[[:space:]]*${extra}([[:space:]]|$)" "$optional_file")
    done
    if ((${#packages[@]})); then
        echo "Installing optional packages for: ${extras[*]}"
        PIP_DISABLE_PIP_VERSION_CHECK=1 "$python_bin" -m pip install -q "${packages[@]}"
    fi
}

if [[ -f "$APP_DIR/requirements.txt" ]]; then
    PIP_DISABLE_PIP_VERSION_CHECK=1 "$PYTHON" -m pip install -q -r "$APP_DIR/requirements.txt"
else
    PIP_DISABLE_PIP_VERSION_CHECK=1 "$PYTHON" -m pip install -q "discord.py>=2.3.2" "Flask>=3.0.0" "gunicorn>=22.0.0" "emoji>=2.16.0"
fi
install_optional_packages "$PYTHON" "$APP_DIR/requirements-optional.txt" "$ENV_FILE"

"$PYTHON" -m py_compile \
    "$APP_DIR/bot.py" \
    "$APP_DIR/dashboard.py" \
    "$APP_DIR/dashboard_account_templates.py" \
    "$APP_DIR/dashboard_admin_roles.py" \
    "$APP_DIR/dashboard_shell_assets.py" \
    "$APP_DIR/dashboard_sidebar.py" \
    "$APP_DIR/reaction_roles.py" \
    "$APP_DIR/dashboard_reaction_roles.py" \
    "$APP_DIR/event_log.py" \
    "$APP_DIR/dashboard_event_log.py" \
    "$APP_DIR/mod_alerts.py" \
    "$APP_DIR/dashboard_custom_pages.py" \
    "$APP_DIR/levels.py" \
    "$APP_DIR/sana_services.py" "$APP_DIR/dashboard_templates.py" "$APP_DIR/bot_constants.py" "$APP_DIR/bot_menus.py" "$APP_DIR/bot_core.py" "$APP_DIR/bot_command_helpers.py" "$APP_DIR/bot_setup_wizard.py" "$APP_DIR/bot_admin_commands.py" "$APP_DIR/bot_community_commands.py" "$APP_DIR/bot_level_commands.py" "$APP_DIR/bot_server_commands.py" "$APP_DIR/bot_submit_commands.py" "$APP_DIR/bot_game_commands.py" "$APP_DIR/bot_scheduled_posts.py" \
    "$APP_DIR/dashboard_levels.py" \
    "$APP_DIR/dashboard_password_reset.py" \
    "$APP_DIR/dashboard_site_editor.py" \
    "$APP_DIR/database_schema.py" \
    "$APP_DIR/settings_store.py" \
    "$APP_DIR/config.py" \
    "$APP_DIR/database_migrations.py" \
    "$APP_DIR/observability.py"

if [[ -f "$APP_DIR/sdac.db" ]]; then
    "$PYTHON" "$APP_DIR/scripts/migrate_database.py" --db "$APP_DIR/sdac.db"
fi

render_service() {
    local template="$1"
    local target="$2"
    sed \
        -e "s#__APP_DIR__#$APP_DIR#g" \
        -e "s#__APP_USER__#$APP_USER#g" \
        -e "s#__ENV_FILE__#$ENV_FILE#g" \
        -e "s#__DASHBOARD_BIND__#$DASHBOARD_BIND#g" \
        "$template" | sudo tee "$target" >/dev/null
}

render_service \
    "$APP_DIR/systemd/sdac-bot.service.template" \
    "/etc/systemd/system/sdac-bot.service"
render_service \
    "$APP_DIR/systemd/sdac-dashboard.service.template" \
    "/etc/systemd/system/sdac-dashboard.service"

sudo chown -R "$APP_USER:$APP_USER" "$APP_DIR" 2>/dev/null || sudo chown -R "$APP_USER" "$APP_DIR"
sudo systemctl daemon-reload
sudo systemctl restart sdac-bot sdac-dashboard
sudo systemctl is-active --quiet sdac-bot
sudo systemctl is-active --quiet sdac-dashboard

echo "Update complete."
echo "Environment file: $ENV_FILE"
echo "Dashboard bind: $DASHBOARD_BIND"
echo "Service status:"
printf '  sdac-bot:       %s\n' "$(systemctl is-active sdac-bot 2>/dev/null || echo unknown)"
printf '  sdac-dashboard: %s\n' "$(systemctl is-active sdac-dashboard 2>/dev/null || echo unknown)"

if [[ -n "$previous_backup" ]]; then
    echo
    echo "Rollback to the previous deploy snapshot with:"
    echo "  cd $APP_DIR"
    echo "  bash scripts/rollback_ubuntu.sh \"$previous_backup\""
else
    echo
    echo "No previous deploy snapshot was found for rollback yet."
fi

echo
echo "Useful logs:"
echo "  journalctl -u sdac-bot -n 80 --no-pager"
echo "  journalctl -u sdac-dashboard -n 80 --no-pager"
