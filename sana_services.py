"""Every Sana service that a server can turn on or off.

The bot and the website both read this list. A server's choices are stored in
its ``features`` settings (``{"levels": True, ...}``); a service that a server
has never changed uses its ``default``.

Services that already existed before the Services page default to on, so
nothing changes for servers that are already set up. The levels, streak,
member of the week and anniversary services are new and default to off.
"""

from sana_plugins import plugin_services

SERVICE_GROUPS = (
    ("media", "Media submissions"),
    ("games", "Games"),
    ("community", "Community"),
    ("levels", "Levels & activity"),
    ("server", "Server tools"),
    ("alerts", "Social alerts"),
    ("web3", "Web3"),
    ("website", "Website"),
)

# key, group, label, description, default, slash commands it owns
SERVICES = (
    ("submissions", "media", "Submissions",
     "Members share screenshots, clips and art with /submit; Sana reposts them in the category channels.",
     True, ("submit", "mysubmissions", "removesubmission", "submissioninfo")),
    ("approval_queue", "media", "Approval queue",
     "Submissions that need a check wait in the review queue before they are posted.",
     True, ()),
    ("weekly_posts", "media", "Weekly top posts",
     "Sana posts the week's most popular submissions in the weekly channel.",
     True, ()),
    ("guessing_games", "games", "Guessing games",
     "Guess-the-anime games, hints, scheduled games and the guessing leaderboard.",
     True, ("guess", "hint", "startgame", "activegame", "cancelgame", "sethint", "revealhint",
            "correct", "schedulegame", "scheduledgames", "cancelscheduledgame", "setguesstimeout")),
    ("anime_profiles", "games", "Anime profiles & activities",
     "Anime profiles, AniList/MyAnimeList imports, anime challenges and the anime leaderboard.",
     True, ("animeprofile", "animeprofileview", "animeleaderboard", "animechallenge",
            "animeactivities", "animeevent")),
    ("community_events", "community", "Events & meetups",
     "Members suggest events and meetups; approved ones are announced in Discord.",
     True, ("createevent", "createmeetup")),
    ("polls", "community", "Polls",
     "Create and vote in community polls.",
     True, ("poll", "createpoll", "polls", "votepoll", "closepoll")),
    ("daily_quotes", "community", "Daily quotes",
     "Members submit quotes; Sana posts one approved quote a day in the quote channel.",
     True, ()),
    ("levels", "levels", "Levels & XP",
     "Members earn XP for chatting (and, if you turn it on, for voice chat) and level up. Level-up messages, level roles, XP bonuses for roles, seasons, /rank, /rankcolor, /leaderboard and /xp.",
     False, ("rank", "rankcolor", "xp")),
    ("activity_streaks", "levels", "Daily activity streaks",
     "Counts how many days in a row each member has been active, with a top 10.",
     False, ()),
    ("member_of_week", "levels", "Member of the week",
     "Every week Sana picks the member with the most XP gained and most active days, and announces them.",
     False, ()),
    ("member_anniversaries", "levels", "Server anniversaries",
     "Sana congratulates members on the day they have been in the server for another full year.",
     False, ()),
    ("achievements", "levels", "Achievements",
     "Members unlock achievements for chatting, voice, reactions, threads and boosts, with roles and XP as rewards.",
     False, ("achievements",)),
    ("welcome", "community", "Welcome & Goodbye",
     "Greets new members in a channel or by DM, gives them roles, and says goodbye when someone leaves.",
     False, ()),
    ("starboards", "community", "Starboards",
     "Messages with enough reactions are shown again in a channel of their own.",
     False, ()),
    ("moderator", "server", "Moderator",
     "Automatic rules for messages, warnings that lead to punishments, and the /mod commands.",
     False, ("mod",)),
    ("honeypot", "server", "Honeypot",
     "A trap channel: anyone who posts there, usually a spam bot, is removed from the server.",
     False, ()),
    ("event_log", "server", "Event log",
     "Records message edits and deletions, joins and leaves, moderation and server changes.",
     True, ("eventlog", "modalerts")),
    ("mod_actions", "server", "Mod action log",
     "Moderators log the warnings, timeouts, kicks and bans they gave, and are warned before logging the same action on a member twice.",
     True, ("modlog",)),
    ("bot_maker", "server", "Bot Maker",
     "Your own slash commands and automations, made on the website without code.",
     True, ()),
    ("reaction_roles", "server", "Reaction roles",
     "Members pick their own roles from reaction, button or dropdown panels.",
     True, ()),
    ("public_gallery", "website", "Public gallery",
     "Posted submissions show on the public website.",
     True, ()),
    ("cross_server_leaderboard", "website", "Cross-server leaderboard",
     "This server's scores count on leaderboards shared with other Sana servers.",
     True, ()),
    ("cross_server_gallery", "website", "Cross-server gallery",
     "This server's submissions can appear in galleries shared with other Sana servers.",
     True, ()),
) + plugin_services()

SERVICE_KEYS = tuple(service[0] for service in SERVICES)
SERVICE_LABELS = {service[0]: service[2] for service in SERVICES}

# Services that need Sana to count members' activity.
ACTIVITY_SERVICES = ("levels", "activity_streaks", "member_of_week")

COMMAND_SERVICES = {
    command: service[0]
    for service in SERVICES
    for command in service[5]
}


def default_features():
    return {service[0]: service[4] for service in SERVICES}


def service_rows(features):
    """Services grouped for display: [{"key", "label", "services": [...]}]."""
    features = features or {}
    groups = []
    for group_key, group_label in SERVICE_GROUPS:
        items = []
        for key, group, label, description, default, commands in SERVICES:
            if group != group_key:
                continue
            items.append({
                "key": key,
                "label": label,
                "description": description,
                "enabled": bool(features.get(key, default)),
                "commands": ["/" + name for name in commands],
            })
        if items:
            groups.append({"key": group_key, "label": group_label, "services": items})
    return groups


def service_for_command(command_name):
    return COMMAND_SERVICES.get(command_name or "")
