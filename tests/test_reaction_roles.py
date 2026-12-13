import asyncio
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from dashboard_reaction_roles import build_message_payload, role_problem
from reaction_roles import (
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


if __name__ == "__main__":
    unittest.main()
