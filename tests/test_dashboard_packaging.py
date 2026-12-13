import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

# Each of these must take its module list from app_modules.txt (or compile
# every top-level .py file), so adding a module never means editing them.
READERS = {
    "tools/build_installers.ps1": "app_modules.txt",
    "scripts/release_readiness.py": "app_modules.txt",
    "scripts/sdac_doctor.py": "app_modules.txt",
    "scripts/install_ubuntu.sh": "compileall -q -l",
    "scripts/update_ubuntu.sh": "compileall -q -l",
    "scripts/release_checklist.sh": "compileall -q -l",
    ".github/workflows/release.yml": "compileall -q -l",
    "tools/release_experimental.ps1": "compileall -q -l",
    "tools/release_official.ps1": "compileall -q -l",
}


def load_readiness():
    spec = importlib.util.spec_from_file_location("release_readiness_for_packaging", ROOT / "scripts" / "release_readiness.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DashboardPackagingTests(unittest.TestCase):
    def test_app_modules_lists_everything_sana_runs(self):
        readiness = load_readiness()
        self.assertEqual(readiness.app_module_problems(), [])
        self.assertGreaterEqual(set(readiness.APP_MODULES), {
            "bot.py",
            "dashboard.py",
            "dashboard_public_api.py",
            "dashboard_custom_pages.py",
            "database_backend.py",
        })

    def test_every_listed_module_is_mirrored(self):
        for name in load_readiness().APP_MODULES:
            self.assertTrue((ROOT / "server" / name).is_file(), f"server/{name}")
        self.assertTrue((ROOT / "server" / "app_modules.txt").is_file())

    def test_install_update_and_release_scripts_use_the_list(self):
        for relative, marker in READERS.items():
            text = (ROOT / relative).read_text(encoding="utf-8")
            self.assertIn(marker, text, relative)
            self.assertNotIn("mod_alerts.py", text, f"{relative} still lists modules by hand")

    def test_a_forgotten_module_is_caught(self):
        readiness = load_readiness()
        readiness.APP_MODULES = [name for name in readiness.APP_MODULES if name != "dashboard_public_api.py"]
        problems = readiness.app_module_problems()
        self.assertTrue(any("dashboard_public_api.py" in problem for problem in problems), problems)


if __name__ == "__main__":
    unittest.main()
