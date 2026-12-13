"""A throwaway copy of the Sana website for the browser tests in e2e/tests.

It uses a fresh database in a temporary folder, one public demo server, and a
site owner account. Tests sign in with /__e2e__/sign-in, a route that only
exists in this script (the real website has no such route), so the tests
never handle a password.

    python e2e/server.py [port]          (default port 5055)
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.getenv("SDAC_E2E_PORT", "5055"))
TEMP = Path(tempfile.mkdtemp(prefix="sana-e2e-"))

os.environ["SDAC_DB_FILE"] = str(TEMP / "sdac.db")
os.environ["SDAC_CONFIG_FILE"] = str(TEMP / "config.json")
os.environ["SDAC_MEDIA_DIR"] = str(TEMP / "media")
os.environ.setdefault("SDAC_SECRET_KEY", "e2e-only-secret-key")
os.environ.pop("SDAC_DATABASE_URL", None)
(TEMP / "media").mkdir()
(TEMP / "config.json").write_text(json.dumps({"guilds": {"111": {
    "guild_name": "E2E Server",
    "features": {"public_gallery": True, "levels": True, "event_log": True},
}}}), encoding="utf-8")

sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import dashboard  # noqa: E402
from flask import redirect, request, session  # noqa: E402
from tests.site_owner import ensure_site_owner  # noqa: E402

OWNER = "e2e-owner"
dashboard.initialize_database()
ensure_site_owner(dashboard, OWNER)


@dashboard.app.get("/__e2e__/sign-in")
def e2e_sign_in():
    session.clear()
    session["sdac_account_username"] = OWNER
    session["sdac_admin"] = True
    session["sdac_admin_username"] = OWNER
    target = request.args.get("next", "/")
    return redirect(target if target.startswith("/") and not target.startswith("//") else "/")


@dashboard.app.get("/__e2e__/sign-out")
def e2e_sign_out():
    session.clear()
    return redirect("/")


if __name__ == "__main__":
    print(f"Sana e2e site on http://127.0.0.1:{PORT} (data in {TEMP})", flush=True)
    dashboard.app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
