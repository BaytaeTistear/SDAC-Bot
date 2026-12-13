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


def read_app_modules(root: Path = ROOT) -> list[str]:
    """Every Python module Sana runs, from app_modules.txt."""
    manifest = root / "app_modules.txt"
    if not manifest.is_file():
        return []
    return [
        line.strip()
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


APP_MODULES = read_app_modules()

CORE_PYTHON_FILES = APP_MODULES + [
    "scripts/archive_old_history.py",
    "scripts/export_sqlite_to_postgres.py",
    "scripts/migrate_database.py",
    "scripts/pre_release_smoke.py",
    "scripts/deploy_environment.py",
    "scripts/dashboard_layout_check.py",
    "scripts/reset_admin_login.py",
    "scripts/sdac_doctor.py",
]

MIRRORED_FILES = APP_MODULES + [
    "app_modules.txt",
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


def local_imports(path: Path) -> set[str]:
    """Top-level modules of this repo that a Python file imports."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
    return {f"{name}.py" for name in names if (ROOT / f"{name}.py").is_file()}


def app_module_problems() -> list[str]:
    """Modules Sana needs that app_modules.txt doesn't list, or listed ones
    that don't exist. Every installer and update script reads that list."""
    listed = set(APP_MODULES)
    problems = [f"{name} is listed but missing" for name in sorted(listed) if not (ROOT / name).is_file()]
    if "bot.py" not in listed or "dashboard.py" not in listed:
        problems.append("bot.py and dashboard.py must be listed")
    needed, queue = set(), ["bot.py", "dashboard.py"]
    while queue:
        name = queue.pop()
        if name in needed:
            continue
        needed.add(name)
        queue.extend(local_imports(ROOT / name) - needed)
    problems.extend(f"{name} is imported but not in app_modules.txt" for name in sorted(needed - listed))
    # Bot parts are loaded by bot.py without an import, so also require every
    # top-level .py file here (they are all part of Sana) to be listed.
    on_disk = {path.name for path in ROOT.glob("*.py")}
    problems.extend(f"{name} is not in app_modules.txt" for name in sorted(on_disk - listed - needed))
    return problems


def check_dashboard_packaging(runner: CheckRunner) -> None:
    problems = app_module_problems()
    if problems:
        runner.fail("App module list", ", ".join(problems[:12]))
    else:
        runner.ok("App module list", f"app_modules.txt lists all {len(APP_MODULES)} module(s)")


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
