"""The catalogue of Sana's optional plugins: tickets, alerts, economy and so on.

Each plugin says here which options it has. The website draws its page from
this list (dashboard_sana_plugins.py) and the bot reads the saved choices
(sana_plugin_bot.py, sana_community.py, sana_economy.py and sana_voice.py), so an option is only described once.

Everything can be switched off: the plugin (``features``), each section of
options (``on`` in its settings), each slash command (``commands_off``) and
each thing made with it, such as one alert or one ticket panel.

Settings are stored in the server's settings under ``plugins``. Things a
server makes are rows in ``plugin_items``.
"""

import json
import re
from collections import namedtuple
from datetime import date, datetime, timedelta, timezone

from database_backend import once_per_database
from sana_essentials import DEFAULT_COLOR, clean_color, clean_text, digits, id_list, now_iso, number, one_line

Field = namedtuple("Field", "name kind label default help extra")
Section = namedtuple("Section", "key title fields help on")
Items = namedtuple("Items", "kind noun plural sections limit publish check")
Plugin = namedtuple("Plugin", "key slug label group about sections commands items needs keys note")

WEEKDAYS = {"0": "Monday", "1": "Tuesday", "2": "Wednesday", "3": "Thursday", "4": "Friday", "5": "Saturday", "6": "Sunday"}
BUTTON_COLORS = {"blue": "Blue", "grey": "Grey", "green": "Green", "red": "Red"}
USER_NAMES = "{user} {user_name} {server} {member_count}"


def F(name, kind, label, default=None, help="", **extra):
    """One field. kind is one of the keys in EMPTY."""
    if default is None:
        default = EMPTY[kind]
    return Field(name, kind, label, default, help, extra)


# Every kind of field, with what it holds when it's empty.
EMPTY = {
    "line": "", "text": "", "number": 0, "decimal": 0.0, "tick": False, "color": DEFAULT_COLOR, "choice": "", "choices": [],
    "channel": "", "channels": [], "voice": "", "category": "", "role": "", "roles": [], "give_role": "", "give_roles": [],
    "url": "", "time": "", "when": "", "rows": [],
}


def S(key, title, *fields, help="", on=None):
    """A group of options. on=None means it has no switch of its own, because
    the plugin can't work without it; otherwise it's whether it starts on."""
    return Section(key, title, fields, help, on)


def plugin(key, label, group, about, sections=(), commands=(), items=(), needs=(), keys=(), note="", slug=""):
    return Plugin(key, slug or key.replace("_", "-"), label, group, about, tuple(sections), tuple(commands), tuple(items),
                  tuple(needs), tuple(keys), note)


def message_sections(default, names, pictures=True):
    """The options every written message shares: text, an embed, buttons."""
    embed = [
        F("title", "line", "Title", limit=256), F("body", "text", "Text", limit=2048), F("color", "color", "Colour"),
        F("author", "line", "Author name", limit=256), F("footer", "line", "Footer", limit=1000),
    ]
    if pictures:
        embed += [F("image", "url", "Picture link"), F("thumbnail", "url", "Small picture link")]
    return (
        S("message", "Message", F("text", "text", "Text", default, f"You can use {names}." if names else "", limit=2000)),
        S("embed", "Embed", *embed, F("fields", "rows", "Fields", max=25, fields=(
            F("name", "line", "Field title", limit=256), F("value", "text", "Field text", limit=1024))),
          on=False, help="A coloured box under the message."),
        S("buttons", "Link buttons", F("links", "rows", "Links", max=5, fields=(
            F("label", "line", "Button name", limit=80), F("emoji", "line", "Emoji", limit=80), F("url", "url", "Link"))), on=False),
    )


# -- checks for items that need more than one field to be right ------------

def check_embed(item):
    on = item["on"]
    if not (item["text"] or (on["embed"] and (item["title"] or item["body"] or item["image"]))):
        raise ValueError("Write some text, or turn the embed on and fill it in.")
    if on["embed"]:
        size = sum(len(item[key]) for key in ("title", "body", "author", "footer"))
        size += sum(len(row["name"]) + len(row["value"]) for row in item["fields"])
        if size > 6000:
            raise ValueError(f"Discord allows 6,000 characters in one embed, and this has {size:,}.")
        if any(not row["name"] or not row["value"] for row in item["fields"]):
            raise ValueError("Every embed field needs a title and a text.")
    if on["buttons"] and any(not row["url"] or not (row["label"] or row["emoji"]) for row in item["links"]):
        raise ValueError("Every link button needs a link, and a name or an emoji.")


def check_reminder(item):
    check_embed(item)
    if not item["days"]:
        raise ValueError("Tick at least one day.")
    if not item["start"]:
        raise ValueError("Choose the time to send it.")
    if item["on"]["repeat"] and item["end"] and item["end"] <= item["start"]:
        raise ValueError("The last time must be later than the first one.")


def check_panel(item):
    if not item["types"]:
        raise ValueError("Add at least one kind of ticket.")
    if any(not row["label"] for row in item["types"]):
        raise ValueError("Every kind of ticket needs a name.")
    if item["style"] == "buttons" and len(item["types"]) > 5:
        raise ValueError("Use the dropdown for more than five kinds of ticket.")
    if not item["managers"]:
        raise ValueError("Choose at least one role that answers tickets.")


def check_counter(item):
    if "{count}" not in item["template"]:
        raise ValueError("The channel name must have {count} in it, where the number goes.")
    if item["metric"] == "role" and not item["count_role"]:
        raise ValueError("Choose the role to count.")
    if COUNTERS[item["metric"]][1] and not item["account"]:
        raise ValueError("Fill in the account, coin or collection to follow.")


def check_giveaway(item):
    if not item["prize"]:
        raise ValueError("Write what the winner gets.")
    if item["gives"] != "custom" and item["amount"] < 1:
        raise ValueError("Say how much XP or how many coins each winner gets.")


def check_shop(item):
    if item["type"] == "role" and not item["give_role"]:
        raise ValueError("Choose the role this item gives.")


def check_boost(item):
    if item["starts"] and item["ends"] and item["ends"] <= item["starts"]:
        raise ValueError("The boost must end after it starts.")


def check_plan(item):
    if not item["roles"]:
        raise ValueError("Choose at least one role subscribers get.")
    if not item["pay_url"]:
        raise ValueError("Add the link where people pay.")


def check_ruleset(item):
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", item["contract"]):
        raise ValueError("The contract address must be 0x followed by 40 letters and numbers.")
    if item["on"]["most"] and item["maximum"] < item["minimum"]:
        raise ValueError("The most they may hold can't be less than the least.")


# -- the catalogue ---------------------------------------------------------

# metric: (label, what it needs in the account field)
COUNTERS = {
    "members": ("All members", ""), "humans": ("Members without bots", ""), "bots": ("Bots", ""),
    "online": ("Members online", ""), "peak": ("Most members online at once", ""),
    "text_channels": ("Text channels", ""), "voice_channels": ("Voice channels", ""), "channels": ("All channels", ""),
    "roles": ("Roles", ""), "boosts": ("Boosts", ""), "role": ("Members with a role", ""),
    "youtube": ("YouTube subscribers", "channel link or @name"), "twitch": ("Twitch followers", "channel name"),
    "kick": ("Kick followers", "channel name"), "bluesky": ("Bluesky followers", "account name"),
    "reddit": ("Subreddit members", "subreddit name"),
    "crypto_price": ("Crypto: price", "coin name"), "crypto_change": ("Crypto: change in 24 hours", "coin name"),
    "crypto_volume": ("Crypto: volume in 24 hours", "coin name"), "crypto_cap": ("Crypto: market cap", "coin name"),
    "crypto_rank": ("Crypto: rank", "coin name"),
    "nft_floor": ("NFT: floor price", "OpenSea collection"), "nft_sales": ("NFT: sales", "OpenSea collection"),
    "nft_volume": ("NFT: volume", "OpenSea collection"), "nft_owners": ("NFT: owners", "OpenSea collection"),
    "nft_minted": ("NFT: number minted", "OpenSea collection"),
}
CURRENCIES = {key: key.upper() for key in ("usd", "eur", "gbp", "jpy", "aud", "cad", "chf", "inr", "brl", "krw")}
CHAINS = {
    "ethereum": "Ethereum", "polygon": "Polygon", "base": "Base", "arbitrum": "Arbitrum One", "optimism": "Optimism", "bsc": "BNB Smart Chain",
}
SHOP_TYPES = {"role": "Gives a role", "use": "Can be used", "static": "Only to own"}

# source: (label, what to type, example, default message)
ALERTS = {
    "twitch": ("Twitch", "Channel name or link", "twitch", "{name} is live: {title}\n{link}"),
    "tiktok": ("TikTok", "RSS feed address of the account", "https://", "{name} posted a new TikTok: {link}"),
    "twitter": ("X (Twitter)", "RSS feed address of the account", "https://", "{name} posted on X: {link}"),
    "bluesky": ("Bluesky", "Account name or link", "bsky.app", "{name} posted on Bluesky: {link}"),
    "youtube": ("YouTube", "Channel link or @name", "@YouTube", "{name} uploaded a new video: {title}\n{link}"),
    "reddit": ("Reddit", "Subreddit name or link", "anime", "New in {name}: {title}\n{link}"),
    "instagram": ("Instagram", "RSS feed address of the account", "https://", "{name} posted on Instagram: {link}"),
    "rss": ("RSS Feeds", "Feed address", "https://", "{name}: {title}\n{link}"),
    "kick": ("Kick", "Channel name or link", "kick", "{name} is live on Kick: {title}\n{link}"),
    "podcast": ("Podcast", "Podcast name, Apple Podcasts link or feed address", "Serial", "New episode of {name}: {title}\n{link}"),
}
FEED_ONLY = ("tiktok", "twitter", "instagram")
ALERT_ABOUT = {
    "twitch": "Posts when a Twitch channel goes live.", "kick": "Posts when a Kick channel goes live.",
    "youtube": "Posts when a YouTube channel uploads a video.", "reddit": "Posts what's new in a subreddit.",
    "rss": "Posts new items from any website with an RSS feed.", "podcast": "Posts new podcast episodes.",
    "bluesky": "Posts what a Bluesky account posts.",
    "tiktok": "Posts new TikToks from an account.", "twitter": "Posts what an X account posts.", "instagram": "Posts new Instagram posts from an account.",
}


def alert_plugin(source):
    label, what, example, text = ALERTS[source]
    sections = ()
    needs, keys, note = (), (), ""
    if source in FEED_ONLY:
        note = (f"{label} doesn't let bots read accounts for free, so Sana reads them through an RSS feed. "
                "Make one with a feed service such as rss.app or your own RSSHub, and paste its address here.")
    if source == "twitch":
        keys = ("SANA_TWITCH_CLIENT_ID", "SANA_TWITCH_CLIENT_SECRET")
        needs = ("manage_roles",)
        sections = (S("live_role", "Role while streaming",
                      F("live_roles", "give_roles", "Give these roles while a member streams"),
                      F("live_only", "roles", "Only members with one of these roles", help="Tick none for everyone."),
                      on=False, help="Needs the Presence Intent, which the bot's owner turns on with SANA_PRESENCE_INTENT=1 "
                                     "and in Discord's Developer Portal."),)
    elif source == "reddit":
        keys = ("SANA_REDDIT_CLIENT_ID", "SANA_REDDIT_CLIENT_SECRET")
    elif source == "kick":
        note = "Kick has no open interface for this yet, so Sana reads the same data as its website. Kick may change it without warning."
    extra = [S("look", "Show a preview", F("wide", "tick", "Large picture", True), on=True, help="An embed with the title and picture.")]
    if source == "bluesky":
        extra.append(S("reposts", "Reposts", on=False, help="Also post what the account reposts."))
    return plugin(
        f"alerts_{source}", f"{label} Alerts" if source != "rss" else label, "alerts", ALERT_ABOUT[source], sections, (), (
            Items("alert", "alert", "alerts", (
                S("main", "What and where",
                  F("account", "line", what, limit=400, required=True, placeholder=example), F("channel", "channel", "Post in", required=True)),
                S("message", "Message", F("text", "text", "Text", text, "You can use {name} {title} {link} {server}.", limit=1500)),
                S("ping", "Ping a role", F("ping_role", "role", "Role"), on=False),
                S("latest", "Start with the newest one", on=False, help="Post the latest one straight away instead of waiting for the next."),
                *extra), 50, False, None),), needs, keys, note, slug=f"{source}-alerts" if source != "rss" else "rss-feeds")


PLUGINS = {item.key: item for item in (
    # -- utilities ---------------------------------------------------------
    plugin("invite_tracker", "Invite Tracker", "community", "Shows who invited whom, with a personal invite link for every member.", (
        S("main", "Personal links", F("channel", "channel", "Channel new members land in", help="Empty uses the first channel everyone can see.")),
        S("early_leave", "Don't count short visits", F("early_hours", "number", "Hours they must stay", 24, low=1, high=720), on=True),
        S("own_invites", "Other invite links", on=True, help="Also count links members made themselves, not only Sana's."),
        S("announce", "Say who invited a new member", F("announce_channel", "channel", "Channel"),
          F("announce_text", "text", "Message", "{user} joined, invited by {inviter}, who now has {invites}.",
            "You can use {user} {user_name} {inviter} {invites} {server}.", limit=500), on=False)),
        ("invites mine", "invites who", "invites leaderboard"), needs=("create_instant_invite", "manage_guild")),
    plugin("ticketing", "Ticketing", "server", "Members open private tickets with your team from a button or a dropdown.", (
        S("limit", "Limit open tickets", F("open_limit", "number", "Open tickets for each member", 1, low=1, high=10), on=True),
        S("claim", "Claiming", on=True, help="Someone on the team can take a ticket, so everybody knows who is answering."),
        S("member_close", "Members can close their own ticket", on=True),
        S("transcript", "Transcripts", F("transcript_channel", "channel", "Post them in"), on=False,
          help="When a ticket is deleted, Sana saves the conversation as a file."),
        S("transcript_dm", "Transcript for the member", on=False, help="Also send the member their own transcript by DM.")),
        ("ticket claim", "ticket close", "ticket reopen", "ticket delete", "ticket add", "ticket remove"), (
            Items("panel", "ticket panel", "ticket panels", (
                S("main", "Panel", F("name", "line", "Name", limit=80, required=True), F("channel", "channel", "Post it in", required=True),
                  F("managers", "roles", "Roles that answer tickets", limit=10),
                  F("style", "choice", "Members choose with", "buttons", options={"buttons": "Buttons", "dropdown": "A dropdown"})),
                *message_sections("Need help? Open a ticket and our team will answer you there.", "{server}"),
                S("types", "Kinds of ticket", F("types", "rows", "Kinds", [{"label": "Open ticket", "emoji": "✉️", "color": "blue", "about": "", "open": "", "claimed": "", "closed": ""}],
                  max=20, fields=(
                    F("label", "line", "Name", limit=80), F("emoji", "line", "Emoji", limit=80),
                    F("color", "choice", "Button colour", "blue", options=BUTTON_COLORS),
                    F("about", "line", "Description (dropdown only)", limit=100),
                    F("open", "category", "Category for open tickets"), F("claimed", "category", "Category once claimed"),
                    F("closed", "category", "Category once closed")))),
                S("intro", "First message in the ticket", F("intro_text", "text", "Text", "Hi {user}! Tell us what's going on and someone will be with you soon.",
                  "You can use {user} {user_name} {server}.", limit=1800), F("intro_ping", "tick", "Ping the roles that answer tickets"), on=True)),
                  25, True, check_panel),),
        ("manage_channels", "manage_roles", "manage_messages")),
    plugin("polls", "Polls", "community", "Create and vote in community polls.", (
        S("vote_roles", "Who can vote", F("vote_mode", "choice", "These roles", "allow", options={"allow": "Can vote, nobody else", "deny": "Can't vote"}),
          F("vote_role_ids", "roles", "Roles"), on=False),
        S("look", "How polls look", F("emojis", "line", "Emoji for the options", help="Up to 20, with spaces between. Empty uses numbers.", limit=600),
          F("color", "color", "Colour"), F("bars", "tick", "Show bars", True), on=False),
        S("live", "Show votes while the poll is open", on=True),
        S("results", "Results message", F("results_text", "text", "Message", "The poll “{question}” has ended. The winner is **{winner}** with {votes}.",
          "You can use {question} {winner} {votes} {total}.", limit=500), on=True)),
        ("poll create", "poll end")),
    plugin("embed_messages", "Embed Messages", "community", "Write good-looking messages on the website and post them anywhere.", (), (), (
        Items("embed", "message", "messages", (
            S("main", "Name and channel", F("name", "line", "Name", limit=80, required=True, help="Only shown here."),
              F("channel", "channel", "Post in", required=True)),
            *message_sections("", "{server} {member_count}")), 500, True, check_embed),),
        note="Publishing again changes the message Sana already posted."),
    plugin("search", "Search Anything", "community", "Look things up without leaving Discord.", (
        S("private", "Only show results to the person asking", on=False),
        S("adult_channels", "Urban Dictionary only in age-restricted channels", on=True,
          help="Its definitions are written by the public and are often crude.")),
        ("search anime", "search manga", "search pokemon", "search urban", "search youtube", "search twitch", "search imgur"),
        keys=("SANA_YOUTUBE_API_KEY", "SANA_IMGUR_CLIENT_ID", "SANA_TWITCH_CLIENT_ID"),
        note="YouTube, Imgur and Twitch searches need a key; the others work without one."),
    plugin("help", "Help", "community", "/help lists the commands that are on in this server, and /dashboard links to the website.", (
        S("custom_note", "Your own note", F("note", "text", "Shown at the top of /help", limit=500), on=False),
        S("custom_commands", "Include commands made in Bot Maker", on=True)),
        ("help", "dashboard")),
    plugin("reminders", "Reminder", "community", "Posts a message at set times, once a day or again and again.", (), (), (
        Items("reminder", "reminder", "reminders", (
            S("main", "Name and channel", F("name", "line", "Name", limit=80, required=True, help="Only shown here."), F("channel", "channel", "Post in", required=True)),
            *message_sections("Remember to vote!", "{server} {member_count}"),
            S("when", "When", F("days", "choices", "Days", list(WEEKDAYS), options=WEEKDAYS),
              F("start", "time", "Time", "12:00", "In this server's time zone (Sana-Chan, Settings).")),
            S("repeat", "Repeat during the day", F("every", "number", "Every how many minutes", 60, low=5, high=1440), F("end", "time", "Until", help="Empty means midnight."), on=False),
            S("quiet", "Wait for conversation", on=True, help="Skip it if nobody has written since the last one, so reminders don't pile up."),
            S("replace", "Delete the previous one", on=False)), 50, False, check_reminder),)),
    plugin("statistics_channels", "Statistics Channels", "server", "Shows numbers, such as your member count, as locked channels.", (
        S("category", "Category", F("category", "category", "Put new counters in"), on=False),), (), (
        Items("counter", "counter", "counters", (
            S("main", "What to show", F("metric", "choice", "Number", "members", options={key: value[0] for key, value in COUNTERS.items()}),
              F("template", "line", "Channel name", "Members: {count}", "{count} is where the number goes.", limit=90, required=True)),
            S("extra", "For role, social, crypto and NFT counters", F("count_role", "role", "Role to count"),
              F("account", "line", "Account, coin or collection", limit=200), F("currency", "choice", "Currency", "usd", options=CURRENCIES)),
        ), 30, False, check_counter),), ("manage_channels", "connect"),
        ("SANA_YOUTUBE_API_KEY", "SANA_TWITCH_CLIENT_ID", "SANA_REDDIT_CLIENT_ID"),
        "Discord only allows two name changes in 10 minutes, so counters update every 20. YouTube, Twitch and Reddit counters need a key."),
    plugin("temporary_channels", "Temporary Channels", "server", "Members join a voice channel and get one of their own, which is deleted when it's empty.", (
        S("ignored", "Members who can't be kicked or banned", F("ignored_roles", "roles", "Roles"), on=False),
        S("moderators", "Channel moderators", F("moderator_roles", "roles", "These roles can use /voice in every temporary channel"), on=False),
        S("only_here", "Only in the channel's own chat", on=False, help="/voice only works in the chat of the voice channel itself."),
        S("usage", "Explain /voice", on=True, help="Post and pin the commands in each new channel's chat.")),
        tuple("voice " + name for name in ("ban", "claim", "clean", "hide", "kick", "limit", "lock", "rename", "reveal", "transfer", "unban", "unlock")), (
        Items("hub", "hub", "hubs", (
            S("main", "Hub", F("hub", "voice", "Voice channel members join", help="Empty: Sana makes a “Join to create” channel."),
              F("name", "line", "Name for new channels", "#{index} - {username}'s channel", "You can use {index} {username}.", limit=90, required=True)),
            S("user_limit", "Member limit", F("limit", "number", "Members", 5, low=1, high=99), on=False),
            S("bitrate", "Sound quality", F("kbps", "number", "Bitrate in kbps", 64, low=8, high=384), on=False),
            S("keep", "Keep empty channels", F("keep_minutes", "number", "Minutes to keep it, or 0 to never delete it", 5, low=0, high=1440), on=False,
              help="Off deletes a channel as soon as it's empty."),
            S("claiming", "Claiming", F("lock_minutes", "number", "Minutes after the owner leaves", 5, low=0, high=1440), on=True,
              help="When the owner is gone, someone else can take over with /voice claim."),
            S("sync", "Copy the category's permissions", on=True, help="Off makes channels that everyone can see and join."),
            S("owner_channel", "Owners can edit the channel", on=False, help="Rename it and change its limit in Discord itself."),
            S("owner_priority", "Owners get Priority Speaker", on=False),
            S("owner_move", "Owners can disconnect others", on=False)), 10, False, None),),
        ("manage_channels", "manage_roles", "move_members", "connect")),
    # -- alerts ------------------------------------------------------------
    *(alert_plugin(source) for source in ALERTS),
    # -- games and fun -----------------------------------------------------
    plugin("giveaways", "Giveaways", "community", "Members enter with a button, and Sana draws the winners.", (
        S("dm_winners", "Tell winners by DM", on=False),
        S("show_count", "Show how many entered", on=True)),
        ("giveaway end", "giveaway reroll", "giveaway list"), (
        Items("giveaway", "giveaway", "giveaways", (
            S("main", "Giveaway", F("name", "line", "Name", limit=80, required=True), F("channel", "channel", "Post in", required=True),
              F("prize", "line", "Prize", limit=200, required=True),
              F("gives", "choice", "Who hands it out", "custom", options={"custom": "You do", "xp": "Sana gives XP (needs Levels)", "coins": "Sana gives coins (needs Economy)"}),
              F("amount", "number", "XP or coins for each winner", 0, low=0, high=1000000),
              F("ends", "when", "Ends", help="In this server's time zone.", required=True), F("winners", "number", "Winners", 1, low=1, high=90)),
            S("look", "Your own look", F("title", "line", "Title", limit=256), F("body", "text", "Text", limit=2000), F("color", "color", "Colour"),
              F("author", "line", "Author name", limit=256), F("footer", "line", "Footer", limit=1000), F("image", "url", "Picture link"), on=False),
            S("only_roles", "Only for some roles", F("role_ids", "roles", "Roles that can enter"), on=False),
            S("odds", "Better odds for some roles", F("odds", "rows", "Odds", max=10, fields=(
                F("role", "role", "Role"), F("times", "number", "Times the chance", 2, low=1, high=100))), on=False)), 50, True, check_giveaway),)),
    plugin("birthdays", "Birthdays", "community", "Members save their birthday, and Sana congratulates them.", (
        S("announce", "Birthday message", F("channel", "channel", "Post in"), F("hour", "number", "Hour of the day", 9, "In this server's time zone.", low=0, high=23),
          F("text", "text", "Message", "Happy birthday, {user}! 🎂", f"You can use {USER_NAMES}.", limit=1500), on=True),
        S("age_text", "Another message when the year is known", F("text_age", "text", "Message", "Happy {age} birthday, {user}! 🎂",
          "Also has {age}, such as 21st.", limit=1500), on=False),
        S("need_year", "Members must give their birth year", on=False),
        S("role", "Birthday role", F("birthday_role", "give_role", "Role for the day"), on=False)),
        ("birthday set", "birthday forget", "birthday show", "birthday next", "birthday set-for", "birthday forget-for"), needs=("manage_roles",)),
    plugin("economy", "Economy", "community", "A pretend currency for your server, with daily coins, games and a shop.", (
        S("currency", "Your own currency", F("currency", "line", "Name", "coins", limit=30), F("emoji", "line", "Emoji", "🪙", limit=80), on=False),
        S("limits", "Most a game can win", F("game_limit", "number", "Coins", 1000, low=1, high=1000000), on=True),
        S("places", "Where commands work", F("place_mode", "choice", "Channels", "allow", options={"allow": "Only in these", "deny": "Everywhere but these"}),
          F("place_ids", "channels", "Channels"), on=False),
        S("gifts", "Gifts between members", on=True)),
        tuple("coins " + name for name in ("daily", "balance", "work", "dice", "guess", "rps", "roulette", "shop", "buy", "use", "items", "give",
                                          "give-item", "richest", "info", "add", "remove", "spawn-item", "remove-item")), (
        Items("item", "shop item", "shop items", (
            S("main", "Item", F("name", "line", "Name", limit=60, required=True), F("price", "number", "Price", 100, low=0, high=1000000),
              F("about", "text", "Description", limit=300), F("emoji", "line", "Emoji", limit=80), F("image", "url", "Picture link"),
              F("type", "choice", "What it does", "static", options=SHOP_TYPES), F("give_role", "give_role", "Role it gives")),
            S("use_on_buy", "Use it straight away when bought", on=False),
            S("destroy", "It's gone once used", on=True),
            S("many", "Members can own more than one", on=True),
            S("stock", "Limited stock", F("stock", "number", "How many are for sale", 10, low=1, high=1000000), on=False),
            S("buy_text", "Message when bought", F("buy_message", "text", "Message", "{user} bought {item}!", "You can use {user} {user_name} {item} {server}.", limit=500), on=False),
            S("use_text", "Message when used", F("use_message", "text", "Message", "{user} used {item}!", "You can use {user} {user_name} {item} {server}.", limit=500), on=False)),
            300, False, check_shop),
        Items("boost", "boost", "boosts", (
            S("main", "Boost", F("name", "line", "Name", limit=60, required=True), F("percent", "number", "Extra coins in %", 100, low=1, high=500)),
            S("days", "Only on some days", F("days", "choices", "Days", options=WEEKDAYS), on=False),
            S("dates", "Only between two moments", F("starts", "when", "From"), F("ends", "when", "Until"), on=False)), 10, False, check_boost)),
        ("manage_roles",)),
    plugin("monetize", "Monetize", "community", "Offer paid plans with roles as the reward.", (
        S("requests", "Payments to check", F("request_channel", "channel", "Post “I've paid” messages in"),
          help="Only your team should see this channel. Someone with Manage Server checks the payment and presses Approve."),
        S("promo", "Your plans message", F("promo_channel", "channel", "Post in"),
          F("promo_text", "text", "Text", "Support our community with a subscription. Pick a plan below.", limit=1800)),
        S("welcome", "Say when someone subscribes", F("welcome_channel", "channel", "Channel"),
          F("welcome_text", "text", "Message", "{user} just subscribed to {plan}. Thank you!", "You can use {user} {user_name} {plan} {server}.", limit=500), on=False),
        S("renewed", "Say when someone renews", F("renewed_channel", "channel", "Channel"),
          F("renewed_text", "text", "Message", "{user} renewed {plan}. Thank you!", "You can use {user} {user_name} {plan} {server}.", limit=500), on=False),
        S("warn_end", "Remind members before their plan ends", F("warn_days", "number", "Days before", 3, low=1, high=14), on=True),
        S("kick_end", "Remove members from the server when their plan ends", on=False, help="Only once none of their plans is left.")), (), (
        Items("plan", "plan", "plans", (
            S("main", "Plan", F("name", "line", "Name", limit=80, required=True), F("price", "line", "Price as shown", limit=60, required=True, placeholder="$5 a month"),
              F("pay_url", "url", "Where people pay", help="A payment page of your own, such as a Stripe Payment Link, Ko-fi or PayPal.Me."),
              F("days", "number", "Days it lasts", 30, low=1, high=3660), F("about", "text", "Description", limit=1000),
              F("roles", "give_roles", "Roles subscribers get")),
            S("perks", "List of perks", F("perks", "rows", "Perks", max=10, fields=(F("emoji", "line", "Emoji", limit=80), F("text", "line", "Perk", limit=150))), on=False)),
            10, False, check_plan),),
        ("manage_roles",), note="Money goes straight to you: Sana never takes or sees a payment, so your team confirms each one. "
                                "Only the server's owner can change this page."),
    # -- web3 --------------------------------------------------------------
    plugin("crypto", "Crypto Queries", "web3", "/crypto shows a coin's price, rank and change today.", (
        S("suggest", "Suggest your own coins", F("coins", "line", "Coins", help="Names with commas between, up to 25.", limit=600), on=False,
          help="Otherwise the ten largest are suggested."),
        S("currency", "Another currency", F("currency", "choice", "Currency", "eur", options=CURRENCIES), on=False)), ("crypto",)),
    plugin("nft", "NFT Queries", "web3", "/nft shows a collection's floor price, owners and sales.", (), ("nft",)),
    plugin("nft_sales", "NFT Sales & Listing", "web3", "Posts when an NFT from a collection is sold or put up for sale.", (), (), (
        Items("collection", "collection", "collections", (
            S("main", "Collection", F("account", "line", "OpenSea collection name or link", limit=200, required=True), F("channel", "channel", "Post in", required=True)),
            S("sales", "Post sales", on=True), S("listings", "Post new listings", on=False)), 10, False, None),), keys=("SANA_OPENSEA_API_KEY",)),
    plugin("gas", "Gas Tracker", "web3", "/gas shows what an Ethereum transaction costs right now.", (
        S("estimates", "Show estimates in dollars", on=True),), ("gas",)),
    plugin("gating", "Gating", "web3", "Gives roles to members who hold an NFT or token, and takes them back when they don't.", (
        S("panel", "Verification message", F("channel", "channel", "Post in"),
          F("text", "text", "Text", "Connect your wallet to get roles for what you hold. It only asks for a signature: it's free and can't move anything.", limit=1500)),
        S("recheck", "Check again", F("recheck_hours", "number", "Every how many hours", 6, low=1, high=168), on=True,
          help="Takes roles back from members who sold.")), (), (
        Items("ruleset", "rule", "rules", (
            S("main", "Rule", F("name", "line", "Name", limit=80, required=True),
              F("type", "choice", "What they hold", "nft", options={"nft": "An NFT", "token": "A token"}),
              F("chain", "choice", "Blockchain", "ethereum", options=CHAINS), F("contract", "line", "Contract address", limit=42, required=True, placeholder="0x"),
              F("minimum", "decimal", "At least", 1, low=0.000001, high=1e15), F("role", "give_role", "Role to give", required=True)),
            S("most", "At most", F("maximum", "decimal", "Most they may hold", 1000, low=0.000001, high=1e15), on=False)), 25, False, check_ruleset),),
        ("manage_roles",)),
)}

# How the website groups the pages.
PAGE_GROUPS = (
    ("Community Tools", ("invite_tracker", "ticketing", "polls", "embed_messages", "search", "help", "reminders", "statistics_channels", "temporary_channels")),
    ("Social Alerts", tuple(f"alerts_{source}" for source in ALERTS)),
    ("Games & Fun", ("giveaways", "birthdays", "economy", "monetize")),
    ("Web3", ("crypto", "nft", "nft_sales", "gas", "gating")),
)

# These already were a service before this catalogue existed.
EXISTING_SERVICES = ("polls",)
ALERT_KEYS = {f"alerts_{source}": source for source in ALERTS}


def plugin_services():
    """The plugins as sana_services.py lists them, all off to start with."""
    return tuple(
        (item.key, item.group, item.label, item.about, False, tuple(dict.fromkeys(name.split()[0] for name in item.commands)))
        for item in PLUGINS.values() if item.key not in EXISTING_SERVICES)


# -- reading settings ------------------------------------------------------

def copy_default(field):
    return json.loads(json.dumps(field.default)) if isinstance(field.default, (list, dict)) else field.default


def with_defaults(sections, stored):
    """Saved choices on top of the defaults, with every section's switch in "on"."""
    stored = stored if isinstance(stored, dict) else {}
    switches = stored.get("on") if isinstance(stored.get("on"), dict) else {}
    values = {"on": {part.key: True if part.on is None else bool(switches.get(part.key, part.on)) for part in sections}}
    for part in sections:
        for field in part.fields:
            values[field.name] = stored[field.name] if field.name in stored else copy_default(field)
    return values


def plugin_settings(guild_config, key):
    plugins = (guild_config or {}).get("plugins")
    return with_defaults(PLUGINS[key].sections, plugins.get(key) if isinstance(plugins, dict) else None)


def items_kind(key, kind):
    return next((part for part in PLUGINS[key].items if part.kind == kind), None)


# -- checking a filled-in form ---------------------------------------------

def clean_field(field, raw):
    """One value from the form, or ValueError with a message for whoever filled it in."""
    kind, extra, label = field.kind, field.extra, field.label
    if kind == "tick":
        return raw in (True, "1")
    if kind == "line":
        value = one_line(raw, extra.get("limit", 200))
    elif kind == "text":
        value = clean_text(raw, label, extra.get("limit", 1800))
    elif kind == "number":
        value = number(raw if str(raw or "").strip() else field.default, extra["low"], extra["high"], label)
    elif kind == "decimal":
        try:
            value = float(raw if str(raw or "").strip() else field.default)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be a number.") from None
        if not extra["low"] <= value <= extra["high"]:
            raise ValueError(f"{label} is out of range.")
    elif kind == "color":
        value = clean_color(raw)
    elif kind == "choice":
        value = raw if raw in extra["options"] else field.default
    elif kind == "choices":
        value = [key for key in extra["options"] if key in (raw or [])]
    elif kind in ("channel", "voice", "category", "role", "give_role"):
        value = digits(raw)
    elif kind in ("channels", "roles", "give_roles"):
        value = id_list(raw)[:extra.get("limit", 100)]
    elif kind == "url":
        value = str(raw or "").strip()[:1000]
        if value and not re.match(r"^https?://[^\s/]+\.[^\s]+$", value):
            raise ValueError(f"{label}: use a full link that starts with https://.")
    elif kind == "time":
        value = str(raw or "").strip()[:5]
        if value and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError(f"{label}: write a time like 18:30.")
    elif kind == "when":
        value = str(raw or "").strip()[:16]
        if value:
            try:
                value = datetime.strptime(value, "%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M")
            except ValueError:
                raise ValueError(f"{label}: choose a date and a time.") from None
    elif kind == "rows":
        value = []
        for row in raw or []:
            row = {part.name: clean_field(part, row.get(part.name)) for part in extra["fields"]}
            # A row that was left as it came doesn't count.
            if any(row[part.name] != part.default and row[part.name] not in ("", []) for part in extra["fields"] if part.kind not in ("choice", "color", "number")):
                value.append(row)
        value = value[:extra["max"]]
    else:
        raise ValueError(f"Unknown field {kind}")
    if extra.get("required") and value in ("", []):
        raise ValueError(f"{label} is missing.")
    return value


def clean_values(sections, raw, check=None):
    """A whole form. raw has the field values and "on", the switched-on sections."""
    switches = raw.get("on") or {}
    values = {"on": {part.key: True if part.on is None else bool(switches.get(part.key)) for part in sections}}
    for part in sections:
        for field in part.fields:
            try:
                values[field.name] = clean_field(field, raw.get(field.name))
            except ValueError:
                # What's in a switched-off section can't stop the rest from being saved.
                if values["on"][part.key]:
                    raise
                values[field.name] = copy_default(field)
    if check:
        check(values)
    return values


def fields_of(sections, *kinds):
    """(field, value getter) for every field of these kinds, also inside rows."""
    found = []
    for part in sections:
        for field in part.fields:
            if field.kind in kinds:
                found.append(lambda values, name=field.name: values[name] if isinstance(values[name], list) else [values[name]])
            elif field.kind == "rows":
                for inner in field.extra["fields"]:
                    if inner.kind in kinds:
                        found.append(lambda values, name=field.name, sub=inner.name: [row[sub] for row in values[name]])
    return found


def values_of(sections, values, *kinds):
    return {value for getter in fields_of(sections, *kinds) for value in getter(values) if value}


# -- commands --------------------------------------------------------------

ALWAYS_ON = ("sana", "setup")


def command_is_off(guild_config, name):
    return name in ((guild_config or {}).get("commands_off") or [])


def set_command(guild_config, name, enabled):
    off = [value for value in guild_config.get("commands_off") or [] if value != name]
    guild_config["commands_off"] = off if enabled else off + [name]


# -- storage ---------------------------------------------------------------

@once_per_database("sana_plugins")
def ensure_plugins_schema(connection):
    for statement in (
        """CREATE TABLE IF NOT EXISTS plugin_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id TEXT NOT NULL, plugin TEXT NOT NULL, kind TEXT NOT NULL,
            definition TEXT NOT NULL DEFAULT '{}', state TEXT NOT NULL DEFAULT '{}', enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS idx_plugin_items_guild ON plugin_items (guild_id, plugin, id)",
        # Small facts that belong to a server and plugin: when a job last ran, a message ID.
        """CREATE TABLE IF NOT EXISTS plugin_notes (
            guild_id TEXT NOT NULL, name TEXT NOT NULL, value TEXT NOT NULL DEFAULT '', PRIMARY KEY (guild_id, name))""",
        """CREATE TABLE IF NOT EXISTS plugin_tickets (
            channel_id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, panel_id INTEGER NOT NULL, type_index INTEGER NOT NULL DEFAULT 0,
            number INTEGER NOT NULL, opener_id TEXT NOT NULL, opener_name TEXT NOT NULL DEFAULT '', claimed_by TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS invite_links (
            guild_id TEXT NOT NULL, code TEXT NOT NULL, user_id TEXT NOT NULL, PRIMARY KEY (guild_id, code))""",
        """CREATE TABLE IF NOT EXISTS invite_joins (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '', inviter_id TEXT NOT NULL,
            inviter_name TEXT NOT NULL DEFAULT '', joined_at TEXT NOT NULL, left_at TEXT NOT NULL DEFAULT '',
            counted INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (guild_id, user_id))""",
        """CREATE TABLE IF NOT EXISTS giveaway_entries (
            item_id INTEGER NOT NULL, user_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '', won INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (item_id, user_id))""",
        """CREATE TABLE IF NOT EXISTS member_birthdays (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '', month INTEGER NOT NULL, day INTEGER NOT NULL,
            year INTEGER NOT NULL DEFAULT 0, announced TEXT NOT NULL DEFAULT '', role_until TEXT NOT NULL DEFAULT '', PRIMARY KEY (guild_id, user_id))""",
        """CREATE TABLE IF NOT EXISTS coin_accounts (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '', balance INTEGER NOT NULL DEFAULT 0,
            daily_at TEXT NOT NULL DEFAULT '', streak INTEGER NOT NULL DEFAULT 0, work_at TEXT NOT NULL DEFAULT '', PRIMARY KEY (guild_id, user_id))""",
        """CREATE TABLE IF NOT EXISTS coin_inventory (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, item_id INTEGER NOT NULL, count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (guild_id, user_id, item_id))""",
        """CREATE TABLE IF NOT EXISTS temporary_voice (
            channel_id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, hub_id INTEGER NOT NULL, number INTEGER NOT NULL, owner_id TEXT NOT NULL,
            owner_left_at TEXT NOT NULL DEFAULT '', empty_since TEXT NOT NULL DEFAULT '')""",
        """CREATE TABLE IF NOT EXISTS plan_members (
            guild_id TEXT NOT NULL, item_id INTEGER NOT NULL, user_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '',
            until TEXT NOT NULL, warned INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (guild_id, item_id, user_id))""",
        """CREATE TABLE IF NOT EXISTS wallet_links (
            guild_id TEXT NOT NULL, user_id TEXT NOT NULL, address TEXT NOT NULL, checked_at TEXT NOT NULL DEFAULT '', PRIMARY KEY (guild_id, user_id))""",
        """CREATE TABLE IF NOT EXISTS wallet_requests (
            token TEXT PRIMARY KEY, guild_id TEXT NOT NULL, user_id TEXT NOT NULL, username TEXT NOT NULL DEFAULT '', expires_at TEXT NOT NULL)""",
    ):
        connection.execute(statement)


def _load(text):
    try:
        value = json.loads(text or "{}")
    except ValueError:
        value = {}
    return value if isinstance(value, dict) else {}


def _item(row):
    part = items_kind(row["plugin"], row["kind"]) if row["plugin"] in PLUGINS else None
    if part is None:
        return None
    definition = with_defaults(part.sections, _load(row["definition"]))
    return {"id": int(row["id"]), "guild_id": row["guild_id"], "plugin": row["plugin"], "kind": row["kind"], "enabled": bool(row["enabled"]),
            "state": _load(row["state"]), "name": definition.get("name") or definition.get("account") or definition.get("template") or part.noun, "d": definition}


def list_plugin_items(connection, guild_id=None, plugin=None, kind=None, enabled=None):
    """Items, oldest first. The filled-in options are in item["d"]."""
    ensure_plugins_schema(connection)
    wheres, values = [], []
    for column, value in (("guild_id", guild_id), ("plugin", plugin), ("kind", kind)):
        if value is not None:
            wheres.append(f"{column} = ?")
            values.append(str(value))
    if enabled is not None:
        wheres.append("enabled = ?")
        values.append(1 if enabled else 0)
    where = f" WHERE {' AND '.join(wheres)}" if wheres else ""
    rows = connection.execute(f"SELECT * FROM plugin_items{where} ORDER BY id", tuple(values)).fetchall()
    return [item for item in map(_item, rows) if item]


def get_plugin_item(connection, guild_id, item_id):
    ensure_plugins_schema(connection)
    if not str(item_id or "").isdigit():
        return None
    row = connection.execute("SELECT * FROM plugin_items WHERE id = ? AND guild_id = ?", (int(item_id), str(guild_id))).fetchone()
    return _item(row) if row else None


def save_plugin_item(connection, guild_id, key, kind, values, item_id=None):
    """Save checked values. Returns the item's ID."""
    ensure_plugins_schema(connection)
    stored, now = json.dumps(values), now_iso()
    if item_id:
        connection.execute("UPDATE plugin_items SET definition = ?, updated_at = ? WHERE id = ? AND guild_id = ?",
                           (stored, now, int(item_id), str(guild_id)))
        return int(item_id)
    part = items_kind(key, kind)
    if len(list_plugin_items(connection, guild_id, key, kind)) >= part.limit:
        raise ValueError(f"This server already has {part.limit} {part.plural}, which is the most it can have.")
    cursor = connection.execute(
        "INSERT INTO plugin_items (guild_id, plugin, kind, definition, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (str(guild_id), key, kind, stored, now, now))
    return int(cursor.lastrowid)


def set_plugin_item(connection, item_id, enabled=None, state=None):
    """Switch an item, or change what the bot remembers about it. state's keys
    are put on top of what is there, read again first, so the website and the
    bot don't undo each other's changes."""
    if enabled is not None:
        connection.execute("UPDATE plugin_items SET enabled = ? WHERE id = ?", (1 if enabled else 0, int(item_id)))
    if state is not None:
        row = connection.execute("SELECT state FROM plugin_items WHERE id = ?", (int(item_id),)).fetchone()
        if row:
            merged = {key: value for key, value in {**_load(row["state"]), **state}.items() if value is not None}
            connection.execute("UPDATE plugin_items SET state = ? WHERE id = ?", (json.dumps(merged), int(item_id)))


def delete_plugin_item(connection, guild_id, item_id):
    item = get_plugin_item(connection, guild_id, item_id)
    if item:
        connection.execute("DELETE FROM giveaway_entries WHERE item_id = ?", (item["id"],))
        connection.execute("DELETE FROM coin_inventory WHERE item_id = ?", (item["id"],))
        connection.execute("DELETE FROM plugin_items WHERE id = ?", (item["id"],))
    return item


def get_note(connection, guild_id, name):
    ensure_plugins_schema(connection)
    row = connection.execute("SELECT value FROM plugin_notes WHERE guild_id = ? AND name = ?", (str(guild_id), name)).fetchone()
    return row["value"] if row else ""


def set_note(connection, guild_id, name, value):
    ensure_plugins_schema(connection)
    connection.execute(
        "INSERT INTO plugin_notes (guild_id, name, value) VALUES (?, ?, ?) "
        "ON CONFLICT(guild_id, name) DO UPDATE SET value = excluded.value", (str(guild_id), name, str(value)))


# -- times -----------------------------------------------------------------

def moment(text):
    """A saved UTC time as a datetime, or None."""
    try:
        value = datetime.fromisoformat(str(text or ""))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def local_moment(text, zone):
    """A date and time from the form, in the server's time zone."""
    try:
        return datetime.strptime(str(text or ""), "%Y-%m-%dT%H:%M").replace(tzinfo=zone)
    except ValueError:
        return None


def reminder_due(item, now, last):
    """Whether a reminder should be sent now. now is in the server's time zone,
    last is when it was last sent. A missed one is still sent for 10 minutes."""
    if str(now.weekday()) not in item["days"]:
        return False
    hour, minute = map(int, item["start"].split(":"))
    start = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if now < start:
        return False
    slot = start
    if item["on"]["repeat"]:
        passed = int((now - start).total_seconds() // 60)
        slot = start + timedelta(minutes=passed - passed % item["every"])
        if item["end"] and slot.strftime("%H:%M") > item["end"]:
            return False
    return now - slot < timedelta(minutes=10) and (last is None or last < slot)


def next_birthday(month, day, today):
    """The next time this birthday comes round. 29 February becomes 28 in other years."""
    for year in (today.year, today.year + 1):
        found = birthday_in(year, month, day)
        if found >= today:
            return found
    return birthday_in(today.year + 1, month, day)


def birthday_in(year, month, day):
    try:
        return date(year, month, day)
    except ValueError:
        return date(year, 2, 28)


def ordinal(value):
    ending = "th" if 10 <= value % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(value % 10, "th")
    return f"{value}{ending}"


def parse_birthday(text, need_year=False, today=None):
    """(month, day, year or 0) from "24 December 1999", "24/12" or "1999-12-24"."""
    today = today or date.today()
    text = " ".join(str(text or "").replace(",", " ").split())
    found = None
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
        try:
            found = datetime.strptime(text, pattern).date()
            break
        except ValueError:
            continue
    if found:
        if not today.year - 120 <= found.year <= today.year or found > today:
            raise ValueError("That birth year can't be right.")
        return found.month, found.day, found.year
    for pattern in ("%d/%m", "%d.%m", "%d %B", "%d %b", "%B %d", "%b %d"):
        try:
            # 2000 was a leap year, so 29 February works.
            found = datetime.strptime(f"{text} 2000", f"{pattern} %Y").date()
            break
        except ValueError:
            continue
    if not found:
        raise ValueError("Write the date like 24 December, 24/12 (day first) or 24 December 1999.")
    if need_year:
        raise ValueError("This server also wants the year, like 24 December 1999.")
    return found.month, found.day, 0
