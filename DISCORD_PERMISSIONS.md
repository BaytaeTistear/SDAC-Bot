# Discord Bot Permissions

Use OAuth2 URL Generator in the Discord Developer Portal with these scopes:

- `bot`
- `applications.commands`

Recommended bot permissions for the current SDAC features:

- View Channels
- Send Messages
- Embed Links
- Attach Files
- Read Message History
- Manage Messages
- Manage Roles
- Change Nickname
- View Audit Log
- Use Slash Commands / Application Commands
- Add Reactions
- Use External Emojis
- Send Messages in Threads

View Audit Log lets the server event log show who kicked, banned, unbanned or
timed out a member, changed nicknames or roles, edited channels and roles, and
deleted other people's messages, along with the reason they gave. Without it,
Sana still records every event but shows the moderator as unknown. Embed Links
is needed for Sana's embed-style messages and for event-log posts in Discord.

Change Nickname lets Sana set its own nickname from setup.

Create Expressions and Manage Expressions are for the website's Emojis page, which
adds, renames and deletes the server's emoji. Sana doesn't need them for anything
else.

The Moderator and Honeypot pages can use Kick Members, Ban Members and Time Out
Members (and Manage Channels for `/mod slowmode` and for making a channel). They
are off by default, so the invite link doesn't ask for these. Add them to Sana's
role on the servers that turn those features on; Bot Access lists what is missing.

The optional plugins need these only while they are on. Each plugin's own page
and Bot Access list what is missing:

| Plugin | Permissions |
| --- | --- |
| Invite Tracker | Create Invite, Manage Server |
| Ticketing | Manage Channels, Manage Roles, Manage Messages |
| Statistics Channels | Manage Channels, Connect |
| Temporary Channels | Manage Channels, Manage Roles, Move Members, Connect |
| Birthdays, Economy, Monetize, Gating | Manage Roles, if they give a role |
| Twitch Alerts | Manage Roles, for the role while streaming |
| Monetize, "Remove members" | Kick Members |

Manage Roles is for level roles, the member of the week role, event and meetup
roles, and self-assignable reaction roles.

Move Sana's bot role above every level role and every role that members can
self-assign. Discord does
not let a bot assign roles above its highest role. The moderator website hides
roles Sana cannot safely assign, and the event/meetup approval controls explain
this when no eligible roles are available.

Voice chat XP (off unless a server turns it on) needs no extra permission, but
Sana must be able to see a voice channel (View Channel) to give XP to the
members in it. Level-up messages for voice XP are posted in the voice channel's
chat, which needs Send Messages there.

Current permissions integer:

```text
9074528087232
```

This is the number Sana's own invite links use (set `SDAC_BOT_PERMISSIONS` to
change it). Before 4.5.6 the invite links used `274878221376`, which left out
Manage Messages, Read Message History, View Audit Log and Use Slash Commands.
From 4.5.6 to 4.6.0 they used `277025778880`, which left out Manage Roles, and
4.6.1 used `277294214336`, which left out Change Nickname. From 4.6.2 to 4.8.15
they used `277361323200`, which left out Create Expressions and Manage
Expressions.
Servers that invited Sana with an older link can add the missing permissions to
Sana's role in Server Settings > Roles instead of re-inviting.

The bot does not need Administrator for normal use. Server admins should only
grant access to the channels where SDAC submissions, approvals, weekly posts,
guessing games, summaries, errors and the optional event log should appear.

## Privileged Gateway Intents

In the Developer Portal, open your application, then Bot > Privileged Gateway
Intents, and turn on:

- **Message Content Intent**: submissions, guessing games and the event log's
  message text (edits show before and after; deletions show what was deleted).
- **Server Members Intent**: the event log's joins, leaves, kicks, nickname
  changes, role changes and timeouts.
- **Presence Intent** (optional): only for "Role while streaming" under Twitch
  Alerts. Also set `SANA_PRESENCE_INTENT=1`. Turn it on in the Developer Portal
  first, because Sana can't start if she asks for an intent she doesn't have.

If Server Members Intent is off, Sana does not crash. It prints a warning at
startup, sends it to the configured system error channel, and keeps running
without member events. Messages, bans, unbans, channel, role and invite changes
are still logged. Turn the intent on and restart Sana to get member events.
Bots in 100 or more servers need Discord's approval for this intent.

## Event Log Channel

The event log is always saved for the dashboard's **Event Log** page
(`/admin/event-log`). Posting it into Discord is off by default. A server admin
can turn it on with:

```text
/eventlog channel:#mod-log
```

and turn it off again with `/eventlog` and no channel. Sana needs View Channel,
Send Messages and Embed Links in that channel. Events that happen in the log
channel itself are not logged, so the channel does not log its own posts.

Moderators can also opt in to DMs for the events they choose with `/modalerts`
(Discord shows it to members with Timeout Members). Sana needs nothing extra for
this, but each moderator must allow Direct Messages from the server.

After inviting the bot or changing channel overrides, run:

```text
/checkpermissions
/repairpermissions
```

Those commands check configured SDAC channels and report missing required bot
permissions. `/repairpermissions` also includes a bot re-authorization link when
the bot client ID is configured.
