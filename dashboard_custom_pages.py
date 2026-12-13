"""Custom pages: whole website pages written from scratch by Full Site Access.

Routes
/admin/custom-pages                  list pages, make a new one, upload files
/admin/custom-pages/<slug>           edit one page (code, settings, history)
/p/<slug>                            the published page (or ?draft=1 for owners)
/page-files/<name>                   files uploaded for the pages

Nothing in a page is filtered: HTML, CSS, JavaScript, iframes and embeds all
work. To keep that safe, every page is served sealed off (a Content-Security-
Policy "sandbox" without allow-same-origin). The browser then treats the page
as coming from nowhere: its scripts run, but they cannot read the site's
cookies or act as the person viewing it. A Full Site Access user can mark a
page "Trusted" when it really needs to use the site as the viewer; trusted
pages are listed at the top of the Custom Pages screen.
"""

import html
import mimetypes
import re
import secrets
from pathlib import Path

from flask import Blueprint, abort, g, make_response, redirect, request, send_from_directory, url_for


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
STARTER_SITE = """<h1>New page</h1>
<p>Write anything here: HTML, <code>&lt;style&gt;</code> and <code>&lt;script&gt;</code> all work.</p>
"""
STARTER_BLANK = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>New page</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; padding: 2rem; }
  </style>
</head>
<body>
  <h1>New page</h1>
  <p>This page is all yours. Nothing from the website is added to it.</p>
  <script>
    // JavaScript works here too.
  </script>
</body>
</html>
"""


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


def page_row(connection, slug):
    ensure_custom_pages_schema(connection)
    return connection.execute("SELECT * FROM custom_pages WHERE slug = ?", (slug,)).fetchone()


def all_pages(connection):
    ensure_custom_pages_schema(connection)
    return connection.execute(
        "SELECT slug,title,layout,visibility,in_menu,trusted,is_published,updated_at,updated_by,"
        "draft_html <> published_html AS has_changes FROM custom_pages ORDER BY title, slug"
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
    ensure_custom_pages_schema(connection)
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


LIST_BODY = r"""
<style>
.cp-grid { display: grid; gap: 1rem; }
.cp-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: .5rem 1rem; align-items: center; padding: .75rem 1rem; border: 1px solid var(--ui-border); border-radius: var(--ui-radius); }
.cp-row h3 { margin: 0; font-size: var(--fs-md) !important; }
.cp-row p { margin: .25rem 0 0; color: var(--ui-muted); font-size: var(--fs-sm); }
.cp-tags { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: .5rem; }
.cp-tag { border: 1px solid var(--ui-border); border-radius: 999px; padding: 0 .5rem; font-size: var(--fs-xs); color: var(--ui-muted); }
.cp-tag.trusted { border-color: var(--ui-danger); color: var(--ui-danger) !important; }
.cp-tag.live { border-color: var(--ui-success); color: var(--ui-success-text) !important; }
.cp-new { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: .75rem; align-items: end; }
.cp-new label, .cp-upload label { display: grid; gap: .25rem; }
.cp-file { display: grid; grid-template-columns: minmax(0, 1fr) auto auto; gap: .5rem; align-items: center; padding: .5rem 0; border-bottom: 1px solid var(--ui-border); }
.cp-file code { overflow-wrap: anywhere; }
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
  <form method="post" action="{{ url_for('custom_pages.create') }}" class="cp-new">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <label>Title<input name="title" maxlength="120" required placeholder="Event rules"></label>
    <label>Address <small>letters, numbers and dashes</small><input name="slug" maxlength="60" pattern="[a-z0-9][a-z0-9-]*" placeholder="event-rules (made from the title if blank)"></label>
    <label>Start from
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
        <p><code>/p/{{ page.slug }}</code> · {{ visibility[page.visibility] or page.visibility }} · {{ 'Blank page' if page.layout == 'blank' else 'Inside the website' }}{% if page.updated_at %} · changed {{ page.updated_at[:16].replace('T', ' ') }} by {{ page.updated_by }}{% endif %}</p>
        <div class="cp-tags">
          {% if page.is_published %}<span class="cp-tag live">Published</span>{% else %}<span class="cp-tag">Not published</span>{% endif %}
          {% if page.is_published and page.has_changes %}<span class="cp-tag">Unpublished changes</span>{% endif %}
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
  <p class="muted">Pictures, fonts, scripts or anything else your pages use, up to {{ file_limit }} each. Use the address shown in your page's code.</p>
  <form method="post" action="{{ url_for('custom_pages.upload') }}" enctype="multipart/form-data" class="cp-upload actions">
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <label>File<input type="file" name="file" required></label>
    <button type="submit">Upload</button>
  </form>
  {% if files %}
  <div>
    {% for file in files %}
    <div class="cp-file">
      <code>{{ url_for('custom_pages.file', name=file.name) }}</code>
      <span class="muted">{{ file.size }}</span>
      <form method="post" action="{{ url_for('custom_pages.delete_file') }}" onsubmit='return confirm({{ ("Delete " ~ file.name ~ "? Pages that use it will show it as missing.")|tojson }})'>
        <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
        <input type="hidden" name="name" value="{{ file.name }}">
        <button type="submit" class="secondary" aria-label="Delete {{ file.name }}">Delete</button>
      </form>
    </div>
    {% endfor %}
  </div>
  {% else %}
  <div class="empty"><strong>No files yet.</strong>Uploaded files show here with the address to use.</div>
  {% endif %}
</section>
"""

EDIT_BODY = r"""
<style>
.cp-edit { display: grid; gap: 1rem; grid-template-columns: minmax(0, 1fr); }
@media (min-width: 75rem) { .cp-edit.wide { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); } }
body.sdac-theme textarea.cp-code { width: 100%; min-height: 32rem; resize: vertical; font-family: SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace !important; font-size: var(--fs-sm) !important; line-height: 1.5; tab-size: 2; white-space: pre; }
.cp-preview { width: 100%; min-height: 32rem; border: 1px solid var(--ui-border); border-radius: var(--ui-radius); background: #fff; }
.cp-settings { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: .75rem 1rem; }
.cp-settings label { display: grid; gap: .25rem; }
.cp-check { display: flex !important; gap: .5rem; align-items: flex-start; }
.cp-check input { margin-top: .25rem; }
.cp-trust { border: 1px solid var(--ui-danger); border-radius: var(--ui-radius); padding: .75rem 1rem; }
.cp-history li { margin: .25rem 0; }
.cp-history form { display: inline; }
.cp-toolbar { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; }
</style>
<p><a href="{{ url_for('custom_pages.manage') }}">All custom pages</a> · Address <code>/p/{{ page.slug }}</code> ·
  {% if page.is_published %}<a href="{{ url_for('custom_pages.view', slug=page.slug) }}">View published page</a>{% else %}Not published yet{% endif %} ·
  <a href="{{ url_for('custom_pages.view', slug=page.slug, draft=1) }}">Open draft in a new tab</a></p>

<form method="post" id="cp-form" action="{{ url_for('custom_pages.edit', slug=page.slug) }}">
  <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
  <section class="panel">
    <h2>Page settings</h2>
    <div class="cp-settings">
      <label>Title<input name="title" maxlength="120" value="{{ page.title }}" required></label>
      <label>Layout
        <select name="layout">{% for key, label in layouts.items() %}<option value="{{ key }}" {% if page.layout == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select>
      </label>
      <label>Who can see it
        <select name="visibility">{% for key, label in visibility.items() %}<option value="{{ key }}" {% if page.visibility == key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select>
      </label>
      <label class="cp-check"><input type="checkbox" name="in_menu" value="1" {% if page.in_menu %}checked{% endif %}> <span>Show in the website menu<br><small>Under "Pages", for people who can see it.</small></span></label>
    </div>
    <div class="cp-trust">
      <label class="cp-check"><input type="checkbox" name="trusted" value="1" {% if page.trusted %}checked{% endif %}>
        <span><strong>Trusted: let this page act as the person viewing it</strong><br>
        <small>Off (recommended): the page is sealed off. Scripts, styles and embeds all work, but they can't use anyone's login on this website.
        On: the page runs as part of the website, so its scripts can do anything the viewer can, like delete submissions or change settings. Only turn this on for code you wrote or fully understand.</small></span></label>
    </div>
  </section>

  <section class="panel">
    <h2>Code</h2>
    <p class="muted">{% if page.layout == 'blank' %}A blank page shows exactly this code, so write a whole document from <code>&lt;!DOCTYPE html&gt;</code>.{% else %}Write the inside of the page; the website adds its menu and theme around it. Paste a whole document instead if you want your own <code>&lt;head&gt;</code>.{% endif %}
      The preview runs sealed off{% if page.layout == 'site' %} and without the website around it{% endif %}.</p>
    <div class="cp-edit wide">
      <textarea class="cp-code" id="cp-code" name="page_html" aria-label="Page code" spellcheck="false" autocapitalize="off" autocomplete="off">{{ page.draft_html }}</textarea>
      <iframe class="cp-preview" id="cp-preview" title="Live preview" sandbox="allow-scripts allow-forms allow-modals allow-popups"></iframe>
    </div>
    <div class="cp-toolbar" style="margin-top:1rem">
      <button type="submit" name="action" value="publish">Publish</button>
      <button type="submit" name="action" value="draft" class="secondary">Save draft</button>
      {% if page.is_published %}<button type="submit" name="action" value="unpublish" class="secondary" onclick="return confirm('Take this page down? Visitors will get a not-found page until you publish again.')">Unpublish</button>{% endif %}
      {% if page.is_published and page.draft_html != page.published_html %}<button type="submit" name="action" value="discard" class="secondary" onclick="return confirm('Throw away the draft and go back to the published code?')">Discard draft</button>{% endif %}
      <span class="muted" id="cp-dirty" aria-live="polite"></span>
    </div>
  </section>
</form>

<section class="panel">
  <h2>History</h2>
  {% if history %}
  <ul class="cp-history">
    {% for item in history %}
    <li>{{ item.saved_at[:16].replace('T', ' ') }} · {{ item.note }} by {{ item.saved_by }}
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
  <h2>Delete this page</h2>
  <form method="post" action="{{ url_for('custom_pages.delete', slug=page.slug) }}" onsubmit='return confirm({{ ("Delete " ~ (page.title or page.slug) ~ " and all its saved versions? This cannot be undone.")|tojson }})'>
    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
    <button type="submit" class="danger">Delete page</button>
  </form>
</section>

<script>
(function () {
  var code = document.getElementById('cp-code');
  var frame = document.getElementById('cp-preview');
  var dirty = document.getElementById('cp-dirty');
  var form = document.getElementById('cp-form');
  var saved = code.value;
  var timer = null;
  function render() { frame.srcdoc = code.value; }
  code.addEventListener('input', function () {
    clearTimeout(timer);
    timer = setTimeout(render, 400);
    dirty.textContent = code.value === saved ? '' : 'Changes not saved yet';
  });
  code.addEventListener('keydown', function (event) {
    if (event.key === 'Tab' && !event.shiftKey && !event.ctrlKey && !event.altKey && !event.metaKey) {
      event.preventDefault();
      var start = code.selectionStart, end = code.selectionEnd;
      code.setRangeText('  ', start, end, 'end');
      code.dispatchEvent(new Event('input'));
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
      event.preventDefault();
      var draft = form.querySelector('button[value="draft"]');
      if (draft) draft.click();
    }
  });
  form.addEventListener('submit', function () { saved = code.value; });
  window.addEventListener('beforeunload', function (event) {
    if (code.value !== saved) { event.preventDefault(); event.returnValue = ''; }
  });
  render();
})();
</script>
"""


def create_custom_pages_blueprint(deps):
    """deps: is_full_access, is_signed_in, is_staff, require_login,
    require_csrf_token, database, add_admin_audit_log, web_actor, utc_now_iso,
    admin_tool_shell, files_dir (a function returning the uploads folder)."""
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

    def list_files():
        if not files_dir().is_dir():
            return []
        return [
            {"name": path.name, "size": human_size(path.stat().st_size)}
            for path in sorted(files_dir().iterdir(), key=lambda item: item.stat().st_mtime, reverse=True)
            if path.is_file()
        ]

    def back(endpoint, notice, error=False, **values):
        return redirect(url_for(endpoint, notice=notice, error=1 if error else None, **values))

    @bp.route("/admin/custom-pages")
    def manage():
        response = require_full_access()
        if response:
            return response
        with deps["database"]() as connection:
            pages = all_pages(connection)
        return deps["admin_tool_shell"](
            "Custom Pages",
            "Build whole website pages from scratch with your own HTML, CSS and JavaScript.",
            LIST_BODY,
            pages=pages,
            trusted_pages=[page for page in pages if page["trusted"]],
            files=list_files(),
            layouts=LAYOUTS,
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
        if not title:
            return back("custom_pages.manage", "Give the page a title.", error=True)
        if not slug:
            return back("custom_pages.manage", "The address can only use lowercase letters, numbers and dashes (up to 60).", error=True)
        now = deps["utc_now_iso"]()
        _actor_id, actor_name = deps["web_actor"]()
        with deps["database"]() as connection:
            if page_row(connection, slug):
                return back("custom_pages.manage", f"There is already a page at /p/{slug}. Pick another address.", error=True)
            starter = STARTER_BLANK if layout == "blank" else STARTER_SITE
            connection.execute(
                "INSERT INTO custom_pages (slug,title,draft_html,published_html,layout,visibility,in_menu,trusted,"
                "is_published,created_at,updated_at,updated_by,published_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (slug, title, starter, "", layout, "public", 0, 0, 0, now, now, str(actor_name), ""),
            )
            audit(connection, "custom_page_created", slug, f"title={title}; layout={layout}")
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
            page = page_row(connection, slug)
            if not page:
                abort(404)
            if request.method == "POST":
                deps["require_csrf_token"]()
                action = request.form.get("action", "draft")
                title = str(request.form.get("title", page["title"])).strip()[:120] or page["title"]
                layout = request.form.get("layout", page["layout"])
                layout = layout if layout in LAYOUTS else page["layout"]
                visibility = request.form.get("visibility", page["visibility"])
                visibility = visibility if visibility in VISIBILITY else page["visibility"]
                in_menu = 1 if request.form.get("in_menu") == "1" else 0
                trusted = 1 if request.form.get("trusted") == "1" else 0
                draft_html = request.form.get("page_html", page["draft_html"]).replace("\r\n", "\n")
                published_html = page["published_html"]
                is_published = page["is_published"]
                published_at = page["published_at"]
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
                else:
                    action = "draft"
                    notice = "Draft saved. Visitors still see the published version." if is_published else "Draft saved."
                    remember(connection, slug, title, draft_html, "Saved draft")
                _actor_id, actor_name = deps["web_actor"]()
                connection.execute(
                    "UPDATE custom_pages SET title=?,draft_html=?,published_html=?,layout=?,visibility=?,in_menu=?,"
                    "trusted=?,is_published=?,published_at=?,updated_at=?,updated_by=? WHERE slug = ?",
                    (title, draft_html, published_html, layout, visibility, in_menu, trusted, is_published,
                     published_at, deps["utc_now_iso"](), str(actor_name), slug),
                )
                details = f"action={action}; layout={layout}; visibility={visibility}; menu={in_menu}; trusted={trusted}"
                audit(connection, f"custom_page_{action}", slug, details)
                if trusted != page["trusted"]:
                    audit(connection, "custom_page_trusted" if trusted else "custom_page_sealed", slug, details)
                return back("custom_pages.edit", notice, slug=slug)
            history = connection.execute(
                "SELECT id,saved_by,saved_at,note FROM custom_page_history WHERE slug = ? ORDER BY id DESC LIMIT ?",
                (slug, HISTORY_LIMIT),
            ).fetchall()
        return deps["admin_tool_shell"](
            f"Edit: {page['title'] or slug}",
            "Your code runs exactly as written. Publish when it's ready.",
            EDIT_BODY,
            page=page, history=history, layouts=LAYOUTS, visibility=VISIBILITY,
        )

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
            page = page_row(connection, slug)
        if not page or (not draft and not page["is_published"]):
            abort(404)
        if not can_view(page["visibility"], who):
            if not who["signed_in"]:
                return deps["require_login"]()
            abort(404)
        code = page["draft_html"] if draft else page["published_html"]
        if page["layout"] == "blank":
            g.sdac_raw_page = True
            body = code
        else:
            body = site_layout_document(page["title"], code)
        response = make_response(body)
        response.mimetype = "text/html"
        response.headers["Cache-Control"] = "no-store" if (draft or page["visibility"] != "public") else "no-cache"
        if not page["trusted"]:
            response.headers["Content-Security-Policy"] = SANDBOX_POLICY
            g.sdac_inline_styles = True
        return response

    return bp
