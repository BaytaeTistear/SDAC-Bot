import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def tracked_by_git(relative):
    """The release scripts stage every tracked file that changed (git add -u)."""
    result = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", relative],
        cwd=ROOT, capture_output=True, text=True,
    )
    return result.returncode == 0


def app_modules():
    return [
        line.strip()
        for line in (ROOT / "app_modules.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


class BackendReleaseReadinessTests(unittest.TestCase):
    def test_release_readiness_skip_tests_passes(self):
        result = subprocess.run(
            [sys.executable, "scripts/release_readiness.py", "--skip-tests"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        if result.returncode != 0:
            self.fail(result.stdout + result.stderr)
        self.assertIn("Release readiness passed.", result.stdout)

    def test_line_ending_check_finds_windows_line_endings(self):
        spec = importlib.util.spec_from_file_location("release_readiness_for_test", ROOT / "scripts" / "release_readiness.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            good = Path(folder) / "good.sh"
            bad = Path(folder) / "bad.sh"
            good.write_bytes(b"#!/usr/bin/env bash\necho ok\n")
            bad.write_bytes(b"#!/usr/bin/env bash\r\necho broken\r\n")
            original_root = module.ROOT
            module.ROOT = Path(folder)
            try:
                self.assertEqual(module.windows_line_ending_files([good, bad]), ["bad.sh"])
            finally:
                module.ROOT = original_root

    def test_every_shell_script_uses_linux_line_endings(self):
        spec = importlib.util.spec_from_file_location("release_readiness_for_test", ROOT / "scripts" / "release_readiness.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        paths = module.shell_script_paths()
        self.assertTrue(any(path.name == "install_ubuntu.sh" for path in paths))
        self.assertTrue(any(path.name == "sdac-doctor" for path in paths))
        self.assertEqual(module.windows_line_ending_files(paths), [])

    def test_release_readiness_is_packaged(self):
        filename = "scripts/release_readiness.py"
        package_files = [
            ROOT / "tools" / "build_installers.ps1",
            ROOT / "tools" / "release_experimental.ps1",
            ROOT / ".github" / "workflows" / "release.yml",
        ]
        self.assertTrue((ROOT / filename).is_file())
        self.assertTrue((ROOT / "server" / filename).is_file())
        for path in package_files:
            self.assertIn("release_readiness.py", path.read_text(encoding="utf-8"))

    def test_docker_support_files_are_packaged(self):
        docker_files = [
            ".dockerignore",
            ".env.example",
            "Dockerfile",
            "docker-compose.yml",
            "DOCKER.md",
        ]
        build_script = (ROOT / "tools" / "build_installers.ps1").read_text(encoding="utf-8")
        for filename in docker_files:
            self.assertTrue((ROOT / filename).is_file(), filename)
            self.assertIn(filename, build_script, f"{filename} missing from the installer payload")
            self.assertTrue(tracked_by_git(filename), f"{filename} is not tracked, so releases won't stage it")
        for script in ("tools/release_experimental.ps1", "tools/release_official.ps1"):
            self.assertIn("git add -u", (ROOT / script).read_text(encoding="utf-8"), script)


    def test_release_scripts_stage_updater_sources(self):
        for filename in ("tools/release_experimental.ps1", "tools/release_official.ps1"):
            self.assertIn("git add -u", (ROOT / filename).read_text(encoding="utf-8"), filename)
        for staged in (
            "scripts/update_from_github.sh",
            "scripts/update_from_github_windows.ps1",
            "server/scripts/update_from_github.sh",
            "server/scripts/update_from_github_windows.ps1",
        ):
            self.assertTrue(tracked_by_git(staged), f"{staged} is not tracked, so releases won't stage it")

    def test_update_script_supports_docker_git_checkouts(self):
        for filename in ("scripts/update_from_github.sh", "server/scripts/update_from_github.sh"):
            script = (ROOT / filename).read_text(encoding="utf-8")
            self.assertIn("DETECTED_APP_DIR", script, filename)
            self.assertIn('SCRIPT_DIR="$(cd "$(dirname "$SCRIPT_PATH")"', script, filename)
            self.assertIn("run_git_docker_update", script, filename)
            self.assertIn("docker compose up -d --build dashboard bot", script, filename)
            self.assertIn("Use 'docker compose', not old 'docker-compose'", script, filename)

    def test_release_builds_installers_with_requested_version(self):
        build_script = (ROOT / "tools" / "build_installers.ps1").read_text(encoding="utf-8")
        self.assertIn('[string]$Version = ""', build_script)
        self.assertIn('$installerVersion = $Version.Trim()', build_script)
        self.assertIn('SANA_BUILD_VERSION', build_script)
        for filename in ("tools/release_experimental.ps1", "tools/release_official.ps1"):
            script = (ROOT / filename).read_text(encoding="utf-8")
            self.assertIn('build_installers.ps1" -Version $Version', script, filename)

    def test_linux_updater_falls_back_to_downloaded_installer_version(self):
        for filename in ("scripts/update_from_github.sh", "server/scripts/update_from_github.sh"):
            script = (ROOT / filename).read_text(encoding="utf-8")
            self.assertIn("detect_installer_version()", script, filename)
            self.assertIn("SANA_INSTALLER_VERSION=", script, filename)
            self.assertIn("refresh_resolved_version_from_installer", script, filename)
            self.assertIn('chmod +x "$INSTALLER_PATH"', script, filename)
            self.assertIn("refresh_resolved_version_from_installer", script, filename)

    def test_one_line_installer_is_verified_and_released(self):
        quick_installer = (ROOT / "scripts" / "quick_install.sh").read_text(encoding="utf-8")
        self.assertIn('"$BASE_URL/$INSTALLER_NAME.sha256"', quick_installer)
        self.assertIn("sha256sum --check", quick_installer)
        self.assertIn("latest-experimental", quick_installer)
        self.assertIn("SANA_APP_DIR", quick_installer)
        for filename in (
            "tools/build_installers.ps1",
            "tools/release_experimental.ps1",
            "tools/release_official.ps1",
            ".github/workflows/release.yml",
        ):
            text = (ROOT / filename).read_text(encoding="utf-8")
            self.assertIn("sana-install", text, filename)
            self.assertIn("Sana-Chan-Linux-Installer.sh.sha256", text, filename)

    def test_myanimelist_account_connection_is_packaged(self):
        self.assertTrue((ROOT / "mal_integration.py").is_file())
        self.assertTrue((ROOT / "server" / "mal_integration.py").is_file())
        self.assertEqual(
            (ROOT / "mal_integration.py").read_bytes(),
            (ROOT / "server" / "mal_integration.py").read_bytes(),
        )
        # Every installer, update and release step reads app_modules.txt.
        self.assertIn("mal_integration.py", app_modules())
        self.assertIn("cryptography>=42.0.0", (ROOT / "requirements.txt").read_text(encoding="utf-8"))

    def test_anilist_account_connection_is_packaged(self):
        self.assertTrue((ROOT / "anilist_integration.py").is_file())
        self.assertTrue((ROOT / "server" / "anilist_integration.py").is_file())
        self.assertEqual(
            (ROOT / "anilist_integration.py").read_bytes(),
            (ROOT / "server" / "anilist_integration.py").read_bytes(),
        )
        # Every installer, update and release step reads app_modules.txt.
        self.assertIn("anilist_integration.py", app_modules())

    def test_docker_compose_uses_portable_environment_syntax(self):
        compose_text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertNotIn("required: false", compose_text)
        self.assertNotIn("path: .env", compose_text)
        self.assertNotIn("env_file:", compose_text)
        self.assertIn("DISCORD_TOKEN: ${DISCORD_TOKEN:-}", compose_text)
        self.assertIn("SDAC_SECRET_KEY: ${SDAC_SECRET_KEY:-}", compose_text)

    def test_sanachan_domain_is_the_canonical_release_default(self):
        canonical_url = "https://sanachan.bot.nu"
        expected_fragments = {
            "bot.py": f'or "{canonical_url}"',
            "dashboard.py": f'DEFAULT_PUBLIC_DASHBOARD_URL = "{canonical_url}"',
            "docker-compose.yml": f"SANA_FRIENDLY_URL: ${{SANA_FRIENDLY_URL:-{canonical_url}}}",
            "scripts/install_ubuntu.sh": f"PUBLIC_URL_INPUT=\"${{PUBLIC_URL_INPUT:-{canonical_url}}}\"",
            "HOSTING.md": f"{canonical_url}/account/mal/callback",
            "README.md": canonical_url,
        }
        for filename, fragment in expected_fragments.items():
            self.assertIn(fragment, (ROOT / filename).read_text(encoding="utf-8"), filename)

        hosting = (ROOT / "HOSTING.md").read_text(encoding="utf-8")
        self.assertIn(f"{canonical_url}/account/anilist/callback", hosting)

if __name__ == "__main__":
    unittest.main()
