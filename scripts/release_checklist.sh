#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="${SDAC_APP_DIR:-$(pwd)}"
PYTHON="${SDAC_PYTHON:-}"

if [[ -z "$PYTHON" ]]; then
    if [[ -x "$APP_DIR/venv/bin/python" ]]; then
        PYTHON="$APP_DIR/venv/bin/python"
    else
        PYTHON="$(command -v python3)"
    fi
fi

cd "$APP_DIR"

echo "SDAC release checklist"
echo "App directory: $APP_DIR"
echo

check() {
    local label="$1"
    shift
    printf '==> %s\n' "$label"
    "$@"
    echo
}

check "Python compile" "$PYTHON" -m py_compile \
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
    database_backend.py \
    database_migrations.py \
    observability.py \
    scripts/reset_admin_login.py \
    scripts/release_readiness.py

if [[ -f scripts/release_readiness.py ]]; then
    check "Backend readiness" "$PYTHON" scripts/release_readiness.py --skip-tests
fi

if command -v git >/dev/null 2>&1 && [[ -d .git ]]; then
    check "Git status" git status --short
fi

if [[ -f scripts/check_production.sh ]]; then
    echo "Optional production check:"
    echo "  SDAC_DOMAIN=your.domain bash scripts/check_production.sh"
fi

echo "Manual release review:"
echo "  - README and RELEASE.md updated for official releases."
echo "  - dist assets rebuilt with tools/build_installers.ps1."
echo "  - latest-experimental tested on your verification server."
echo "  - latest-official only moved after validation."
