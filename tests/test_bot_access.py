import os
import tempfile
import unittest
from unittest import mock

import dashboard_bot_access as access
from tests.site_owner import ensure_site_owner

GUILD = "100"
BOT = "900"


def perms(*names):
    value = 0
    for name in names:
        value |= access.bit(name)
    return str(value)


BASIC = ("view_channel", "send_messages", "embed_links", "attach_files", "read_message_history",
         "add_reactions", "manage_messages", "manage_roles", "change_nickname", "external_emojis",
         "send_messages_in_threads")


def guild(bot_role_perms=BASIC):
    return {
        "id": GUILD,
        "owner_id": "1",
        "roles": [
            {"id": GUILD, "name": "@everyone", "position": 0, "permissions": perms("view_channel", "send_messages")},
            {"id": "201", "name": "Level 5", "position": 1, "permissions": "0"},
            {"id": "202", "name": "Sana-Chan", "position": 5, "permissions": perms(*bot_role_perms), "managed": True},
            {"id": "203", "name": "Rewarded VIP", "position": 8, "permissions": "0"},
            {"id": "204", "name": "Nitro Booster", "position": 2, "permissions": "0", "managed": True},
        ],
    }


CONFIG = {
    "submit_channel": "301",
    "error_channel": "302",
    "event_log_channel": "399",
    "categories": {"petcostumes": "303"},
    "levels": {"announce_channel": "301", "role_rewards": [{"level": 5, "role_id": "201"}], "motw_role": "203"},
}

CHANNELS = [
    {"id": "301", "name": "submit", "type": 0, "permission_overwrites": []},
    {"id": "302", "name": "errors", "type": 0, "permission_overwrites": [
        {"id": GUILD, "type": 0, "allow": "0", "deny": perms("view_channel")},
    ]},
    {"id": "303", "name": "pets", "type": 0, "permission_overwrites": [
        {"id": "202", "type": 0, "allow": "0", "deny": perms("attach_files", "manage_messages")},
    ]},
]


class PermissionMathTests(unittest.TestCase):
    def test_overwrites_follow_discords_order(self):
        roles = guild()["roles"]
        base = access.base_permissions(GUILD, "1", roles, BOT, ["202"])
        self.assertTrue(access.has(base, "manage_roles"))
        self.assertFalse(access.has(base, "view_audit_log"))
        everyone_hidden = {"permission_overwrites": [
            {"id": GUILD, "type": 0, "allow": "0", "deny": perms("view_channel")},
        ]}
        # @everyone deny wins when Sana's role doesn't allow it back on the channel
        self.assertEqual(access.channel_permissions(base, everyone_hidden, GUILD, BOT, ["202"]) & access.bit("send_messages"), 0)
        allowed_back = {"permission_overwrites": everyone_hidden["permission_overwrites"] + [
            {"id": "202", "type": 0, "allow": perms("view_channel"), "deny": "0"},
        ]}
        self.assertTrue(access.has(access.channel_permissions(base, allowed_back, GUILD, BOT, ["202"]), "send_messages"))
        member_deny = {"permission_overwrites": [{"id": BOT, "type": 1, "allow": "0", "deny": perms("send_messages")}]}
        self.assertFalse(access.has(access.channel_permissions(base, member_deny, GUILD, BOT, ["202"]), "send_messages"))

    def test_administrator_and_owner_pass_everything(self):
        roles = guild(bot_role_perms=("administrator",))["roles"]
        base = access.base_permissions(GUILD, "1", roles, BOT, ["202"])
        self.assertTrue(access.has(base, "view_audit_log"))
        self.assertTrue(access.has(access.base_permissions(GUILD, BOT, [], BOT, []), "manage_roles"))

    def test_configured_channels_finds_nested_settings_and_categories(self):
        found = access.configured_channels(CONFIG)
        self.assertEqual(set(found), {"301", "302", "303", "399"})
        self.assertIn("Submit channel", found["301"])
        self.assertIn("Levels Announce channel", found["301"])
        self.assertEqual(found["303"], ["Category: petcostumes"])


class ReportTests(unittest.TestCase):
    def test_report_lists_every_problem(self):
        report = access.build_report(GUILD, guild(), {"roles": ["202"]}, BOT, CHANNELS, CONFIG,
                                     [("204", "Boosters"), ("201", "Levels")], {"399": {"state": "gone"}})
        server = {item["name"]: item["ok"] for item in report["server"]}
        self.assertFalse(server["View Audit Log"])
        self.assertTrue(server["Manage Roles"])
        channels = {row["id"]: row for row in report["channels"]}
        self.assertEqual(channels["399"]["state"], "gone")
        self.assertEqual(channels["302"]["state"], "missing")
        self.assertIn("View Channel", channels["302"]["missing"])
        self.assertEqual(channels["303"]["missing"], ["Attach Files"])
        self.assertEqual(channels["303"]["recommended"], ["Manage Messages"])
        self.assertEqual(channels["301"]["state"], "ok")
        roles = {row["name"]: row for row in report["roles"]}
        self.assertEqual(roles["Level 5"]["state"], "ok")
        self.assertEqual(sorted(roles["Level 5"]["purposes"]), ["Level 5 reward", "Reaction role: Levels"])
        self.assertEqual(roles["Rewarded VIP"]["state"], "blocked")
        self.assertIn("Sana-Chan", roles["Rewarded VIP"]["note"])
        self.assertEqual(roles["Nitro Booster"]["state"], "blocked")
        self.assertEqual(report["top_name"], "Sana-Chan")
        # audit log + gone channel + errors channel + pets channel + VIP + booster
        self.assertEqual(report["problems"], 6)

    def test_threads_are_checked_through_their_parent_channel(self):
        config = {"submit_channel": "501", "error_channel": "502", "categories": {"pets": "503", "old": "504"},
                  "event_log_channel": "505"}
        channels = [
            {"id": "600", "name": "forum", "type": 15, "permission_overwrites": []},
            {"id": "601", "name": "locked-down", "type": 0, "permission_overwrites": [
                {"id": "202", "type": 0, "allow": "0", "deny": perms("send_messages")},
            ]},
        ]
        found = {
            "/users/@me": ({"id": BOT, "username": "sana"}, ""),
            f"/guilds/{GUILD}": (guild(), ""),
            f"/guilds/{GUILD}/members/{BOT}": ({"roles": ["202"]}, ""),
            f"/guilds/{GUILD}/channels": (channels, ""),
            "/channels/501": ({"id": "501", "name": "submit-here", "type": 11, "guild_id": GUILD, "parent_id": "600",
                               "thread_metadata": {"archived": True}}, ""),
            "/channels/502": ({"id": "502", "name": "errors", "type": 11, "guild_id": GUILD, "parent_id": "601"}, ""),
            "/channels/503": (None, "Discord returned HTTP 404. {\"message\": \"Unknown Channel\"}"),
            "/channels/504": (None, "Discord returned HTTP 403. {\"message\": \"Missing Access\"}"),
            "/channels/505": ({"id": "505", "name": "elsewhere", "type": 0, "guild_id": "777"}, ""),
        }
        asked = []

        def discord_get(path):
            asked.append(path)
            return found[path]

        report, error = access.fetch_report(discord_get, GUILD, config, [])
        self.assertEqual(error, "")
        rows = {row["id"]: row for row in report["channels"]}
        self.assertEqual(rows["501"]["state"], "ok")
        self.assertIn("A forum post in #forum", " ".join(rows["501"]["notes"]))
        self.assertIn("archived", " ".join(rows["501"]["notes"]))
        # a thread only needs Send Messages in Threads, which the role still has
        self.assertEqual(rows["502"]["state"], "ok")
        self.assertEqual(rows["503"]["state"], "gone")
        self.assertEqual(rows["504"]["state"], "hidden")
        self.assertEqual(rows["505"]["state"], "elsewhere")
        self.assertNotIn("/channels/600", asked)

    def test_thread_without_threads_permission_is_flagged(self):
        roles = guild(bot_role_perms=tuple(name for name in BASIC if name != "send_messages_in_threads"))["roles"]
        base = access.base_permissions(GUILD, "1", roles, BOT, ["202"])
        thread = {"id": "1", "type": 11}
        missing, _, _ = access.check_channel(base, thread, {"id": "2", "type": 0, "permission_overwrites": []},
                                             GUILD, BOT, ["202"])
        self.assertEqual(missing, ["Send Messages in Threads"])

    def test_fetch_report_passes_discord_errors_on(self):
        def discord_get(path):
            if path == "/users/@me":
                return {"id": BOT, "username": "sana"}, ""
            return None, "Discord returned HTTP 403."
        report, error = access.fetch_report(discord_get, GUILD, CONFIG, [])
        self.assertIsNone(report)
        self.assertIn("403", error)


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        cls.tmp.close()
        os.environ["SDAC_DB_FILE"] = cls.tmp.name
        import dashboard

        cls.dashboard = dashboard

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(cls.tmp.name)
        except OSError:
            pass

    def test_page_shows_live_report(self):
        responses = {
            "/users/@me": {"id": BOT, "username": "sana", "global_name": "Sana-Chan"},
            f"/guilds/{GUILD}": guild(),
            f"/guilds/{GUILD}/members/{BOT}": {"roles": ["202"]},
            f"/guilds/{GUILD}/channels": CHANNELS,
        }
        missing_channel = (None, "Discord returned HTTP 404.")
        config = {"guilds": {GUILD: {"guild_name": "Club", **CONFIG}}}
        ensure_site_owner(self.dashboard)
        with self.dashboard.app.test_client() as client:
            self.assertEqual(client.get("/admin/bot-access").status_code, 302)
            with client.session_transaction() as session:
                session["sdac_admin"] = True
                session["sdac_admin_username"] = "baytae"
                session["sdac_admin_role"] = "bot_owner"
            with mock.patch.object(self.dashboard, "load_config", return_value=config), \
                    mock.patch.object(self.dashboard, "community_discord_api",
                                      side_effect=lambda method, path: (responses[path], "") if path in responses else missing_channel):
                page = client.get(f"/admin/bot-access?guild_id={GUILD}").get_data(as_text=True)
        self.assertIn("5 things to fix", page)
        self.assertIn("View Audit Log", page)
        self.assertIn("Rewarded VIP", page)
        self.assertIn("Drag Sana&#39;s role above it", page)
        self.assertIn("#pets", page)
        self.assertIn("Channel deleted", page)


if __name__ == "__main__":
    unittest.main()
