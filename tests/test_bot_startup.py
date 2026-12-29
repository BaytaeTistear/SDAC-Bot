import asyncio
import inspect
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tests.bot_source import class_source


class BotStartupTests(unittest.TestCase):
    def test_bot_import_initializes_database(self):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        tmp.close()
        os.environ["SDAC_DB_FILE"] = tmp.name
        try:
            import bot

            self.assertFalse(hasattr(bot, "OWNER_OVERRIDE_USERNAME"))
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

    def test_simplified_commands_are_visible_by_default(self):
        import bot

        command_names = {command.name for command in bot.tree.get_commands()}
        self.assertEqual(command_names, {"sana", "submit", "mysubmissions", "guess", "hint", "createevent", "createmeetup", "eventlog", "modalerts", "modlog", "rank", "leaderboard", "xp", "rankcolor", "mod", "achievements", "repairpermissions",
                                         "ticket", "poll", "search", "help", "dashboard", "voice", "giveaway", "birthday", "invites", "coins", "crypto", "nft", "gas"})
        self.assertTrue(bot.SIMPLIFIED_SLASH_COMMANDS)
        self.assertNotIn("animeprofileimport", bot.LOW_COST_COMMAND_COOLDOWNS)
        self.assertIn("animeactivities", bot.PRUNED_SLASH_COMMANDS)
        self.assertIn("admincommands", bot.PRUNED_SLASH_COMMANDS)

    def test_event_and_meetup_commands_are_added_to_server_sync(self):
        import bot

        guild_id = 987654321012345678
        guild = SimpleNamespace(id=guild_id, name="Command Sync Test")
        discord_guild = bot.discord.Object(id=guild_id)

        async def capture_guild_commands(*, guild=None):
            return bot.tree.get_commands(guild=guild)

        try:
            with patch.object(bot, "get_guild_config", return_value={}), patch.object(
                bot.tree, "sync", new=AsyncMock(side_effect=capture_guild_commands)
            ):
                synced = asyncio.run(bot.sync_guild_slash_commands(guild))
            names = {command.name for command in synced}
            self.assertTrue({"createevent", "createmeetup"}.issubset(names))
        finally:
            for command in list(bot.tree.get_commands(guild=discord_guild)):
                bot.tree.remove_command(command.name, guild=discord_guild)

    def test_event_and_meetup_commands_are_not_published_globally(self):
        import bot

        guild_id = 987654321012345679
        guild = SimpleNamespace(id=guild_id, name="Command Sync Test")
        discord_guild = bot.discord.Object(id=guild_id)
        original_commands = {
            name: bot.tree.get_command(name)
            for name in bot.GUILD_FAST_SLASH_COMMANDS
        }

        async def capture_sync(*, guild=None):
            return bot.tree.get_commands(guild=guild)

        try:
            with patch.object(bot, "get_guild_config", return_value={}), patch.object(
                bot.tree, "sync", new=AsyncMock(side_effect=capture_sync)
            ):
                synced_global, synced_guild = asyncio.run(
                    bot.sync_public_and_guild_slash_commands(guild)
                )
            self.assertFalse(
                {command.name for command in synced_global}
                & set(bot.GUILD_FAST_SLASH_COMMANDS)
            )
            self.assertTrue(
                set(bot.GUILD_FAST_SLASH_COMMANDS)
                <= {command.name for command in synced_guild}
            )
        finally:
            for command in list(bot.tree.get_commands(guild=discord_guild)):
                bot.tree.remove_command(command.name, guild=discord_guild)
            for command in original_commands.values():
                if command is not None and bot.tree.get_command(command.name) is None:
                    bot.tree.add_command(command)

    def test_event_creation_modal_hands_off_to_continue_button(self):
        import bot

        modal = SimpleNamespace(
            owner_id=123,
            post_type="event",
            title_input=SimpleNamespace(value="Club night"),
            starts_input=SimpleNamespace(value="2026-11-15T18:00-08:00"),
            ends_input=SimpleNamespace(value=""),
            location_input=SimpleNamespace(value="Online"),
            host_input=SimpleNamespace(value="SDAC"),
        )
        send_message = AsyncMock()
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=123),
            response=SimpleNamespace(send_message=send_message),
        )

        asyncio.run(bot.CommunityCreateDetailsModal.on_submit(modal, interaction))

        send_message.assert_awaited_once()
        view = send_message.await_args.kwargs["view"]
        self.assertIsInstance(view, bot.CommunityCreateDetailsContinueView)
        self.assertEqual(view.children[0].values["title"], "Club night")

    def test_command_alias_validation_supports_server_launchers(self):
        import bot

        self.assertEqual(bot.validate_command_alias("/Pepo Hub"), "pepo-hub")
        self.assertEqual(bot.validate_command_alias("sana"), "")
        self.assertEqual(bot.command_alias_display({"command_alias": "pepo"}), "/pepo")
        self.assertTrue(bot.PROJECT_WIKI_URL.endswith("/wiki"))
        with self.assertRaises(ValueError):
            bot.validate_command_alias("submit")

    def test_bot_nickname_validation_matches_discord_limits(self):
        import bot

        self.assertEqual(bot.normalize_bot_nickname("  Media Helper  "), "Media Helper")
        self.assertEqual(bot.normalize_bot_nickname(""), "")
        with self.assertRaises(ValueError):
            bot.normalize_bot_nickname("x" * 33)
        with self.assertRaises(ValueError):
            bot.normalize_bot_nickname("bad\nname")

    def test_bot_avatar_validation_accepts_supported_images(self):
        import bot
        import dashboard

        self.assertEqual(
            bot.normalize_bot_avatar_url("  https://example.com/avatar.png  "),
            "https://example.com/avatar.png",
        )
        self.assertEqual(
            dashboard.discord_avatar_payload(b"abc", "image/png"),
            "data:image/png;base64,YWJj",
        )
        with self.assertRaises(ValueError):
            bot.normalize_bot_avatar_url("http://example.com/avatar.png")
        with self.assertRaises(ValueError):
            bot.validate_bot_avatar_bytes(b"abc", "text/plain")
        with self.assertRaises(ValueError):
            dashboard.validate_bot_avatar_bytes(b"", "image/png")

    def test_setup_identity_steps_are_optional(self):
        import bot

        original_avatar_timestamp = bot.config.get("bot_avatar_updated_at", "")
        try:
            bot.config["bot_avatar_updated_at"] = ""
            rows = {row["label"]: row for row in bot.setup_status_rows({})}
            self.assertFalse(rows["Bot name"]["required"])
            self.assertFalse(rows["Bot image"]["required"])
            self.assertFalse(rows["Bot name"]["ok"])
            self.assertFalse(rows["Bot image"]["ok"])

            bot.config["bot_avatar_updated_at"] = "2026-07-12T00:00:00+00:00"
            rows = {row["label"]: row for row in bot.setup_status_rows({"bot_nickname": "Media Helper"})}
            self.assertTrue(rows["Bot name"]["ok"])
            self.assertTrue(rows["Bot image"]["ok"])
        finally:
            bot.config["bot_avatar_updated_at"] = original_avatar_timestamp

    def test_command_visibility_audit_reports_simplified_surface(self):
        import bot

        lines = bot.command_visibility_audit_lines()
        joined = "\n".join(lines)
        self.assertIn("/sana", joined)
        self.assertIn("/submit", joined)
        self.assertIn("Advanced commands are behind `/sana`", joined)
        self.assertNotIn("Extra global commands visible", joined)

    def test_mal_profile_summary_uses_public_list_data(self):
        import bot

        profile = bot.summarize_mal_profile(
            "example_user",
            {"data": [{"anime": {"title": "Watching One"}}]},
            {"data": [{"anime": {"title": "Completed One"}}]},
            {"data": {
                "anime": [{"title": "Favorite One"}],
                "manga": [{"title": "Favorite Manga"}],
            }},
            {"data": [{"manga": {"title": "Reading One"}}]},
            {"data": [{"manga": {"title": "Completed Manga"}}]},
        )
        self.assertIn("Favorite One", profile["anime_favorites"])
        self.assertIn("Watching One", profile["anime_watching"])
        self.assertNotIn("Completed One", profile["anime_watching"])
        self.assertIn("Completed One", profile["anime_completed"])
        self.assertIn("Favorite Manga", profile["manga_favorites"])
        self.assertIn("Reading One", profile["manga_reading"])
        self.assertNotIn("Completed Manga", profile["manga_reading"])
        self.assertIn("Completed Manga", profile["manga_completed"])

    def test_mal_xml_profile_summary_splits_anime_and_manga(self):
        import bot

        profile = bot.summarize_mal_xml_profile("""
        <myanimelist>
          <myinfo><user_name>test_user</user_name></myinfo>
          <anime><series_title>Anime Watching</series_title><my_status>Watching</my_status><series_image>https://cdn.example/anime1.jpg</series_image></anime>
          <anime><series_title>Anime Done</series_title><my_status>Completed</my_status><series_image>https://cdn.example/anime2.jpg</series_image></anime>
          <manga><manga_title>Manga Reading</manga_title><my_status>Reading</my_status><series_image>https://cdn.example/manga1.jpg</series_image></manga>
          <manga><manga_title>Manga Done</manga_title><my_status>Completed</my_status><series_image>https://cdn.example/manga2.jpg</series_image></manga>
        </myanimelist>
        """)
        self.assertEqual(profile["mal_profile_url"], "https://myanimelist.net/profile/test_user")
        self.assertEqual(profile["anime_favorites"], "")
        self.assertIn("Anime Watching", profile["anime_watching"])
        self.assertIn("Anime Done", profile["anime_completed"])
        self.assertEqual(profile["manga_favorites"], "")
        self.assertIn("Manga Reading", profile["manga_reading"])
        self.assertIn("Manga Done", profile["manga_completed"])
        self.assertEqual(profile["anime_preview_images"][:1], ["https://cdn.example/anime1.jpg"])
        self.assertEqual(profile["manga_preview_images"][:1], ["https://cdn.example/manga1.jpg"])
    def test_scheduled_auto_hint_time_scales_to_question_window(self):
        from datetime import datetime, timedelta, timezone
        import bot

        now = datetime(2026, 7, 18, 12, 0, tzinfo=timezone.utc)
        next_question = now + timedelta(minutes=30)
        hints = ["Hint 1", "Hint 2"]
        self.assertEqual(bot.scaled_auto_hint_minutes(60, hints, next_question, now=now), 10)
        self.assertEqual(bot.scaled_auto_hint_minutes(5, hints, next_question, now=now), 5)
        self.assertEqual(bot.scaled_auto_hint_minutes(60, [], next_question, now=now), 60)
        close_deadline = bot.scheduled_hint_deadline(close_after_minutes=30, now=now)
        self.assertEqual(bot.scaled_auto_hint_minutes(60, hints, close_deadline, now=now), 10)
        self.assertIsNone(bot.scheduled_hint_deadline(close_after_minutes=0, now=now))

    def test_library_item_range_limits_automatic_selection(self):
        import bot

        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("""
            CREATE TABLE guess_library_items (
                id INTEGER PRIMARY KEY,
                guild_id TEXT,
                status TEXT,
                enabled INTEGER,
                media_path TEXT,
                category TEXT,
                last_used_at TEXT
            )
        """)
        connection.executemany(
            """
            INSERT INTO guess_library_items (
                id, guild_id, status, enabled, media_path,
                category, last_used_at
            )
            VALUES (?, '111', 'active', 1, 'media.png', 'anime', ?)
            """,
            [
                (300, ""),
                (301, "2026-01-01T00:00:00+00:00"),
                (302, ""),
                (303, ""),
                (487, ""),
            ],
        )

        item = bot.select_library_item_for_game(
            connection,
            "111",
            item_ids=bot.parse_library_item_selection("301-303"),
            category="anime",
        )
        connection.close()

        self.assertEqual(item["id"], 302)


    def test_guess_points_are_blocked_only_after_all_generated_hints(self):
        import bot

        self.assertTrue(bot.guess_points_allowed({
            "hints_json": '["First letter: A", "Word count: 2"]',
            "hint_level": 0,
            "hint_revealed_at": "",
        }))
        self.assertTrue(bot.guess_points_allowed({
            "hints_json": '["First letter: A", "Word count: 2"]',
            "hint_level": 1,
            "hint_revealed_at": "2026-07-10T00:00:00+00:00",
        }))
        exhausted_game = {
            "hints_json": '["First letter: A", "Word count: 2"]',
            "hint_level": 2,
            "hint_revealed_at": "2026-07-10T00:00:00+00:00",
        }
        self.assertFalse(bot.guess_points_allowed(exhausted_game))
        active_game = {
            "hints_json": '["First letter: A", "Word count: 2"]',
            "hint_level": 1,
            "hint_revealed_at": "2026-07-10T00:00:00+00:00",
        }
        self.assertEqual(bot.guess_points_for_correct_answer(active_game, 0), 2)
        self.assertEqual(bot.guess_points_for_correct_answer(active_game, 1), 1)
        self.assertEqual(bot.guess_points_for_correct_answer(exhausted_game, 0), 0)


    def test_sana_hub_admin_menu_includes_games(self):
        import bot

        admin_values = [value for value, _label, _description in bot.SDAC_HUB_ADMIN_OPTIONS]
        self.assertIn("games", admin_values)
        self.assertIn("games", bot.SDAC_SUBMENUS)
        game_labels = [label for _value, label, _description in bot.SDAC_SUBMENUS["games"]["options"]]
        self.assertIn("Create Game", game_labels)
        self.assertIn("Start Library Game", game_labels)
        self.assertIn("Bulk Schedule", game_labels)
        self.assertIn("Guess Timeout", game_labels)
        self.assertIn("Cancel Scheduled", game_labels)
        self.assertIn("Cancel Game", game_labels)
        self.assertIn("Create Guessing Game", bot.SDAC_SUBMENU_DETAILS["games_create"])
        self.assertTrue(bot.DASHBOARD_BASE_URL.startswith("https://"))
        self.assertNotIn("/activegame", bot.SDAC_SUBMENU_DETAILS["games_active"])
        self.assertNotIn("/startlibrarygame", bot.SDAC_SUBMENU_DETAILS["games_start_library"])
        self.assertIn("DD:HH:MM", bot.SDAC_SUBMENU_DETAILS["games_bulk_schedule"])
        self.assertIn("wrong guess", bot.SDAC_SUBMENU_DETAILS["games_timeout"])
        self.assertIn("queued or starting", bot.SDAC_SUBMENU_DETAILS["games_cancel_scheduled"])
        self.assertNotIn("/cancelgame", bot.SDAC_SUBMENU_DETAILS["games_cancel"])
        self.assertTrue(hasattr(bot, "StartLibraryGameWizardView"))
        self.assertTrue(hasattr(bot, "ScheduleGameWizardView"))
        self.assertTrue(hasattr(bot, "ScheduleGameModal"))
        self.assertTrue(hasattr(bot, "BulkScheduleGameWizardView"))
        self.assertTrue(hasattr(bot, "BulkScheduleGameModal"))
        self.assertFalse(hasattr(bot, "BulkScheduleUnitView"))
        self.assertFalse(hasattr(bot, "BulkScheduleUnitSelect"))
        self.assertTrue(hasattr(bot, "parse_dd_hh_mm_duration"))
        self.assertTrue(hasattr(bot, "format_dd_hh_mm_duration"))
        self.assertEqual(bot.parse_dd_hh_mm_duration("00:00:30"), 30)
        self.assertEqual(bot.parse_dd_hh_mm_duration("00:03:00"), 180)
        self.assertEqual(bot.parse_dd_hh_mm_duration("07:00:00"), 10080)
        self.assertEqual(bot.format_dd_hh_mm_duration(10080), "07:00:00")
        self.assertTrue(hasattr(bot, "ScheduleHintTimingView"))
        self.assertTrue(hasattr(bot, "ScheduleHintTimingButton"))
        self.assertTrue(hasattr(bot, "BulkScheduleHintTimingView"))
        self.assertTrue(hasattr(bot, "BulkScheduleHintTimingButton"))
        import inspect
        bulk_modal_source = class_source(bot.BulkScheduleGameModal)
        self.assertIn("Start when?", bulk_modal_source)
        self.assertIn("Repeat every (DD:HH:MM)", bulk_modal_source)
        self.assertIn("parse_scheduled_start_time", bulk_modal_source)
        self.assertIn("Question count (0 = all selected IDs)", bulk_modal_source)
        self.assertIn("parse_library_item_selection", bulk_modal_source)
        self.assertIn("item_ids[index]", bulk_modal_source)
        schedule_modal_source = class_source(bot.ScheduleGameModal)
        self.assertIn("Library item IDs or range", schedule_modal_source)
        self.assertIn("parse_library_item_selection", schedule_modal_source)
        self.assertTrue(hasattr(bot, "GuessTimeoutModal"))
        self.assertTrue(hasattr(bot, "CancelScheduledGamesView"))
        self.assertTrue(hasattr(bot, "ConfirmCancelScheduledGamesButton"))
        self.assertTrue(hasattr(bot, "CancelActiveGameView"))
        self.assertTrue(hasattr(bot, "ConfirmCancelActiveGameButton"))
        self.assertTrue(hasattr(bot, "start_library_game_from_interaction"))
        self.assertEqual(bot.parse_library_item_selection("301-486"), list(range(301, 487)))
        self.assertEqual(
            bot.parse_library_item_selection("301,305,320-322,301"),
            [301, 305, 320, 321, 322],
        )
        self.assertEqual(bot.parse_library_item_selection("0"), [])
        with self.assertRaises(ValueError):
            bot.parse_library_item_selection("486-301")
        with self.assertRaises(ValueError):
            bot.parse_library_item_selection("1-501", max_items=500)
        self.assertTrue(hasattr(bot, "schedule_library_game_record"))
        self.assertTrue(hasattr(bot, "set_wrong_guess_timeout"))
        self.assertTrue(hasattr(bot, "scaled_auto_hint_minutes"))
        self.assertTrue(hasattr(bot, "count_cancellable_scheduled_games"))
        self.assertTrue(hasattr(bot, "cancel_all_scheduled_games"))
        self.assertTrue(hasattr(bot, "cancel_active_game_from_interaction"))
        self.assertTrue(hasattr(bot, "handle_sana_instant_action"))
        for action in [value for value, _label, _description in bot.SDAC_SUBMENUS["games"]["options"]]:
            self.assertNotIn("Run `/", bot.SDAC_SUBMENU_DETAILS[action])
            self.assertNotIn("/activegame", bot.SDAC_SUBMENU_DETAILS[action])
            self.assertNotIn("/cancelgame", bot.SDAC_SUBMENU_DETAILS[action])
        self.assertTrue(hasattr(bot, "active_guess_game_content"))
        self.assertTrue(hasattr(bot, "current_hint_content"))
        self.assertTrue(hasattr(bot, "sana_categories_content"))
        self.assertTrue(hasattr(bot, "resolve_selected_text_channel"))
        self.assertTrue(hasattr(bot, "resolve_text_channel_by_id"))
        self.assertTrue(hasattr(bot, "ChannelIdButton"))
        self.assertTrue(hasattr(bot, "ChannelIdModal"))

    def test_channel_id_fallback_buttons_exist_for_guided_channel_flows(self):
        import bot

        views = [
            bot.SubmissionSetupView(True, 123),
            bot.SubmissionChannelOnlyView(True, 123),
            bot.SubmissionCategoryOnlyView(True, 123),
            bot.CommunityPostingSetupView(123, "event"),
            bot.QuoteSetupView(123),
            bot.SetGuessingChannelView(True, "games", 123),
            bot.ScheduleGameWizardView(True, 123),
            bot.BulkScheduleGameWizardView(True, 123),
            bot.StartLibraryGameWizardView(True, "games", 123),
        ]
        for view in views:
            labels = [getattr(child, "label", "") for child in view.children]
            self.assertTrue(any("ID" in label for label in labels), labels)
            rows = [child.row for child in view.children if child.row is not None]
            self.assertLessEqual(max(rows), 4, labels)
            for row in range(5):
                self.assertLessEqual(sum(1 for child in view.children if child.row == row), 5, labels)
        setup_page_one = bot.SetupWizardView(123, 456, 1)
        setup_page_two = bot.SetupWizardView(123, 456, 2)
        self.assertIn("Channel IDs", [getattr(child, "label", "") for child in setup_page_one.children])
        self.assertIn("Channel IDs", [getattr(child, "label", "") for child in setup_page_two.children])
        page_one_modal = bot.SetupChannelIdModal(123, 456, 1, ["submit", "category", "approval"])
        self.assertEqual(len(page_one_modal.children), 4)

    def test_quotes_are_available_from_sana_with_moderation_and_daily_setup(self):
        import bot

        self.assertIn("quotes", {value for value, _label, _description in bot.SDAC_HUB_USER_OPTIONS})
        quote_actions = {value for value, _label, _description in bot.SDAC_SUBMENUS["quotes"]["options"]}
        self.assertEqual(
            quote_actions,
            {"quote_submit", "quote_random", "quote_queue", "quote_review", "quote_channel_setup"},
        )
        self.assertIsNone(bot.DEFAULT_GUILD_CONFIG["quote_channel"])
        self.assertEqual(bot.DEFAULT_GUILD_CONFIG["quote_time_local"], "09:00")
        self.assertTrue(hasattr(bot, "post_daily_quote"))
        self.assertTrue(hasattr(bot, "daily_quote_scheduler"))

    def test_event_logging_inserts_have_matching_placeholders(self):
        import inspect
        import re
        import bot

        source = inspect.getsource(bot.record_rate_limit_event)
        source += "\n" + inspect.getsource(bot.record_content_moderation_event)
        source += "\n" + inspect.getsource(bot.guess.callback)
        for match in re.finditer(r"INSERT INTO (rate_limit_events|content_moderation_events) \((.*?)\)\s*VALUES \((.*?)\)", source, re.S):
            columns = [column.strip() for column in match.group(2).replace("\n", " ").split(",") if column.strip()]
            placeholders = re.findall(r"\?", match.group(3))
            self.assertEqual(len(columns), len(placeholders), match.group(1))
    def test_scheduled_game_start_message_hides_internal_status(self):
        import inspect
        import bot

        source = inspect.getsource(bot.start_library_game_item)
        self.assertNotIn("Scheduled game `{scheduled_id}` is now live.", source)
        self.assertNotIn("Hint timing was shortened to fit before the next scheduled question.", source)
        self.assertIn("Automatic hints are enabled every", source)
        self.assertIn("scale_hint_timing", source)
        self.assertIn("scheduled_hint_deadline", source)

    def test_hint_display_replaces_pipe_separators(self):
        import bot

        raw_hint = "Admin hint: Anime category: Drama / Romance / Supernatural|Title word count: 8|First letter: R"
        formatted = bot.format_hint_text_for_display(raw_hint)
        self.assertNotIn("|", formatted)
        self.assertIn("Supernatural Title word count", formatted)
        self.assertIn("8 First letter", formatted)
        self.assertEqual(bot.append_hint_text("First letter: R", "Extra|Detail"), "First letter: R\nExtra Detail")

    def test_sana_setup_menu_includes_doctor(self):
        import inspect
        import bot

        setup_values = [value for value, _label, _description in bot.SDAC_SUBMENUS["setup"]["options"]]
        self.assertIn("setup_doctor", setup_values)
        for section_key in bot.SDAC_SUBMENUS:
            view = bot.SDACSubmenuView(True, section_key)
            rows = [child.row for child in view.children if child.row is not None]
            self.assertLessEqual(max(rows), 4, section_key)
            for row in range(5):
                self.assertLessEqual(sum(1 for child in view.children if child.row == row), 5, section_key)
        setup_view = bot.SDACSubmenuView(True, "setup")
        self.assertTrue(any(isinstance(child, bot.SDACSubmenuSelect) for child in setup_view.children))
        doctor_buttons = [
            child
            for child in setup_view.children
            if isinstance(child, bot.SDACSubmenuButton) and child.value == "setup_doctor"
        ]
        self.assertEqual(len(doctor_buttons), 1)
        self.assertEqual(doctor_buttons[0].label, "Doctor")
        self.assertIn("Sana-Chan Doctor", bot.SDAC_SUBMENU_DETAILS["setup_doctor"])
        self.assertTrue(hasattr(bot, "doctor_summary_lines"))
        self.assertTrue(hasattr(bot, "run_sana_doctor_action"))
        summary = "\n".join(bot.doctor_summary_lines(["[OK] Ready", "[MISSING] Fix this", "[OPTIONAL] Polish this"]))
        self.assertIn("Blockers: `1`", summary)
        self.assertIn("Go Live Checklist", summary)
        source = inspect.getsource(bot.start_library_game_from_interaction)
        self.assertIn("belongs to a different server", source)
        self.assertIn("Check the server filter, item status, and media attachment", source)

    def test_sana_anime_profile_view_is_guided(self):
        import bot

        anime_labels = [label for _value, label, _description in bot.SDAC_SUBMENUS["anime"]["options"]]
        self.assertIn("View Profile", anime_labels)
        self.assertIn("Choose a server member", bot.SDAC_SUBMENU_DETAILS["anime_view"])
        self.assertNotIn("/animeprofileview", bot.SDAC_SUBMENU_DETAILS["anime_view"])
        self.assertIn(".xml", bot.SDAC_SUBMENU_DETAILS["anime_import"])
        self.assertIn("Sign into your own MyAnimeList account", bot.SDAC_SUBMENU_DETAILS["anime_import"])
        self.assertIn("Public username import stays disabled", bot.SDAC_SUBMENU_DETAILS["anime_import"])
        self.assertNotIn("/animeprofileimport", bot.SDAC_SUBMENU_DETAILS["anime_import"])
        self.assertTrue(hasattr(bot, "AnimeProfileView"))
        self.assertTrue(hasattr(bot, "AnimeProfileMemberSelect"))
        self.assertTrue(hasattr(bot, "AnimeProfileSelfButton"))
        self.assertTrue(hasattr(bot, "AnimeProfileSyncButton"))
        self.assertTrue(hasattr(bot, "AnimeProfileImportView"))
        import_view = bot.AnimeProfileImportView(123)
        connect_buttons = [child for child in import_view.children if child.label == "Connect MyAnimeList Account"]
        self.assertEqual(len(connect_buttons), 1)
        self.assertEqual(connect_buttons[0].url, f"{bot.DASHBOARD_BASE_URL}/account/mal/start")
        anilist_buttons = [
            item
            for item in import_view.children
            if getattr(item, "label", "") == "Connect AniList Account"
        ]
        self.assertEqual(len(anilist_buttons), 1)
        self.assertEqual(anilist_buttons[0].url, f"{bot.DASHBOARD_BASE_URL}/account/anilist/start")
        self.assertFalse(hasattr(bot, "AnimeProfileImportUsernameModal"))
        self.assertTrue(hasattr(bot, "import_mal_xml_attachment_flow"))
        self.assertFalse(hasattr(bot, "AnimeProfileImportXmlModal"))
        self.assertTrue(hasattr(bot, "handle_sana_anime_action"))
        member_callback = inspect.getsource(bot.AnimeProfileMemberSelect.callback)
        self_callback = inspect.getsource(bot.AnimeProfileSelfButton.callback)
        lookup_helper = inspect.getsource(bot.edit_anime_profile_selection)
        self.assertLess(member_callback.index("response.defer()"), member_callback.index("self.values[0]"))
        self.assertIn("response.defer()", self_callback)
        self.assertIn("asyncio.to_thread", lookup_helper)
        self.assertIn("asyncio.wait_for", lookup_helper)
        self.assertEqual(bot.AnimeProfileView(123).timeout, 900)
        sync_buttons = [
            child for child in bot.AnimeProfileView(123).children
            if isinstance(child, bot.AnimeProfileSyncButton)
        ]
        self.assertEqual([button.label for button in sync_buttons], ["Sync MyAnimeList", "Sync AniList"])
        sync_callback = inspect.getsource(bot.AnimeProfileSyncButton.callback)
        self.assertIn("response.defer()", sync_callback)
        self.assertIn("asyncio.to_thread", sync_callback)
        self.assertIn("sync_connected_anime_profile", sync_callback)
        detail_buttons = [
            child for child in bot.AnimeProfileView(123).children
            if isinstance(child, bot.AnimeProfileDetailsButton)
        ]
        self.assertEqual([button.label for button in detail_buttons], ["View MAL Details", "View AniList Details"])
        admin_profile_view = bot.AnimeProfileView(123, is_admin=True)
        profile_doctor_buttons = [
            child
            for child in admin_profile_view.children
            if isinstance(child, bot.SDACSubmenuButton) and child.value == "setup_doctor"
        ]
        self.assertEqual(len(profile_doctor_buttons), 1)
        self.assertEqual(profile_doctor_buttons[0].label, "Run Doctor")
        diagnostics_source = inspect.getsource(bot.diagnostic_lines)
        self.assertIn("Anime profile storage and account columns are readable", diagnostics_source)

    def test_anime_profile_view_supports_legacy_profile_schema(self):
        import bot

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        tmp.close()
        original_db_file = bot.DB_FILE
        try:
            connection = sqlite3.connect(tmp.name)
            connection.execute("""
                CREATE TABLE anime_profiles (
                    guild_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    username TEXT,
                    favorites TEXT,
                    watching TEXT,
                    updated_at TEXT,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            connection.execute(
                "INSERT INTO anime_profiles (guild_id, user_id, username, favorites, watching, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("guild-1", "user-1", "Legacy User", "Favorite Show", "Watching Show", "2026-09-28T00:00:00+00:00"),
            )
            connection.commit()
            connection.close()
            bot.DB_FILE = Path(tmp.name)
            member = SimpleNamespace(id="user-1", mention="<@user-1>", display_name="Fallback User")

            content = bot.anime_profile_content_for_member("guild-1", member)

            self.assertIn("Legacy User", content)
            self.assertIn("Favorite Show", content)
            self.assertIn("Watching Show", content)
            self.assertIn("Manga", content)
            self.assertEqual(
                bot.safe_profile_image_list('["https://cdn.example/cover.jpg", "javascript:bad"]'),
                ["https://cdn.example/cover.jpg"],
            )
            self.assertEqual(bot.safe_profile_image_list("not-json"), [])
        finally:
            bot.DB_FILE = original_db_file
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

    def test_bot_can_sync_a_connected_mal_account(self):
        import bot
        import mal_integration

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        tmp.close()
        original_db_file = bot.DB_FILE
        try:
            connection = sqlite3.connect(tmp.name)
            connection.executescript("""
                CREATE TABLE dashboard_admin_users (
                    username TEXT PRIMARY KEY, discord_user_id TEXT, disabled INTEGER
                );
                CREATE TABLE dashboard_mal_connections (
                    dashboard_username TEXT PRIMARY KEY, mal_user_id TEXT, mal_username TEXT,
                    access_token_encrypted TEXT, refresh_token_encrypted TEXT, token_type TEXT,
                    expires_at TEXT, updated_at TEXT, last_sync_at TEXT,
                    last_sync_status TEXT, last_sync_error TEXT
                );
                CREATE TABLE anime_profiles (
                    guild_id TEXT NOT NULL, user_id TEXT NOT NULL, username TEXT,
                    favorites TEXT, watching TEXT, manga_favorites TEXT, manga_reading TEXT,
                    mal_profile_url TEXT, anilist_profile_url TEXT, anime_preview_images TEXT,
                    manga_preview_images TEXT, anime_completed TEXT, anime_planned TEXT,
                    anime_on_hold TEXT, manga_completed TEXT, manga_planned TEXT,
                    manga_on_hold TEXT, mal_profile_json TEXT, anilist_profile_json TEXT,
                    updated_at TEXT, PRIMARY KEY (guild_id, user_id)
                );
            """)
            secret = "test-sync-secret"
            connection.execute(
                "INSERT INTO dashboard_admin_users VALUES (?, ?, ?)",
                ("viewer", "123", 0),
            )
            connection.execute(
                "INSERT INTO dashboard_mal_connections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "viewer", "42", "mal_viewer",
                    mal_integration.encrypt_mal_token("access-token", secret),
                    mal_integration.encrypt_mal_token("refresh-token", secret),
                    "Bearer", "2099-01-01T00:00:00+00:00", "2026-09-28T00:00:00+00:00",
                    "", "", "",
                ),
            )
            connection.commit()
            connection.close()
            bot.DB_FILE = Path(tmp.name)
            summary = {
                "username": "mal_viewer", "mal_profile_url": "https://myanimelist.net/profile/mal_viewer",
                "anime_favorites": "Favorite", "anime_watching": "Watching",
                "anime_completed": "Finished", "anime_planned": "Planned", "anime_on_hold": "Paused",
                "manga_favorites": "Manga Favorite", "manga_reading": "Reading",
                "manga_completed": "Manga Finished", "manga_planned": "Manga Planned", "manga_on_hold": "Manga Paused",
                "anime_preview_images": [], "manga_preview_images": [],
            }
            with patch.dict(os.environ, {"SDAC_SECRET_KEY": secret}, clear=False), patch.object(
                bot, "mal_profile_summary", return_value=summary
            ):
                provider = bot.sync_connected_anime_profile(
                    "guild-1", SimpleNamespace(id=123, __str__=lambda self: "Viewer"), "mal"
                )
            self.assertEqual(provider, "MyAnimeList")
            anime_text, manga_text = bot.anime_provider_detail_sections("guild-1", 123, "mal")
            self.assertIn("MyAnimeList", anime_text)
            self.assertIn("Favorites: Favorite", anime_text)
            self.assertIn("Finished: Finished", anime_text)
            self.assertIn("Manga Favorite", manga_text)
            connection = sqlite3.connect(tmp.name)
            row = connection.execute(
                "SELECT favorites, watching, anime_completed, anime_planned, mal_profile_json FROM anime_profiles"
            ).fetchone()
            connection.close()
            self.assertEqual(row[:4], ("Favorite", "Watching", "Finished", "Planned"))
            self.assertIn('"anime_favorites":"Favorite"', row[4])
        finally:
            bot.DB_FILE = original_db_file
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

    def test_sana_events_menu_has_discord_posting_setup(self):
        import bot

        event_values = [value for value, _label, _description in bot.SDAC_SUBMENUS["events"]["options"]]
        self.assertIn("events_posting_setup", event_values)
        self.assertIn("community_event_submitted", bot.NOTIFICATION_EVENT_LABELS)
        self.assertIn("community_meetup_submitted", bot.NOTIFICATION_EVENT_LABELS)
        self.assertIn("community_event_approved", bot.NOTIFICATION_EVENT_LABELS)
        self.assertIn("community_meetup_approved", bot.NOTIFICATION_EVENT_LABELS)
        self.assertEqual(bot.community_posting_event_key("event"), "community_event_approved")
        self.assertEqual(bot.community_posting_event_key("meetup"), "community_meetup_approved")
        self.assertIn("confirm", bot.SDAC_SUBMENU_DETAILS["events_posting_setup"].lower())
        self.assertTrue(hasattr(bot, "CommunityPostingSetupView"))
        self.assertTrue(hasattr(bot, "CommunityPostingConfirmView"))
        self.assertTrue(hasattr(bot, "save_community_posting_route"))
        self.assertTrue(hasattr(bot, "handle_sana_events_action"))
        self.assertTrue(hasattr(bot, "record_community_rsvp_poll_vote"))
        self.assertTrue(hasattr(bot, "on_raw_poll_vote_add"))
        self.assertTrue(hasattr(bot, "on_raw_poll_vote_remove"))
        self.assertTrue(bot.intents.polls)

if __name__ == "__main__":
    unittest.main()

