"""Copy every file the server/ folder mirrors from the main folder.

The release scripts run this before the readiness check, so server/ always
matches what is being released. The list of mirrored files is
MIRRORED_FILES in scripts/release_readiness.py (every module in
app_modules.txt plus the scripts and documents the server copy carries).

    python tools/sync_server_mirror.py          copy what changed
    python tools/sync_server_mirror.py --check  only report, exit 1 if stale
"""

import argparse
import importlib.util
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def mirrored_files():
    spec = importlib.util.spec_from_file_location("release_readiness_for_sync", ROOT / "scripts" / "release_readiness.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.MIRRORED_FILES


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def stale_files():
    stale = []
    for relative in mirrored_files():
        source = ROOT / relative
        target = ROOT / "server" / relative
        if source.is_file() and (not target.is_file() or normalized(source) != normalized(target)):
            stale.append(relative)
    return stale


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report files that differ")
    args = parser.parse_args(argv)
    stale = stale_files()
    if args.check:
        print("server/ is up to date." if not stale else "Out of date in server/: " + ", ".join(stale))
        return 1 if stale else 0
    for relative in stale:
        target = ROOT / "server" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    print("Copied to server/: " + ", ".join(stale) if stale else "server/ is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
