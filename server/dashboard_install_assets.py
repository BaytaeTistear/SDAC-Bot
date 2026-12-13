"""What browsers need to install the website as an app: the app manifest,
its icon and the small service worker (/manifest.webmanifest, /app-icon.svg,
/sw.js). Endpoint names are unchanged (pwa_manifest, pwa_icon,
pwa_service_worker).
"""

import json

from flask import Response, url_for


ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4f46e5"/><stop offset="1" stop-color="#06b6d4"/></linearGradient></defs>
<rect width="512" height="512" rx="96" fill="url(#g)"/>
<path d="M126 174c0-31 25-56 56-56h148c31 0 56 25 56 56v164c0 31-25 56-56 56H182c-31 0-56-25-56-56V174Z" fill="#0f172a" opacity=".92"/>
<path d="M176 194h160v44H176v-44Zm0 70h116v44H176v-44Zm0 70h160v44H176v-44Z" fill="#f8fafc"/>
<circle cx="342" cy="286" r="34" fill="#f59e0b"/>
</svg>"""

SERVICE_WORKER_SCRIPT = """
// Sana's app helper only makes "Install app" work. It does not handle page
// loads: the browser loads every page itself, exactly like a normal website.
// (Handling page loads here broke filtering in some desktop browsers, where
// blockers stopped the helper's requests.) It also deletes anything older
// versions of this helper saved.
self.addEventListener('install', () => {
  self.skipWaiting();
});
self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});
""".strip() + "\n"


def register_install_assets(app, deps):
    """deps: dashboard_theme (returns the saved theme colours)."""

    def pwa_manifest():
        manifest = {
            "name": "Sana-Chan Bot and App",
            "short_name": "Sana-Chan",
            "description": "Sana-Chan submissions, games, moderation, and server tools.",
            "start_url": url_for("app_home"),
            "scope": "/",
            "display": "standalone",
            "display_override": ["window-controls-overlay", "standalone", "browser"],
            "background_color": "#0f172a",
            "theme_color": deps["dashboard_theme"]().get("primary", "#4f46e5"),
            "orientation": "any",
            "categories": ["social", "utilities", "entertainment"],
            "icons": [
                {
                    "src": url_for("pwa_icon", _external=False),
                    "sizes": "any",
                    "type": "image/svg+xml",
                    "purpose": "any maskable",
                }
            ],
            "shortcuts": [
                {"name": "Submissions", "url": url_for("index"), "description": "Open Sana-Chan submissions."},
                {"name": "My Account", "url": url_for("account_home"), "description": "Open your Sana-Chan account."},
                {"name": "Guessing", "url": url_for("guessing_leaderboard"), "description": "Open guessing leaderboards."},
            ],
        }
        return Response(
            json.dumps(manifest, indent=2) + "\n",
            mimetype="application/manifest+json",
            headers={"Cache-Control": "public, max-age=300"},
        )


    def pwa_icon():
        svg = ICON_SVG
        return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


    def pwa_service_worker():
        script = SERVICE_WORKER_SCRIPT
        return Response(
            script,
            mimetype="application/javascript",
            headers={
                "Cache-Control": "public, max-age=300",
                "Service-Worker-Allowed": "/",
            },
        )

    app.add_url_rule("/manifest.webmanifest", "pwa_manifest", pwa_manifest)
    app.add_url_rule("/app-icon.svg", "pwa_icon", pwa_icon)
    app.add_url_rule("/sw.js", "pwa_service_worker", pwa_service_worker)
