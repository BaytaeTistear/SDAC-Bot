"""Custom pages: whole website pages written from scratch by Full Site Access.

Routes
/admin/custom-pages                    list pages, make a new one, upload files
/admin/custom-pages/<slug>             edit one page (code, settings, schedule)
/admin/custom-pages/<slug>/compare     what changed between two versions
/admin/custom-pages/<slug>/preview     unsaved code shown inside the website
/p/<slug>                              the published page (?draft=1 for owners)
/page-files/<name>                     files uploaded for the pages

Nothing in a page is filtered: HTML, CSS, JavaScript, iframes and embeds all
work. To keep that safe, every page is served sealed off (a Content-Security-
Policy "sandbox" without allow-same-origin). The browser then treats the page
as coming from nowhere: its scripts run, but they cannot read the site's
cookies or act as the person viewing it. Sealed pages can still read the
site's public data feeds (/api/...), which allow any origin. A Full Site
Access user can mark a page "Trusted" when it really needs to use the site as
the viewer; trusted pages are listed at the top of the Custom Pages screen.
"""

import difflib
import html
import mimetypes
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, abort, g, make_response, redirect, request, send_from_directory, url_for

from database_backend import using_postgres


SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,58}[a-z0-9])?$")
LAYOUTS = {
    "site": "Inside the website (menu and theme around it)",
    "blank": "Blank page (only your code)",
}
VISIBILITY = {
    "public": "Everyone",
    "logged_in": "Signed-in users",
    "staff": "Moderators and up",
    "full_access": "Full Site Access only",
}
# Everything a page might want, except allow-same-origin: without it the page
# cannot touch the site's logins, whatever its scripts do.
SANDBOX_POLICY = (
    "sandbox allow-scripts allow-forms allow-popups allow-popups-to-escape-sandbox "
    "allow-modals allow-downloads allow-presentation allow-pointer-lock "
    "allow-orientation-lock allow-top-navigation-by-user-activation"
)
FILE_LIMIT_BYTES = 25 * 1024 * 1024
HISTORY_LIMIT = 30
DESCRIPTION_LIMIT = 300
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg"}

# Public feeds a page can read with fetch(), sealed off or not.
DATA_FEEDS = [
    ("/api/servers", "Public servers with their submission and guessing totals."),
    ("/api/server/SERVER_ID", "One server's totals and its 20 latest submissions, with links to their pictures and videos."),
    ("/api/levels/SERVER_ID", "The XP leaderboard of a server with levels turned on (add ?limit=50 for more)."),
    ("/api/leaderboard", "This month's guessing-game leaderboard across public servers."),
    ("/api/stats", "Totals across all public servers."),
    ("/api/v1/community?type=event", "Approved community events (or type=meetup)."),
    ("/api/v1/quotes", "Approved community quotes."),
]

TEMPLATES = {
    "simple": "Simple page",
    "event": "Event with a countdown",
    "rules": "Rules",
    "links": "Links",
    "gallery": "Latest submissions gallery",
    "leaderboard": "XP leaderboard",
}

_SIMPLE = """<h1>{title}</h1>
<p>Write anything here: HTML, <code>&lt;style&gt;</code> and <code>&lt;script&gt;</code> all work.</p>
"""

_EVENT = """<style>
  .ev {{ max-width: 40rem; margin: 0 auto; text-align: center; }}
  .ev-count {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 1rem; margin: 1.5rem 0; }}
  .ev-count div {{ min-width: 5rem; padding: .75rem; border-radius: 12px; background: rgba(192, 38, 90, .12); }}
  .ev-count strong {{ display: block; font-size: 2rem; }}
</style>
<div class="ev">
  <h1>{title}</h1>
  <p>Tell people what's happening, where, and what to bring.</p>
  <div class="ev-count" id="ev-count" aria-live="polite"></div>
  <p id="ev-when"></p>
</div>
<script>
  // When the event starts, in your own time zone.
  const START = new Date("{start}");

  const box = document.getElementById("ev-count");
  document.getElementById("ev-when").textContent = "Starts " + START.toLocaleString();
  function tick() {{
    let left = Math.max(0, START - Date.now());
    if (!left) {{ box.textContent = "It's on now!"; return; }}
    const parts = [["days", 86400000], ["hours", 3600000], ["minutes", 60000], ["seconds", 1000]];
    box.replaceChildren(...parts.map(([label, size]) => {{
      const value = Math.floor(left / size);
      left -= value * size;
      const cell = document.createElement("div");
      const number = document.createElement("strong");
      number.textContent = value;
      cell.append(number, label);
      return cell;
    }}));
  }}
  tick();
  setInterval(tick, 1000);
</script>
"""

_RULES = """<style>
  .rules {{ max-width: 48rem; }}
  .rules ol {{ padding-left: 1.5rem; }}
  .rules li {{ margin: .75rem 0; }}
  .rules li strong {{ display: block; }}
</style>
<div class="rules">
  <h1>{title}</h1>
  <p>Please read these before joining in. Breaking them can get you a warning, a timeout or a ban.</p>
  <ol>
    <li><strong>Be kind.</strong> No harassment, hate speech or personal attacks.</li>
    <li><strong>Keep it safe for work.</strong> No NSFW pictures, videos or links.</li>
    <li><strong>No spoilers outside spoiler channels.</strong> Use spoiler tags for anything recent.</li>
    <li><strong>Post in the right channel.</strong> Check the channel topic first.</li>
    <li><strong>Listen to the moderators.</strong> If you disagree, message them privately.</li>
  </ol>
</div>
"""

_LINKS = """<style>
  .links {{ max-width: 28rem; margin: 0 auto; text-align: center; }}
  .links a {{ display: block; margin: .75rem 0; padding: .75rem 1rem; border-radius: 999px;
             background: #c0265a; color: #fff !important; text-decoration: none; font-weight: 500; }}
  .links a:hover {{ background: #a01f4b; }}
</style>
<div class="links">
  <h1>{title}</h1>
  <p>Everything in one place.</p>
  <a href="https://discord.com" target="_blank" rel="noopener">Join our Discord</a>
  <a href="https://www.youtube.com" target="_blank" rel="noopener">YouTube</a>
  <a href="https://www.twitch.tv" target="_blank" rel="noopener">Twitch</a>
  <a href="/">Latest submissions</a>
</div>
"""

_GALLERY = """<style>
  .gal {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); gap: 1rem; }}
  .gal figure {{ margin: 0; border-radius: 12px; overflow: hidden; background: rgba(127, 127, 127, .12); }}
  .gal img, .gal video {{ display: block; width: 100%; aspect-ratio: 16 / 10; object-fit: cover; }}
  .gal figcaption {{ padding: .5rem .75rem; font-size: .875rem; }}
</style>
<h1>{title}</h1>
<div class="gal" id="gallery" aria-live="polite">Loading...</div>
<script>
  // Leave empty to use the first public server, or put a server ID here.
  const SERVER_ID = "";

  async function loadGallery() {{
    const box = document.getElementById("gallery");
    try {{
      let id = SERVER_ID;
      if (!id) {{
        const servers = await (await fetch("/api/servers")).json();
        id = servers.servers.length ? servers.servers[0].id : "";
      }}
      if (!id) {{ box.textContent = "No public servers yet."; return; }}
      const data = await (await fetch("/api/server/" + id)).json();
      box.replaceChildren();
      for (const post of data.recent_submissions) {{
        const file = post.media[0];
        if (!file) continue;
        const figure = document.createElement("figure");
        const isVideo = (file.type || "").startsWith("video") || /\\.(mp4|webm|mov)$/i.test(file.url);
        const media = document.createElement(isVideo ? "video" : "img");
        media.src = file.url;
        if (isVideo) {{ media.controls = true; media.muted = true; }} else {{ media.alt = post.category || "Submission"; media.loading = "lazy"; }}
        const caption = document.createElement("figcaption");
        caption.textContent = post.username + (post.category ? " · " + post.category : "");
        figure.append(media, caption);
        box.append(figure);
      }}
      if (!box.children.length) box.textContent = "No pictures yet.";
    }} catch (error) {{
      box.textContent = "Couldn't load submissions right now.";
    }}
  }}
  loadGallery();
</script>
"""

_LEADERBOARD = """<style>
  .lb {{ max-width: 40rem; }}
  .lb table {{ width: 100%; border-collapse: collapse; }}
  .lb th, .lb td {{ padding: .5rem .75rem; text-align: left; border-bottom: 1px solid rgba(127, 127, 127, .3); }}
  .lb td:first-child {{ font-weight: 600; width: 3rem; }}
</style>
<div class="lb">
  <h1>{title}</h1>
  <table>
    <thead><tr><th scope="col">#</th><th scope="col">Member</th><th scope="col">Level</th><th scope="col">XP</th></tr></thead>
    <tbody id="board"><tr><td colspan="4">Loading...</td></tr></tbody>
  </table>
</div>
<script>
  // Leave empty to use the first public server, or put a server ID here.
  const SERVER_ID = "";

  async function loadBoard() {{
    const body = document.getElementById("board");
    const message = (text) => {{ body.innerHTML = "<tr><td colspan='4'></td></tr>"; body.querySelector("td").textContent = text; }};
    try {{
      let id = SERVER_ID;
      if (!id) {{
        const servers = await (await fetch("/api/servers")).json();
        id = servers.servers.length ? servers.servers[0].id : "";
      }}
      const response = id ? await fetch("/api/levels/" + id) : null;
      if (!response || !response.ok) {{ message("This server has no public leaderboard."); return; }}
      const data = await response.json();
      if (!data.leaderboard.length) {{ message("Nobody has XP yet."); return; }}
      body.replaceChildren(...data.leaderboard.map((row) => {{
        const tr = document.createElement("tr");
        for (const value of [row.rank, row.username, row.level, row.xp.toLocaleString()]) {{
          const td = document.createElement("td");
          td.textContent = value;
          tr.append(td);
        }}
        return tr;
      }}));
    }} catch (error) {{
      message("Couldn't load the leaderboard right now.");
    }}
  }}
  loadBoard();
</script>
"""

_FRAGMENTS = {
    "simple": _SIMPLE,
    "event": _EVENT,
    "rules": _RULES,
    "links": _LINKS,
    "gallery": _GALLERY,
    "leaderboard": _LEADERBOARD,
}

_BLANK_SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    :root {{ color-scheme: light dark; }}
    body {{ font-family: system-ui, sans-serif; line-height: 1.5; margin: 0; padding: 2rem; }}
  </style>
</head>
<body>
{body}</body>
</html>
"""


def starter_code(template, layout, title):
    """The code a new page starts with."""
    title = html.escape(title or "New page")
    start = (datetime.now() + timedelta(days=7)).replace(hour=20, minute=0, second=0, microsecond=0)
    fragment = _FRAGMENTS.get(template, _SIMPLE)
    body = fragment.format(title=title, start=start.strftime("%Y-%m-%dT%H:%M:%S"))
    if layout == "blank":
        return _BLANK_SHELL.format(title=title, body=body)
    return body


def _now():
    return datetime.now(timezone.utc)


def parse_utc(value):
    """An ISO time from the browser (or stored) as an aware UTC datetime, or None."""
    value = str(value or "").strip()
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def utc_text(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds") if moment else ""


def _table_columns(connection, table):
    if using_postgres():
        rows = connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?", (table,),
        ).fetchall()
        return {row[0] for row in rows}
    return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}


def ensure_custom_pages_schema(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS custom_pages (
            slug TEXT PRIMARY KEY,
            title TEXT NOT NULL DEFAULT '',
            draft_html TEXT NOT NULL DEFAULT '',
            published_html TEXT NOT NULL DEFAULT '',
            layout TEXT NOT NULL DEFAULT 'site',
            visibility TEXT NOT NULL DEFAULT 'public',
            in_menu INTEGER NOT NULL DEFAULT 0,
            trusted INTEGER NOT NULL DEFAULT 0,
            is_published INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT '',
            published_at TEXT NOT NULL DEFAULT ''
        )
    """)
    existing = _table_columns(connection, "custom_pages")
    for column in ("description", "share_image", "publish_at", "unpublish_at", "scheduled_html"):
        if column not in existing:
            connection.execute(f"ALTER TABLE custom_pages ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS custom_page_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            page_html TEXT NOT NULL DEFAULT '',
            saved_by TEXT NOT NULL DEFAULT '',
            saved_at TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT ''
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_custom_page_history
        ON custom_page_history (slug, id DESC)
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS custom_page_redirects (
            old_slug TEXT PRIMARY KEY,
            new_slug TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT ''
        )
    """)


def valid_slug(value):
    value = str(value or "").strip().casefold()
    return value if SLUG_PATTERN.match(value) else ""


def slug_from_title(title):
    slug = re.sub(r"[^a-z0-9]+", "-", str(title or "").casefold()).strip("-")
    return slug[:60].strip("-")


def is_full_document(page_html):
    return bool(re.search(r"<html[\s>]|<body[\s>]", page_html or "", re.IGNORECASE))


def site_layout_document(title, page_html):
    """Wrap a page body so the website adds its menu and theme around it."""
    if is_full_document(page_html):
        return page_html
    return (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{html.escape(title or 'Page')}</title>\n</head>\n<body>\n"
        f"<main class=\"sdac-custom-page\">\n{page_html}\n</main>\n</body>\n</html>\n"
    )


def absolute_url(value, root):
    value = str(value or "").strip()
    if not value:
        return ""
    if value.startswith("/") and not value.startswith("//"):
        return root.rstrip("/") + value
    return value if value.startswith(("https://", "http://")) else ""


def link_preview_tags(page, page_url, root):
    """Meta tags Discord (and other apps) read to show a link preview card."""
    title = page["title"] or page["slug"]
    description = page["description"] or ""
    image = absolute_url(page["share_image"], root)
    tags = [
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Sana-Chan">',
        f'<meta property="og:title" content="{html.escape(title, quote=True)}">',
        f'<meta property="og:url" content="{html.escape(page_url, quote=True)}">',
        '<meta name="theme-color" content="#c0265a">',
    ]
    if description:
        tags.append(f'<meta name="description" content="{html.escape(description, quote=True)}">')
        tags.append(f'<meta property="og:description" content="{html.escape(description, quote=True)}">')
    if image:
        tags.append(f'<meta property="og:image" content="{html.escape(image, quote=True)}">')
        tags.append('<meta name="twitter:card" content="summary_large_image">')
    else:
        tags.append('<meta name="twitter:card" content="summary">')
    return "\n".join(tags) + "\n"


def add_head_tags(document, tags):
    head = re.search(r"<head\b[^>]*>", document, re.IGNORECASE)
    if head:
        return document[:head.end()] + "\n" + tags + document[head.end():]
    opening = re.search(r"<html\b[^>]*>", document, re.IGNORECASE)
    if opening:
        return document[:opening.end()] + "<head>\n" + tags + "</head>" + document[opening.end():]
    return tags + document


def apply_schedules(connection):
    """Publish or take down pages whose scheduled time has come."""
    ensure_custom_pages_schema(connection)
    rows = connection.execute(
        "SELECT slug,title,draft_html,scheduled_html,publish_at,unpublish_at FROM custom_pages "
        "WHERE publish_at <> '' OR unpublish_at <> ''"
    ).fetchall()
    now = _now()
    for row in rows:
        publish_at = parse_utc(row["publish_at"])
        if publish_at and publish_at <= now:
            code = row["scheduled_html"] or row["draft_html"]
            stamp = utc_text(now)
            connection.execute(
                "UPDATE custom_pages SET published_html=?, is_published=1, published_at=?, publish_at='', "
                "scheduled_html='', updated_at=? WHERE slug = ?",
                (code, stamp, stamp, row["slug"]),
            )
            connection.execute(
                "INSERT INTO custom_page_history (slug,title,page_html,saved_by,saved_at,note) VALUES (?,?,?,?,?,?)",
                (row["slug"], row["title"], code, "schedule", stamp, "Published on schedule"),
            )
        unpublish_at = parse_utc(row["unpublish_at"])
        if unpublish_at and unpublish_at <= now:
            connection.execute(
                "UPDATE custom_pages SET is_published=0, unpublish_at='', updated_at=? WHERE slug = ?",
                (utc_text(now), row["slug"]),
            )


def page_row(connection, slug):
    ensure_custom_pages_schema(connection)
    return connection.execute("SELECT * FROM custom_pages WHERE slug = ?", (slug,)).fetchone()


def redirect_target(connection, slug):
    ensure_custom_pages_schema(connection)
    row = connection.execute("SELECT new_slug FROM custom_page_redirects WHERE old_slug = ?", (slug,)).fetchone()
    return row["new_slug"] if row else ""


def all_pages(connection):
    apply_schedules(connection)
    return connection.execute(
        "SELECT slug,title,layout,visibility,in_menu,trusted,is_published,updated_at,updated_by,"
        "publish_at,unpublish_at,draft_html <> published_html AS has_changes FROM custom_pages ORDER BY title, slug"
    ).fetchall()


def can_view(visibility, viewer):
    """viewer: dict with signed_in, staff, full_access booleans."""
    if viewer.get("full_access"):
        return True
    if visibility == "public":
        return True
    if visibility == "logged_in":
        return bool(viewer.get("signed_in"))
    if visibility == "staff":
        return bool(viewer.get("staff"))
    return False


def menu_links(connection, viewer, current_slug=""):
    """Published pages the viewer may see that are set to show in the menu."""
    apply_schedules(connection)
    rows = connection.execute(
        "SELECT slug,title,visibility FROM custom_pages WHERE in_menu = 1 AND is_published = 1 ORDER BY title, slug"
    ).fetchall()
    return [
        {"label": row["title"] or row["slug"], "slug": row["slug"], "active": row["slug"] == current_slug}
        for row in rows
        if can_view(row["visibility"], viewer)
    ]


def safe_file_name(name):
    name = Path(str(name or "")).name
    stem, dot, suffix = name.rpartition(".")
    if not dot:
        stem, suffix = name, ""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-")[:60] or "file"
    suffix = re.sub(r"[^A-Za-z0-9]+", "", suffix)[:10].casefold()
    return f"{secrets.token_hex(4)}-{stem}" + (f".{suffix}" if suffix else "")


def human_size(size):
    size = float(size)
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def diff_rows(old_text, new_text):
    """Changed lines between two versions, with a few lines around each change."""
    rows = []
    old_line = new_line = 0
    for line in difflib.unified_diff(
        (old_text or "").splitlines(), (new_text or "").splitlines(), lineterm="", n=3,
    ):
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("@@"):
            numbers = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", line)
            old_line, new_line = (int(numbers.group(1)), int(numbers.group(2))) if numbers else (0, 0)
            rows.append({"kind": "hunk", "text": f"Around line {new_line}", "old": "", "new": ""})
            continue
        kind = {"+": "add", "-": "del"}.get(line[:1], "same")
        text = line[1:]
        if kind == "add":
            rows.append({"kind": kind, "text": text, "old": "", "new": new_line})
            new_line += 1
        elif kind == "del":
            rows.append({"kind": kind, "text": text, "old": old_line, "new": ""})
            old_line += 1
        else:
            rows.append({"kind": kind, "text": text, "old": old_line, "new": new_line})
            old_line += 1
            new_line += 1
    return rows


SHARED_STYLE = r"""
<style>
.cp-tags { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: .5rem; }
.cp-tag { border: 1px solid var(--ui-border); border-radius: 999px; padding: 0 .5rem; font-size: var(--fs-xs); color: var(--ui-muted); }
.cp-tag.trusted { border-color: var(--ui-danger); color: var(--ui-danger) !important; }
.cp-tag.live { border-color: var(--ui-success); color: var(--ui-success-text) !important; }
.cp-tag.soon { border-color: var(--ui-primary); color: var(--ui-link) !important; }
.cp-check { display: flex !important; gap: .5rem; align-items: flex-start; }
.cp-check input { margin-top: .25rem; flex: none; }
.cp-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: .75rem 1rem; align-items: end; }
.cp-fields label { display: grid; gap: .25rem; }
.cp-find[hidden], .cp-check[hidden] { display: none !important; }
</style>
"""

LIST_BODY = SHARED_STYLE + r"""
<style>
.cp-grid { display: grid; gap: 1rem; }
.cp-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: .5rem 1rem; align-items: center; padding: .75rem 1rem; border: 1px solid var(--ui-border); border-radius: var(--ui-radius); }
.cp-row h3 { margin: 0; font-size: var(--fs-md) !important; }
.cp-row p { margin: .25rem 0 0; color: var(--ui-muted); font-size: var(--fs-sm); }
.cp-file { display: grid; grid-template-columns: 4rem minmax(0, 1fr) auto; gap: .75rem; align-items: center; padding: .75rem 0; border-bottom: 1px solid var(--ui-border); }
.cp-thumb { width: 4rem; height: 4rem; border-radius: var(--ui-control-radius); background: var(--ui-raised); display: grid; place-items: center; overflow: hidden; font-size: var(--fs-xs); color: var(--ui-muted); text-transform: uppercase; }
.cp-thumb img { width: 100%; height: 100%; object-fit: cover; }
.cp-file code { overflow-wrap: anywhere; }
.cp-file p { margin: .25rem 0 0; color: var(--ui-muted); font-size: var(--fs-sm); }
</style>

{% if trusted_pages %}
<section class="panel warning">
  <h2>Trusted pages</h2>
  <p>These pages run as part of the website, so their scripts can do anything the person viewing them can do. Only keep a page trusted if it needs that.</p>
  <ul>{% for page in trusted_pages %}<li><a href="{{ url_for('custom_pages.edit', slug=page.slug) }}">{{ page.title or page.slug }}</a> <code>/p/{{ page.slug }}</code></li>{% endfor %}</ul>
</section>
{% endif %}

<section class="panel">
  <h2>Make a new page</h2>
  <form method="post" action="{{ url_for('custom_pages.create') }}" class="cp-fields">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <label>Title<input name="title" maxlength="120" required placeholder="Event rules"></label>
    <label>Address <small>letters, numbers and dashes</small><input name="slug" maxlength="60" pattern="[a-z0-9][a-z0-9-]*" placeholder="event-rules (made from the title if blank)"></label>
    <label>Start from
      <select name="template">{% for key, label in templates.items() %}<option value="{{ key }}">{{ label }}</option>{% endfor %}</select>
    </label>
    <label>Layout
      <select name="layout">{% for key, label in layouts.items() %}<option value="{{ key }}">{{ label }}</option>{% endfor %}</select>
    </label>
    <button type="submit">Make page</button>
  </form>
</section>

<section class="panel">
  <h2>Your pages</h2>
  {% if pages %}
  <div class="cp-grid">
    {% for page in pages %}
    <div class="cp-row">
      <div>
        <h3><a href="{{ url_for('custom_pages.edit', slug=page.slug) }}">{{ page.title or page.slug }}</a></h3>
        <p><code>/p/{{ page.slug }}</code> · {{ visibility[page.visibility] or page.visibility }} · {{ 'Blank page' if page.layout == 'blank' else 'Inside the website' }}{% if page.updated_at %} · changed <span data-utc="{{ page.updated_at }}">{{ page.updated_at[:16].replace('T', ' ') }} UTC</span> by {{ page.updated_by }}{% endif %}</p>
        <div class="cp-tags">
          {% if page.is_published %}<span class="cp-tag live">Published</span>{% else %}<span class="cp-tag">Not published</span>{% endif %}
          {% if page.is_published and page.has_changes %}<span class="cp-tag">Unpublished changes</span>{% endif %}
          {% if page.publish_at %}<span class="cp-tag soon">Goes live <span data-utc="{{ page.publish_at }}">{{ page.publish_at }}</span></span>{% endif %}
          {% if page.unpublish_at %}<span class="cp-tag soon">Comes down <span data-utc="{{ page.unpublish_at }}">{{ page.unpublish_at }}</span></span>{% endif %}
          {% if page.in_menu %}<span class="cp-tag">In the menu</span>{% endif %}
          {% if page.trusted %}<span class="cp-tag trusted">Trusted</span>{% else %}<span class="cp-tag">Sealed off</span>{% endif %}
        </div>
      </div>
      <div class="actions">
        <a class="button" href="{{ url_for('custom_pages.edit', slug=page.slug) }}">Edit</a>
        {% if page.is_published %}<a class="button secondary" href="{{ url_for('custom_pages.view', slug=page.slug) }}">View</a>{% endif %}
      </div>
    </div>
    {% endfor %}
  </div>
  {% else %}
  <div class="empty"><strong>No custom pages yet.</strong>Make one above; it stays hidden until you publish it.</div>
  {% endif %}
</section>

<section class="panel">
  <h2>Files for your pages</h2>
  <p class="muted">Pictures, fonts, scripts or anything else your pages use, up to {{ file_limit }} each.{% if files %} {{ files|length }} file{{ '' if files|length == 1 else 's' }}, {{ files_total }} in all.{% endif %}</p>
  <form method="post" action="{{ url_for('custom_pages.upload') }}" enctype="multipart/form-data" class="actions">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <label>File <input type="file" name="file" required></label>
    <button type="submit">Upload</button>
  </form>
  {% if files %}
  <div>
    {% for file in files %}
    <div class="cp-file">
      <div class="cp-thumb">{% if file.is_image %}<img src="{{ file.url }}" alt="" width="64" height="64" loading="lazy">{% else %}{{ file.kind }}{% endif %}</div>
      <div>
        <code>{{ file.url }}</code>
        <p>{{ file.size }} · uploaded <span data-utc="{{ file.uploaded }}">{{ file.uploaded }}</span> ·
          {% if file.used_by %}used by {% for page in file.used_by %}<a href="{{ url_for('custom_pages.edit', slug=page.slug) }}">{{ page.title }}</a>{{ ', ' if not loop.last }}{% endfor %}{% else %}not used by any page{% endif %}</p>
      </div>
      <div class="actions">
        <button type="button" class="secondary" data-copy="{{ file.url }}" aria-label="Copy the address of {{ file.name }}">Copy address</button>
        <form method="post" action="{{ url_for('custom_pages.delete_file') }}" onsubmit='return confirm({{ (("Delete " ~ file.name ~ "? " ~ (("It is used by " ~ (file.used_by|map(attribute="title")|join(", ")) ~ ", which will show it as missing.") if file.used_by else "No page uses it.")))|tojson }})'>
          <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
          <input type="hidden" name="name" value="{{ file.name }}">
          <button type="submit" class="secondary" aria-label="Delete {{ file.name }}">Delete</button>
        </form>
      </div>
    </div>
    {% endfor %}
  </div>
  {% else %}
  <div class="empty"><strong>No files yet.</strong>Uploaded files show here with the address to use.</div>
  {% endif %}
</section>
<script>
document.querySelectorAll('[data-utc]').forEach(function (el) {
  var moment = new Date(el.getAttribute('data-utc'));
  if (!isNaN(moment)) el.textContent = moment.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
});
document.querySelectorAll('[data-copy]').forEach(function (button) {
  button.addEventListener('click', function () {
    var text = location.origin + button.getAttribute('data-copy');
    var done = function () { button.textContent = 'Copied'; setTimeout(function () { button.textContent = 'Copy address'; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, function () { prompt('Copy this address', text); });
    else prompt('Copy this address', text);
  });
});
</script>
"""

EDIT_BODY = SHARED_STYLE + r"""
<style>
.cp-editor-wrap { display: grid; gap: 1rem; grid-template-columns: minmax(0, 1fr); }
@media (min-width: 80rem) { .cp-editor-wrap { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); } }
.cp-editor { --cp-mono: SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace; --cp-size: 14px;
  position: relative; display: grid; grid-template-columns: auto minmax(0, 1fr); height: 34rem; min-height: 12rem;
  border: 1px solid var(--ui-border); border-radius: var(--ui-radius); background: var(--ui-input-bg); overflow: hidden; resize: vertical; }
@media (pointer: coarse) { .cp-editor { --cp-size: 16px; } }
.cp-gutter { position: relative; overflow: hidden; min-width: 3.25rem; background: var(--ui-raised); border-right: 1px solid var(--ui-border); }
.cp-gutter pre, .cp-layer, .cp-marks { margin: 0; padding: 12px; font: var(--cp-size)/1.5 var(--cp-mono); white-space: pre; tab-size: 2; }
.cp-gutter pre { text-align: right; color: var(--ui-muted); padding-left: 8px; user-select: none; }
.cp-scroller { position: relative; overflow: hidden; }
.cp-layer, .cp-marks { position: absolute; top: 0; left: 0; min-width: 100%; pointer-events: none; color: var(--ui-text); }
.cp-marks { color: transparent; }
.cp-marks mark { color: transparent; background: rgba(255, 193, 7, .45); border-radius: 2px; }
body.sdac-theme .cp-editor textarea.cp-code {
  position: absolute; inset: 0; width: 100%; height: 100%; min-height: 0 !important; margin: 0; padding: 12px !important;
  border: 0 !important; border-radius: 0 !important; background: transparent !important; box-shadow: none !important;
  color: transparent !important; -webkit-text-fill-color: transparent; caret-color: var(--ui-text);
  font: var(--cp-size)/1.5 var(--cp-mono) !important; white-space: pre; overflow: auto; resize: none; tab-size: 2; }
body.sdac-theme .cp-editor textarea.cp-code::selection { background: rgba(192, 38, 90, .3); }
.cp-layer .t { color: #c0265a; } .cp-layer .a { color: #8a5300; } .cp-layer .s { color: #1a7f37; }
.cp-layer .c { color: var(--ui-muted); font-style: italic; } .cp-layer .k { color: #0b5cad; } .cp-layer .n { color: #a34700; }
html.sdac-dark .cp-layer .t { color: #f58fae; } html.sdac-dark .cp-layer .a { color: #f5c46b; } html.sdac-dark .cp-layer .s { color: #7ee2a8; }
html.sdac-dark .cp-layer .k { color: #7cc4ff; } html.sdac-dark .cp-layer .n { color: #ffb070; }
.cp-status { display: flex; flex-wrap: wrap; justify-content: space-between; gap: .5rem; margin-top: .25rem; color: var(--ui-muted); font-size: var(--fs-sm); }
.cp-find { display: flex; flex-wrap: wrap; gap: .5rem; align-items: end; margin-bottom: .5rem; padding: .75rem; border: 1px solid var(--ui-border); border-radius: var(--ui-radius); background: var(--ui-raised); }
.cp-find label { display: grid; gap: .25rem; }
.cp-find .cp-check { align-self: center; }
.cp-preview-bar { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; margin-bottom: .5rem; }
.cp-preview-bar button[aria-pressed="true"] { color: #fff !important; background: var(--ui-primary) !important; border-color: var(--ui-primary) !important; }
.cp-preview-box { display: flex; overflow: auto; height: 34rem; border: 1px solid var(--ui-border); border-radius: var(--ui-radius); background: var(--ui-raised); }
.cp-preview { flex: none; margin: 0 auto; width: 100%; height: 100%; border: 0; background: #fff; }
.cp-trust { border: 1px solid var(--ui-danger); border-radius: var(--ui-radius); padding: .75rem 1rem; margin-top: 1rem; }
.cp-card { max-width: 26rem; border-left: 4px solid #c0265a; border-radius: 4px; padding: .75rem 1rem; background: var(--ui-raised); }
.cp-card small { color: var(--ui-muted); }
.cp-card strong { display: block; color: var(--ui-link); margin: .25rem 0; }
.cp-card p { margin: 0 0 .5rem; font-size: var(--fs-sm); }
.cp-card img { display: block; max-width: 100%; max-height: 12rem; border-radius: 4px; }
.cp-history li { margin: .5rem 0; }
.cp-history form { display: inline; }
.cp-toolbar { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; }
.cp-feeds code { overflow-wrap: anywhere; }
</style>
<p><a href="{{ url_for('custom_pages.manage') }}">All custom pages</a> · Address <code>/p/{{ page.slug }}</code> ·
  {% if page.is_published %}<a href="{{ url_for('custom_pages.view', slug=page.slug) }}">View published page</a>{% else %}Not published yet{% endif %} ·
  <a href="{{ url_for('custom_pages.view', slug=page.slug, draft=1) }}" target="_blank" rel="noopener">Open saved draft in a new tab</a>
  {% if page.is_published and page.draft_html != page.published_html %} · <a href="{{ url_for('custom_pages.compare', slug=page.slug, old='published', new='draft') }}">See what changed since publishing</a>{% endif %}</p>

<form method="post" id="cp-form" action="{{ url_for('custom_pages.edit', slug=page.slug) }}">
  <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
  <section class="panel">
    <h2>Page settings</h2>
    <div class="cp-fields">
      <label>Title<input name="title" id="cp-title" maxlength="120" value="{{ page.title }}" required></label>
      <label>Layout
        <select name="layout" id="cp-layout">{% for key, label in layouts.items() %}<option value="{{ key }}" {% if page.layout == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select>
      </label>
      <label>Who can see it
        <select name="visibility">{% for key, label in visibility.items() %}<option value="{{ key }}" {% if page.visibility == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select>
      </label>
      <label class="cp-check"><input type="checkbox" name="in_menu" value="1" {% if page.in_menu %}checked{% endif %}> <span>Show in the website menu<br><small>Under "Pages", for people who can see it.</small></span></label>
    </div>
    <div class="cp-trust">
      <label class="cp-check"><input type="checkbox" name="trusted" value="1" {% if page.trusted %}checked{% endif %}>
        <span><strong>Trusted: let this page act as the person viewing it</strong><br>
        <small>Off (recommended): the page is sealed off. Scripts, styles, embeds and Sana's public data feeds all work, but the page can't use anyone's login on this website.
        On: the page runs as part of the website, so its scripts can do anything the viewer can, like delete submissions or change settings. Only turn this on for code you wrote or fully understand.</small></span></label>
    </div>
  </section>

  <section class="panel">
    <h2>Link preview</h2>
    <p class="muted">What Discord and other apps show when someone pastes the page's link.</p>
    <div class="cp-fields">
      <label>Description <small>up to {{ description_limit }} characters</small><textarea name="description" id="cp-description" maxlength="{{ description_limit }}" rows="3">{{ page.description }}</textarea></label>
      <div class="cp-fields" style="grid-template-columns: 1fr">
        <label>Picture address<input name="share_image" id="cp-share-image" value="{{ page.share_image }}" placeholder="/page-files/... or https://..."></label>
        {% if image_files %}
        <label>Or pick an uploaded picture
          <select id="cp-image-pick"><option value="">Choose...</option>{% for file in image_files %}<option value="{{ file.url }}">{{ file.name }}</option>{% endfor %}</select>
        </label>
        {% endif %}
      </div>
    </div>
    <p class="muted" style="margin-top:1rem">How it will look:</p>
    <div class="cp-card" aria-label="Link preview example">
      <small>Sana-Chan</small>
      <strong id="cp-card-title">{{ page.title }}</strong>
      <p id="cp-card-description">{{ page.description }}</p>
      <img id="cp-card-image" alt="" {% if page.share_image %}src="{{ page.share_image }}"{% else %}hidden{% endif %}>
    </div>
  </section>

  <section class="panel">
    <h2>Code</h2>
    <p class="muted" id="cp-layout-help" data-site="Write the inside of the page; the website adds its menu and theme around it. Paste a whole document instead if you want your own &lt;head&gt;." data-blank="A blank page shows exactly this code, so write a whole document from &lt;!DOCTYPE html&gt;."></p>
    <div class="cp-toolbar" style="margin-bottom:.5rem">
      <button type="button" class="secondary" id="cp-open-find">Find and replace</button>
      <span class="muted">Ctrl+S saves a draft · Ctrl+F finds · Tab indents · press Esc, then Tab, to leave the code box</span>
    </div>
    <div class="cp-find" id="cp-find" hidden>
      <label>Find<input id="cp-find-text" type="search" autocomplete="off"></label>
      <label>Replace with<input id="cp-replace-text" autocomplete="off"></label>
      <label class="cp-check"><input type="checkbox" id="cp-find-case"> Match case</label>
      <button type="button" class="secondary" id="cp-find-prev">Previous</button>
      <button type="button" class="secondary" id="cp-find-next">Next</button>
      <button type="button" class="secondary" id="cp-replace-one">Replace</button>
      <button type="button" class="secondary" id="cp-replace-all">Replace all</button>
      <span id="cp-find-count" class="muted" aria-live="polite"></span>
      <button type="button" class="secondary" id="cp-find-close">Close</button>
    </div>
    <div class="cp-editor-wrap">
      <div>
        <div class="cp-editor">
          <div class="cp-gutter" aria-hidden="true"><pre id="cp-lines">1</pre></div>
          <div class="cp-scroller">
            <pre class="cp-marks" id="cp-marks" aria-hidden="true"></pre>
            <pre class="cp-layer" id="cp-layer" aria-hidden="true"></pre>
            <textarea class="cp-code" id="cp-code" name="page_html" aria-label="Page code" spellcheck="false" autocapitalize="off" autocomplete="off" wrap="off">{{ page.draft_html }}</textarea>
          </div>
        </div>
        <div class="cp-status"><span id="cp-status" aria-live="polite">Line 1, column 1</span><span id="cp-dirty" aria-live="polite"></span></div>
      </div>
      <div>
        <div class="cp-preview-bar" role="group" aria-label="Preview size">
          <span class="muted">Preview:</span>
          <button type="button" class="secondary" data-width="375" aria-pressed="false">Phone</button>
          <button type="button" class="secondary" data-width="768" aria-pressed="false">Tablet</button>
          <button type="button" class="secondary" data-width="" aria-pressed="true">Full width</button>
          <label class="cp-check" id="cp-with-site-label"><input type="checkbox" id="cp-with-site"> With the website around it</label>
        </div>
        <div class="cp-preview-box">
          <iframe class="cp-preview" id="cp-preview" name="cp-preview-frame" title="Live preview" sandbox="allow-scripts allow-forms allow-modals allow-popups"></iframe>
        </div>
      </div>
    </div>
    <div class="cp-toolbar" style="margin-top:1rem">
      <button type="submit" name="action" value="publish">Publish</button>
      <button type="submit" name="action" value="draft" class="secondary">Save draft</button>
      {% if page.is_published %}<button type="submit" name="action" value="unpublish" class="secondary" onclick="return confirm('Take this page down? Visitors will get a not-found page until you publish again.')">Unpublish</button>{% endif %}
      {% if page.is_published and page.draft_html != page.published_html %}<button type="submit" name="action" value="discard" class="secondary" onclick="return confirm('Throw away the draft and go back to the published code?')">Discard draft</button>{% endif %}
    </div>
    <details class="cp-feeds" style="margin-top:1rem">
      <summary>Sana's data your page can use</summary>
      <p class="muted">Read these with <code>fetch()</code>, even on a sealed-off page. Each returns JSON. Replace SERVER_ID with a server's ID, which <code>/api/servers</code> lists.</p>
      <ul>{% for path, about in feeds %}<li><code>{{ path }}</code> {{ about }}</li>{% endfor %}</ul>
      <p class="muted">Example: <code>const data = await (await fetch("/api/servers")).json();</code></p>
    </details>
  </section>

  <section class="panel">
    <h2>Schedule</h2>
    <p class="muted">Times are in your own time zone. Scheduling a publish freezes the code as it is when you press the button, so you can keep editing the draft.</p>
    {% if page.publish_at or page.unpublish_at %}
    <p>{% if page.publish_at %}Goes live <strong data-utc="{{ page.publish_at }}">{{ page.publish_at }}</strong>. {% endif %}{% if page.unpublish_at %}Comes down <strong data-utc="{{ page.unpublish_at }}">{{ page.unpublish_at }}</strong>.{% endif %}</p>
    {% endif %}
    <div class="cp-fields">
      <label>Publish at<input type="datetime-local" data-utc-input="{{ page.publish_at }}" id="cp-publish-local"></label>
      <label>Take down at<input type="datetime-local" data-utc-input="{{ page.unpublish_at }}" id="cp-unpublish-local"></label>
      <input type="hidden" name="publish_at" id="cp-publish-at">
      <input type="hidden" name="unpublish_at" id="cp-unpublish-at">
      <div class="cp-toolbar">
        <button type="submit" name="action" value="schedule" class="secondary">Save schedule</button>
        {% if page.publish_at or page.unpublish_at %}<button type="submit" name="action" value="clear_schedule" class="secondary">Clear schedule</button>{% endif %}
      </div>
    </div>
  </section>
</form>

<form method="post" id="cp-preview-form" action="{{ url_for('custom_pages.preview', slug=page.slug) }}" hidden>
  <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
  <input type="hidden" name="page_html">
  <input type="hidden" name="title">
</form>

<section class="panel">
  <h2>History</h2>
  {% if history %}
  <ul class="cp-history">
    {% for item in history %}
    <li><span data-utc="{{ item.saved_at }}">{{ item.saved_at[:16].replace('T', ' ') }} UTC</span> · {{ item.note }} by {{ item.saved_by }} ·
      <a href="{{ url_for('custom_pages.compare', slug=page.slug, old=item.id, new='draft') }}">Compare with the draft</a> ·
      <form method="post" action="{{ url_for('custom_pages.restore', slug=page.slug) }}">
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="history_id" value="{{ item.id }}">
        <button type="submit" class="secondary" aria-label="Put this version back as the draft">Use as draft</button>
      </form>
    </li>
    {% endfor %}
  </ul>
  {% else %}
  <div class="empty"><strong>No saved versions yet.</strong>Each save and publish is kept here so you can go back.</div>
  {% endif %}
</section>

<section class="panel">
  <h2>Address and copies</h2>
  <form method="post" action="{{ url_for('custom_pages.change_address', slug=page.slug) }}" class="cp-fields">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <label>New address <small>the old one will forward here</small><input name="new_slug" maxlength="60" pattern="[a-z0-9][a-z0-9-]*" value="{{ page.slug }}" required></label>
    <button type="submit" class="secondary">Change address</button>
  </form>
  <form method="post" action="{{ url_for('custom_pages.duplicate', slug=page.slug) }}" style="margin-top:1rem">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <button type="submit" class="secondary">Duplicate this page</button>
    <span class="muted">The copy starts unpublished, sealed off and out of the menu.</span>
  </form>
</section>

<section class="panel">
  <h2>Delete this page</h2>
  <form method="post" action="{{ url_for('custom_pages.delete', slug=page.slug) }}" onsubmit='return confirm({{ ("Delete " ~ (page.title or page.slug) ~ " and all its saved versions? This cannot be undone.")|tojson }})'>
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <button type="submit" class="danger">Delete page</button>
  </form>
</section>

<script>
(function () {
  var code = document.getElementById('cp-code');
  var layer = document.getElementById('cp-layer');
  var marks = document.getElementById('cp-marks');
  var lines = document.getElementById('cp-lines');
  var status = document.getElementById('cp-status');
  var dirty = document.getElementById('cp-dirty');
  var form = document.getElementById('cp-form');
  var layout = document.getElementById('cp-layout');
  var frame = document.getElementById('cp-preview');
  var withSite = document.getElementById('cp-with-site');
  var withSiteLabel = document.getElementById('cp-with-site-label');
  var previewForm = document.getElementById('cp-preview-form');
  var help = document.getElementById('cp-layout-help');
  var saved = code.value;
  var previewTimer = null;
  var escaped = false;
  var match = null;

  /* ---- highlighting ---- */
  function esc(text) { return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
  function wrap(cls, text) { return '<span class="' + cls + '">' + esc(text) + '</span>'; }
  function tokens(src, re, classes) {
    var out = '', last = 0, found;
    re.lastIndex = 0;
    while ((found = re.exec(src))) {
      if (!found[0]) { re.lastIndex++; continue; }
      out += esc(src.slice(last, found.index));
      var cls = '';
      for (var i = 1; i < found.length; i++) { if (found[i] !== undefined) { cls = classes[i - 1]; break; } }
      out += cls ? wrap(cls, found[0]) : esc(found[0]);
      last = re.lastIndex;
    }
    return out + esc(src.slice(last));
  }
  var JS_RE = /(\/\/[^\n]*|\/\*[\s\S]*?(?:\*\/|$))|("(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|`(?:\\[\s\S]|[^`\\])*`?)|\b(const|let|var|function|return|if|else|for|while|do|break|continue|new|class|extends|import|from|export|default|async|await|try|catch|finally|throw|typeof|instanceof|in|of|switch|case|this|null|undefined|true|false)\b|(\b\d+(?:\.\d+)?\b)/g;
  var CSS_RE = /(\/\*[\s\S]*?(?:\*\/|$))|("(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|(@[\w-]+)|([\w-]+)(?=\s*:[^;{}]*(?:;|\}|$))|(#[0-9a-fA-F]{3,8}\b|-?\b\d+(?:\.\d+)?(?:px|rem|em|%|vh|vw|dvh|ms|s|deg|fr)?\b)/g;
  var ATTR_RE = /([^\s=\/>"']+)(?=\s*=)|("[^"]*"?|'[^']*'?)/g;
  function tag(text) {
    var parts = /^(<\/?)([A-Za-z][\w:-]*)([\s\S]*?)(\/?>)?$/.exec(text);
    if (!parts) return esc(text);
    return esc(parts[1]) + wrap('t', parts[2]) + tokens(parts[3], ATTR_RE, ['a', 's']) + (parts[4] ? esc(parts[4]) : '');
  }
  function highlight(src) {
    var out = '', last = 0, found, re = /<!--[\s\S]*?(?:-->|$)|<\/?[A-Za-z][^>]*>?/g;
    var lower = src.toLowerCase();
    while ((found = re.exec(src))) {
      out += esc(src.slice(last, found.index));
      var text = found[0];
      last = re.lastIndex;
      if (text.slice(0, 4) === '<!--') { out += wrap('c', text); continue; }
      out += tag(text);
      var open = /^<(script|style)\b/i.exec(text);
      if (open && text.slice(-2) !== '/>') {
        var name = open[1].toLowerCase();
        var close = lower.indexOf('</' + name, last);
        var end = close === -1 ? src.length : close;
        var inner = src.slice(last, end);
        out += name === 'script' ? tokens(inner, JS_RE, ['c', 's', 'k', 'n']) : tokens(inner, CSS_RE, ['c', 's', 'k', 'a', 'n']);
        last = end;
        re.lastIndex = end;
      }
    }
    return out + esc(src.slice(last));
  }
  function paintMarks() {
    if (!match) { marks.textContent = ''; return; }
    var v = code.value;
    marks.innerHTML = esc(v.slice(0, match.start)) + '<mark>' + esc(v.slice(match.start, match.start + match.length)) + '</mark>' + esc(v.slice(match.start + match.length)) + '\n';
  }
  function paint() {
    layer.innerHTML = highlight(code.value) + '\n';
    var count = code.value.split('\n').length;
    if (lines.getAttribute('data-count') !== String(count)) {
      var numbers = [];
      for (var i = 1; i <= count; i++) numbers.push(i);
      lines.textContent = numbers.join('\n') + '\n';
      lines.setAttribute('data-count', count);
    }
    paintMarks();
    sync();
  }
  function sync() {
    var shift = 'translate(' + (-code.scrollLeft) + 'px,' + (-code.scrollTop) + 'px)';
    layer.style.transform = shift;
    marks.style.transform = shift;
    lines.style.transform = 'translateY(' + (-code.scrollTop) + 'px)';
  }

  /* ---- caret position and matching brackets ---- */
  var OPENS = { '(': ')', '[': ']', '{': '}' }, CLOSES = { ')': '(', ']': '[', '}': '{' };
  function lineCol(pos) {
    var before = code.value.slice(0, pos);
    return [before.split('\n').length, pos - before.lastIndexOf('\n')];
  }
  function bracketMatch(pos) {
    var v = code.value, at = pos - 1, ch = v[at];
    if (!(ch in OPENS) && !(ch in CLOSES)) { at = pos; ch = v[at]; }
    var depth = 0, i;
    if (ch in OPENS) {
      for (i = at; i < v.length; i++) { if (v[i] === ch) depth++; else if (v[i] === OPENS[ch] && !--depth) return i; }
      return -1;
    }
    if (ch in CLOSES) {
      for (i = at; i >= 0; i--) { if (v[i] === ch) depth++; else if (v[i] === CLOSES[ch] && !--depth) return i; }
      return -1;
    }
    return null;
  }
  function updateStatus() {
    var spot = lineCol(code.selectionStart), text = 'Line ' + spot[0] + ', column ' + spot[1];
    var other = bracketMatch(code.selectionStart);
    if (other === -1) text += ' · no matching bracket';
    else if (other !== null) text += ' · matching bracket on line ' + lineCol(other)[0];
    status.textContent = text;
  }

  /* ---- editing ---- */
  function changed() {
    paint();
    updateStatus();
    dirty.textContent = code.value === saved ? '' : 'Changes not saved yet';
    clearTimeout(previewTimer);
    previewTimer = setTimeout(renderPreview, withSite.checked ? 900 : 400);
  }
  function insert(text, start, end) {
    code.focus();
    code.setSelectionRange(start, end);
    if (!document.execCommand || !document.execCommand('insertText', false, text)) {
      code.setRangeText(text, start, end, 'end');
      changed();
    }
  }
  code.addEventListener('input', changed);
  code.addEventListener('scroll', sync);
  ['keyup', 'click', 'select'].forEach(function (name) { code.addEventListener(name, updateStatus); });
  code.addEventListener('keydown', function (event) {
    var start = code.selectionStart, end = code.selectionEnd, v = code.value;
    var mod = event.ctrlKey || event.metaKey;
    if (event.key === 'Escape') { escaped = true; closeFind(); return; }
    if (event.key === 'Tab' && !mod && !event.altKey) {
      if (escaped) { escaped = false; return; }
      event.preventDefault();
      if (start === end && !event.shiftKey) { insert('  ', start, end); return; }
      var lineStart = v.lastIndexOf('\n', start - 1) + 1;
      var lineEnd = v.indexOf('\n', end > start ? end - 1 : end);
      if (lineEnd === -1) lineEnd = v.length;
      var block = v.slice(lineStart, lineEnd);
      var moved = event.shiftKey ? block.replace(/^ {1,2}/gm, '') : block.replace(/^/gm, '  ');
      insert(moved, lineStart, lineEnd);
      code.setSelectionRange(lineStart, lineStart + moved.length);
      return;
    }
    escaped = false;
    if (event.key === 'Enter' && !mod && !event.altKey && !event.shiftKey) {
      event.preventDefault();
      var from = v.lastIndexOf('\n', start - 1) + 1;
      var indent = /^[ \t]*/.exec(v.slice(from, start))[0];
      var before = v[start - 1];
      var extra = before in OPENS ? '  ' : '';
      if (extra && v[start] === OPENS[before]) {
        insert('\n' + indent + extra + '\n' + indent, start, end);
        var caret = start + 1 + indent.length + extra.length;
        code.setSelectionRange(caret, caret);
      } else {
        insert('\n' + indent + extra, start, end);
      }
      return;
    }
    if (mod && event.key.toLowerCase() === 's') { event.preventDefault(); form.querySelector('button[value="draft"]').click(); }
    if (mod && event.key.toLowerCase() === 'f') { event.preventDefault(); openFind(); }
    if (mod && event.key.toLowerCase() === 'h') { event.preventDefault(); openFind(true); }
  });

  /* ---- find and replace ---- */
  var findBar = document.getElementById('cp-find');
  var findText = document.getElementById('cp-find-text');
  var replaceText = document.getElementById('cp-replace-text');
  var matchCase = document.getElementById('cp-find-case');
  var findCount = document.getElementById('cp-find-count');
  function openFind(toReplace) {
    findBar.hidden = false;
    var picked = code.value.slice(code.selectionStart, code.selectionEnd);
    if (picked && picked.indexOf('\n') === -1) findText.value = picked;
    (toReplace ? replaceText : findText).focus();
    findText.select();
    countMatches();
  }
  function closeFind() { if (findBar.hidden) return; findBar.hidden = true; match = null; paintMarks(); }
  function haystack() { return matchCase.checked ? code.value : code.value.toLowerCase(); }
  function needle() { return matchCase.checked ? findText.value : findText.value.toLowerCase(); }
  function countMatches() {
    var n = needle();
    if (!n) { findCount.textContent = ''; return 0; }
    var h = haystack(), total = 0, at = 0, place = 0;
    while ((at = h.indexOf(n, at)) !== -1) { total++; if (match && at === match.start) place = total; at += n.length; }
    findCount.textContent = total ? (place ? place + ' of ' + total : total + ' found') : 'Not found';
    return total;
  }
  function show(at, length) {
    match = { start: at, length: length };
    code.setSelectionRange(at, at + length);
    var line = code.value.slice(0, at).split('\n').length;
    var height = parseFloat(getComputedStyle(code).lineHeight) || 21;
    code.scrollTop = Math.max(0, (line - 6) * height);
    paintMarks();
    sync();
    updateStatus();
  }
  function findNext(back) {
    var n = needle();
    if (!n) return;
    var h = haystack();
    var from = match ? (back ? match.start - 1 : match.start + match.length) : (back ? code.selectionStart - 1 : code.selectionEnd);
    var at = back ? h.lastIndexOf(n, Math.max(from, 0)) : h.indexOf(n, from);
    if (at === -1 || (back && from < 0)) at = back ? h.lastIndexOf(n) : h.indexOf(n);
    if (at === -1) { match = null; paintMarks(); countMatches(); return; }
    show(at, n.length);
    countMatches();
  }
  function replaceOne() {
    var n = needle();
    if (match && n && haystack().substr(match.start, match.length) === n) {
      var at = match.start;
      insert(replaceText.value, at, at + match.length);
      match = { start: at, length: replaceText.value.length };
    }
    findNext(false);
    findText.focus();
  }
  function replaceAll() {
    if (!findText.value) return;
    var total = countMatches();
    if (!total) return;
    var pattern = new RegExp(findText.value.replace(/[.*+?^$()|[\]\\{}]/g, '\\$&'), matchCase.checked ? 'g' : 'gi');
    var swap = replaceText.value;
    insert(code.value.replace(pattern, function () { return swap; }), 0, code.value.length);
    match = null;
    paintMarks();
    findCount.textContent = 'Replaced ' + total;
    findText.focus();
  }
  document.getElementById('cp-open-find').addEventListener('click', function () { openFind(); });
  document.getElementById('cp-find-next').addEventListener('click', function () { findNext(false); });
  document.getElementById('cp-find-prev').addEventListener('click', function () { findNext(true); });
  document.getElementById('cp-replace-one').addEventListener('click', replaceOne);
  document.getElementById('cp-replace-all').addEventListener('click', replaceAll);
  document.getElementById('cp-find-close').addEventListener('click', function () { closeFind(); code.focus(); });
  findText.addEventListener('input', function () { match = null; paintMarks(); countMatches(); });
  matchCase.addEventListener('change', function () { match = null; paintMarks(); countMatches(); });
  [findText, replaceText].forEach(function (box) {
    box.addEventListener('keydown', function (event) {
      if (event.key === 'Enter') { event.preventDefault(); if (box === replaceText) replaceOne(); else findNext(event.shiftKey); }
      if (event.key === 'Escape') { event.preventDefault(); closeFind(); code.focus(); }
    });
  });

  /* ---- preview ---- */
  var previewRun = 0;
  function renderPreview() {
    var run = ++previewRun;
    if (!(withSite.checked && layout.value === 'site')) { frame.srcdoc = code.value; return; }
    var data = new FormData(previewForm);
    data.set('page_html', code.value);
    data.set('title', document.getElementById('cp-title').value);
    fetch(previewForm.action, { method: 'POST', body: data, credentials: 'same-origin' })
      .then(function (response) { if (!response.ok) throw new Error(response.status); return response.text(); })
      .then(function (page) { if (run === previewRun) frame.srcdoc = page; })
      .catch(function () { if (run === previewRun) frame.srcdoc = '<p style="font-family:sans-serif">Couldn\'t load the preview with the website around it. Try turning it off and on again.</p>'; });
  }
  document.querySelectorAll('[data-width]').forEach(function (button) {
    button.addEventListener('click', function () {
      document.querySelectorAll('[data-width]').forEach(function (other) { other.setAttribute('aria-pressed', other === button ? 'true' : 'false'); });
      var width = button.getAttribute('data-width');
      frame.style.width = width ? width + 'px' : '100%';
    });
  });
  function layoutChanged() {
    var blank = layout.value === 'blank';
    help.textContent = help.getAttribute(blank ? 'data-blank' : 'data-site');
    withSiteLabel.hidden = blank;
    if (blank) withSite.checked = false;
    renderPreview();
  }
  withSite.addEventListener('change', renderPreview);
  layout.addEventListener('change', layoutChanged);

  /* ---- link preview card ---- */
  var cardTitle = document.getElementById('cp-card-title');
  var cardText = document.getElementById('cp-card-description');
  var cardImage = document.getElementById('cp-card-image');
  var shareImage = document.getElementById('cp-share-image');
  var pick = document.getElementById('cp-image-pick');
  document.getElementById('cp-title').addEventListener('input', function (event) { cardTitle.textContent = event.target.value; });
  document.getElementById('cp-description').addEventListener('input', function (event) { cardText.textContent = event.target.value; });
  function updateCardImage() {
    var value = shareImage.value.trim();
    cardImage.hidden = !value;
    if (value) cardImage.src = value;
  }
  shareImage.addEventListener('input', updateCardImage);
  if (pick) pick.addEventListener('change', function () { if (pick.value) { shareImage.value = pick.value; updateCardImage(); } });

  /* ---- times shown and sent in the browser's own time zone ---- */
  function pad(number) { return String(number).padStart(2, '0'); }
  document.querySelectorAll('[data-utc]').forEach(function (el) {
    var moment = new Date(el.getAttribute('data-utc'));
    if (!isNaN(moment)) el.textContent = moment.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
  });
  document.querySelectorAll('[data-utc-input]').forEach(function (input) {
    var moment = new Date(input.getAttribute('data-utc-input'));
    if (input.getAttribute('data-utc-input') && !isNaN(moment)) {
      input.value = moment.getFullYear() + '-' + pad(moment.getMonth() + 1) + '-' + pad(moment.getDate()) + 'T' + pad(moment.getHours()) + ':' + pad(moment.getMinutes());
    }
  });
  form.addEventListener('submit', function () {
    [['cp-publish-local', 'cp-publish-at'], ['cp-unpublish-local', 'cp-unpublish-at']].forEach(function (pair) {
      var local = document.getElementById(pair[0]).value;
      var moment = local ? new Date(local) : null;
      document.getElementById(pair[1]).value = moment && !isNaN(moment) ? moment.toISOString() : '';
    });
    saved = code.value;
  });
  window.addEventListener('beforeunload', function (event) {
    if (code.value !== saved) { event.preventDefault(); event.returnValue = ''; }
  });

  paint();
  updateStatus();
  layoutChanged();
})();
</script>
"""

COMPARE_BODY = r"""
<style>
.cp-diff { width: 100%; border-collapse: collapse; font: .875rem/1.5 SFMono-Regular, Menlo, Consolas, monospace; }
html body.sdac-theme table.cp-diff tbody td { padding: 0 .5rem !important; line-height: 1.6; white-space: pre-wrap; overflow-wrap: anywhere; border: 0 !important; vertical-align: top; background: transparent !important; }
.cp-diff td.num { width: 3.5rem; text-align: right; color: var(--ui-muted); user-select: none; }
html body.sdac-theme table.cp-diff tbody tr.add td { background: rgba(25, 135, 84, .2) !important; }
html body.sdac-theme table.cp-diff tbody tr.del td { background: rgba(220, 53, 69, .2) !important; }
html body.sdac-theme table.cp-diff tbody tr.hunk td { background: var(--ui-raised) !important; color: var(--ui-muted); padding: .25rem .5rem !important; }
.cp-diff .sign { width: 1.25rem; text-align: center; user-select: none; }
.cp-compare-pick { display: flex; flex-wrap: wrap; gap: .75rem; align-items: end; }
.cp-compare-pick label { display: grid; gap: .25rem; }
</style>
<p><a href="{{ url_for('custom_pages.edit', slug=page.slug) }}">Back to {{ page.title or page.slug }}</a></p>
<section class="panel">
  <h2>Compare versions</h2>
  <form method="get" class="cp-compare-pick">
    <label>Older<select name="old">{% for key, label in choices %}<option value="{{ key }}" {% if key == old_key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
    <label>Newer<select name="new">{% for key, label in choices %}<option value="{{ key }}" {% if key == new_key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select></label>
    <button type="submit" class="secondary">Compare</button>
  </form>
  <p class="muted">{{ added }} line{{ '' if added == 1 else 's' }} added, {{ removed }} removed.</p>
  {% if rows %}
  <table class="cp-diff">
    <tbody>
    {% for row in rows %}
      {% if row.kind == 'hunk' %}
      <tr class="hunk"><td colspan="4">{{ row.text }}</td></tr>
      {% else %}
      <tr class="{{ row.kind }}"><td class="num">{{ row.old }}</td><td class="num">{{ row.new }}</td><td class="sign" aria-label="{{ 'added' if row.kind == 'add' else ('removed' if row.kind == 'del' else 'unchanged') }}">{{ '+' if row.kind == 'add' else ('-' if row.kind == 'del' else '') }}</td><td>{{ row.text }}</td></tr>
      {% endif %}
    {% endfor %}
    </tbody>
  </table>
  {% else %}
  <div class="empty"><strong>These two versions are the same.</strong>Pick other versions above.</div>
  {% endif %}
</section>
"""


def create_custom_pages_blueprint(deps):
    """deps: is_full_access, is_signed_in, is_staff, require_login,
    require_csrf_token, database, add_admin_audit_log, web_actor, utc_now_iso,
    admin_tool_shell, files_dir (a function returning the uploads folder),
    public_url (optional: the site's public address, for link previews)."""
    bp = Blueprint("custom_pages", __name__)

    def files_dir():
        return Path(deps["files_dir"]())

    def viewer():
        return {
            "signed_in": bool(deps["is_signed_in"]()),
            "staff": bool(deps["is_staff"]()),
            "full_access": bool(deps["is_full_access"]()),
        }

    def require_full_access():
        response = deps["require_login"]()
        if response:
            return response
        if not deps["is_full_access"]():
            abort(403)
        return None

    def audit(connection, action, slug, details=""):
        actor_id, actor_name = deps["web_actor"]()
        deps["add_admin_audit_log"](connection, None, action, actor_id, actor_name, "custom_page", slug, details)

    def remember(connection, slug, title, page_html, note):
        _actor_id, actor_name = deps["web_actor"]()
        last = connection.execute(
            "SELECT page_html, title FROM custom_page_history WHERE slug = ? ORDER BY id DESC LIMIT 1", (slug,)
        ).fetchone()
        if last and last["page_html"] == page_html and last["title"] == title:
            return
        connection.execute(
            "INSERT INTO custom_page_history (slug,title,page_html,saved_by,saved_at,note) VALUES (?,?,?,?,?,?)",
            (slug, title, page_html, str(actor_name), deps["utc_now_iso"](), note),
        )
        connection.execute(
            "DELETE FROM custom_page_history WHERE slug = ? AND id NOT IN "
            "(SELECT id FROM custom_page_history WHERE slug = ? ORDER BY id DESC LIMIT ?)",
            (slug, slug, HISTORY_LIMIT),
        )

    def list_files(connection=None):
        folder = files_dir()
        if not folder.is_dir():
            return []
        pages = []
        if connection is not None:
            pages = connection.execute(
                "SELECT slug,title,draft_html,published_html,scheduled_html,share_image FROM custom_pages"
            ).fetchall()
        files = []
        for path in sorted(folder.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True):
            if not path.is_file():
                continue
            stat = path.stat()
            used_by = [
                {"slug": page["slug"], "title": page["title"] or page["slug"]}
                for page in pages
                if any(path.name in (page[key] or "") for key in ("draft_html", "published_html", "scheduled_html", "share_image"))
            ]
            suffix = path.suffix.casefold()
            files.append({
                "name": path.name,
                "url": url_for("custom_pages.file", name=path.name),
                "size": human_size(stat.st_size),
                "bytes": stat.st_size,
                "uploaded": utc_text(datetime.fromtimestamp(stat.st_mtime, timezone.utc)),
                "is_image": suffix in IMAGE_SUFFIXES,
                "kind": suffix.lstrip(".")[:4] or "file",
                "used_by": used_by,
            })
        return files

    def back(endpoint, notice, error=False, **values):
        return redirect(url_for(endpoint, notice=notice, error=1 if error else None, **values))

    def free_slug(connection, slug):
        """True when no page uses this address (an old forwarded address is fine)."""
        return page_row(connection, slug) is None

    def claim_slug(connection, slug):
        """A new page takes over an address that only forwarded somewhere."""
        connection.execute("DELETE FROM custom_page_redirects WHERE old_slug = ?", (slug,))

    @bp.route("/admin/custom-pages")
    def manage():
        response = require_full_access()
        if response:
            return response
        with deps["database"]() as connection:
            pages = all_pages(connection)
            files = list_files(connection)
        return deps["admin_tool_shell"](
            "Custom Pages",
            "Build whole website pages from scratch with your own HTML, CSS and JavaScript.",
            LIST_BODY,
            pages=pages,
            trusted_pages=[page for page in pages if page["trusted"]],
            files=files,
            files_total=human_size(sum(item["bytes"] for item in files)),
            layouts=LAYOUTS,
            templates=TEMPLATES,
            visibility=VISIBILITY,
            file_limit=human_size(FILE_LIMIT_BYTES),
        )

    @bp.route("/admin/custom-pages/new", methods=["POST"])
    def create():
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        title = str(request.form.get("title", "")).strip()[:120]
        raw_slug = str(request.form.get("slug", "")).strip()
        slug = valid_slug(raw_slug or slug_from_title(title))
        layout = request.form.get("layout", "site")
        layout = layout if layout in LAYOUTS else "site"
        template = request.form.get("template", "simple")
        template = template if template in TEMPLATES else "simple"
        if not title:
            return back("custom_pages.manage", "Give the page a title.", error=True)
        if not slug:
            return back("custom_pages.manage", "The address can only use lowercase letters, numbers and dashes (up to 60).", error=True)
        now = deps["utc_now_iso"]()
        _actor_id, actor_name = deps["web_actor"]()
        with deps["database"]() as connection:
            if not free_slug(connection, slug):
                return back("custom_pages.manage", f"There is already a page at /p/{slug}. Pick another address.", error=True)
            claim_slug(connection, slug)
            connection.execute(
                "INSERT INTO custom_pages (slug,title,draft_html,published_html,layout,visibility,in_menu,trusted,"
                "is_published,created_at,updated_at,updated_by,published_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (slug, title, starter_code(template, layout, title), "", layout, "public", 0, 0, 0, now, now, str(actor_name), ""),
            )
            audit(connection, "custom_page_created", slug, f"title={title}; layout={layout}; template={template}")
        return back("custom_pages.edit", "Page made. It stays hidden until you publish it.", slug=slug)

    @bp.route("/admin/custom-pages/<slug>", methods=["GET", "POST"])
    def edit(slug):
        response = require_full_access()
        if response:
            return response
        slug = valid_slug(slug)
        if not slug:
            abort(404)
        with deps["database"]() as connection:
            apply_schedules(connection)
            page = page_row(connection, slug)
            if not page:
                abort(404)
            if request.method == "POST":
                deps["require_csrf_token"]()
                return save_page(connection, page)
            history = connection.execute(
                "SELECT id,saved_by,saved_at,note FROM custom_page_history WHERE slug = ? ORDER BY id DESC LIMIT ?",
                (slug, HISTORY_LIMIT),
            ).fetchall()
            files = list_files()
        return deps["admin_tool_shell"](
            f"Edit: {page['title'] or slug}",
            "Your code runs exactly as written. Publish when it's ready.",
            EDIT_BODY,
            page=page, history=history, layouts=LAYOUTS, visibility=VISIBILITY, feeds=DATA_FEEDS,
            description_limit=DESCRIPTION_LIMIT,
            image_files=[item for item in files if item["is_image"]],
        )

    def save_page(connection, page):
        slug = page["slug"]
        action = request.form.get("action", "draft")
        title = str(request.form.get("title", page["title"])).strip()[:120] or page["title"]
        layout = request.form.get("layout", page["layout"])
        layout = layout if layout in LAYOUTS else page["layout"]
        visibility = request.form.get("visibility", page["visibility"])
        visibility = visibility if visibility in VISIBILITY else page["visibility"]
        in_menu = 1 if request.form.get("in_menu") == "1" else 0
        trusted = 1 if request.form.get("trusted") == "1" else 0
        description = re.sub(r"\s+", " ", str(request.form.get("description", page["description"]))).strip()[:DESCRIPTION_LIMIT]
        share_image = str(request.form.get("share_image", page["share_image"])).strip()[:500]
        if share_image and not absolute_url(share_image, "https://x"):
            return back("custom_pages.edit", "The picture address must start with /page-files/, https:// or http://.", error=True, slug=slug)
        draft_html = request.form.get("page_html", page["draft_html"]).replace("\r\n", "\n")
        published_html = page["published_html"]
        is_published = page["is_published"]
        published_at = page["published_at"]
        publish_at, unpublish_at, scheduled_html = page["publish_at"], page["unpublish_at"], page["scheduled_html"]
        if action == "publish":
            published_html, is_published, published_at = draft_html, 1, deps["utc_now_iso"]()
            notice = f"Published. Anyone allowed can see it at /p/{slug}."
            remember(connection, slug, title, draft_html, "Published")
        elif action == "unpublish":
            is_published = 0
            notice = "Taken down. The code is kept; publish again to bring it back."
        elif action == "discard":
            draft_html = published_html
            notice = "Draft thrown away; back to the published code."
        elif action == "schedule":
            go_live = parse_utc(request.form.get("publish_at"))
            come_down = parse_utc(request.form.get("unpublish_at"))
            now = _now()
            if not go_live and not come_down:
                return back("custom_pages.edit", "Pick a time to publish or to take the page down.", error=True, slug=slug)
            if (go_live and go_live <= now) or (come_down and come_down <= now):
                return back("custom_pages.edit", "Scheduled times must be in the future.", error=True, slug=slug)
            if go_live and come_down and come_down <= go_live:
                return back("custom_pages.edit", "The page must come down after it goes live.", error=True, slug=slug)
            publish_at, unpublish_at = utc_text(go_live), utc_text(come_down)
            scheduled_html = draft_html if go_live else ""
            remember(connection, slug, title, draft_html, "Scheduled")
            notice = "Schedule saved."
        elif action == "clear_schedule":
            publish_at = unpublish_at = scheduled_html = ""
            notice = "Schedule cleared."
        else:
            action = "draft"
            notice = "Draft saved. Visitors still see the published version." if is_published else "Draft saved."
            remember(connection, slug, title, draft_html, "Saved draft")
        _actor_id, actor_name = deps["web_actor"]()
        connection.execute(
            "UPDATE custom_pages SET title=?,draft_html=?,published_html=?,layout=?,visibility=?,in_menu=?,"
            "trusted=?,is_published=?,published_at=?,description=?,share_image=?,publish_at=?,unpublish_at=?,"
            "scheduled_html=?,updated_at=?,updated_by=? WHERE slug = ?",
            (title, draft_html, published_html, layout, visibility, in_menu, trusted, is_published,
             published_at, description, share_image, publish_at, unpublish_at, scheduled_html,
             deps["utc_now_iso"](), str(actor_name), slug),
        )
        details = (
            f"action={action}; layout={layout}; visibility={visibility}; menu={in_menu}; trusted={trusted}; "
            f"publish_at={publish_at or '-'}; unpublish_at={unpublish_at or '-'}"
        )
        audit(connection, f"custom_page_{action}", slug, details)
        if trusted != page["trusted"]:
            audit(connection, "custom_page_trusted" if trusted else "custom_page_sealed", slug, details)
        return back("custom_pages.edit", notice, slug=slug)

    @bp.route("/admin/custom-pages/<slug>/restore", methods=["POST"])
    def restore(slug):
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        slug = valid_slug(slug)
        with deps["database"]() as connection:
            if not slug or not page_row(connection, slug):
                abort(404)
            item = connection.execute(
                "SELECT * FROM custom_page_history WHERE id = ? AND slug = ?",
                (request.form.get("history_id", ""), slug),
            ).fetchone()
            if not item:
                return back("custom_pages.edit", "That version is gone.", error=True, slug=slug)
            connection.execute(
                "UPDATE custom_pages SET draft_html=?,updated_at=? WHERE slug = ?",
                (item["page_html"], deps["utc_now_iso"](), slug),
            )
            audit(connection, "custom_page_restored", slug, f"history_id={item['id']}")
        return back("custom_pages.edit", "That version is now the draft. Publish to make it live.", slug=slug)

    @bp.route("/admin/custom-pages/<slug>/compare")
    def compare(slug):
        response = require_full_access()
        if response:
            return response
        slug = valid_slug(slug)
        with deps["database"]() as connection:
            page = page_row(connection, slug) if slug else None
            if not page:
                abort(404)
            history = connection.execute(
                "SELECT id,saved_at,note,page_html FROM custom_page_history WHERE slug = ? ORDER BY id DESC LIMIT ?",
                (slug, HISTORY_LIMIT),
            ).fetchall()
        versions = {"draft": ("Current draft", page["draft_html"])}
        if page["is_published"] or page["published_html"]:
            versions["published"] = ("Published page", page["published_html"])
        for item in history:
            versions[str(item["id"])] = (f"{item['saved_at'][:16].replace('T', ' ')} UTC · {item['note']}", item["page_html"])
        old_key = str(request.args.get("old", "published"))
        new_key = str(request.args.get("new", "draft"))
        if old_key not in versions:
            old_key = next((key for key in versions if key != "draft"), "draft")
        if new_key not in versions:
            new_key = "draft"
        rows = diff_rows(versions[old_key][1], versions[new_key][1])
        return deps["admin_tool_shell"](
            f"Compare: {page['title'] or slug}",
            "Lines in red were removed, lines in green were added.",
            COMPARE_BODY,
            page=page,
            rows=rows,
            choices=[(key, value[0]) for key, value in versions.items()],
            old_key=old_key,
            new_key=new_key,
            added=sum(1 for row in rows if row["kind"] == "add"),
            removed=sum(1 for row in rows if row["kind"] == "del"),
        )

    @bp.route("/admin/custom-pages/<slug>/preview", methods=["POST"])
    def preview(slug):
        """Unsaved code shown inside the website, for the editor's preview."""
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        slug = valid_slug(slug)
        with deps["database"]() as connection:
            page = page_row(connection, slug) if slug else None
        if not page:
            abort(404)
        title = str(request.form.get("title", page["title"]))[:120]
        body = site_layout_document(title, request.form.get("page_html", ""))
        g.sdac_inline_styles = True
        result = make_response(body)
        result.mimetype = "text/html"
        result.headers["Cache-Control"] = "no-store"
        result.headers["Content-Security-Policy"] = SANDBOX_POLICY
        return result

    @bp.route("/admin/custom-pages/<slug>/address", methods=["POST"])
    def change_address(slug):
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        slug = valid_slug(slug)
        new_slug = valid_slug(request.form.get("new_slug"))
        with deps["database"]() as connection:
            page = page_row(connection, slug) if slug else None
            if not page:
                abort(404)
            if not new_slug:
                return back("custom_pages.edit", "The address can only use lowercase letters, numbers and dashes (up to 60).", error=True, slug=slug)
            if new_slug == slug:
                return back("custom_pages.edit", "That's already the page's address.", slug=slug)
            if not free_slug(connection, new_slug):
                return back("custom_pages.edit", f"There is already a page at /p/{new_slug}.", error=True, slug=slug)
            claim_slug(connection, new_slug)
            connection.execute("UPDATE custom_pages SET slug = ? WHERE slug = ?", (new_slug, slug))
            connection.execute("UPDATE custom_page_history SET slug = ? WHERE slug = ?", (new_slug, slug))
            connection.execute("UPDATE custom_page_redirects SET new_slug = ? WHERE new_slug = ?", (new_slug, slug))
            connection.execute(
                "INSERT INTO custom_page_redirects (old_slug,new_slug,created_at) VALUES (?,?,?)",
                (slug, new_slug, deps["utc_now_iso"]()),
            )
            audit(connection, "custom_page_address_changed", new_slug, f"from={slug}")
        return back("custom_pages.edit", f"The page now lives at /p/{new_slug}. /p/{slug} forwards there.", slug=new_slug)

    @bp.route("/admin/custom-pages/<slug>/duplicate", methods=["POST"])
    def duplicate(slug):
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        slug = valid_slug(slug)
        now = deps["utc_now_iso"]()
        _actor_id, actor_name = deps["web_actor"]()
        with deps["database"]() as connection:
            page = page_row(connection, slug) if slug else None
            if not page:
                abort(404)
            base = slug[:55].strip("-") + "-copy"
            copy_slug, number = base, 2
            while not free_slug(connection, copy_slug):
                copy_slug = f"{base}-{number}"
                number += 1
            claim_slug(connection, copy_slug)
            title = (page["title"] + " (copy)")[:120]
            connection.execute(
                "INSERT INTO custom_pages (slug,title,draft_html,published_html,layout,visibility,in_menu,trusted,"
                "is_published,created_at,updated_at,updated_by,published_at,description,share_image) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (copy_slug, title, page["draft_html"], "", page["layout"], page["visibility"], 0, 0, 0,
                 now, now, str(actor_name), "", page["description"], page["share_image"]),
            )
            audit(connection, "custom_page_duplicated", copy_slug, f"from={slug}")
        return back("custom_pages.edit", f"Copied to /p/{copy_slug}. It isn't published yet.", slug=copy_slug)

    @bp.route("/admin/custom-pages/<slug>/delete", methods=["POST"])
    def delete(slug):
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        slug = valid_slug(slug)
        with deps["database"]() as connection:
            page = page_row(connection, slug) if slug else None
            if not page:
                abort(404)
            connection.execute("DELETE FROM custom_pages WHERE slug = ?", (slug,))
            connection.execute("DELETE FROM custom_page_history WHERE slug = ?", (slug,))
            connection.execute("DELETE FROM custom_page_redirects WHERE new_slug = ?", (slug,))
            audit(connection, "custom_page_deleted", slug, f"title={page['title']}")
        return back("custom_pages.manage", f"Deleted /p/{slug}.")

    @bp.route("/admin/custom-pages/files", methods=["POST"])
    def upload():
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        upload_file = request.files.get("file")
        if not upload_file or not upload_file.filename:
            return back("custom_pages.manage", "Pick a file to upload.", error=True)
        data = upload_file.read(FILE_LIMIT_BYTES + 1)
        if len(data) > FILE_LIMIT_BYTES:
            return back("custom_pages.manage", f"That file is over {human_size(FILE_LIMIT_BYTES)}.", error=True)
        files_dir().mkdir(parents=True, exist_ok=True)
        name = safe_file_name(upload_file.filename)
        (files_dir() / name).write_bytes(data)
        with deps["database"]() as connection:
            audit(connection, "custom_page_file_uploaded", name, f"size={len(data)}")
        return back("custom_pages.manage", f"Uploaded. Use {url_for('custom_pages.file', name=name)} in your page.")

    @bp.route("/admin/custom-pages/files/delete", methods=["POST"])
    def delete_file():
        response = require_full_access()
        if response:
            return response
        deps["require_csrf_token"]()
        name = Path(str(request.form.get("name", ""))).name
        target = files_dir() / name
        if not name or not target.is_file():
            return back("custom_pages.manage", "That file is already gone.", error=True)
        target.unlink()
        with deps["database"]() as connection:
            audit(connection, "custom_page_file_deleted", name)
        return back("custom_pages.manage", f"Deleted {name}.")

    @bp.route("/page-files/<name>")
    def file(name):
        name = Path(str(name)).name
        if not name or not (files_dir() / name).is_file():
            abort(404)
        mimetype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        response = send_from_directory(files_dir(), name, mimetype=mimetype, max_age=3600)
        # An uploaded .html or .svg opened on its own must not run as the site.
        response.headers["Content-Security-Policy"] = SANDBOX_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    @bp.route("/p/<slug>")
    def view(slug):
        slug = valid_slug(slug)
        if not slug:
            abort(404)
        who = viewer()
        draft = request.args.get("draft") == "1"
        if draft:
            response = require_full_access()
            if response:
                return response
        with deps["database"]() as connection:
            apply_schedules(connection)
            page = page_row(connection, slug)
            if not page:
                target = redirect_target(connection, slug)
                if target:
                    return redirect(url_for("custom_pages.view", slug=target, **({"draft": 1} if draft else {})), code=301)
        if not page or (not draft and not page["is_published"]):
            abort(404)
        if not can_view(page["visibility"], who):
            if not who["signed_in"]:
                return deps["require_login"]()
            abort(404)
        code = page["draft_html"] if draft else page["published_html"]
        root = (deps["public_url"]() if "public_url" in deps else "") or request.url_root
        tags = link_preview_tags(page, root.rstrip("/") + url_for("custom_pages.view", slug=slug), root)
        if page["layout"] == "blank":
            g.sdac_raw_page = True
            body = add_head_tags(code, tags)
        else:
            body = add_head_tags(site_layout_document(page["title"], code), tags)
        response = make_response(body)
        response.mimetype = "text/html"
        response.headers["Cache-Control"] = "no-store" if (draft or page["visibility"] != "public") else "no-cache"
        if not page["trusted"]:
            response.headers["Content-Security-Policy"] = SANDBOX_POLICY
            g.sdac_inline_styles = True
        return response

    return bp
