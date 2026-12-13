import io
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import dashboard_custom_pages as custom_pages
from tests.site_owner import ensure_site_owner


class CustomPageHelperTests(unittest.TestCase):
    def test_slugs(self):
        self.assertEqual(custom_pages.valid_slug("Event-Rules"), "event-rules")
        self.assertEqual(custom_pages.valid_slug("-bad"), "")
        self.assertEqual(custom_pages.valid_slug("../etc"), "")
        self.assertEqual(custom_pages.slug_from_title("Movie Night: 2027!"), "movie-night-2027")

    def test_site_layout_wraps_only_fragments(self):
        wrapped = custom_pages.site_layout_document("Hi", "<p>x</p>")
        self.assertIn("<main class=\"sdac-custom-page\">", wrapped)
        self.assertIn("<title>Hi</title>", wrapped)
        whole = "<!DOCTYPE html><html><body>mine</body></html>"
        self.assertEqual(custom_pages.site_layout_document("Hi", whole), whole)

    def test_visibility(self):
        guest = {"signed_in": False, "staff": False, "full_access": False}
        member = {"signed_in": True, "staff": False, "full_access": False}
        mod = {"signed_in": True, "staff": True, "full_access": False}
        owner = {"signed_in": True, "staff": True, "full_access": True}
        self.assertTrue(custom_pages.can_view("public", guest))
        self.assertFalse(custom_pages.can_view("logged_in", guest))
        self.assertTrue(custom_pages.can_view("logged_in", member))
        self.assertFalse(custom_pages.can_view("staff", member))
        self.assertTrue(custom_pages.can_view("staff", mod))
        self.assertFalse(custom_pages.can_view("full_access", mod))
        self.assertTrue(custom_pages.can_view("full_access", owner))

    def test_safe_file_names(self):
        name = custom_pages.safe_file_name("../../My Picture!.PNG")
        self.assertRegex(name, r"^[0-9a-f]{8}-My-Picture\.png$")

    def test_every_template_builds(self):
        for key in custom_pages.TEMPLATES:
            site = custom_pages.starter_code(key, "site", "Movie <Night>")
            self.assertIn("Movie &lt;Night&gt;", site)
            self.assertNotIn("<html", site)
            blank = custom_pages.starter_code(key, "blank", "Movie Night")
            self.assertTrue(blank.startswith("<!DOCTYPE html>"))

    def test_head_tags_go_inside_head(self):
        document = custom_pages.add_head_tags("<html><head><title>x</title></head><body></body></html>", "<meta a>\n")
        self.assertIn("<head>\n<meta a>\n<title>x</title>", document)
        bare = custom_pages.add_head_tags("<html><body></body></html>", "<meta a>\n")
        self.assertIn("<html><head>\n<meta a>\n</head><body>", bare)

    def test_diff_rows(self):
        rows = custom_pages.diff_rows("a\nb\nc", "a\nB\nc\nd")
        kinds = [(row["kind"], row["text"]) for row in rows if row["kind"] != "hunk"]
        self.assertIn(("del", "b"), kinds)
        self.assertIn(("add", "B"), kinds)
        self.assertIn(("add", "d"), kinds)
        self.assertEqual(custom_pages.diff_rows("same", "same"), [])


class CustomPageWebsiteTests(unittest.TestCase):
    def setUp(self):
        import dashboard

        self.dashboard = dashboard
        self.folder = tempfile.TemporaryDirectory()
        self.original_db_file = dashboard.DB_FILE
        dashboard.DB_FILE = Path(self.folder.name) / "pages-site.db"
        dashboard.initialize_database()
        self.files_dir = Path(self.folder.name) / "custom_pages"
        self.media = mock.patch.object(dashboard, "MEDIA_DIR", Path(self.folder.name))
        self.media.start()
        self.config = mock.patch.object(dashboard, "load_config", return_value={"guilds": {}})
        self.config.start()

    def tearDown(self):
        self.config.stop()
        self.media.stop()
        self.dashboard.DB_FILE = self.original_db_file
        self.folder.cleanup()

    def owner(self):
        ensure_site_owner(self.dashboard)
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["sdac_account_username"] = "baytae"
            session["csrf_token"] = "test-csrf"
        return client

    def member(self):
        with self.dashboard.database() as connection:
            connection.execute(
                "INSERT INTO dashboard_admin_users (username, password_hash, role, disabled, created_at, updated_at, guild_ids_json) "
                "VALUES ('member', 'x', 'user', 0, '', '', '[]') ON CONFLICT(username) DO NOTHING"
            )
        client = self.dashboard.app.test_client()
        with client.session_transaction() as session:
            session["sdac_account_username"] = "member"
            session["csrf_token"] = "test-csrf"
        return client

    def make_page(self, client, title="Event Rules", layout="site", **settings):
        made = client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": title, "layout": layout})
        self.assertEqual(made.status_code, 302)
        slug = custom_pages.slug_from_title(title)
        form = {
            "csrf_token": "test-csrf", "title": title, "layout": layout,
            "visibility": "public", "page_html": "<p id=mine>Hello</p><script>window.x = 1</script>",
            "action": "publish",
        }
        form.update(settings)
        saved = client.post(f"/admin/custom-pages/{slug}", data=form)
        self.assertEqual(saved.status_code, 302)
        return slug

    def stored(self, slug):
        with self.dashboard.database() as connection:
            return connection.execute("SELECT * FROM custom_pages WHERE slug = ?", (slug,)).fetchone()

    def test_only_full_access_can_open_the_tool(self):
        self.assertEqual(self.dashboard.app.test_client().get("/admin/custom-pages").status_code, 302)
        self.assertEqual(self.member().get("/admin/custom-pages").status_code, 403)
        page = self.owner().get("/admin/custom-pages")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Make a new page", page.get_data(as_text=True))

    def test_new_page_is_hidden_until_published(self):
        client = self.owner()
        client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": "Secret", "layout": "site"})
        self.assertEqual(self.dashboard.app.test_client().get("/p/secret").status_code, 404)
        self.assertEqual(client.get("/p/secret?draft=1").status_code, 200)
        self.assertEqual(self.member().get("/p/secret?draft=1").status_code, 403)

    def test_new_page_starts_from_a_template(self):
        client = self.owner()
        client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": "Gallery", "template": "gallery"})
        self.assertIn("/api/server/", self.stored("gallery")["draft_html"])
        edit = client.get("/admin/custom-pages/gallery").get_data(as_text=True)
        self.assertIn("Find and replace", edit)
        self.assertIn("/api/levels/SERVER_ID", edit)

    def test_published_page_runs_code_unfiltered_and_sealed_off(self):
        slug = self.make_page(self.owner())
        response = self.dashboard.app.test_client().get(f"/p/{slug}")
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("<script>window.x = 1</script>", body)
        self.assertIn("sdac-custom-page", body)
        policy = response.headers.get("Content-Security-Policy", "")
        self.assertTrue(policy.startswith("sandbox "))
        self.assertIn("allow-scripts", policy)
        self.assertNotIn("allow-same-origin", policy)
        # The shared styles are linked (cached by browsers), not copied in.
        self.assertIn('href="/assets/look-', body)
        self.assertNotIn('<style id="sdac-dashboard-redesign">', body)

    def test_trusted_page_is_not_sealed_off(self):
        slug = self.make_page(self.owner(), trusted="1")
        response = self.dashboard.app.test_client().get(f"/p/{slug}")
        self.assertNotIn("Content-Security-Policy", response.headers)
        listing = self.owner().get("/admin/custom-pages").get_data(as_text=True)
        self.assertIn("Trusted pages", listing)

    def test_blank_layout_is_only_the_owners_code_plus_link_preview(self):
        code = "<!DOCTYPE html><html><head><title>Mine</title></head><body><canvas></canvas></body></html>"
        slug = self.make_page(self.owner(), title="Blank One", layout="blank", page_html=code)
        body = self.dashboard.app.test_client().get(f"/p/{slug}").get_data(as_text=True)
        self.assertTrue(body.startswith("<!DOCTYPE html><html><head>"))
        self.assertIn('<meta property="og:title" content="Blank One">', body)
        self.assertTrue(body.endswith("<title>Mine</title></head><body><canvas></canvas></body></html>"))
        self.assertNotIn("sdac-sidebar", body)

    def test_link_preview_tags(self):
        slug = self.make_page(
            self.owner(), description="Our  rules\nfor events", share_image="/page-files/abc-pic.png",
        )
        body = self.dashboard.app.test_client().get(f"/p/{slug}").get_data(as_text=True)
        self.assertIn('<meta property="og:description" content="Our rules for events">', body)
        self.assertIn('<meta property="og:image" content="http://localhost/page-files/abc-pic.png">', body)
        self.assertIn('content="summary_large_image"', body)
        bad = self.owner().post(f"/admin/custom-pages/{slug}", data={
            "csrf_token": "test-csrf", "title": "Event Rules", "share_image": "javascript:alert(1)", "action": "draft",
        })
        self.assertIn("error=1", bad.headers["Location"])

    def test_who_can_see_it(self):
        slug = self.make_page(self.owner(), visibility="logged_in")
        guest = self.dashboard.app.test_client().get(f"/p/{slug}")
        self.assertEqual(guest.status_code, 302)
        self.assertIn("/account/login", guest.headers["Location"])
        self.assertEqual(self.member().get(f"/p/{slug}").status_code, 200)
        staff_slug = self.make_page(self.owner(), title="Mods Only", visibility="staff")
        self.assertEqual(self.member().get(f"/p/{staff_slug}").status_code, 404)

    def test_menu_link_shows_for_people_who_can_see_it(self):
        self.make_page(self.owner(), in_menu="1")
        self.make_page(self.owner(), title="Hidden Menu", in_menu="1", visibility="full_access")
        page = self.dashboard.app.test_client().get("/p/event-rules").get_data(as_text=True)
        self.assertIn('href="/p/event-rules"', page)
        self.assertNotIn('href="/p/hidden-menu"', page)

    def test_draft_history_and_restore(self):
        client = self.owner()
        slug = self.make_page(client)
        client.post(f"/admin/custom-pages/{slug}", data={
            "csrf_token": "test-csrf", "title": "Event Rules", "layout": "site",
            "visibility": "public", "page_html": "<p>Changed</p>", "action": "draft",
        })
        live = self.dashboard.app.test_client().get(f"/p/{slug}").get_data(as_text=True)
        self.assertIn("Hello", live)
        self.assertNotIn("Changed", live)
        with self.dashboard.database() as connection:
            first = connection.execute(
                "SELECT id FROM custom_page_history WHERE slug = ? ORDER BY id LIMIT 1", (slug,)
            ).fetchone()["id"]
        client.post(f"/admin/custom-pages/{slug}/restore", data={"csrf_token": "test-csrf", "history_id": first})
        self.assertIn("Hello", self.stored(slug)["draft_html"])

    def test_compare_versions(self):
        client = self.owner()
        slug = self.make_page(client)
        client.post(f"/admin/custom-pages/{slug}", data={
            "csrf_token": "test-csrf", "title": "Event Rules", "page_html": "<p>Changed line</p>", "action": "draft",
        })
        page = client.get(f"/admin/custom-pages/{slug}/compare").get_data(as_text=True)
        self.assertIn('<tr class="add">', page)
        self.assertIn("Changed line", page)
        self.assertIn('<tr class="del">', page)
        self.assertEqual(self.member().get(f"/admin/custom-pages/{slug}/compare").status_code, 403)

    def test_change_address_forwards_the_old_one(self):
        client = self.owner()
        slug = self.make_page(client)
        moved = client.post(f"/admin/custom-pages/{slug}/address", data={"csrf_token": "test-csrf", "new_slug": "house-rules"})
        self.assertIn("/admin/custom-pages/house-rules", moved.headers["Location"])
        guest = self.dashboard.app.test_client()
        old = guest.get(f"/p/{slug}")
        self.assertEqual(old.status_code, 301)
        self.assertTrue(old.headers["Location"].endswith("/p/house-rules"))
        self.assertEqual(guest.get("/p/house-rules").status_code, 200)
        client.post("/admin/custom-pages/house-rules/address", data={"csrf_token": "test-csrf", "new_slug": "rules"})
        self.assertTrue(guest.get(f"/p/{slug}").headers["Location"].endswith("/p/rules"))
        with self.dashboard.database() as connection:
            history = connection.execute("SELECT COUNT(*) AS n FROM custom_page_history WHERE slug = 'rules'").fetchone()["n"]
        self.assertGreater(history, 0)
        # A new page can take over an address that only forwarded.
        self.make_page(client, title="Event Rules")
        self.assertEqual(guest.get(f"/p/{slug}").status_code, 200)

    def test_duplicate_starts_hidden_and_sealed(self):
        client = self.owner()
        slug = self.make_page(client, trusted="1", in_menu="1")
        copied = client.post(f"/admin/custom-pages/{slug}/duplicate", data={"csrf_token": "test-csrf"})
        self.assertIn("event-rules-copy", copied.headers["Location"])
        copy = self.stored("event-rules-copy")
        self.assertIn("Hello", copy["draft_html"])
        self.assertEqual((copy["is_published"], copy["trusted"], copy["in_menu"]), (0, 0, 0))
        client.post(f"/admin/custom-pages/{slug}/duplicate", data={"csrf_token": "test-csrf"})
        self.assertIsNotNone(self.stored("event-rules-copy-2"))

    def test_scheduled_publish_and_take_down(self):
        client = self.owner()
        client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": "Later"})
        soon = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        rejected = client.post("/admin/custom-pages/later", data={
            "csrf_token": "test-csrf", "title": "Later", "action": "schedule", "publish_at": past,
        })
        self.assertIn("error=1", rejected.headers["Location"])
        client.post("/admin/custom-pages/later", data={
            "csrf_token": "test-csrf", "title": "Later", "page_html": "<p>Frozen</p>", "action": "schedule", "publish_at": soon,
        })
        client.post("/admin/custom-pages/later", data={
            "csrf_token": "test-csrf", "title": "Later", "page_html": "<p>Still editing</p>", "action": "draft",
        })
        guest = self.dashboard.app.test_client()
        self.assertEqual(guest.get("/p/later").status_code, 404)
        with self.dashboard.database() as connection:
            connection.execute("UPDATE custom_pages SET publish_at = ?, unpublish_at = ? WHERE slug = 'later'", (past, soon))
        live = guest.get("/p/later")
        self.assertEqual(live.status_code, 200)
        self.assertIn("Frozen", live.get_data(as_text=True))
        self.assertEqual(self.stored("later")["draft_html"], "<p>Still editing</p>")
        with self.dashboard.database() as connection:
            connection.execute("UPDATE custom_pages SET unpublish_at = ? WHERE slug = 'later'", (past,))
        self.assertEqual(guest.get("/p/later").status_code, 404)

    def test_preview_inside_the_website_is_sealed(self):
        client = self.owner()
        slug = self.make_page(client)
        preview = client.post(f"/admin/custom-pages/{slug}/preview", data={
            "csrf_token": "test-csrf", "title": "Event Rules", "page_html": "<p>Unsaved</p>",
        })
        self.assertEqual(preview.status_code, 200)
        self.assertIn("<p>Unsaved</p>", preview.get_data(as_text=True))
        self.assertTrue(preview.headers["Content-Security-Policy"].startswith("sandbox "))
        # The editor's preview frame carries its own copy of the styles.
        self.assertIn('<style id="sdac-dashboard-redesign">', preview.get_data(as_text=True))
        self.assertEqual(client.post(f"/admin/custom-pages/{slug}/preview", data={"page_html": "x"}).status_code, 400)

    def test_bad_and_taken_addresses(self):
        client = self.owner()
        bad = client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": "X", "slug": "Bad Slug!"})
        self.assertIn("error=1", bad.headers["Location"])
        self.make_page(client)
        taken = client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": "Event Rules"})
        self.assertIn("error=1", taken.headers["Location"])

    def test_files_are_served_sealed_off_and_listed(self):
        client = self.owner()
        uploaded = client.post("/admin/custom-pages/files", data={
            "csrf_token": "test-csrf", "file": (io.BytesIO(b"<svg onload=alert(1)></svg>"), "pic.svg"),
        }, content_type="multipart/form-data")
        self.assertEqual(uploaded.status_code, 302)
        name = next(self.files_dir.iterdir()).name
        served = self.dashboard.app.test_client().get(f"/page-files/{name}")
        self.assertEqual(served.status_code, 200)
        self.assertTrue(served.headers["Content-Security-Policy"].startswith("sandbox "))
        self.assertEqual(served.headers["X-Content-Type-Options"], "nosniff")
        served.close()
        self.assertEqual(self.dashboard.app.test_client().get("/page-files/..%2Fpages-site.db").status_code, 404)
        self.make_page(client, page_html=f'<img src="/page-files/{name}" alt="">')
        listing = client.get("/admin/custom-pages").get_data(as_text=True)
        self.assertIn(f'<img src="/page-files/{name}"', listing)
        self.assertIn("used by", listing)
        self.assertIn("in all.", listing)

    def test_delete_page(self):
        client = self.owner()
        slug = self.make_page(client)
        client.post(f"/admin/custom-pages/{slug}/delete", data={"csrf_token": "test-csrf"})
        self.assertEqual(self.dashboard.app.test_client().get(f"/p/{slug}").status_code, 404)
        self.assertIsNone(self.stored(slug))

    def test_public_data_can_be_read_by_sealed_pages(self):
        guest = self.dashboard.app.test_client()
        stats = guest.get("/api/stats")
        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.headers.get("Access-Control-Allow-Origin"), "*")
        servers = guest.get("/api/servers")
        self.assertEqual(servers.headers.get("Access-Control-Allow-Origin"), "*")
        self.assertEqual(guest.get("/api/levels/123").status_code, 404)
        self.assertNotIn("Access-Control-Allow-Origin", guest.get("/admin/custom-pages").headers)


if __name__ == "__main__":
    unittest.main()
