import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


def http_error(bot, kind, status):
    return getattr(bot.discord, kind)(SimpleNamespace(status=status, reason="x"), "x")


class ChannelCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import bot
        cls.bot = bot

    def check(self, error, problems_only=True, config=None):
        guild = SimpleNamespace(id=1, get_channel=lambda _id: None)
        config = config or {"submit_channel": "55", "categories": {"cats": "55"}}
        with patch.object(self.bot.bot, "fetch_channel", new=AsyncMock(side_effect=error)):
            return asyncio.run(self.bot.channel_check_lines(guild, config, problems_only))

    def test_says_what_the_channel_is_for_and_why_it_fails(self):
        gone = self.check(http_error(self.bot, "NotFound", 404))
        self.assertEqual(len(gone), 1)
        self.assertIn("Submit channel, Category cats", gone[0])
        self.assertIn("deleted", gone[0])
        hidden = self.check(http_error(self.bot, "Forbidden", 403))[0]
        self.assertIn("<#55>", hidden)
        self.assertIn("View Channel", hidden)

    def test_a_discord_outage_is_not_an_alert(self):
        error = http_error(self.bot, "DiscordServerError", 503)
        self.assertEqual(self.check(error), [])
        self.assertIn("didn't answer", self.check(error, problems_only=False)[0])

    def test_message_fits_and_keeps_the_help(self):
        text = self.bot.channel_check_text(SimpleNamespace(id=1), "Problems:", ["- " + "x" * 200] * 40)
        self.assertLessEqual(len(text), 1900)
        self.assertRegex(text, r"- and \d+ more")
        self.assertIn("/admin/bot-access?guild_id=1", text)

    def test_the_alert_only_names_a_command_people_can_run(self):
        names = {command.name for command in self.bot.tree.get_commands()}
        text = self.bot.channel_check_text(SimpleNamespace(id=1), "x", ["y"])
        self.assertIn("`/repairpermissions`", text)
        self.assertIn("repairpermissions", names)

    def test_repairpermissions_answers_admins_only(self):
        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=1), guild_id=1, followup=SimpleNamespace(send=AsyncMock()),
            response=SimpleNamespace(defer=AsyncMock()))
        lines = ["- " + "x" * 200] * 40
        for allowed in (True, False):
            interaction.followup.send.reset_mock()
            with patch.object(self.bot, "require_admin", new=AsyncMock(return_value=allowed)), \
                    patch.object(self.bot, "get_guild_config", return_value={}), \
                    patch.object(self.bot, "audit_interaction"), \
                    patch.object(self.bot, "bot_invite_url", return_value="https://discord.com/" + "y" * 150), \
                    patch.object(self.bot, "channel_check_lines", new=AsyncMock(return_value=lines)):
                asyncio.run(self.bot.tree.get_command("repairpermissions").callback(interaction))
            if allowed:
                sent = interaction.followup.send.await_args
                self.assertLessEqual(len(sent.args[0]), 2000)
                self.assertTrue(sent.kwargs["ephemeral"])
            else:
                interaction.followup.send.assert_not_awaited()

    def test_menu_runs_the_check(self):
        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=1), guild_id=1, edit_original_response=AsyncMock(),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()))

        async def run():
            return await self.bot.handle_sana_instant_action(interaction, "moderation_permissions", True, "moderation")
        with patch.object(self.bot, "admin_only", return_value=True), patch.object(self.bot, "get_guild_config", return_value={}):
            self.assertTrue(asyncio.run(run()))
        self.assertIn("No channels are set up yet", interaction.edit_original_response.await_args.kwargs["content"])
        interaction.edit_original_response.reset_mock()
        with patch.object(self.bot, "admin_only", return_value=False):
            self.assertTrue(asyncio.run(run()))
        interaction.edit_original_response.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
