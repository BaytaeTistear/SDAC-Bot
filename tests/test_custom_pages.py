import io
import tempfile
import unittest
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

    def test_trusted_page_is_not_sealed_off(self):
        slug = self.make_page(self.owner(), trusted="1")
        response = self.dashboard.app.test_client().get(f"/p/{slug}")
        self.assertNotIn("Content-Security-Policy", response.headers)
        listing = self.owner().get("/admin/custom-pages").get_data(as_text=True)
        self.assertIn("Trusted pages", listing)

    def test_blank_layout_is_only_the_owners_code(self):
        code = "<!DOCTYPE html><html><head><title>Mine</title></head><body><canvas></canvas></body></html>"
        slug = self.make_page(self.owner(), title="Blank One", layout="blank", page_html=code)
        body = self.dashboard.app.test_client().get(f"/p/{slug}").get_data(as_text=True)
        self.assertEqual(body, code)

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
        with self.dashboard.database() as connection:
            draft = connection.execute("SELECT draft_html FROM custom_pages WHERE slug = ?", (slug,)).fetchone()["draft_html"]
        self.assertIn("Hello", draft)

    def test_bad_and_taken_addresses(self):
        client = self.owner()
        bad = client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": "X", "slug": "Bad Slug!"})
        self.assertIn("error=1", bad.headers["Location"])
        self.make_page(client)
        taken = client.post("/admin/custom-pages/new", data={"csrf_token": "test-csrf", "title": "Event Rules"})
        self.assertIn("error=1", taken.headers["Location"])

    def test_files_are_served_sealed_off(self):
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

    def test_delete_page(self):
        client = self.owner()
        slug = self.make_page(client)
        client.post(f"/admin/custom-pages/{slug}/delete", data={"csrf_token": "test-csrf"})
        self.assertEqual(self.dashboard.app.test_client().get(f"/p/{slug}").status_code, 404)
        with self.dashboard.database() as connection:
            self.assertIsNone(connection.execute("SELECT 1 FROM custom_pages WHERE slug = ?", (slug,)).fetchone())


if __name__ == "__main__":
    unittest.main()
