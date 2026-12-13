#!/usr/bin/env python3
"""Release-readiness checks for SDAC backend builds."""

from __future__ import annotations

import argparse
import ast
import py_compile
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "server"

CORE_PYTHON_FILES = [
    "bot.py",
    "community_extensions.py",
    "config.py",
    "dashboard.py",
    "dashboard_account_templates.py",
    "dashboard_admin_roles.py",
    "dashboard_shell_assets.py",
    "dashboard_sidebar.py",
    "database_backend.py",
    "database_migrations.py",
    "anilist_integration.py",
    "mal_integration.py",
    "observability.py",
    "professional_services.py",
    "reaction_roles.py",
    "dashboard_reaction_roles.py",
    "event_log.py",
    "dashboard_event_log.py",
    "mod_alerts.py",
    "dashboard_custom_pages.py",
    "levels.py",
    "sana_services.py", "dashboard_templates.py", "bot_constants.py", "bot_menus.py", "bot_core.py", "bot_command_helpers.py", "bot_setup_wizard.py", "bot_admin_commands.py", "bot_community_commands.py", "bot_level_commands.py", "bot_server_commands.py", "bot_submit_commands.py", "bot_game_commands.py", "bot_scheduled_posts.py",
    "dashboard_levels.py",
    "dashboard_password_reset.py",
    "dashboard_site_editor.py",
    "database_schema.py",
    "settings_store.py",
    "scripts/archive_old_history.py",
    "scripts/export_sqlite_to_postgres.py",
    "scripts/migrate_database.py",
    "scripts/pre_release_smoke.py",
    "scripts/deploy_environment.py",
    "scripts/dashboard_layout_check.py",
    "scripts/reset_admin_login.py",
    "scripts/sdac_doctor.py",
]

MIRRORED_FILES = [
    "bot.py",
    "community_extensions.py",
    "config.py",
    "dashboard.py",
    "dashboard_account_templates.py",
    "dashboard_admin_roles.py",
    "dashboard_shell_assets.py",
    "dashboard_sidebar.py",
    "database_backend.py",
    "database_migrations.py",
    "anilist_integration.py",
    "mal_integration.py",
    "observability.py",
    "professional_services.py",
    "reaction_roles.py",
    "dashboard_reaction_roles.py",
    "event_log.py",
    "dashboard_event_log.py",
    "mod_alerts.py",
    "dashboard_custom_pages.py",
    "levels.py",
    "sana_services.py", "dashboard_templates.py", "bot_constants.py", "bot_menus.py", "bot_core.py", "bot_command_helpers.py", "bot_setup_wizard.py", "bot_admin_commands.py", "bot_community_commands.py", "bot_level_commands.py", "bot_server_commands.py", "bot_submit_commands.py", "bot_game_commands.py", "bot_scheduled_posts.py",
    "dashboard_levels.py",
    "dashboard_password_reset.py",
    "dashboard_site_editor.py",
    "database_schema.py",
    "settings_store.py",
    "scripts/archive_old_history.py",
    "scripts/backup_guild_offsite.sh",
    "scripts/backup_offsite.sh",
    "scripts/create_recovery_bundle.sh",
    "scripts/check_production.sh",
    "scripts/dashboard_layout_check.py",
    "scripts/deploy_environment.py",
    "scripts/export_sqlite_to_postgres.py",
    "scripts/install_backup_prereqs.sh",
    "scripts/install_nginx_site.sh",
    "scripts/install_ubuntu.sh",
    "scripts/quick_install.sh",
    "scripts/migrate_database.py",
    "scripts/pre_release_smoke.py",
    "scripts/release_checklist.sh",
    "scripts/restore_recovery_bundle.sh",
    "scripts/reset_admin_login.py",
    "scripts/rollback_ubuntu.sh",
    "scripts/sdac_doctor.py",
    "scripts/standardize_env_file.sh",
    "scripts/support_bundle.sh",
    "scripts/sync_media_rclone.sh",
    "scripts/test_restore.sh",
    "scripts/update_from_github.sh",
    "scripts/update_from_github_windows.ps1",
    "scripts/update_ubuntu.sh",
]

PACKAGE_FILES = [
    ".github/workflows/release.yml",
    "scripts/install_ubuntu.sh",
    "scripts/release_checklist.sh",
    "scripts/update_ubuntu.sh",
    "server/scripts/install_ubuntu.sh",
    "server/scripts/release_checklist.sh",
    "server/scripts/update_ubuntu.sh",
    "tools/build_installers.ps1",
    "tools/release_experimental.ps1",
]

FOCUSED_TESTS = [
    "tests.test_community_extensions",
    "tests.test_database_migrations",
    "tests.test_anime_activities_seed",
    "tests.test_app_readiness",
    "tests.test_bot_startup",
    "tests.test_dashboard_access",
    "tests.test_dashboard_packaging",
    "tests.test_dashboard_page_sweep",
    "tests.test_dashboard_release_status",
    "tests.test_dashboard_sidebar_layout",
    "tests.test_dashboard_sidebar_routes",
    "tests.test_event_log",
    "tests.test_password_reset",
    "tests.test_mal_integration",
    "tests.test_anilist_integration",
    "tests.test_public_bot_invite",
    "tests.test_professional_features",
    "tests.test_recovery_bundle",
    "tests.test_submission_lifecycle",
    "tests.test_site_owner_and_sessions",
    "tests.test_settings_store",
    "tests.test_roles_and_invites",
    "tests.test_theme_colors",
    "tests.test_review_fixes",
    "tests.test_bot_database_threads",
]


class CheckRunner:
    def __init__(self) -> None:
        self.failures: list[str] = []

    def ok(self, label: str, detail: str = "") -> None:
        suffix = f" - {detail}" if detail else ""
        print(f"[OK] {label}{suffix}")

    def fail(self, label: str, detail: str) -> None:
        self.failures.append(f"{label}: {detail}")
        print(f"[FAIL] {label} - {detail}")

    def warn(self, label: str, detail: str) -> None:
        print(f"[WARN] {label} - {detail}")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def normalized_text(path: Path) -> str:
    return read_text(path).replace("\r\n", "\n")


def dashboard_helper_modules() -> set[str]:
    tree = ast.parse(read_text(ROOT / "dashboard.py"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("dashboard_"):
            modules.add(node.module)
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("dashboard_"):
                    modules.add(alias.name)
    return modules


def check_compile(runner: CheckRunner) -> None:
    missing = [path for path in CORE_PYTHON_FILES if not (ROOT / path).is_file()]
    if missing:
        runner.fail("Core Python files", "missing " + ", ".join(missing))
        return
    for relative in CORE_PYTHON_FILES:
        try:
            py_compile.compile(str(ROOT / relative), doraise=True)
        except py_compile.PyCompileError as error:
            runner.fail("Python compile", f"{relative}: {error.msg}")
            return
    runner.ok("Python compile", f"{len(CORE_PYTHON_FILES)} core file(s)")


def check_server_mirror(runner: CheckRunner) -> None:
    mismatches = []
    for relative in MIRRORED_FILES:
        root_path = ROOT / relative
        server_path = SERVER / relative
        if not root_path.is_file():
            mismatches.append(f"missing root {relative}")
            continue
        if not server_path.is_file():
            mismatches.append(f"missing server/{relative}")
            continue
        if normalized_text(root_path) != normalized_text(server_path):
            mismatches.append(relative)
    if mismatches:
        runner.fail("Server mirror", ", ".join(mismatches[:12]))
    else:
        runner.ok("Server mirror", f"{len(MIRRORED_FILES)} file(s) match")


def check_dashboard_packaging(runner: CheckRunner) -> None:
    modules = dashboard_helper_modules()
    missing = []
    for module in sorted(modules):
        filename = f"{module}.py"
        if not (ROOT / filename).is_file():
            missing.append(filename)
        if not (SERVER / filename).is_file():
            missing.append(f"server/{filename}")
        for package_file in PACKAGE_FILES:
            package_path = ROOT / package_file
            if filename not in read_text(package_path):
                missing.append(f"{filename} not in {package_file}")
    if missing:
        runner.fail("Dashboard helper packaging", ", ".join(missing[:12]))
    else:
        runner.ok("Dashboard helper packaging", ", ".join(sorted(modules)))


def check_release_metadata(runner: CheckRunner) -> None:
    release_text = read_text(ROOT / "RELEASE.md")
    server_release_text = read_text(SERVER / "RELEASE.md")
    match = re.search(r"(?:Sana-Chan|SDAC Bot) Version\s+([0-9]+(?:\.[0-9]+){1,2})", release_text)
    if not match:
        runner.fail("Release notes", "top RELEASE.md entry does not expose a version")
        return
    version = match.group(1)
    if not server_release_text.startswith(release_text.split("\n---\n", 1)[0]):
        runner.fail("Release notes", "server/RELEASE.md top entry differs from RELEASE.md")
        return
    updater = read_text(ROOT / "scripts/update_from_github.sh")
    required_bits = ["SDAC_RELEASE_TAG", "SDAC_RELEASE", "Resolved version"]
    missing = [item for item in required_bits if item not in updater]
    if missing:
        runner.fail("Release metadata", "updater missing " + ", ".join(missing))
        return
    runner.ok("Release metadata", f"top version {version}")


def shell_script_paths() -> list[Path]:
    """Every tracked shell script: *.sh files, and files without an extension
    that start with #! (sdac-doctor, sana-update and friends)."""
    try:
        listed = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, text=True, capture_output=True, timeout=30, check=True,
        ).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        listed = [str(path.relative_to(ROOT)) for path in ROOT.rglob("*.sh") if ".git" not in path.parts]
    paths = []
    for relative in listed:
        path = ROOT / relative
        if not path.is_file():
            continue
        if path.suffix == ".sh":
            paths.append(path)
        elif not path.suffix:
            with path.open("rb") as handle:
                if handle.read(2) == b"#!":
                    paths.append(path)
    return paths


def windows_line_ending_files(paths: list[Path]) -> list[str]:
    """Shell scripts with Windows (CRLF) line endings. bash fails on those with
    errors like "$'\\r': command not found", so they must never ship."""
    bad = []
    for path in paths:
        if b"\r\n" in path.read_bytes():
            bad.append(path.relative_to(ROOT).as_posix())
    return bad


def check_line_endings(runner: CheckRunner) -> None:
    paths = shell_script_paths()
    bad = windows_line_ending_files(paths)
    if bad:
        runner.fail(
            "Shell script line endings",
            "Windows line endings in " + ", ".join(bad[:12]) + " (convert them with: sed -i 's/\\r$//' FILE)",
        )
    else:
        runner.ok("Shell script line endings", f"{len(paths)} script(s) use Linux line endings")


def check_support_tools(runner: CheckRunner) -> None:
    required = [
        "scripts/check_production.sh",
        "scripts/dashboard_layout_check.py",
        "scripts/release_checklist.sh",
        "scripts/sdac_doctor.py",
        "scripts/support_bundle.sh",
        "scripts/update_from_github.sh",
    ]
    missing = [path for path in required if not (ROOT / path).is_file()]
    if missing:
        runner.fail("Support tools", "missing " + ", ".join(missing))
        return
    support_bundle = read_text(ROOT / "scripts/support_bundle.sh")
    if "sdac-doctor" not in support_bundle and "sdac_doctor.py" not in support_bundle:
        runner.warn("Support bundle", "does not capture sdac-doctor output yet")
    runner.ok("Support tools", f"{len(required)} script(s) present")


def run_tests(runner: CheckRunner) -> None:
    command = [sys.executable, "-m", "unittest", *FOCUSED_TESTS]
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=120)
    if result.returncode != 0:
        runner.fail("Focused tests", (result.stdout + result.stderr).strip()[-2000:])
        return
    runner.ok("Focused tests", f"{len(FOCUSED_TESTS)} suite(s)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SDAC backend release-readiness checks.")
    parser.add_argument("--skip-tests", action="store_true", help="Skip focused unittest suites.")
    args = parser.parse_args()

    runner = CheckRunner()
    print(f"SDAC backend release readiness: {ROOT}")
    check_compile(runner)
    check_server_mirror(runner)
    check_dashboard_packaging(runner)
    check_release_metadata(runner)
    check_support_tools(runner)
    check_line_endings(runner)
    if not args.skip_tests:
        run_tests(runner)

    if runner.failures:
        print("\nRelease readiness failed:")
        for failure in runner.failures:
            print(f"- {failure}")
        return 1
    print("\nRelease readiness passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
