import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import sana_services


class SetupWizardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import bot
        cls.bot = bot

    def setUp(self):
        self.config = {"features": dict(self.bot.DEFAULT_FEATURES)}
        for name, value in (("get_guild_config", lambda *_args, **_kwargs: self.config), ("save_config", lambda _data: None),
                            ("audit_interaction", lambda *_args: None), ("admin_only", lambda _interaction: True)):
            patcher = patch.object(self.bot, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.interaction = SimpleNamespace(guild=SimpleNamespace(id=5), guild_id=5, user=SimpleNamespace(id=1),
                                           response=SimpleNamespace(edit_message=AsyncMock(), send_message=AsyncMock()))

    def run_async(self, work):
        async def run():
            return await work()
        return asyncio.run(run())

    def check_limits(self, view):
        """Discord rejects a message that breaks any of these."""
        rows = view.to_components()
        self.assertLessEqual(len(rows), 5)
        for row in rows:
            for item in row["components"]:
                options = item.get("options") or []
                self.assertLessEqual(len(options), 25)
                self.assertLessEqual(item.get("max_values", 1), 25)
                for option in options:
                    self.assertLessEqual(len(option["label"]), 100)
                    self.assertLessEqual(len(option.get("description") or ""), 100)

    def sent_view(self):
        return self.interaction.response.edit_message.await_args.kwargs["view"]

    def test_next_opens_every_page_within_discords_limits(self):
        async def work():
            view = self.bot.SetupWizardView(1, 5, 1)
            self.check_limits(view)
            for page in (2, 3):
                await view.handle_button(self.interaction, "next")
                view = self.sent_view()
                self.assertEqual(view.page, page)
                self.check_limits(view)
        self.run_async(work)

    def test_every_feature_is_in_a_group_menu_that_fits(self):
        async def work():
            seen = []
            for group in sana_services.service_rows({}):
                await self.bot.show_setup_features(self.interaction, 1, 5, group["key"])
                self.check_limits(self.sent_view())
                seen += [option.value for option in self.sent_view().children[1].options]
            self.assertEqual(sorted(seen), sorted(self.bot.DEFAULT_FEATURES))
        self.run_async(work)

    def test_saving_a_group_leaves_the_others_alone(self):
        self.config["features"].update(ticketing=True, moderator=True, giveaways=True)

        async def work():
            await self.bot.show_setup_features(self.interaction, 1, 5, "server")
            menu = self.sent_view().children[1]
            menu._values = ["honeypot"]
            with patch.object(type(menu), "values", ["honeypot"]):
                await menu.callback(self.interaction)
        self.run_async(work)
        features = self.config["features"]
        self.assertTrue(features["honeypot"])
        self.assertFalse(features["moderator"])
        self.assertTrue(features["giveaways"])

    def test_a_preset_keeps_plugins(self):
        self.config["features"].update(giveaways=True, submissions=True)

        async def work():
            view = self.bot.SetupWizardView(1, 5, 3)
            menu = next(item for item in view.children if isinstance(item, self.bot.SetupPresetSelect))
            with patch.object(type(menu), "values", ["game_only"]):
                await menu.callback(self.interaction)
        self.run_async(work)
        self.assertTrue(self.config["features"]["giveaways"])
        self.assertFalse(self.config["features"]["submissions"])

    def test_status_values_are_plain_text(self):
        for config in ({}, {"admin_role_ids": ["7"], "categories": {"cats": "8"}, "approval_enabled": True, "approval_channel": "9"}):
            for row in self.bot.setup_status_rows(config):
                self.assertIsInstance(row["value"], str, row["label"])
            self.assertNotIn("',)", self.bot.setup_wizard_content(config, 2))

    def test_no_command_has_more_choices_than_discord_allows(self):
        choices = asyncio.run(self.bot.feature_suggestions(None, ""))
        self.assertEqual(len(choices), 25)
        self.assertIn("ticketing", [choice.value for choice in asyncio.run(self.bot.feature_suggestions(None, "ticket"))])


if __name__ == "__main__":
    unittest.main()
