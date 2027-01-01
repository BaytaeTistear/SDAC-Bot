import asyncio
import io
import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import discord
from flask import Flask

from dashboard_reaction_roles import build_message_payload, create_reaction_roles_blueprint, role_problem
from reaction_roles import (
    apply_component_role_selection,
    describe_role_changes,
    ensure_reaction_role_schema,
    handle_reaction_role_event,
)


class FakeRole:
    def __init__(self, role_id, name, position, managed=False):
        self.id = role_id
        self.name = name
        self.position = position
        self.managed = managed

    def __lt__(self, other):
        return self.position < other.position

    def __ge__(self, other):
        return self.position >= other.position


class FakeMember:
    def __init__(self, member_id, roles):
        self.id = member_id
        self.bot = False
        self.roles = list(roles)

    async def add_roles(self, *roles, reason=""):
        self.roles.extend(role for role in roles if role not in self.roles)

    async def remove_roles(self, *roles, reason=""):
        self.roles = [role for role in self.roles if role not in roles]


class FakeMessage:
    def __init__(self):
        self.removed = []

    async def remove_reaction(self, emoji, member):
        self.removed.append((emoji, member.id))


class FakeChannel:
    def __init__(self, manage_messages=True):
        self.message = FakeMessage()
        self.manage_messages = manage_messages

    def permissions_for(self, _member):
        return SimpleNamespace(manage_messages=self.manage_messages)

    def get_partial_message(self, _message_id):
        return self.message


class FakeGuild:
    def __init__(self, roles, member, channel):
        self.id = 1
        self.roles = {role.id: role for role in roles}
        self.member = member
        self.channel = channel
        self.me = SimpleNamespace(
            guild_permissions=SimpleNamespace(manage_roles=True),
            top_role=FakeRole(99, "Sana", 50),
        )

    def get_role(self, role_id):
        return self.roles.get(role_id)

    def get_member(self, member_id):
        return self.member if member_id == self.member.id else None

    def get_channel_or_thread(self, _channel_id):
        return self.channel


class ReactionRoleEventTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "rr.db"
        with self.database() as connection:
            ensure_reaction_role_schema(connection)
            connection.execute(
                "INSERT INTO reaction_role_panels (message_id,guild_id,channel_id,title,mode,display_mode) "
                "VALUES ('500','1','7','Colours','single','reactions')"
            )
            for position, (emoji, role_id) in enumerate((("🔴", "10"), ("🔵", "11"))):
                connection.execute(
                    "INSERT INTO reaction_role_options (message_id,emoji,role_id,position) VALUES ('500',?,?,?)",
                    (emoji, role_id, position),
                )
        self.red = FakeRole(10, "Red", 5)
        self.blue = FakeRole(11, "Blue", 6)
        self.member = FakeMember(42, [self.red])
        self.channel = FakeChannel()
        self.guild = FakeGuild([self.red, self.blue], self.member, self.channel)
        self.bot = SimpleNamespace(user=SimpleNamespace(id=1000), get_guild=lambda _id: self.guild)

    def tearDown(self):
        self.folder.cleanup()

    @contextmanager
    def database(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def payload(self, emoji):
        return SimpleNamespace(
            guild_id=1, channel_id=7, message_id=500, user_id=42, emoji=emoji, member=self.member,
        )

    def test_one_choice_swaps_role_and_tidies_old_reaction(self):
        asyncio.run(handle_reaction_role_event(self.payload("🔵"), self.bot, self.database))
        self.assertEqual(self.member.roles, [self.blue])
        self.assertEqual(self.channel.message.removed, [("🔴", 42)])

    def test_one_choice_without_manage_messages_still_swaps_role(self):
        self.channel.manage_messages = False
        asyncio.run(handle_reaction_role_event(self.payload("🔵"), self.bot, self.database))
        self.assertEqual(self.member.roles, [self.blue])
        self.assertEqual(self.channel.message.removed, [])

    def test_removing_reaction_removes_role(self):
        asyncio.run(handle_reaction_role_event(self.payload("🔴"), self.bot, self.database, remove=True))
        self.assertEqual(self.member.roles, [])

    def test_role_above_sana_is_left_alone(self):
        self.blue.position = 60
        asyncio.run(handle_reaction_role_event(self.payload("🔵"), self.bot, self.database))
        self.assertEqual(self.member.roles, [self.red])

    def test_schema_upgrade_adds_position(self):
        with self.database() as connection:
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(reaction_role_options)")}
        self.assertIn("position", columns)


class PanelClickTests(ReactionRoleEventTests):
    """Buttons and dropdowns, which Discord wants answered within 3 seconds."""

    def click(self, role_id, late_code=None, off_message=None):
        said = []

        async def defer(**_options):
            if late_code:
                raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), {"code": late_code, "message": "Unknown"})
            said.append("deferred")

        async def send(text, ephemeral=False):
            said.append(text)

        class Member(FakeMember):
            pass

        self.member.__class__ = Member
        interaction = SimpleNamespace(
            guild=self.guild, user=self.member, message=SimpleNamespace(id=500),
            created_at=discord.utils.utcnow() - timedelta(seconds=4),
            response=SimpleNamespace(defer=defer), followup=SimpleNamespace(send=send),
        )
        with patch("reaction_roles.discord.Member", Member), patch("builtins.print") as printed:
            asyncio.run(apply_component_role_selection(interaction, [role_id], self.database, off_message))
        return said, printed

    def test_click_swaps_the_role(self):
        said, _ = self.click("11")
        self.assertEqual(said, ["deferred", "You now have **Blue**. Removed **Red**."])
        self.assertEqual(self.member.roles, [self.blue])

    def test_expired_click_changes_nothing_and_is_one_log_line(self):
        said, printed = self.click("11", late_code=10062)
        self.assertEqual(said, [])
        self.assertEqual(self.member.roles, [self.red])
        self.assertIn("4.0s old", printed.call_args.args[0])

    def test_other_not_found_errors_are_still_reported(self):
        with self.assertRaises(discord.NotFound):
            self.click("11", late_code=10003)

    def test_turned_off_only_says_so(self):
        said, _ = self.click("11", off_message="Off")
        self.assertEqual(said, ["deferred", "Off"])
        self.assertEqual(self.member.roles, [self.red])


class PanelMessageTests(unittest.TestCase):
    ROLES = {"10": {"id": "10", "name": "Red"}, "11": {"id": "11", "name": "Blue"}}

    def mappings(self):
        return [
            {"emoji": "🔴", "display": "🔴", "role_id": "10", "label": ""},
            {"emoji": "wave:123456789012345678", "display": "<:wave:123456789012345678>", "role_id": "11", "label": "Ocean"},
        ]

    def test_buttons_keep_title_and_explain_use(self):
        payload, error = build_message_payload("Colours", "Pick one", "single", "buttons", self.mappings(), self.ROLES)
        self.assertEqual(error, "")
        self.assertTrue(payload["content"].startswith("**Colours**\nPick one"))
        self.assertIn("Picking another swaps it", payload["content"])
        buttons = payload["components"][0]["components"]
        self.assertEqual([button["label"] for button in buttons], ["Red", "Ocean"])
        self.assertEqual(buttons[1]["emoji"], {"id": "123456789012345678", "name": "wave"})

    def test_reactions_list_roles_in_order(self):
        payload, _ = build_message_payload("Colours", "", "multi", "reactions", self.mappings(), self.ROLES)
        self.assertLess(payload["content"].index("<@&10>"), payload["content"].index("<@&11>"))
        self.assertEqual(payload["components"], [])

    def test_choices_without_an_emoji_leave_it_out(self):
        rows = [{"emoji": "-:10", "display": "", "role_id": "10", "label": ""}] + self.mappings()[1:]
        for display_mode in ("buttons", "dropdown"):
            payload, error = build_message_payload("Colours", "", "multi", display_mode, rows, self.ROLES)
            self.assertEqual(error, "")
            items = payload["components"][0]["components"]
            if display_mode == "dropdown":
                items = items[0]["options"]
            self.assertNotIn("emoji", items[0])
            self.assertEqual(items[0]["label"], "Red")
            self.assertEqual(items[1]["emoji"]["name"], "wave")

    def test_dropdown_allows_one_in_single_mode(self):
        payload, _ = build_message_payload("Colours", "", "single", "dropdown", self.mappings(), self.ROLES)
        self.assertEqual(payload["components"][0]["components"][0]["max_values"], 1)

    def test_role_problems(self):
        self.assertEqual(role_problem(None, "1", 5), "deleted")
        self.assertEqual(role_problem({"id": "2", "position": 9, "permissions": "0"}, "1", 5), "above Sana's role")
        self.assertEqual(role_problem({"id": "2", "position": 1, "permissions": "8"}, "1", 5), "has moderator powers")
        self.assertEqual(role_problem({"id": "2", "position": 1, "permissions": "0"}, "1", 5), "")

    def test_change_sentence(self):
        red, blue = FakeRole(1, "Red", 1), FakeRole(2, "Blue", 2)
        self.assertEqual(describe_role_changes([blue], [red]), "You now have **Blue**. Removed **Red**.")
        self.assertIn("No change", describe_role_changes([], []))


class PanelPageTests(unittest.TestCase):
    """The website form, with Discord replaced by a small stand-in."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        path = Path(self.folder.name) / "page.db"
        self.sent = []

        @contextmanager
        def database():
            connection = sqlite3.connect(path)
            connection.row_factory = sqlite3.Row
            try:
                yield connection
                connection.commit()
            finally:
                connection.close()

        self.database = database
        with database() as connection:
            ensure_reaction_role_schema(connection)
        self.shown = {}

        def shell(_title, _intro, _body, **values):
            self.shown = values
            return "page"

        app = Flask(__name__)
        app.register_blueprint(create_reaction_roles_blueprint({
            "TOKEN": "test", "ADMIN_KEY": "", "database": database,
            "require_admin_login": lambda _role: None, "require_csrf_token": lambda: None,
            "load_config": dict, "guild_options": lambda _config, minimum_role: [{"id": "1", "name": "Alpha"}],
            "can_access": lambda _guild: True, "web_actor": lambda: ("5", "Mod"),
            "utc_now_iso": lambda: "now", "add_admin_audit_log": lambda *_args: None,
            "admin_tool_shell": shell,
        }))
        self.client = app.test_client()
        patcher = patch("dashboard_reaction_roles.urlopen", self.discord)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.folder.cleanup)

    def discord(self, api_request, timeout=0):
        path = api_request.full_url.partition("/v10")[2]
        method = api_request.get_method()
        if method in {"POST", "PATCH"}:
            self.sent.append(json.loads(api_request.data))
            answer = {"id": str(900 + len(self.sent)) if method == "POST" else path.rsplit("/", 1)[1]}
        elif path == "/users/@me":
            answer = {"id": "7"}
        elif path.endswith("/members/7"):
            answer = {"roles": ["30"]}
        elif path.endswith("/roles"):
            answer = [{"id": "30", "name": "Sana", "position": 9}, {"id": "10", "name": "Red", "position": 1},
                      {"id": "11", "name": "Blue", "position": 2}]
        elif path.endswith("/channels"):
            answer = [{"id": "50", "name": "roles", "type": 0}]
        elif path.endswith("/emojis"):
            answer = []
        else:
            answer = {}
        return io.BytesIO(json.dumps(answer).encode())

    def save(self, display_mode, **fields):
        response = self.client.post("/admin/reaction-roles", data={
            "guild_id": "1", "channel_id": "50", "title": "Colours", "mode": "multi",
            "display_mode": display_mode, **fields,
        })
        return parse_qs(urlsplit(response.location).query)["notice"][0]

    def test_buttons_and_menus_save_edit_and_repost_without_emojis(self):
        for display_mode in ("buttons", "dropdown"):
            notice = self.save(display_mode, role_1="10", role_2="11")
            self.assertEqual(notice, "Panel posted in Discord.")
            self.assertNotIn('"emoji"', json.dumps(self.sent[-1]))
        self.client.get("/admin/reaction-roles?guild_id=1&edit_message_id=901")
        self.assertEqual([row["emoji"] for row in self.shown["edit_options"]], ["", ""])
        self.assertEqual([row["role_id"] for row in self.shown["edit_options"]], ["10", "11"])

        notice = self.save("buttons", action="edit", message_id="901", role_1="10", unicode_emoji_1="🔴", role_2="11")
        self.assertEqual(notice, "Panel updated in Discord.")
        buttons = self.sent[-1]["components"][0]["components"]
        self.assertEqual(["emoji" in button for button in buttons], [True, False])

        self.client.post("/admin/reaction-roles", data={"guild_id": "1", "action": "repost", "message_id": "901"})
        self.assertEqual(self.sent[-1]["components"][0]["components"], buttons)

    def test_reactions_still_need_an_emoji(self):
        notice = self.save("reactions", role_1="10")
        self.assertIn("Choice 1 needs an emoji", notice)
        self.assertIn("Buttons or Dropdown menu", notice)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
